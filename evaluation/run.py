"""Generate independent exhibits and separate gold. Execute both methods on the same arrival stream."""
import base64
import csv
import json
import os
import statistics
import sys
import tempfile
import time
from datetime import date,timedelta
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import documents as doc
import domain
import store
from review import analyze

BASE=Path(__file__).resolve().parent
OUT=BASE/"corpus"
GOLD=BASE/"labels"
SPEC={"delayA":"A","delayB":"B","format":"","shared":"AB","missing":"A","old":"","alias":"B","overlap":"AB","late":"","concurrent":"A","pending":"A","riderB":"B","future":"","duplicate":"A"}
PREFIX=["Alder","Briar","Castor","Dune","Elder","Ferry","Garnet","Hazel","Ibis","Juniper","Kestrel","Linden","Moor","Nacre"]
SUFFIX=["Field","Basin","Crossing","Point","Yard","Green","Bridge","Lock","Gate"]
LAYOUTS=[("Facility","Customer service","Asset"),("Customer service","Asset","Facility"),("Asset","Customer service","Facility")]
MODES={"old":("A","2026-01-01"),"future":("campus","2040-01-01"),"pending":("A","2028-01-02"),"riderB":("B","2028-01-02")}


def generate(i,scenario,campus,split,expected,expected_clause=None):
    cid=f"{split}-{i:03}"
    folder=OUT/cid
    folder.mkdir(parents=True,exist_ok=True)
    GOLD.mkdir(parents=True,exist_ok=True)
    columns=LAYOUTS[i%3] if split!="dev" else ("Asset","Facility","Customer service")
    title=(["Drawdown","Service gates","Facility dates"][i%3] if split!="dev" else "Milestones")
    dates=[date(2028,6,1)+timedelta(days=i%25),date(2028,10,1)+timedelta(days=i%21)]
    assets=[f"{cid}-01",f"{cid}-02"]
    rows=[(assets[j],("West" if scenario=="alias" else ["Unit I","Unit II"][j]),str(dates[j])) for j in range(2)]
    def pdf(name,pages):
        (folder/name).write_bytes(doc.pages(name,pages,campus))
    pdf("base.pdf",[("OP 1 | Indicated entry",f"Our indications follow the two service dates {dates[0]} and {dates[1]}."),("DSU 4 | Delayed service","Specified physical damage to the works must cause delay. Supply evidence of that causal connection."),("CN 2 | Shared plant","Both units rely on the acceptance of the common pump system.")])
    pdf("E01.pdf",[("E01 | DSU 4 replacement","For both units replace DSU 4 only. Specified physical damage must cause delayed customer service. Submit a loss report and causal chronology.")])
    pdf("engineer.pdf",[("Inspection register",f"Works identifier {assets[0]} is Phase Alpha; {assets[1]} is Phase Beta. Mechanical completion was witnessed. Customer acceptance testing was not witnessed.")])
    pdf("lender.pdf",[("H1 | Release checklist","Our funding condition requires written confirmation for each handover. Review the current operating date.")])
    (folder/"approved.xlsx").write_bytes(doc.schedule(rows,title,columns=columns))
    changes=dict(delayA="A",delayB="B",missing="A",alias="B",overlap="A",concurrent="A",duplicate="A",late="A").get(scenario,"")
    new=[(asset,name,str(dates[j]+timedelta(days=(7+i%40) if "AB"[j] in changes else 0))) for j,(asset,name,_) in enumerate(rows)]
    if i%2:
        new.reverse()
    (folder/"programme.xlsx").write_bytes(doc.schedule(new,title,True,columns))
    events=[dict(file="programme.xlsx",kind="schedule",scope="campus",version=2 if scenario=="late" else 4,effective="2028-01-01")]
    if scenario=="duplicate":events.append(events[0].copy())
    if scenario in ("shared","overlap"):
        pdf("condition.pdf",[("CN 2 | Common pump condition","Both buildings now need lender-witnessed acceptance of the campus pump test.")])
        events.append(dict(file="condition.pdf",kind="condition",scope="campus",version=2,effective="2028-01-02"))
    if scenario in MODES:
        scope,eff=MODES[scenario]
        pdf("E02.pdf",[("E02 | DSU 4 replacement","Specified physical damage must cause the delay. Supply the signed customer commissioning test and the forensics report.")])
        events.append(dict(file="E02.pdf",kind="rider",scope=scope,version=2,effective=eff,index=scenario!="pending"))
    msg=doc.mail(campus+" | revised programme","Please review the attached programme and terms for this campus. A service-date revision alone does not establish a damage cause.",[(e["file"],(folder/e["file"]).read_bytes()) for e in events],mid=cid)
    (folder/"broker.eml").write_bytes(msg)
    manifest=dict(case=cid,campus=campus,template=title,asset_map=dict(zip(assets,"AB")),events=events)
    (folder/"intake.json").write_text(json.dumps(manifest),encoding="utf8")
    controlling=expected_clause or (["HOLD","E01"] if scenario=="pending" else ["E01","E02"] if scenario=="riderB" else ["E01","E01"])
    labels={}
    for j,b in enumerate("AB"):
        use_old=scenario=="late"
        idx=(j if use_old or not i%2 else 1-j)+2
        cell=chr(65+columns.index("Customer service"))+str(idx)
        labels[b]=dict(reopen=b in expected,missing=b in expected,clause=controlling[j],schedule=("approved.xlsx" if use_old else "programme.xlsx")+"#"+title+"!"+cell,
                       clause_cite=controlling[j]+".pdf#Page 1" if controlling[j]!="HOLD" else None)
    (GOLD/(cid+".json")).write_text(json.dumps(dict(scenario=scenario,split=split,labels=labels,origin="hand-authored scenario, machine-expanded citations" if split=="hard" else "synthetic generator",independent_review=False)),encoding="utf8")
    return folder


