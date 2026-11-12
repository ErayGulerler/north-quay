import json
from datetime import date
from email import policy
from email.parser import BytesParser
from pathlib import Path

import documents as docs
from store import Problem, digest, get, now, original, retain, save, setup, sql, tx

SCOPES = {"NQ-01":"A","NQ-02":"B"}
MODE = __import__("os").getenv("QUAY_MODE","offline")
ROLES = {"original":{"underwriter","senior"},"approve":{"underwriter","senior"},"ingest":{"intake","underwriter","senior"},
         "index":{"intake","underwriter","senior"},"correct":{"underwriter","senior"},"answer":{"engineer"},
         "decide":{"senior"},"draft":{"liaison","senior"},"send":{"senior"},"reply":{"intake","liaison"},
         "match":{"intake"},"work":{"underwriter","senior"}}


def event(c, actor, verb, detail, refs=()):
    c["history"].append(dict(id=f"h{len(c['history'])+1}",at=now(),actor=actor,action=verb,detail=detail,evidence=list(refs)))


def empty(tenant,cid,name):
    return dict(id=cid,tenant=tenant,name=name,rev=0,docs={},evidence={},facts={},corrections={},buildings={
        b:dict(rev=0,status="Unreviewed",dates=[],decisions=[],relies=[],tasks={},touched=now(),clock=[],work=None) for b in "AB"},
        history=[],seen={},draft="",messages=[],match=None,trace=[],runs={},sessions=[])


def add_doc(db,c,name,data,scope="campus",effective="2028-01-01",kind="reference",pending=False,version=1):
    sha=retain(db,c["tenant"],data)
    key=name.rsplit(".",1)[0]+"-"+sha[:10]
    if key in c["docs"]:
        previous=c["docs"][key]
        identity=(scope,effective,kind,version)
        if identity==tuple(previous[field] for field in ("scope","effective","kind","version")):
            return key
        key+="-"+digest(json.dumps(identity).encode())[:10]
        if key in c["docs"]:
            return key
    parsed=docs.parse(name,data)
    doc=dict(id=key,name=name,sha=sha,scope=scope,kind=kind,effective=effective,received=now(),version=version,
             status="Indexing" if pending else "Indexed",evidence=[])
    c["docs"][key]=doc
    if not pending:
        doc["indexed"]=now()
    for i,rec in enumerate(parsed,1):
        ref=key+"."+str(i)
        loc,value=rec[:2]
        building=c.get("asset_map",SCOPES).get(rec[2]) if len(rec)>2 else scope
        if not building:
            raise Problem(422,"Unknown asset identifier")
        ev=dict(id=ref,doc=key,scope=building,location=loc,text=value,kind=kind,effective=effective,version=version)
        if len(rec)>2:
            ev.update(asset=rec[2],alias=rec[3])
        if not value:
            doc["status"]="Replacement required"
            doc.pop("indexed",None)
            for b in "AB":
                if scope in (b,"campus"):
                    c["buildings"][b]["tasks"]["replace-"+ref]=dict(id="replace-"+ref,owner="Intake",status="Open",question=f"Request a legible replacement for {name}, {loc}.",evidence=[ref])
        c["evidence"][ref]=ev
        doc["evidence"].append(ref)
    return key


def refs(c,kind,b):
    return [e["id"] for e in c["evidence"].values() if e["kind"]==kind and e["scope"] in (b,"campus")]


def wording(c,b,day):
    base=refs(c,"base",b)
    riders=[c["evidence"][r] for r in refs(c,"rider",b) if c["evidence"][r]["effective"]<=day and c["docs"][c["evidence"][r]["doc"]]["status"]=="Indexed"]
    riders.sort(key=lambda e:(e["effective"],e["version"],e["id"]),reverse=True)
    return {"inception":base[:1],"base_dsu":base[1:2],"applicable_dsu":[riders[0]["id"]] if riders else base[1:2],
            "campus":refs(c,"condition",b)[-1:] or base[2:3]}


def evidence_view(c,b):
    item=c["buildings"][b]
    if not item["dates"]:
        return []
    parts=wording(c,b,item["dates"][-1]["value"])
    result=[d["ref"] for d in item["dates"][-2:]]
    replacements=[r for d in c["docs"].values() if d.get("replaces") and relevant(c,d,b) for r in d["evidence"]]
    for group in [*parts.values(),refs(c,"engineer",b),refs(c,"lender",b),refs(c,"engineering_reply",b),refs(c,"broker_reply",b),refs(c,"correction",b),replacements]:
        result.extend(group)
    return list(dict.fromkeys(result))


