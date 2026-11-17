"""Durable outbox. Arm the intent before the provider call; reconcile before any retry."""
import hashlib
import json
import os
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import quote,urlencode
from urllib.request import Request,urlopen

from store import sql,tx


def api(url,method="GET",body=None,headers=None):
    req=Request(url,data=json.dumps(body).encode() if body is not None else None,method=method,headers={"Content-Type":"application/json",**(headers or {})})
    with urlopen(req,timeout=8) as res:
        return json.load(res)


class LocalProvider:
    def exists(self,tenant,eid,kind):
        with tx() as db:
            return bool(sql(db,"SELECT id FROM mailbox WHERE tenant=? AND id=?",(tenant,eid)).fetchone())
    def send(self,tenant,eid,kind,payload):
        with tx(True) as db:
            sql(db,"INSERT INTO mailbox VALUES(?,?,?) ON CONFLICT DO NOTHING",(tenant,eid,payload))


class TestServices:
    """Mailpit HTTP search + SMTP, Gitea issues REST API. Only designated tenant/test record."""
    def check(self,tenant):
        if tenant!=os.environ["INTEGRATION_TENANT"]:
            raise ValueError("No test destination configured for tenant")
    def message_id(self,tenant,eid):
        return hashlib.sha256((tenant+"/"+eid).encode()).hexdigest()+"@quay.test"
    def issue(self,number=None):
        return os.environ["GITEA_URL"].rstrip("/")+"/api/v1/repos/"+"/".join(quote(x,safe="") for x in os.environ["GITEA_REPO"].split("/"))+"/issues/"+str(int(number or os.environ["GITEA_ISSUE"]))
    def target_issue(self,tenant,eid):
        with tx() as db:
            row=sql(db,"SELECT caseid FROM effects WHERE tenant=? AND id=? AND kind='case'",(tenant,eid)).fetchone()
        targets=json.loads(os.getenv("GITEA_CASE_ISSUES","{}"))
        targets.setdefault(os.getenv("GITEA_CASE_ID","NQ-INTEGRATION"),os.environ["GITEA_ISSUE"])
        if not row or row[0] not in targets:
            raise ValueError("No external test issue mapped to this case")
        return self.issue(targets[row[0]])
    def headers(self):
        if os.getenv("GITEA_TOKEN"):
            return {"Authorization":"token "+os.environ["GITEA_TOKEN"]}
        import base64
        cred="desk-test:"+os.environ["GITEA_TEST_PASSWORD"]
        return {"Authorization":"Basic "+base64.b64encode(cred.encode()).decode()}
    def exists(self,tenant,eid,kind):
        self.check(tenant)
        if kind=="email":
            mid=self.message_id(tenant,eid)
            result=api(os.environ["MAILPIT_URL"].rstrip("/")+"/api/v1/search?"+urlencode({"query":"message-id:"+mid}))
            return any(m.get("MessageID","").strip("<>")==mid for m in result.get("messages",[]))
        return "[quay:"+eid+"]" in api(self.target_issue(tenant,eid),headers=self.headers()).get("body","")
    def send(self,tenant,eid,kind,payload):
        self.check(tenant)
        if kind=="email":
            msg=EmailMessage()
            msg["From"]="desk@quay.test"
            msg["To"]=os.getenv("TEST_BROKER","broker@quay.test")
            msg["Subject"]="North Quay | clarification requested"
            msg["Message-ID"]="<"+self.message_id(tenant,eid)+">"
            msg.set_content(payload)
            secure=os.getenv("QUAY_MODE")=="aws" or os.getenv("MAILPIT_SMTP_TLS")=="1"
            connection=smtplib.SMTP_SSL if secure else smtplib.SMTP
            options={"context":ssl.create_default_context()} if secure else {}
            with connection(os.environ["MAILPIT_HOST"],int(os.getenv("MAILPIT_PORT","465" if secure else "1025")),timeout=8,**options) as smtp:
                smtp.send_message(msg)
        else:
            target=self.target_issue(tenant,eid)
            issue=api(target,headers=self.headers())
            d=json.loads(payload)
            marker="[quay:"+eid+"]"
            if marker not in issue["body"]:
                api(target,"PATCH",{"body":issue["body"]+"\n\n"+marker+" "+d["outcome"]+" · "+d["actor"]+"\n"+d["reason"]},self.headers())


def deliver(tenant,eid,provider=None,crash=False):
    if provider is None:
        mode=os.getenv("QUAY_PROVIDER","local-receipts")
        if mode=="local-services":
            from local_services import LocalServices
            provider=LocalServices()
        else:
            provider=TestServices() if mode=="test-services" else LocalProvider()
    with tx(True) as db:
        from store import PG
        row=sql(db,"SELECT kind,payload,status FROM effects WHERE tenant=? AND id=?"+(" FOR UPDATE" if PG else ""),(tenant,eid)).fetchone()
        if not row or row[2]=="Sent":
            return
        kind,payload,old=row
        if old=="Queued":
            sql(db,"UPDATE effects SET status='Might have been sent' WHERE tenant=? AND id=?",(tenant,eid))
    try:
        if not provider.exists(tenant,eid,kind):
            if old!="Queued":
                return  # A negative lookup may be eventual. Keep the uncertain item visible.
            provider.send(tenant,eid,kind,payload)
        if crash:
            raise SystemExit("Injected crash after remote acceptance")
        status="Sent" if provider.exists(tenant,eid,kind) else "Might have been sent"
    except Exception:
        status="Might have been sent"
    with tx(True) as db:
        sql(db,"UPDATE effects SET status=? WHERE tenant=? AND id=? AND status!='Sent'",(status,tenant,eid))

