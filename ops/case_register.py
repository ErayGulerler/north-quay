"""Standalone local case register. The WSGI application owns its own SQLite database.
Use --serve for loopback HTTP, --request for a single JSON request on stdin.
"""
import argparse
import hmac
import json
import os
import re
import sqlite3
import sys
from io import BytesIO
from pathlib import Path
from wsgiref.simple_server import make_server
from wsgiref.util import setup_testing_defaults

PATH=re.compile(r"/v1/cases/([A-Za-z0-9_-]+)(?:/decisions/([A-Za-z0-9_-]+))?")

def endpoint(method,path,data,tenant):
    match=PATH.fullmatch(path)
    if not match:
        return 404,{"error":"Unknown endpoint"}
    cid,did=match.groups()
    root=Path(os.environ["QUAY_REGISTER_DATA"])
    root.mkdir(exist_ok=True,parents=True)
    db=sqlite3.connect(root/"cases.sqlite",timeout=10)
    db.row_factory=sqlite3.Row
    try:
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS cases(tenant TEXT,id TEXT,title TEXT NOT NULL,PRIMARY KEY(tenant,id))")
            db.execute("CREATE TABLE IF NOT EXISTS decisions(tenant TEXT,cid TEXT,id TEXT,record TEXT NOT NULL,PRIMARY KEY(tenant,cid,id))")
            if method=="PUT" and not did and isinstance(data.get("title"),str):
                db.execute("INSERT INTO cases VALUES(?,?,?) ON CONFLICT DO NOTHING",(tenant,cid,data["title"]))
                return 200,{"id":cid}
            case=db.execute("SELECT id,title FROM cases WHERE tenant=? AND id=?",(tenant,cid)).fetchone()
            if not case:
                return 404,{"error":"Unknown case"}
            if method=="GET" and not did:
                items=db.execute("SELECT record FROM decisions WHERE tenant=? AND cid=? ORDER BY id",(tenant,cid))
                return 200,{**dict(case),"decisions":[json.loads(r[0]) for r in items]}
            if not did:
                return 405,{"error":"Use GET or PUT"}
            if method=="PUT":
                if data.get("id")!=did or not all(data.get(k) for k in ("actor","reason","outcome","evidence")):
                    return 422,{"error":"Decision requires actor, outcome, reason and evidence"}
                payload=json.dumps(data,sort_keys=True)
                db.execute("INSERT INTO decisions VALUES(?,?,?,?) ON CONFLICT DO NOTHING",(tenant,cid,did,payload))
            row=db.execute("SELECT record FROM decisions WHERE tenant=? AND cid=? AND id=?",(tenant,cid,did)).fetchone()
            if method=="PUT" and row[0]!=payload:
                return 409,{"error":"Decision key already has a different signed record"}
            if method not in ("GET","PUT"):
                return 405,{"error":"Use GET or PUT"}
            return (200,json.loads(row[0])) if row else (404,{"error":"Unknown decision"})
    finally:
        db.close()

def app(env,start_response):
    tenant=env.get("HTTP_X_QUAY_TENANT","")
    authorized=os.environ.get("QUAY_REGISTER_TOKEN","")
    supplied=env.get("HTTP_AUTHORIZATION","")
    if tenant!=os.getenv("QUAY_REGISTER_TENANT","harbour") or not authorized or not hmac.compare_digest(supplied,"Bearer "+authorized):
        status,body=403,{"error":"Access denied"}
    else:
        size=int(env.get("CONTENT_LENGTH") or 0)
        if size>1000000:
            status,body=413,{"error":"Record too large"}
        else:
            data=json.loads(env["wsgi.input"].read(size) or b"{}")
            status,body=endpoint(env["REQUEST_METHOD"],env["PATH_INFO"],data,tenant)
    raw=json.dumps(body).encode()
    from http import HTTPStatus
    start_response(str(status)+" "+HTTPStatus(status).phrase,[("Content-Type","application/json"),("Content-Length",str(len(raw)))])
    return [raw]

def request(message):
    env={}
    setup_testing_defaults(env)
    raw=json.dumps(message.get("data") or {}).encode()
    env.update(REQUEST_METHOD=message["method"],PATH_INFO=message["path"],HTTP_X_QUAY_TENANT=message["tenant"],
               HTTP_AUTHORIZATION=message["authorization"],CONTENT_LENGTH=str(len(raw)))
    env["wsgi.input"]=BytesIO(raw)
    result={}
    def start(status,headers):result["status"]=int(status[:3])
    result["body"]=json.loads(b"".join(app(env,start)))
    return result

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--serve",action="store_true")
    parser.add_argument("--port",default=8767,type=int)
    args=parser.parse_args()
    if args.serve:
        with make_server("127.0.0.1",args.port,app) as server:
            server.serve_forever()
    else:
        print(json.dumps(request(json.load(sys.stdin))))

