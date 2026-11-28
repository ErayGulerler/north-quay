"""Browser test transport for hosts which disable loopback. All requests use the real router and DB."""
import base64,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from domain import seed,seed_all
from webapi import handle
seed("original")
seed_all()
for line in sys.stdin:
    r=json.loads(line)
    try:
        status,headers,data=handle(r["method"],r["path"],r["headers"],r["body"].encode())
        print(json.dumps({"status":status,"headers":headers,"body":base64.b64encode(data).decode()}),flush=True)
    except Exception as exc:
        print(json.dumps({"status":500,"headers":{},"body":base64.b64encode(str(exc).encode()).decode()}),flush=True)

