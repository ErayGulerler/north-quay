import argparse
import json
import logging
import os
import time
from contextlib import ExitStack
from domain import seed_all
from review import analyze,graph
from delivery import deliver
from store import PG,DSN,get,save,sql,tx,now


def record(tenant,cid,b,rev,result):
    key=b+"/"+str(rev)
    with tx(True) as db:
        c=get(db,tenant,cid,True)
        item=c["buildings"][b]
        if key in c["runs"] or item["rev"]!=rev:
            return
        c["runs"][key]=dict(result,started=now())
        c["trace"].extend(result.get("trace",[]))
        save(db,c)


def process(tenant,cid,flow=None):
    with tx() as db:
        c=get(db,tenant,cid)
    for b,item in c["buildings"].items():
        rev=item["rev"]
        key=f"{b}/{rev}"
        if item["status"]=="Review required" and key not in c["runs"]:
            if flow:
                cfg={"configurable":{"thread_id":f"{tenant}/{cid}/{key}"},"recursion_limit":8}
                snap=flow.get_state(cfg)
                if not snap.values:
                    flow.invoke(dict(tenant=tenant,cid=cid,building=b,revision=rev),cfg)
                result=flow.get_state(cfg).values["review"]
            else:
                result=analyze(c,b)
            record(tenant,cid,b,rev,result)
        for previous,run in c["runs"].items():
            if run["building"]!=b or run["status"] not in ("Waiting for reviewer","Needs attention") or run["revision"]==rev:
                continue
            d=next((x for x in item["decisions"] if x["revision"]==run["revision"]),None)
            accepted=bool(d and d["revision"]+1==rev)
            if accepted:
                from webapi import account
                accepted=account(d["actor"])==(tenant,"senior")
            if flow:
                from langgraph.types import Command
                cfg={"configurable":{"thread_id":f"{tenant}/{cid}/{previous}"}}
                state=flow.get_state(cfg)
                if state.next:
                    flow.invoke(Command(resume={"id":d["id"] if d else ""}),cfg)
                accepted=flow.get_state(cfg).values.get("receipt",{}).get("accepted",False)
            with tx(True) as db:
                current=get(db,tenant,cid,True)
                if current["buildings"][b]["rev"]!=rev:
                    continue
                current["runs"][previous].update(status="Completed" if accepted else "Superseded",resumed=now())
                save(db,current)


def tick(flow=None):
    with tx() as db:
        keys=list(sql(db,"SELECT tenant,id FROM cases"))
        effects=list(sql(db,"SELECT tenant,id FROM effects WHERE status!='Sent'"))
    for tenant,cid in keys:
        process(tenant,cid,flow)
    for tenant,eid in effects:
        deliver(tenant,eid)
    from replies import poll_mailpit,process_replies
    if os.getenv("QUAY_PROVIDER")=="test-services":
        poll_mailpit()
    if os.getenv("QUAY_PROVIDER")=="local-services":
        from local_services import LocalServices
        LocalServices().receive()
    process_replies()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--once",action="store_true")
    args=parser.parse_args()
    seed_all()
    with ExitStack() as stack:
        flow=None
        if PG:
            from langgraph.checkpoint.postgres import PostgresSaver
            saver=stack.enter_context(PostgresSaver.from_conn_string(DSN))
            saver.setup()
            flow=graph(saver)
        while True:
            try:
                if os.environ.get("QUAY_MODE")=="aws":
                    from cloudio import cloud_tick
                    cloud_tick(flow)
                else:
                    tick(flow)
            except Exception as exc:
                if args.once:
                    raise
                logging.error("Worker tick deferred: %s",type(exc).__name__)
                time.sleep(3)
            if args.once:
                return
            time.sleep(2)

if __name__=="__main__":
    main()