def full(folder,m):
    c=domain.empty("benchmark",m["case"],m["campus"])
    c["asset_map"]=m["asset_map"]
    with store.tx(True) as db:
        for name,kind in [("base.pdf","base"),("E01.pdf","rider"),("engineer.pdf","engineer"),("lender.pdf","lender"),("broker.eml","email")]:
            domain.add_doc(db,c,name,(folder/name).read_bytes(),kind=kind)
        domain.ingest_schedule(db,c,"approved.xlsx",(folder/"approved.xlsx").read_bytes(),3,"fixture")
        for b in "AB":
            domain.sign(c,b,"fixture.reviewer","Original programme accepted provisionally",False,0)
        for e in m["events"]:
            raw=(folder/e["file"]).read_bytes()
            if e["kind"]=="condition":
                k=domain.add_doc(db,c,e["file"],raw,kind="condition")
                domain.invalidate(c,["campus"],"fixture","Common pump acceptance changed")
            else:
                p=dict(filename=e["file"],raw=base64.b64encode(raw).decode(),**e)
                domain.apply(db,c,"intake.demo","upload",p)
                if e["kind"]=="rider" and e.get("index"):
                    k=next(d["id"] for d in c["docs"].values() if d["name"]==e["file"])
                    domain.apply(db,c,"intake.demo","index",{"doc":k})
    def loc(r):
        ev=c["evidence"][r]
        return c["docs"][ev["doc"]]["name"]+"#"+ev["location"]
    out={}
    for b,item in c["buildings"].items():
        result=analyze(c,b)
        f=result.get("finding",{})
        found=[loc(r) for r in f.get("evidence_ids",[])]
        relevant=domain.wording(c,b,item["dates"][-1]["value"])
        ranked=[loc(r) for r in relevant["applicable_dsu"]+relevant["base_dsu"]] if f else []
        out[b]=dict(reopen=item["status"]=="Review required",ready=f.get("next_action")=="Retain provisional approval",ranked=ranked,citations=found,
                    chosen=ranked[0] if ranked else "HOLD",referral=f.get("next_action")=="Refer to underwriter" or not f,retries=0)
    return out


def baseline(folder,m):
    # File diff + exact asset/date joins. Keywords recognize campus changes. Newest received rider wins.
    old={x[2]:x[1] for x in doc.parse("approved.xlsx",(folder/"approved.xlsx").read_bytes())}
    latest={}
    for loc,day,asset,_ in doc.parse("programme.xlsx",(folder/"programme.xlsx").read_bytes()):
        latest[m["asset_map"][asset]]=(day!=old[asset],"programme.xlsx#"+loc)
    passages={}
    for name in ("base.pdf","E01.pdf","engineer.pdf","lender.pdf"):
        passages[name]=doc.parse(name,(folder/name).read_bytes())
    doc.parse("broker.eml",(folder/"broker.eml").read_bytes())
    out={}
    for b,(changed,cell) in latest.items():
        rank=["E01.pdf#Page 1","base.pdf#Page 2"]
        for e in m["events"]:
            if e["scope"] not in (b,"campus") or not e["file"].endswith(".pdf"):continue
            pages=doc.parse(e["file"],(folder/e["file"]).read_bytes())
            text=" ".join(p[1] for p in pages).lower()
            if "both buildings" in text:changed=True
            if "dsu 4" in text:
                changed=True
                rank.insert(0,e["file"]+"#Page 1")
        out[b]=dict(reopen=changed,ready=not changed,ranked=rank,citations=[cell,rank[0]],chosen=rank[0],referral=changed,retries=0)
    return out


