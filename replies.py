"""Correlate raw test-mailbox messages to an authorized original outbox intent."""
import os
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import parseaddr
from urllib.parse import quote,urlencode
from urllib.request import urlopen

from delivery import TestServices,api
from domain import add_doc,event,invalidate
from store import Problem,digest,get,original,retain,save,sql,tx


def message_id(tenant,eid):
    return TestServices().message_id(tenant,eid)


def capture(db,tenant,raw):
    if len(raw)>5_000_000:
        raise Problem(413,"Message exceeds 5 MB.")
    sha=retain(db,tenant,raw)
    sql(db,"INSERT INTO inbound VALUES(?,?,?) ON CONFLICT DO NOTHING",(tenant,sha,"Received"))


def simulated_reply(db,c,b,body):
    if not body.strip():
        raise Problem(422,"Enter the broker's reply.")
    threads=c.get("threads",{})
    ids=[eid for (eid,) in sql(db,"SELECT id FROM effects WHERE tenant=? AND caseid=? AND kind='email' AND status='Sent'",(c["tenant"],c["id"])) if threads.get(eid,{}).get("building","A")==b]
    if not ids:
        raise Problem(409,"Wait for a sent clarification for this building.")
    parent=message_id(c["tenant"],ids[-1])
    msg=EmailMessage(policy=policy.SMTP)
    msg["From"]=os.getenv("TEST_BROKER","broker@quay.test")
    msg["To"]="desk@quay.test"
    msg["Subject"]="Re: clarification requested"
    msg["In-Reply-To"]="<"+parent+">"
    msg["Message-ID"]="<"+digest((parent+body).encode())[:32]+"@broker.test>"
    msg.set_content(body)
    if os.getenv("QUAY_PROVIDER")=="local-services":
        from local_services import LocalServices
        services=LocalServices()
        services.check(c["tenant"])
        services.mailbox("desk-inbox").add(msg.as_bytes(policy=policy.default))
    else:
        capture(db,c["tenant"],msg.as_bytes())


def poll_mailpit():
    tenant=os.environ["INTEGRATION_TENANT"]
    url=os.environ["MAILPIT_URL"].rstrip("/")
    start=0
    while True:
        params=urlencode({"query":"to:desk@quay.test","start":start,"limit":100})
        page=api(url+"/api/v1/search?"+params)
        messages=page.get("messages",[])
        for message in messages:
            with urlopen(url+"/api/v1/message/"+quote(message["ID"],safe="")+"/raw",timeout=8) as response:
                raw=response.read(5_000_001)
            if len(raw)<=5_000_000:
                with tx(True) as db:
                    capture(db,tenant,raw)
        start+=len(messages)
        if not messages or start>=page["total"]:
            return


def process_replies():
    with tx() as db:
        pending=list(sql(db,"SELECT tenant,sha FROM inbound WHERE status='Received'"))
    for tenant,sha in pending:
        with tx(True) as db:
            raw=original(db,tenant,sha)
            msg=BytesParser(policy=policy.default).parsebytes(raw)
            parent=str(msg.get("In-Reply-To","")).strip("<> ")
            sender=parseaddr(str(msg.get("From","")))[1].lower()
            deliveries=sql(db,"SELECT id,caseid FROM effects WHERE tenant=? AND kind='email' AND status IN ('Sent','Might have been sent')",(tenant,))
            thread=next(((eid,cid) for eid,cid in deliveries if message_id(tenant,eid)==parent),None)
            status="Needs intake matching"
            if thread and sender==os.getenv("TEST_BROKER","broker@quay.test").lower():
                eid,cid=thread
                c=get(db,tenant,cid,True)
                mid=str(msg.get("Message-ID") or sha)
                b=c.get("threads",{}).get(eid,{}).get("building","A")
                dedupe="mailbox:"+mid
                if dedupe not in c["seen"]:
                    key=add_doc(db,c,"broker-reply.eml",raw,b,kind="broker_reply")
                    c["seen"][dedupe]=sha
                    c["messages"].append(dict(id=mid,subject=str(msg.get("Subject","Broker reply")),doc=key,reply_to=eid))
                    invalidate(c,["service."+b],"mailbox","Broker reply received for Building "+b)
                    event(c,"mailbox","Broker reply received",str(msg.get("Subject","")),c["docs"][key]["evidence"])
                    c["rev"]+=1
                    save(db,c)
                status="Filed" if c["seen"][dedupe]==sha else "Message ID collision"
            else:
                from inbox import stage
                try:
                    stage(db,tenant,raw,1)
                except Problem:
                    status="Message ID collision"
            sql(db,"UPDATE inbound SET status=? WHERE tenant=? AND sha=?",(status,tenant,sha))

