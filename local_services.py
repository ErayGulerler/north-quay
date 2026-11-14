"""Filesystem Maildir and an independently persisted case register, both for synthetic data."""
import json
import mailbox
import os
import secrets
import subprocess
import sys
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError

import store
from delivery import TestServices
from store import Problem,sql,tx


class LocalServices:
    def __init__(self):
        self.root=store.ROOT/"services"
        self.root.mkdir(parents=True,exist_ok=True)
        self.tenant=os.getenv("INTEGRATION_TENANT","harbour")
        self.script=Path(__file__).parent/"ops/case_register.py"
        self.token=os.getenv("QUAY_REGISTER_TOKEN","local-fixture-key")
    def check(self,tenant):
        if tenant!=self.tenant:
            raise Problem(403,"No case register or mailbox configured for this tenant")
    def mailbox(self,name):
        return mailbox.Maildir(str(self.root/name),create=True)
    def register(self,tenant,method,path,data=None):
        self.check(tenant)
        auth="Bearer "+self.token
        url=os.getenv("QUAY_REGISTER_URL")
        if url:
            req=Request(url.rstrip("/")+path,data=json.dumps(data).encode() if data is not None else None,method=method,
                        headers={"Authorization":auth,"X-Quay-Tenant":tenant,"Content-Type":"application/json"})
            try:
                with urlopen(req,timeout=8) as res:return res.status,json.load(res)
            except HTTPError as ex:return ex.code,json.load(ex)
        env={**os.environ,"QUAY_REGISTER_DATA":str(self.root/"register"),"QUAY_REGISTER_TENANT":tenant,"QUAY_REGISTER_TOKEN":self.token}
        result=subprocess.run([sys.executable,str(self.script)],input=json.dumps(dict(method=method,path=path,data=data,tenant=tenant,authorization=auth)),text=True,
                              capture_output=True,timeout=10,check=True,env=env)
        reply=json.loads(result.stdout)
        return reply["status"],reply["body"]
    def case_id(self,tenant,eid):
        with tx() as db:
            row=sql(db,"SELECT caseid FROM effects WHERE tenant=? AND id=?",(tenant,eid)).fetchone()
        if not row:
            raise Problem(404,"Unknown authorized action")
        return row[0]
    def exists(self,tenant,eid,kind):
        self.check(tenant)
        if kind=="email":
            mid=TestServices().message_id(tenant,eid)
            box=self.mailbox("broker-inbox")
            return any(str(BytesParser(policy=policy.default).parsebytes(box.get_bytes(k)).get("Message-ID","")).strip().strip("<>")==mid for k in box.iterkeys())
        path="/v1/cases/"+self.case_id(tenant,eid)+"/decisions/"+eid
        status,_=self.register(tenant,"GET",path)
        if status not in (200,404):raise RuntimeError("Case register lookup failed")
        return status==200
    def send(self,tenant,eid,kind,payload):
        self.check(tenant)
        if kind=="email":
            msg=EmailMessage(policy=policy.SMTP)
            msg["From"],msg["To"]="desk@quay.test",os.getenv("TEST_BROKER","broker@quay.test")
            msg["Subject"]="North Quay | clarification requested"
            msg["Message-ID"]="<"+TestServices().message_id(tenant,eid)+">"
            msg.set_content(payload)
            self.mailbox("broker-inbox").add(msg.as_bytes(policy=policy.default))
            return
        cid=self.case_id(tenant,eid)
        path="/v1/cases/"+cid
        first,_=self.register(tenant,"PUT",path,{"title":"Underwriting case "+cid})
        if first!=200:raise RuntimeError("Case register unavailable")
        result,_=self.register(tenant,"PUT",path+"/decisions/"+eid,json.loads(payload))
        if result!=200:raise RuntimeError("Case register refused signed record")
    def receive(self):
        from replies import capture
        mb=self.mailbox("desk-inbox")
        for key in mb.iterkeys():
            raw=mb.get_bytes(key)
            with tx(True) as db:
                capture(db,self.tenant,raw)

