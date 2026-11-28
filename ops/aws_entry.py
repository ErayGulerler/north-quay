"""ECS-only bootstrap. Secrets arrive via Secrets Manager injection."""
import json
import os
import subprocess
import sys
from urllib.parse import quote

def main():
    job=sys.argv[1]
    if job=="worker":
        integrations=json.loads(os.environ["QUAY_INTEGRATIONS"])
        for key in ("INTEGRATION_TENANT","MAILPIT_HOST","MAILPIT_PORT","MAILPIT_URL","GITEA_URL","GITEA_TOKEN","GITEA_REPO","GITEA_ISSUE","GITEA_CASE_ID","GITEA_CASE_ISSUES","TEST_BROKER"):
            if key in integrations:
                os.environ[key]=str(integrations[key]) if not isinstance(integrations[key],dict) else json.dumps(integrations[key])
        if not all(os.environ.get(key,"").startswith("https://") for key in ("GITEA_URL","MAILPIT_URL")):
            raise RuntimeError("Managed test-service endpoints require HTTPS")
        os.environ["QUAY_PROVIDER"]="test-services"
    account=json.loads(os.environ["DB_APP_SECRET"])
    def dsn(user,password):
        return "postgresql://"+quote(user,safe="")+":"+quote(password,safe="")+"@"+os.environ["DB_HOST"]+":5432/quay?sslmode=verify-full&sslrootcert=/app/rds.pem"
    os.environ["DATABASE_URL"]=dsn(account["username"],account["password"])
    if job=="init":
        import psycopg
        from psycopg import sql
        admin=json.loads(os.environ["DB_ADMIN_SECRET"])
        with psycopg.connect(dsn(admin["username"],admin["password"])) as db:
            if not db.execute("SELECT 1 FROM pg_roles WHERE rolname=%s",(account["username"],)).fetchone():
                db.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(account["username"]),sql.Literal(account["password"])))
            db.execute(sql.SQL("GRANT CONNECT ON DATABASE quay TO {}").format(sql.Identifier(account["username"])))
            db.execute(sql.SQL("GRANT USAGE,CREATE ON SCHEMA public TO {}").format(sql.Identifier(account["username"])))
        return
    if job=="app":
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","7","-subj","/CN=quay-task","-keyout","/tmp/quay.key","-out","/tmp/quay.crt"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
        os.execvp("uvicorn",["uvicorn","app:app","--host","0.0.0.0","--port","8765","--ssl-keyfile","/tmp/quay.key","--ssl-certfile","/tmp/quay.crt"])
    os.execvp(sys.executable,[sys.executable,"worker.py"])

if __name__=="__main__":main()

