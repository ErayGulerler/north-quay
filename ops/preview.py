"""Export the incoming revision as a standalone exhibit with its original attachments."""
import base64
import html
import mimetypes
import os
import sys
import tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import store
from domain import seed_all,view,refs

def build(path):
    if store.PG:
        raise RuntimeError("Generate the fictional preview with DATABASE_URL unset.")
    previous=store.ROOT
    try:
        with tempfile.TemporaryDirectory() as td:
            store.ROOT=Path(td)
            seed_all()
            case=view("harbour","NQ")
            css=(Path(__file__).resolve().parents[1]/"web/desk.css").read_text(encoding="utf8")
            def source(ref):
                ev=case["evidence"][ref]
                doc=case["docs"][ev["doc"]]
                with store.tx() as db:
                    raw=store.original(db,"harbour",doc["sha"])
                mime=mimetypes.guess_type(doc["name"])[0] or "application/octet-stream"
                uri="data:"+mime+";base64,"+base64.b64encode(raw).decode()
                return f'<details><summary>{html.escape(doc["name"])} · {html.escape(ev["location"])}</summary><blockquote>{html.escape(ev["text"])}</blockquote><a href="{uri}" download="{html.escape(doc["name"],quote=True)}">Download original</a></details>'
            a,b=case["buildings"].values()
            parts=['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>North Quay · Broker revision</title><style>'+css+'</style><header><span class="mark">Q</span><strong>Handover Desk</strong><small>Fictional case · offline evidence snapshot</small></header><main><p class="crumb">Underwriting desk / NQ / Revision</p><h1>North Quay</h1><p>Broker programme revision · v3 to v4</p><div class="tiles"><div class="tile alert"><strong>Building A</strong><p>Review required · 42-day change</p></div><div class="tile"><strong>Building B</strong><p>Independent provisional approval can carry on</p></div></div><div class="split"><div><section class="panel"><h2>Building A · customer service</h2><div class="datebox"><div><small>Reviewed v3</small><strong>1 June 2028</strong></div><div><small>Received v4</small><strong>13 July 2028</strong></div></div>']
            parts.extend(source(d["ref"]) for d in a["dates"])
            parts.append('<h3>Proposed inception and lender check</h3><p>The operational proposal still lists 1 June. The lender wants written confirmation that cover continues through handover. The underwriter must revisit that confirmation.</p>')
            parts.extend(source(r) for r in a["wording"]["inception"]+refs(case,"lender","A"))
            parts.append('</section><section class="panel"><h2>Building B · customer service</h2><p>Both schedules record 2 October 2028. B’s original approval relied on its own service date.</p>')
            parts.extend(source(d["ref"]) for d in b["dates"])
            parts.append('</section></div><div><section class="panel"><h2>Engineer’s next step</h2><p>Identify the witnessed service date and supply the signed commissioning record. The engineer reports mechanical completion on 1 June and identifies Phase 1 as asset NQ-01, broker Hall A.</p>')
            parts.extend(source(r) for r in refs(case,"engineer","A"))
            parts.append('</section><section class="panel"><h2>Broker’s coverage question</h2><p>The schedule establishes a delay. The applicable rider requires evidence that specified physical damage caused it. Refer the question to the underwriter.</p>')
            parts.extend(source(r) for r in a["wording"]["base_dsu"]+a["wording"]["applicable_dsu"]+refs(case,"email","A")[-1:])
            parts.append('</section><section class="panel"><h2>Open the working case</h2><p>Run <strong>Start-North-Quay.cmd</strong> on Windows or follow README.md. The live desk supports edits, review handoffs and a signed history export.</p></section></div></div></main></html>')
            path.write_text("".join(parts),encoding="utf8")
    finally:
        store.ROOT=previous

if __name__=="__main__":
    build(Path(__file__).resolve().parents[1]/"North-Quay-Revision.html")

