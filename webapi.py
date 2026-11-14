"""Shared HTTP routing for FastAPI and the dependency-light local reference server."""
import base64
import hashlib
import hmac
import html
import json
import mimetypes
import os
import secrets
import time
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from domain import command, seed_all, view, evidence_view
from store import Problem, get, original, sql, tx, PG

WEB=Path(__file__).parent/"web"
DEMO=os.environ.get("QUAY_DEMO","1")=="1" and os.environ.get("QUAY_MODE","offline")!="aws"
USERS={r+".demo":("harbour",r) for r in ("senior","underwriter","intake","engineer","liaison","lead")}
USERS["senior.estuary"]=("estuary","senior")


def account(actor):
    if DEMO:
        return USERS.get(actor)
    entry=json.loads(os.environ.get("QUAY_ACCOUNTS","{}")).get(actor)
    return (entry["tenant"],entry["role"]) if entry else None


def session(actor):
    token=secrets.token_urlsafe(32)
    with tx(True) as db:
        sql(db,"INSERT INTO sessions VALUES(?,?,?)",(hashlib.sha256(token.encode()).hexdigest(),actor,int(time.time()+28800)))
    return token


def ident(headers):
    ck=SimpleCookie()
    ck.load(headers.get("cookie",""))
    if "quay" not in ck:
        return None
    with tx() as db:
        row=sql(db,"SELECT actor FROM sessions WHERE token=? AND expires>?",(hashlib.sha256(ck["quay"].value.encode()).hexdigest(),int(time.time()))).fetchone()
    return row[0] if row and account(row[0]) else None


def response(data,code=200,extra=None,mime="application/json"):
    if not isinstance(data,bytes):
        data=json.dumps(data).encode()
    return code,{"Content-Type":mime,"Cache-Control":"no-store","X-Content-Type-Options":"nosniff",**(extra or {})},data


def history_report(c):
    esc=lambda v:html.escape(str(v))
    rows=[]
    for e in c["history"]:
        rows.append(f"<li><b>{esc(e['action'])}</b> · {esc(e['actor'])} · {esc(e['at'])}<p>{esc(e['detail'])}</p>")
        for r in e["evidence"]:
            v=c["evidence"][r]
            d=c["docs"][v["doc"]]
            rows.append(f"<details><summary>{esc(d['name'])} · {esc(v['location'])} · {esc(r)}</summary><p>{esc(v['text'])}</p><small>SHA-256 {esc(d['sha'])} · received {esc(d['received'])} · effective {esc(v['effective'])}</small></details>")
        rows.append("</li>")
    return ("<!doctype html><meta charset=utf-8><title>North Quay | Decision history</title><style>body{font:16px/1.5 system-ui;color:#162d38;max-width:56rem;margin:3rem auto}li{margin:1rem 0}summary{cursor:pointer}small{overflow-wrap:anywhere}</style><h1>"+esc(c["name"])+" · Decision history</h1><p>Fictional underwriting file · "+esc(c["mode"])+"</p><ol>"+"".join(rows)+"</ol>").encode()


