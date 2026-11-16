import base64
import re
from datetime import date
from io import BytesIO
from zipfile import ZipFile
from domain import add_doc,event,incoming,ingest_schedule,invalidate,relevant
from store import Problem,digest


def upload(db,c,actor,p):
    name=str(p.get("filename",""))
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_. -]{0,80}",name):
        raise Problem(422,"Use a short filename with no path.")
    data=base64.b64decode(p["raw"],validate=True)
    if not data or len(data)>5_000_000:
        raise Problem(422,"Choose an exhibit below 5 MB.")
    scope=p["scope"]
    version=int(p["version"])
    effective=date.fromisoformat(p["effective"]).isoformat()
    if scope not in ("campus","A","B") or not 1<=version<=10000:
        raise Problem(422,"Invalid scope or version.")
    key="upload-"+digest(data)
    if key in c["seen"]:
        return
    if p["kind"]=="unmatched" and name.lower().endswith(".eml"):
        from inbox import stage
        stage(db,c["tenant"],data,version)
        return
    if p["kind"]=="replacement" and name.lower().endswith(".pdf"):
        old=c["docs"].get(p.get("replaces"))
        if not old or old["status"]!="Replacement required" or old.get("replaced_by"):
            raise Problem(409,"Select an outstanding unreadable exhibit.")
        doc=add_doc(db,c,name,data,old["scope"],old["effective"],old["kind"],version=old["version"]+1)
        new=c["docs"][doc]
        if doc==old["id"] or new["status"]!="Indexed" or len(new["evidence"])!=len(old["evidence"]):
            raise Problem(422,"Supply a complete, legible copy with the same page count.")
        old["replaced_by"]=doc
        old["status"]="Superseded"
        new["replaces"]=old["id"]
        keys=[]
        for b,item in c["buildings"].items():
            if old["scope"] in (b,"campus"):
                keys.append("clause."+b)
                for src,dst in zip(old["evidence"],new["evidence"]):
                    task=item["tasks"].get("replace-"+src)
                    if task:
                        task.update(status="Answered",answer="Replacement received",ref=dst)
        invalidate(c,keys,actor,"Legible replacement received")
        event(c,actor,"Unreadable exhibit replaced",old["name"]+" replaced by "+name,old["evidence"]+new["evidence"])
    elif name.lower().endswith(".xlsx") and p["kind"]=="schedule":
        if sum(i.file_size for i in ZipFile(BytesIO(data)).infolist())>30_000_000:
            raise Problem(422,"Workbook exceeds expanded size limit.")
        doc=ingest_schedule(db,c,name,data,version,actor)
    elif name.lower().endswith(".pdf") and p["kind"]=="rider":
        doc=add_doc(db,c,name,data,scope,effective,"rider",pending=True,version=version)
        keys=["clause."+b for b in "AB" if relevant(c,c["docs"][doc],b)]
        invalidate(c,keys,actor,"Received "+name)
    elif name.lower().endswith(".eml") and p["kind"]=="email":
        incoming(db,c,data,actor,version)
        c["seen"][key]=name
        return
    else:
        raise Problem(422,"File extension and intake type must agree.")
    c["seen"][key]=name
    c["rev"]+=1
    event(c,actor,"Exhibit received",name,c["docs"][doc]["evidence"])

