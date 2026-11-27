"""Exercise the actual local integrations in a new disposable data directory."""
import json
import os
import sys
import tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import store
from delivery import deliver
from domain import command,seed_all,view
from local_services import LocalServices
from replies import process_replies

def verify():
    if store.PG:raise SystemExit("Use a fresh offline process with DATABASE_URL unset.")
    previous=store.ROOT
    with tempfile.TemporaryDirectory() as td:
        store.ROOT=Path(td)
        try:
            seed_all()
            p=LocalServices()
            cid,tenant="NQ","harbour"
            def cmd(op,role,**args):
                command(tenant,cid,role+".demo",op,{"building":"A",**args})
            cmd("answer","engineer",reason="IST-17 witnessed and signed on 13 July 2028.")
            cmd("decide","senior",revision=view(tenant,cid)["buildings"]["A"]["rev"],reason="Refer coverage pending damage and reserve lender confirmation.")
            cmd("draft","liaison",reason="Please supply the loss adjuster report.")
            cmd("send","senior",reason="Please supply the loss adjuster report.")
            effects=view(tenant,cid)["effects"]
            for e in effects:
                try:deliver(tenant,e["id"],p,crash=True)
                except SystemExit:pass
                assert next(i for i in view(tenant,cid)["effects"] if i["id"]==e["id"])["status"]=="Might have been sent"
                deliver(tenant,e["id"],LocalServices())
                deliver(tenant,e["id"],LocalServices())
            decision=view(tenant,cid)["buildings"]["A"]["decisions"][-1]
            status,record=p.register(tenant,"GET","/v1/cases/NQ")
            assert status==200 and record["decisions"]==[decision]
            assert p.register(tenant,"GET","/v1/cases/NQE")[0]==404
            assert len(list(p.mailbox("broker-inbox")))==1
            cmd("test_reply","liaison",reason="Signed test available. No cause established.")
            for _ in range(2):
                LocalServices().receive()
                process_replies()
            messages=[m for m in view(tenant,cid)["messages"] if m.get("reply_to")]
            assert len(messages)==1
            return dict(mode="offline",case_register="Independent WSGI application, subprocess transport, separate SQLite file",
                        mailbox="Two filesystem Maildirs with original MIME bytes",case_id=record["id"],signed_record=decision["id"],
                        actor=decision["actor"],signed_evidence_count=len(decision["evidence"]),authorized_actions=len(effects),
                        crash_after_acceptance=len(effects),case_records=len(record["decisions"]),outgoing_messages=1,threaded_replies=1,
                        duplicate_actions=0,unrelated_case_http_status=404)
        finally:
            store.ROOT=previous

if __name__=="__main__":
    os.environ["QUAY_PROVIDER"]="local-services"
    print(json.dumps(verify(),indent=2))