def relevant(c,doc,b):
    if doc["scope"] not in (b,"campus") or doc.get("replaced_by"):
        return False
    dates=c["buildings"][b]["dates"]
    if doc["kind"]!="rider" or not dates:
        return True
    day=dates[-1]["value"]
    if doc["effective"]>day:
        return False
    stronger=[d for d in c["docs"].values() if d["kind"]=="rider" and d["scope"] in (b,"campus")
              and d["status"]=="Indexed" and d["effective"]<=day and
              (d["effective"],d["version"])>(doc["effective"],doc["version"])]
    return not stronger


def transition(item,status):
    stamp=now()
    item["clock"].append({"state":item["status"],"owner":item["work"],"start":item["touched"],"end":stamp})
    item.update(status=status,touched=stamp)


def invalidate(c,keys,actor,reason):
    for b,item in c["buildings"].items():
        if not item["decisions"] and item["dates"] and any(key=="campus" or key.endswith("."+b) for key in keys):
            item["rev"]+=1
        if set(item["relies"]) & set(keys):
            item["rev"]+=1
            transition(item,"Review required")
            event(c,actor,"Reopened",f"Building {b}. {reason}")


def ingest_schedule(db,c,name,data,version,actor):
    key=add_doc(db,c,name,data,kind="schedule",version=version)
    seen=set()
    for r in c["docs"][key]["evidence"]:
        ev=c["evidence"][r]
        b=ev["scope"]
        if b in seen:
            raise Problem(422,"Duplicate building rows")
        seen.add(b)
        item=c["buildings"][b]
        if item["dates"] and version <= item["dates"][-1]["version"]:
            continue
        before=item["dates"][-1] if item["dates"] else None
        new=dict(value=ev["text"],ref=r,version=version)
        if before and before["value"]!=new["value"]:
            before["state"]="Superseded"
            invalidate(c,["service."+b],actor,f"Service date changed from {before['value']} to {new['value']}.")
            item["tasks"].setdefault("commission",dict(id="commission-"+b,owner="Risk engineer",status="Open",
                  question=f"Provide the signed integrated commissioning record for Building {b} and identify the witnessed customer-service date.",evidence=[before["ref"],r]))
            item["tasks"].setdefault("coverage",dict(id="coverage-"+b,owner="Senior underwriter",status="Open",
                  question="Does specified physical damage explain the delay? Obtain a damage report and causal chronology before any coverage confirmation.",evidence=[r]))
            item["tasks"].setdefault("lender",dict(id="lender-"+b,owner="Underwriter",status="Open",
                  question="Recheck continuity at revised handover with the lender. Written insurer confirmation is outstanding.",evidence=refs(c,"lender",b)))
            item["work"]="Risk engineer"
        new["state"]="Provisional"
        item["dates"].append(new)
        if b in c["corrections"] and c["corrections"][b]["value"]!=new["value"]:
            new["state"]="Disputed"
    if seen!={"A","B"}:
        raise Problem(422,"Both asset rows required")
    return key


def incoming(db,c,data,actor,version):
    msg=BytesParser(policy=policy.default).parsebytes(data)
    mid=str(msg["Message-ID"])
    if mid in c["seen"]:
        if c["seen"][mid]!=digest(data):
            raise Problem(409,"Message ID collision. Intake review required.")
        return False
    c["seen"][mid]=digest(data)
    key=add_doc(db,c,"broker-"+str(version)+".eml",data,kind="email",version=version)
    c["messages"].append(dict(id=mid,subject=str(msg["Subject"]),doc=key))
    for part in msg.iter_attachments():
        name=part.get_filename()
        raw=part.get_payload(decode=True)
        if name.endswith(".xlsx"):
            ingest_schedule(db,c,name,raw,version,actor)
        elif name.lower().endswith(".pdf"):
            kind={"base.pdf":"base","e01.pdf":"rider","engineer.pdf":"engineer","lender.pdf":"lender"}.get(name,"reference")
            add_doc(db,c,name,raw,kind=kind)
        else:
            raise Problem(422,"Unsupported attachment. Submit a PDF or workbook.")
    event(c,actor,"Email received",str(msg["Subject"]),c["docs"][key]["evidence"])
    c["rev"]+=1
    return True