def main():
    report=BASE.parent/"reports"
    report.mkdir(exist_ok=True)
    cases=[]
    for i,scenario in enumerate(SPEC):
        generate(i,scenario,"Development campus "+str(i),"dev",SPEC[scenario])
    for i in range(126):
        scenario=list(SPEC)[i%len(SPEC)]
        cases.append(generate(i,scenario,PREFIX[i%14]+" "+SUFFIX[i//14],"holdout",SPEC[scenario]))
    for i,h in enumerate(json.loads((BASE/"hard.json").read_text())):
        cases.append(generate(i,h["scenario"],h["name"],"hard",h["affected"],h["clause"]))
    results=[]
    with tempfile.TemporaryDirectory() as td:
        if store.PG:raise SystemExit("Evaluate in a separate process with DATABASE_URL unset.")
        store.ROOT=Path(td);store.setup()
        for folder in cases:
            m=json.loads((folder/"intake.json").read_text())
            for name,func in [("rules",baseline),("workbench",full)]:
                t=time.perf_counter()
                prediction=func(folder,m)
                ms=(time.perf_counter()-t)*1000
                gold=json.loads((GOLD/(m["case"]+".json")).read_text())
                for b,p in prediction.items():
                    g=gold["labels"][b]
                    results.append(dict(case=m["case"],split=gold["split"],scenario=gold["scenario"],building=b,method=name,episode_ms=round(ms,2),
                            material=g["reopen"],reopen=p["reopen"],missing=g["missing"],ready=p["ready"],clause_expected=g["clause"],
                            top3=g["clause_cite"] in p["ranked"][:3] if g["clause_cite"] else None,
                            version=p["chosen"]==(g["clause_cite"] or "HOLD"),cited=(g["schedule"] in p["citations"] and g["clause_cite"] in p["citations"]) if g["clause_cite"] else None,
                            referral=p["referral"],chosen=p["chosen"],expected=g["clause_cite"] or "HOLD",retries=p["retries"]))
    with (report/"predictions.csv").open("w",newline="",encoding="utf8") as f:
        writer=csv.DictWriter(f,fieldnames=results[0]);writer.writeheader();writer.writerows(results)
    lines=["# Offline evaluation","", "126 held-out multi-document episodes, 6 separately hand-authored hard scenarios and 14 development examples. Each episode has two independently scored buildings. Development, held-out and hard campus names are disjoint. Held-out workbook headings are re-ordered and use three sheet templates absent from development. Policy language comes from the same synthetic clause family. Hard scenarios were authored for this project and have no independent professional adjudication.","","|Split / method|Material found|Unchanged reopened|Ready despite missing evidence|Clause in top 3|Current version or correct hold|Cell + clause citation|Human referrals|Episode p50 / p95 ms|","|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for split in ("holdout","hard"):
        for method in ("rules","workbench"):
            rows=[r for r in results if r["split"]==split and r["method"]==method]
            def rate(key,pred):
                selected=[r for r in rows if pred(r)]
                return f"{sum(bool(r[key]) for r in selected)}/{len(selected)}"
            lat=sorted(r["episode_ms"] for r in rows if r["building"]=="A")
            fields=[rate("reopen",lambda r:r["material"]),rate("reopen",lambda r:not r["material"]),rate("ready",lambda r:r["missing"]),rate("top3",lambda r:r["top3"] is not None),rate("version",lambda r:True),rate("cited",lambda r:r["cited"] is not None),rate("referral",lambda r:True),f"{statistics.median(lat):.1f} / {lat[int(.95*(len(lat)-1))]:.1f}"]
            lines.append("|"+split+" / "+method+"|"+"|".join(fields)+"|")
    lines+=["","## Reading the results","","Timed episodes include parsing and local decision support, exclude fixture generation, and use one sequential process. The workbench also retains the originals. First-three retrieval is deterministic clause selection. Citation support checks the expected service cell and controlling clause by locator. Semantic entailment and professional judgment remain unmeasured. Pending clauses are excluded from retrieval/citation denominators and included in version/hold scoring. Missing evidence is the unresolved requirement for an affected approval. Both approaches see the same evidence and arrival metadata. The baseline uses stable asset IDs, exact date comparison and keyword search, and selects riders by arrival order.","","All observed runs were offline. Model calls, model retries and Bedrock usage charges were zero. Generated referral counts describe software actions. Active professional review time, role waiting time, human correction time, total cost per professionally completed case and savings are unmeasured. The concurrent-labelled corpus episodes present the revision in the evidence stream; actual competing signatures and worker restarts are separately executed by the acceptance suite.","","## Examples"]
    for scenario in ("format","old","future","pending","late","alias","overlap"):
        for method in ("rules","workbench"):
            row=next(r for r in results if r["scenario"]==scenario and r["method"]==method and r["building"]==("B" if scenario=="alias" else "A"))
            lines+= [f"- {row['case']}, {scenario}, Building {row['building']}, {method}. Reopened {row['reopen']} (expected {row['material']}). Selected {row['chosen']} (expected {row['expected']})."]
    (report/"evaluation.md").write_text("\n".join(lines)+"\n",encoding="utf8")
    print("\n".join(lines[4:10]))

if __name__=="__main__":main()

