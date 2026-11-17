import argparse
import os
import subprocess
import sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

from domain import seed_all
from webapi import handle


class Handler(BaseHTTPRequestHandler):
    def dispatch(self):
        size=int(self.headers.get("Content-Length",0))
        if size>8000000:
            self.send_error(413)
            return
        status,headers,body=handle(self.command,self.path,{k.lower():v for k,v in self.headers.items()},self.rfile.read(size))
        self.send_response(status)
        for k,v in headers.items():
            self.send_header(k,v)
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    do_GET=do_POST=dispatch
    def log_message(self,*args):
        pass


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--seed",action="store_true")
    parser.add_argument("--with-worker",action="store_true",help="Run the app and its durable review worker together")
    args=parser.parse_args()
    if args.with_worker:
        os.environ.setdefault("QUAY_PROVIDER","local-services")
    seed_all()
    if not args.seed:
        with ThreadingHTTPServer(("127.0.0.1",args.port),Handler) as server:
            worker=subprocess.Popen([sys.executable,str(Path(__file__).with_name("worker.py"))]) if args.with_worker else None
            print(f"North Quay desk   http://127.0.0.1:{args.port}/",flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                if worker:
                    worker.terminate()
                    worker.wait()

