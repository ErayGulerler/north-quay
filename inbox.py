"""Tenant-scoped intake. Hold an uncertain envelope until a person selects its case."""
import json
from email import policy
from email.parser import BytesParser
from pathlib import Path
from store import PG,Problem,digest,get,now,original,retain,save,sql


def stage(db,tenant,raw,version):
    message=BytesParser(policy=policy.default).parsebytes(raw)
    mid=str(message.get("Message-ID") or digest(raw))
    sha=retain(db,tenant,raw)
    existing=sql(db,"SELECT sha FROM inbox WHERE tenant=? AND mid=?",(tenant,mid)).fetchone()
    if existing and existing[0]!=sha:
        raise Problem(409,"The same message ID has different original bytes.")
    sql(db,"INSERT INTO inbox (tenant,mid,sha,subject,version,received) VALUES(?,?,?,?,?,?) ON CONFLICT DO NOTHING",
        (tenant,mid,sha,str(message.get("Subject") or "Unlabelled message"),version,now()))
    return mid


def seed_example(db):
    raw=(Path(__file__).parent/"fixtures/north-quay/uncertain.eml").read_bytes()
    stage(db,"harbour",raw,1)


def pending(db,tenant):
    rows=sql(db,"SELECT mid,subject,sha,received FROM inbox WHERE tenant=? AND target IS NULL ORDER BY received",(tenant,))
    result=[]
    for mid,subject,sha,received in rows:
        msg=BytesParser(policy=policy.default).parsebytes(original(db,tenant,sha))
        parts=[]
        import documents
        for part in msg.iter_attachments():
            filename=str(part.get_filename() or "")
            text=""
            if filename.lower().endswith((".pdf",".xlsx")):
                parsed=documents.parse(filename,part.get_payload(decode=True))
                text=" ".join(str(cell[1]) for cell in parsed)[:1600]
            parts.append(dict(name=filename,preview=text))
        result.append(dict(id=mid,subject=subject,received=received,attachments=parts))
    return result


def resolve(db,source,actor,target_id,mid,reason):
    from domain import event,incoming
    if not reason or not target_id:
        raise Problem(422,"Select a case and explain the asset match.")
    tenant=source["tenant"]
    row=sql(db,"SELECT sha,version,target FROM inbox WHERE tenant=? AND mid=?"+(" FOR UPDATE" if PG else ""),(tenant,mid)).fetchone()
    if not row:
        raise Problem(404,"Inbox message unavailable")
    sha,version,previous=row
    if previous:
        if previous==target_id:
            return
        raise Problem(409,"Another reviewer already routed this message.")
    target=source if target_id==source["id"] else get(db,tenant,target_id,True)
    incoming(db,target,original(db,tenant,sha),actor,version)
    record=dict(target=target_id,message_id=mid,reason=reason,actor=actor)
    source["match"]=target["match"]=record
    sql(db,"UPDATE inbox SET target=?,reason=?,actor=? WHERE tenant=? AND mid=?",(target_id,reason,actor,tenant,mid))
    event(target,actor,"Inbox match resolved",reason)
    if target is not source:
        save(db,target)

