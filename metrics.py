from datetime import datetime,timezone
from decimal import Decimal
import os


def metrics(cases):
    wall=datetime.now(timezone.utc)
    result=dict(wait_seconds={},active_review_seconds=0.0,oldest_wait_seconds=0,oldest_case=None,
                index_seconds=[],failed_runs=0,resumed_runs=0,input_tokens=0,output_tokens=0,completed_reviews=0)
    for c in cases:
        for i in c["buildings"].values():
            result["completed_reviews"]+=sum(d["outcome"].startswith("Refer") for d in i["decisions"])
            intervals=i["clock"]+[dict(start=i["touched"],end=wall.isoformat(),owner=i["work"])]
            for t in intervals:
                owner=t.get("owner")
                if not owner:
                    continue
                elapsed=max(0,(datetime.fromisoformat(t["end"])-datetime.fromisoformat(t["start"])).total_seconds())
                result["wait_seconds"][owner]=result["wait_seconds"].get(owner,0)+elapsed
            age=(wall-datetime.fromisoformat(i["touched"])).total_seconds()
            if i["work"] and age>result["oldest_wait_seconds"]:
                result["oldest_wait_seconds"],result["oldest_case"]=age,c["id"]
        for d in c["docs"].values():
            if d.get("indexed"):
                result["index_seconds"].append((datetime.fromisoformat(d["indexed"])-datetime.fromisoformat(d["received"])).total_seconds())
        for s in c.get("sessions",[]):
            if "end" in s:
                result["active_review_seconds"]+=(datetime.fromisoformat(s["end"])-datetime.fromisoformat(s["start"])).total_seconds()
        for r in c["runs"].values():
            result["failed_runs"]+=int(r["status"]=="Needs attention")
            result["resumed_runs"]+=int("resumed" in r)
        for t in c["trace"]:
            result["input_tokens"]+=t["usage"].get("inputTokens",0)
            result["output_tokens"]+=t["usage"].get("outputTokens",0)
    ip=Decimal(os.getenv("INPUT_USD_PER_MILLION","0.06"))
    op=Decimal(os.getenv("OUTPUT_USD_PER_MILLION","0.24"))
    cost=(result["input_tokens"]*ip+result["output_tokens"]*op)/Decimal(1000000)
    result["model_cost_usd_estimate"]=str(cost)
    result["model_cost_per_completed_review"]=str(cost/result["completed_reviews"]) if result["completed_reviews"] else None
    return result