def route(method,url,h,body):
    p=urlsplit(url)
    path=p.path.strip("/").split("/")
    q=parse_qs(p.query)
    if method=="POST":
        if h.get("origin") and urlsplit(h["origin"]).netloc!=h.get("host"):
            raise Problem(403,"Cross-origin write denied")
        if "application/json" not in h.get("content-type",""):
            raise Problem(415,"JSON required")
        try:
            payload=json.loads(body or b"{}")
        except ValueError:
            raise Problem(400,"Invalid JSON")
        if not isinstance(payload,dict):
            raise Problem(422,"Expected an object")
    if path==["health"]:
        return response({"ok":True})
    if path[0]!="api":
        if method!="GET":
            raise Problem(405,"GET required")
        name=path[-1] or "index.html"
        file=WEB/name
        if file.parent.resolve()!=WEB.resolve() or not file.is_file():
            raise Problem(404,"Page unavailable")
        return response(file.read_bytes(),mime=mimetypes.guess_type(name)[0] or "application/octet-stream")
    if path==["api","login"] and method=="POST":
        actor=payload.get("actor","senior.demo")
        if not account(actor):
            raise Problem(403,"Invalid credentials")
        if not DEMO:
            entry=json.loads(os.environ["QUAY_ACCOUNTS"])[actor]
            hashed=hashlib.pbkdf2_hmac("sha256",str(payload.get("password","")).encode(),bytes.fromhex(entry["salt"]),600000).hex()
            if not hmac.compare_digest(hashed,entry["hash"]):
                raise Problem(403,"Invalid credentials")
        return response({"actor":actor},extra={"Set-Cookie":"quay="+session(actor)+"; Path=/; HttpOnly; SameSite=Strict"+("" if DEMO else "; Secure")})
    actor=ident(h)
    if not actor:
        raise Problem(401,"Sign in to the desk")
    tenant,role=account(actor)
    if path==["api","desk"] and method=="GET":
        with tx() as db:
            cases=[json.loads(r[0]) for r in sql(db,"SELECT body FROM cases WHERE tenant=? ORDER BY id",(tenant,))]
        from metrics import metrics
        return response(dict(actor=actor,role=role,demo=DEMO,metrics=metrics(cases),storage="PostgreSQL" if PG else "SQLite",cases=[dict(id=c["id"],name=c["name"],buildings={b:{"status":v["status"],"work":v["work"],"touched":v["touched"],"clock":v["clock"]} for b,v in c["buildings"].items()}) for c in cases]))
    if len(path)<3 or path[1]!="case":
        raise Problem(404,"Route unavailable")
    cid=path[2]
    c=view(tenant,cid)
    if method=="GET":
        if len(path)==3:
            if role in ("intake","senior","underwriter"):
                from inbox import pending
                with tx() as db:
                    c["unmatched"]=pending(db,tenant)
            if role not in ("senior","lead","underwriter"):
                c.pop("trace",None)
                c.pop("runs",None)
            return response(c)
        if path[3]=="export" and role in ("senior","lead","underwriter"):
            data=history_report(c)
            if c["mode"]=="aws":
                from cloudio import archive_export
                archive_export(c,data)
            return response(data,extra={"Content-Disposition":'attachment; filename="decision-history.html"'},mime="text/html; charset=utf-8")
        if path[3]=="search":
            term=q.get("q",[""])[0].lower()
            b=q.get("building",["A"])[0]
            if b not in ("A","B"):
                raise Problem(422,"Invalid building")
            ids=evidence_view(c,b)
            if "decision" in q:
                record=next((d for d in c["buildings"][b]["decisions"] if d["id"]==q["decision"][0]),None)
                if not record:
                    raise Problem(404,"Decision unavailable")
                ids=record["evidence"]
            return response([c["evidence"][r] for r in ids if term in c["evidence"][r]["text"].lower()])
        if path[3]=="source" and len(path)==5 and path[4] in c["docs"]:
            d=c["docs"][path[4]]
            with tx() as db:
                return response(original(db,tenant,d["sha"]),extra={"Content-Disposition":"inline; filename=\""+d["name"]+"\""},mime=mimetypes.guess_type(d["name"])[0] or "application/octet-stream")
        raise Problem(403 if path[3]=="export" else 404,"Resource unavailable")
    if method=="POST" and len(path)==4:
        # Keep the authoritative role separate from the human identity.
        command(tenant,cid,actor,path[3],payload,role)
        return response({"ok":True})
    raise Problem(404,"Route unavailable")


def handle(method,url,h,body):
    try:
        if len(body)>8_000_000:
            raise Problem(413,"Request exceeds 8 MB")
        return route(method,url,h,body)
    except Problem as ex:
        return response({"error":str(ex)},ex.status)
    except (ValueError,TypeError,KeyError) as ex:
        return response({"error":"Invalid document or request field."},422)

