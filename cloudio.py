"""AWS mode only. Originals and passages are distinct S3 prefixes."""
import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from store import get,save,original,sql,tx,now


@lru_cache(maxsize=8)
def client(name):
    import boto3
    return boto3.client(name,region_name=os.getenv("AWS_REGION","us-east-1"))


def bucket():
    return os.environ["SOURCE_BUCKET"]


def put(key,data,**extra):
    return client("s3").put_object(Bucket=bucket(),Key=key,Body=data,**extra)


def archive_export(c,data):
    put(f"exports/{c['tenant']}/{c['id']}/{c['rev']}.html",data,ContentType="text/html")


def retrieve(c,b,ids):
    if not ids:
        return []
    def eq(k,v):
        return {"equals":{"key":k,"value":v}}
    filters=[eq("tenant",c["tenant"]),eq("case_id",c["id"]),{"orAll":[eq("building",b),eq("building","campus")]},
             {"in":{"key":"evidence_id","value":ids}}]
    resp=client("bedrock-agent-runtime").retrieve(knowledgeBaseId=os.environ["KB_ID"],retrievalQuery={"text":"Delay in customer service due to specified physical damage. Applicable wording and replacement endorsements."},
        retrievalConfiguration={"vectorSearchConfiguration":{"numberOfResults":min(30,len(ids)+3),"filter":{"andAll":filters}}})
    return [r["metadata"]["evidence_id"] for r in resp["retrievalResults"] if r.get("metadata",{}).get("evidence_id") in ids and r["metadata"].get("tenant")==c["tenant"] and r["metadata"].get("case_id")==c["id"] and r["metadata"].get("building") in (b,"campus")]


def sync(tenant,cid):
    with tx() as db:
        c=get(db,tenant,cid)
    retry = c.get("ingestion_retry", {})
    if retry.get("after", "") > now():
        return
    pending=[d for d in c["docs"].values() if d.get("cloud_status")!="Complete" and not d.get("replaced_by") and d["status"]!="Replacement required"]
    if not pending:
        return
    agent=client("bedrock-agent")
    common={"knowledgeBaseId":os.environ["KB_ID"],"dataSourceId":os.environ["KB_SOURCE"]}
    for d in pending:
        job=d.get("job")
        if not job:
            with tx() as db:
                raw=original(db,tenant,d["sha"])
            put(f"originals/{tenant}/{cid}/{d['sha']}",raw)
            for ref in d["evidence"]:
                e=c["evidence"][ref]
                key=f"passages/{tenant}/{cid}/{ref}.txt"
                meta={"tenant":tenant,"case_id":cid,"building":e["scope"],"evidence_id":ref,"version":d["version"],"kind":e["kind"],"effective":d["effective"],"received":d["received"]}
                put(key+".metadata.json",json.dumps({"metadataAttributes":meta}).encode())
                put(key,(d["name"]+" | "+e["location"]+" | "+e.get("asset","")+" "+e.get("alias","")+"\n"+e["text"]).encode())
            token=hashlib.sha256((tenant+cid+d["id"]+d["received"]).encode()).hexdigest()
            try:
                started = agent.start_ingestion_job(**common, clientToken=token)
            except Exception as error:
                detail = getattr(error, "response", {}).get("Error", {})
                code = detail.get("Code")
                message = detail.get("Message", "").lower()
                throttled = code in ("ThrottlingException", "ServiceQuotaExceededException") or (
                    code == "ValidationException" and ("too many requests" in message or "status code: 429" in message)
                )
                if not throttled:
                    raise
                with tx(True) as db:
                    current = get(db, tenant, cid, True)
                    retained = current["docs"][d["id"]]
                    if retained.get("job") or retained.get("replaced_by"):
                        return
                    attempts = current.get("ingestion_retry", {}).get("attempts", 0) + 1
                    delay = min(900, 60 * 2 ** min(attempts - 1, 4))
                    after = datetime.now(timezone.utc) + timedelta(seconds=delay)
                    current["ingestion_retry"] = {
                        "doc": d["id"], "attempts": attempts, "after": after.isoformat(),
                        "reason": "Bedrock embedding quota reached", "owner": "Intake",
                    }
                    retained["cloud_status"] = "Waiting for model quota"
                    save(db, current)
                return
            job = started["ingestionJob"]["ingestionJobId"]
            with tx(True) as db:
                cur=get(db,tenant,cid,True)
                cur.pop("ingestion_retry", None)
                cur["docs"][d["id"]].update(job=job,cloud_status="Indexing")
                save(db,cur)
            return
        report=agent.get_ingestion_job(**common,ingestionJobId=job)["ingestionJob"]
        if report["status"]=="COMPLETE" and not report.get("statistics",{}).get("numberOfDocumentsFailed",0):
            with tx(True) as db:
                cur=get(db,tenant,cid,True)
                doc=cur["docs"][d["id"]]
                doc.update(cloud_status="Complete",status="Indexed",indexed=now())
                for b,i in cur["buildings"].items():
                    if doc["scope"] in (b,"campus") and i["status"]=="Review required":
                        i["rev"]+=1
                save(db,cur)
        elif report["status"] in ("FAILED","STOPPED","COMPLETE"):
            with tx(True) as db:
                cur=get(db,tenant,cid,True)
                cur["docs"][d["id"]].update(status="Replacement required",cloud_status="Failed")
                save(db,cur)
        return


def cloud_tick(flow):
    from worker import process
    from delivery import deliver
    from metrics import metrics
    queue=client("sqs")
    url=os.environ["QUEUE_URL"]
    with tx() as db:
        cases=[json.loads(r[0]) for r in sql(db,"SELECT body FROM cases")]
        effects=list(sql(db,"SELECT tenant,id FROM effects WHERE status!='Sent'"))
    for c in cases:
        sync(c["tenant"],c["id"])
        # DB is the source of truth. Unpublished revision tokens survive a crash.
        token=str(c["rev"])+"-"+",".join(str(i["rev"]) for i in c["buildings"].values())
        if c.get("published")!=token:
            queue.send_message(QueueUrl=url,MessageBody=json.dumps([c["tenant"],c["id"]]))
            with tx(True) as db:
                fresh=get(db,c["tenant"],c["id"],True)
                fresh["published"]=token
                save(db,fresh)
    for m in queue.receive_message(QueueUrl=url,MaxNumberOfMessages=10,WaitTimeSeconds=1).get("Messages",[]):
        tenant,cid=json.loads(m["Body"])
        process(tenant,cid,flow)
        queue.delete_message(QueueUrl=url,ReceiptHandle=m["ReceiptHandle"])
    for tenant,eid in effects:
        deliver(tenant,eid)
    if os.getenv("QUAY_PROVIDER")=="test-services":
        from replies import poll_mailpit,process_replies
        poll_mailpit()
        process_replies()
    stats=metrics(cases)
    gauges={"OldestWaitingSeconds":stats["oldest_wait_seconds"],"FailedRuns":stats["failed_runs"],"ResumedRuns":stats["resumed_runs"],"InputTokens":stats["input_tokens"],"OutputTokens":stats["output_tokens"],"MaxIngestionSeconds":max(stats["index_seconds"],default=0),"ModelCostUSD":float(stats["model_cost_usd_estimate"])}
    client("cloudwatch").put_metric_data(Namespace="QuayDesk",MetricData=[{"MetricName":k,"Value":v} for k,v in gauges.items()])