def sign(c,b,who,reason,final,expected):
    item=c["buildings"][b]
    if item["rev"]!=expected:
        raise Problem(409,"This review is stale. Inspect the new evidence and reopen the decision.")
    if any(relevant(c,d,b) and (d["status"]!="Indexed" or (MODE=="aws" and final and d.get("cloud_status")!="Complete")) for d in c["docs"].values()):
        raise Problem(409,"Intake must finish indexing or replace the unreadable page.")
    if not reason.strip():
        raise Problem(422,"Record the decision reason.")
    if not refs(c,"base",b) or not refs(c,"lender",b):
        raise Problem(409,"The proposed policy and lender checklist are required for an approval.")
    if final and item["tasks"].get("commission",{}).get("status")=="Open":
        raise Problem(409,"Awaiting the engineer's commissioning evidence.")
    if not item["dates"] or (not final and item["decisions"]):
        raise Problem(409,"Original provisional approval unavailable.")
    if final and item["status"]!="Review required":
        raise Problem(409,"No open revision to sign.")
    if final and b in c["corrections"] and c["corrections"][b]["value"]!=item["dates"][-1]["value"]:
        raise Problem(409,"Resolve the disputed date with a documented correction first.")
    snapshot=evidence_view(c,b)
    if final and not snapshot:
        raise Problem(409,"No evidence to sign.")
    item["relies"]=["service."+b,"clause."+b,"campus","lender."+b,"engineer."+b]
    decision=dict(id=f"{c['id']}-{b}-{expected}",actor=who,revision=expected,at=now(),reason=reason,
                  outcome="Refer coverage; reserve lender confirmation" if final else "Provisional approval",
                  evidence=snapshot,dependencies=item["relies"][:],open_items=[t["question"] for t in item["tasks"].values() if t["status"]=="Open"])
    item["decisions"].append(decision)
    item["rev"]+=1
    transition(item,"Referred" if final else "Provisionally approved")
    item["work"]="Broker" if final else None
    event(c,who,decision["outcome"],f"Building {b}. {reason}",snapshot)
    return decision


def seed(stage="revision",tenant="harbour",cid="NQ",name="North Quay"):
    setup()
    with tx(True) as db:
        if sql(db,"SELECT id FROM cases WHERE tenant=? AND id=?",(tenant,cid)).fetchone():
            return
        c=empty(tenant,cid,name)
        if stage!="empty":
            files=docs.exhibits()
            incoming(db,c,files["original.eml"],"intake.demo",3)
            if stage!="original":
                for b in "AB":
                    sign(c,b,"underwriter.demo","Original schedule and lender checklist reviewed; provisional only.",False,0)
                incoming(db,c,files["revision.eml"],"intake.demo",4)
        sql(db,"INSERT INTO cases VALUES(?,?,?)",(tenant,cid,json.dumps(c)))


def seed_all():
    import os
    seed(os.getenv("QUAY_FIXTURE_STAGE","revision"))
    seed("empty","harbour","NQE","North Quay East")
    seed("original","estuary","EST","Estuary Point")
    from inbox import seed_example
    with tx(True) as db:
        seed_example(db)


