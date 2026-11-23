"""Operate only on the configured disposable Gitea issue and Mailpit test mailbox."""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from urllib.error import HTTPError
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from delivery import TestServices,api,deliver
from domain import command,seed,view
from store import sql,tx


def provision(p):
    base=os.environ["GITEA_URL"]+"/api/v1"
    try:
        api(base+"/repos/"+os.environ["GITEA_REPO"],headers=p.headers())
    except HTTPError as e:
        if e.code!=404:raise
        api(base+"/user/repos","POST",{"name":"underwriting","private":True,"auto_init":True},p.headers())
    try:
        api(p.issue(),headers=p.headers())
    except HTTPError as e:
        if e.code!=404:raise
        record=api(base+"/repos/"+os.environ["GITEA_REPO"]+"/issues","POST",{"title":"North Quay | disposable acceptance record","body":"Integration test record."},p.headers())
        assert record["number"]==int(os.environ["GITEA_ISSUE"])


def verify(p):
    tenant=os.environ["INTEGRATION_TENANT"]
    cid="NQ-INTEGRATION"
    seed("revision",tenant,cid,"North Quay integration test")
    c=view(tenant,cid)
    def act(role,op,**params):command(tenant,cid,role+".demo",op,params)
    if not c["effects"]:
        act("engineer","answer",reason="IST-17 signed for A. Cause not established.")
        act("senior","decide",revision=view(tenant,cid)["buildings"]["A"]["rev"],reason="Refer coverage pending damage and reserve lender confirmation.")
        act("liaison","draft",reason="Please supply the NQ integration damage chronology.")
        act("senior","send",reason="Please supply the NQ integration damage chronology.")
    for effect in view(tenant,cid)["effects"]:
        eid,kind=effect["id"],effect["kind"]
        try:deliver(tenant,eid,p,crash=True)
        except SystemExit:pass
        for _ in range(2):deliver(tenant,eid,p)
        assert p.exists(tenant,eid,kind)
        if kind=="case":
            assert api(p.issue(),headers=p.headers())["body"].count("[quay:"+eid+"]")==1
        else:
            from urllib.parse import urlencode
            found=api(os.environ["MAILPIT_URL"]+"/api/v1/search?"+urlencode({"query":"message-id:"+p.message_id(tenant,eid)}))
            assert found["total"]==1
            from email.message import EmailMessage
            from email import policy
            from smtplib import SMTP
            from replies import poll_mailpit,process_replies
            msg=EmailMessage(policy=policy.SMTP)
            msg["From"]=os.getenv("TEST_BROKER","broker@quay.test")
            msg["To"]="desk@quay.test"
            msg["Subject"]="Re: integration test"
            msg["Message-ID"]="<"+hashlib.sha256(eid.encode()).hexdigest()+"@broker.test>"
            msg["In-Reply-To"]="<"+p.message_id(tenant,eid)+">"
            msg.set_content("The adjuster is assembling the signed report.")
            with SMTP(os.environ["MAILPIT_HOST"],int(os.getenv("MAILPIT_PORT","1025")),timeout=8) as smtp:
                smtp.send_message(msg)
            for _ in range(2):
                poll_mailpit()
                process_replies()
            assert sum(m.get("reply_to")==eid for m in view(tenant,cid)["messages"])==1
    print("One approved case marker, one outbound clarification, one threaded broker reply after replay.")


if __name__=="__main__":
    a=argparse.ArgumentParser()
    a.add_argument("command",choices=["provision","verify"])
    args=a.parse_args()
    (provision if args.command=="provision" else verify)(TestServices())

