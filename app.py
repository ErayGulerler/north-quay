from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from domain import seed_all
from webapi import handle


@asynccontextmanager
async def startup(app):
    seed_all()
    yield


app=FastAPI(lifespan=startup,docs_url=None,redoc_url=None,openapi_url=None)


@app.api_route("/{path:path}",methods=["GET","POST"])
async def entry(path:str,request:Request):
    data=bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data)>8_000_000:
            return Response(status_code=413)
    status,headers,raw=await run_in_threadpool(handle,request.method,request.url.path+"?"+request.url.query,dict(request.headers),bytes(data))
    return Response(content=raw,status_code=status,headers=headers)