def apply(db,c,user,op,p,role=None):
    role=role or user.split(".")[0]
    if op=="test_reply":
        import os
        if MODE!="offline" or os.getenv("QUAY_PROVIDER")=="test-services" or role not in ("liaison","intake"):
            raise Problem(403,"Offline test mailbox access required.")
        if p.get("building") not in ("A","B"):
            raise Problem(422,"Select a building.")
        from replies import simulated_reply
        simulated_reply(db,c,p["building"],str(p.get("reason","")))
        return
    if op=="upload":
        from intake import upload
        if role not in ROLES["ingest"]:
            raise Problem(403,"Intake permission required")
        upload(db,c,user,p)
        return
    if role not in ROLES.get(op,set()):
        raise Problem(403,"Your role cannot perform this action.")
    b=p.get("building","A")
    if b not in ("A","B"):
        raise Problem(422,"Select a building.")
    item=c["buildings"][b]
    reason=str(p.get("reason","")).strip()
    if op=="work":
        sessions=c.setdefault("sessions",[])
        active=next((x for x in sessions if x["actor"]==user and not x.get("end")),None)
        if p.get("state")=="start" and not active:
            sessions.append(dict(actor=user,building=b,start=now()))
        elif p.get("state")=="stop" and active:
            active["end"]=now()
        return
    if op in ("decide","approve"):
        decision=sign(c,b,user,reason,op=="decide",p.get("revision"))
        if op=="decide":
            sql(db,"INSERT INTO effects VALUES(?,?,?,?,?,?) ON CONFLICT DO NOTHING",(c["tenant"],decision["id"],c["id"],"case",json.dumps(decision),"Queued"))
    elif op=="ingest":
        typ=p.get("type","revision")
        eventid=str(p.get("event_id",typ))
        if eventid in c["seen"]:
            return
        if typ=="revision":
            incoming(db,c,docs.exhibits()["revision.eml"],user,4)
        elif typ=="format":
            rows=[(r[0],r[1],c["buildings"][scope]["dates"][-1]["value"]) for r,scope in zip(docs.ROWS,"AB")]
            ingest_schedule(db,c,"schedule-v5.xlsx",docs.schedule(rows,formatted=True),5,user)
        elif typ in ("amend","shared","scan"):
            scope=b if typ!="shared" else "campus"
            if typ=="amend":
                data,name,kind=docs.amendment(),"E02.pdf","rider"
            elif typ=="shared":
                data=docs.pages("Site condition C2",[("CN 2 | Shared fire-water condition","Replace CN 2. Submit an independent fire-water flow test witnessed by the lender for both buildings.")])
                name,kind="shared-C2.pdf","condition"
            else:
                from pypdf import PdfWriter
                from io import BytesIO
                buf=BytesIO()
                writer=PdfWriter()
                writer.add_blank_page(595,842)
                writer.write(buf)
                data,name,kind=buf.getvalue(),"scan.pdf","scan"
            key=add_doc(db,c,name,data,scope,"2028-06-15",kind,pending=typ=="amend",version=2)
            invalidate(c,["campus" if typ=="shared" else "clause."+b],user,name+" arrived")
            event(c,user,"Document received",name,c["docs"][key]["evidence"])
        else:
            raise Problem(422,"Unknown intake item")
        c["seen"][eventid]=typ
    elif op=="index":
        doc=c["docs"].get(p.get("doc"))
        if not doc or doc["status"]!="Indexing":
            raise Problem(409,"No pending document.")
        if MODE=="aws":
            raise Problem(409,"Managed ingestion must confirm the document is indexed.")
        doc["status"]="Indexed"
        doc["indexed"]=now()
        for scope,building in c["buildings"].items():
            if relevant(c,doc,scope) and building["status"]=="Review required":
                building["rev"]+=1
        event(c,user,"Index completed",doc["name"],doc["evidence"])
    elif op in ("answer","reply","correct"):
        if not reason:
            raise Problem(422,"Enter evidence or a reason.")
        if op=="answer" and item["tasks"].get("commission",{}).get("status")!="Open":
            raise Problem(409,"No open engineering request.")
        if op=="correct":
            try:
                value=date.fromisoformat(p.get("value","")).isoformat()
            except ValueError:
                raise Problem(422,"Enter an ISO service date.")
            reason=value+" | "+reason
        msg=docs.mail("Case note "+b,reason,sender=user+"@desk.example",mid=digest(reason.encode())[:18])
        kind={"answer":"engineering_reply","reply":"broker_reply","correct":"correction"}[op]
        key=add_doc(db,c,op+".eml",msg,b,kind=kind)
        if op=="answer":
            item["tasks"]["commission"].update(status="Answered",answer=reason,ref=c["docs"][key]["evidence"][0])
            item["work"]="Senior underwriter"
        if op=="correct":
            c["corrections"][b]=dict(value=value,reason=reason,actor=user,ref=c["docs"][key]["evidence"][0])
        if op=="reply":
            c["messages"].append(dict(id=key,subject="Broker reply",doc=key))
        invalidate(c,["service."+b],user,"New "+kind.replace("_"," "))
        event(c,user,kind,reason,c["docs"][key]["evidence"])
    elif op=="draft":
        if not reason:
            raise Problem(422,"Clarification cannot be blank.")
        c["draft"]=reason
        c["draft_building"]=b
        event(c,user,"Draft saved",reason)
    elif op=="send":
        if not c["draft"] or reason!=c["draft"]:
            raise Problem(409,"Review the current clarification before sending.")
        if b!=c.get("draft_building","A"):
            raise Problem(409,"Review the draft for the selected building.")
        eid=c["id"]+"-"+b+"-mail-"+digest(reason.encode())[:16]
        c.setdefault("threads",{})[eid]=dict(building=b,authorized_by=user)
        sql(db,"INSERT INTO effects VALUES(?,?,?,?,?,?) ON CONFLICT DO NOTHING",(c["tenant"],eid,c["id"],"email",reason,"Queued"))
        event(c,user,"Clarification authorized",eid)
    elif op=="match":
        from inbox import resolve
        resolve(db,c,user,p.get("target"),p.get("message_id","<expansion-checklist-1@northquay.example>"),reason)
    else:
        raise Problem(422,"Unknown operation")
    c["rev"]+=1


def command(tenant,cid,user,op,p,role=None):
    with tx(True) as db:
        c=get(db,tenant,cid,True)
        apply(db,c,user,op,p,role)
        save(db,c)


def view(tenant,cid):
    with tx() as db:
        c=get(db,tenant,cid)
        for b,item in c["buildings"].items():
            if item["dates"]:
                item["wording"]=wording(c,b,item["dates"][-1]["value"])
                item["snapshot"]=evidence_view(c,b)
        c["effects"]=[dict(id=r[0],kind=r[1],status=r[2]) for r in sql(db,"SELECT id,kind,status FROM effects WHERE tenant=? AND caseid=?",(tenant,cid))]
        c["mode"]=MODE
        return c

