import React from "react";
import {createRoot} from "react-dom/client";
import {mount} from "../web/desk.js";

type Building = "A"|"B";
type DateFact = {value:string;ref:string;version:number};
type Evidence = {id:string;doc:string;kind:string;location:string;text:string;alias?:string};
type Decision = {actor:string;reason:string;evidence:string[]};
interface Props {
  b:Building;
  c:{
    evidence:Record<string,Evidence>;
    docs:Record<string,{name:string}>;
    buildings:Record<Building,{
      dates:DateFact[];decisions:Decision[];snapshot:string[];
      wording:Record<"base_dsu"|"applicable_dsu"|"inception"|"campus",string[]>
    }>;
  };
  showEvidence:(ref:string)=>void;
}
const fmt=new Intl.DateTimeFormat("en-GB",{dateStyle:"medium",timeZone:"UTC"});

function Revision({b,c,showEvidence}:Props) {
  const item=c.buildings[b];
  const old=item.decisions[0];
  const before=item.dates.find(d=>old?.evidence.includes(d.ref))||item.dates[0];
  const after=item.dates[item.dates.length-1];
  const delta=(Date.parse(after.value)-Date.parse(before.value))/86400000;
  const citations=(ids:string[])=>ids.map(id=>{
    const e=c.evidence[id];
    return <React.Fragment key={id}><button className="source" onClick={()=>showEvidence(id)}>{c.docs[e.doc].name} · {e.location}</button>{" "}</React.Fragment>;
  });
  const forKind=(kind:string)=>item.snapshot.filter(id=>c.evidence[id].kind===kind);
  return <>
    <section className="panel"><div className="row"><h2>Customer service milestone</h2><span className={"pill "+(delta?"warn":"")}>{delta?((delta>0?"+":"")+delta+" days"):"Same date"}</span></div>
      <p>Building {b} · {c.evidence[after.ref].alias}</p>
      <div className="datebox">{[before,after].map((d,j)=><div key={j}><small>{j?"Latest schedule":"Reviewed schedule"} · v{d.version}</small><strong>{fmt.format(new Date(d.value))}</strong>{citations([d.ref])}</div>)}</div>
      <h3>Proposed operational inception</h3>{citations(item.wording.inception)}
      <h3>Lender continuity check</h3>{citations(forKind("lender"))}
      {old&&<details><summary>Original approval · {old.actor}</summary><p>{old.reason}</p>{citations(old.evidence)}</details>}
    </section>
    <section className="panel"><h2>Engineering evidence</h2><p>The asset register connects the engineer’s Phase 1 to Hall A through NQ-01. Mechanical completion and customer-service readiness are separate milestones.</p>{citations([...forKind("engineer"),...forKind("engineering_reply")])}</section>
    <section className="panel"><h2>Does the wording respond?</h2><p>A schedule revision establishes a change of date. The reviewer still needs evidence of specified physical damage and its causal link to the delay.</p>
      <h3>Base wording</h3>{citations(item.wording.base_dsu)}<h3>Applicable wording</h3>{citations(item.wording.applicable_dsu)}<h3>Continuing campus condition</h3>{citations(item.wording.campus)}
    </section>
  </>;
}

mount(document.getElementById("root")!,{
  revision(node:HTMLElement,props:Props) {
    const root=createRoot(node);
    root.render(<Revision {...props}/>);
    return ()=>root.unmount();
  }
});

