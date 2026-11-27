import base64
import os
import tempfile
import unittest
from email import policy
from email.parser import BytesParser
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

import cloudio
import documents
import domain
import replies
import store
from delivery import deliver
from worker import tick
from storage_fixture import isolated_storage


class Handoffs(unittest.TestCase):
    def setUp(self):
        isolated_storage(self)
        domain.seed_all()

    def cmd(self,op,user="senior",**data):
        domain.command("harbour","NQ",user+".demo",op,data)

    def case(self):
        return domain.view("harbour","NQ")

    def test_assignment_routes_original_and_all_attachments_once(self):
        from inbox import pending
        with store.tx() as db:
            before=pending(db,"harbour")
            self.assertEqual(len(before),1)
            self.assertIn("NQE-1",before[0]["attachments"][0]["preview"])
            self.assertEqual(pending(db,"estuary"),[])
        self.cmd("match","intake",target="NQE",message_id=before[0]["id"],reason="Attachment names NQE-1.")
        self.cmd("match","intake",target="NQE",message_id=before[0]["id"],reason="Replay")
        east=domain.view("harbour","NQE")
        self.assertEqual(len(east["messages"]),1)
        self.assertEqual({d["name"] for d in east["docs"].values()},{"broker-1.eml","funding-letter.pdf"})
        self.assertFalse(any(d["name"]=="funding-letter.pdf" for d in self.case()["docs"].values()))
        with self.assertRaises(store.Problem):
            self.cmd("match","intake",target="NQ",message_id=before[0]["id"],reason="Racing assignment")
        with store.tx() as db:
            self.assertEqual(pending(db,"harbour"),[])

    def test_unreadable_is_replaced_with_lineage_and_signature(self):
        self.cmd("answer","engineer",reason="IST-17, signed.")
        self.cmd("ingest",type="scan")
        c=self.case()
        old=next(d for d in c["docs"].values() if d["name"]=="scan.pdf")
        before=c["buildings"]["A"]["rev"]
        orig=old["evidence"][0]
        self.assertIn("Page 1",c["buildings"]["A"]["tasks"]["replace-"+orig]["question"])
        with self.assertRaisesRegex(store.Problem,"replace"):
            self.cmd("decide",revision=before,reason="Reserve coverage")
        with store.tx() as db:
            raw=store.original(db,"harbour",old["sha"])
        common=dict(scope="B",version=9,effective="2030-01-01",kind="replacement",replaces=old["id"])
        with self.assertRaises(store.Problem):
            self.cmd("upload","intake",filename="still-blank.pdf",raw=base64.b64encode(raw).decode(),**common)
        good=documents.pages("Replacement",[("Handover record","Legible copy of the signed test for NQ-01.")])
        self.cmd("upload","intake",filename="legible.pdf",raw=base64.b64encode(good).decode(),**common)
        c=self.case()
        new=c["docs"][c["docs"][old["id"]]["replaced_by"]]
        self.assertEqual((new["scope"],new["effective"],new["replaces"]),("A",old["effective"],old["id"]))
        self.assertEqual(c["buildings"]["A"]["tasks"]["replace-"+orig]["ref"],new["evidence"][0])
        with self.assertRaisesRegex(store.Problem,"stale"):
            self.cmd("decide",revision=before,reason="old tab")
        self.cmd("decide",revision=c["buildings"]["A"]["rev"],reason="Reserve coverage and confirm receipt of replacement.")
        self.assertIn(new["evidence"][0],self.case()["buildings"]["A"]["decisions"][-1]["evidence"])

    def test_automatic_reply_replay_and_unknown_parent(self):
        self.cmd("draft","liaison",reason="Please supply the loss report.")
        self.cmd("send",reason="Please supply the loss report.")
        with self.assertRaisesRegex(store.Problem,"sent clarification"):
            self.cmd("test_reply","liaison",building="A",reason="Not yet sent")
        tick()
        self.cmd("test_reply","liaison",building="A",reason="The commissioning record is attached to our file.")
        tick()
        c=self.case()
        received=[m for m in c["messages"] if m.get("reply_to")]
        self.assertEqual(len(received),1)
        self.assertEqual(c["docs"][received[0]["doc"]]["scope"],"A")
        b=c["buildings"]["B"]["rev"]
        self.cmd("test_reply","liaison",building="A",reason="The commissioning record is attached to our file.")
        tick()
        self.assertEqual(len(self.case()["messages"]),len(c["messages"]))
        self.assertEqual(self.case()["buildings"]["B"]["rev"],b)
        raw=documents.mail("Uncorrelated reply","A new question",mid="unmatched-77")
        with store.tx(True) as db:
            replies.capture(db,"estuary",raw)
        replies.process_replies()
        from inbox import pending
        with store.tx() as db:
            self.assertEqual(len(pending(db,"estuary")),1)
            self.assertTrue(all(m["subject"]!="Uncorrelated reply" for m in pending(db,"harbour")))

    def test_managed_retrieval_rechecks_metadata(self):
        c=self.case()
        valid=c["buildings"]["A"]["wording"]["applicable_dsu"]
        class Fake:
            def retrieve(self,**params):
                self.params=params
                base=dict(tenant="harbour",case_id="NQ",building="campus",evidence_id=valid[0])
                return {"retrievalResults":[{"metadata":dict(base,tenant="estuary")},{"metadata":dict(base,building="B")},{"metadata":dict(base,case_id="NQE")},{"metadata":base}]}
        fake=Fake()
        with patch.object(cloudio,"client",return_value=fake),patch.dict(os.environ,KB_ID="test"):
            self.assertEqual(cloudio.retrieve(c,"A",valid),valid)
        terms=fake.params["retrievalConfiguration"]["vectorSearchConfiguration"]["filter"]["andAll"]
        self.assertIn({"equals":{"key":"tenant","value":"harbour"}},terms)
        self.assertIn({"equals":{"key":"case_id","value":"NQ"}},terms)

    def test_correct_links_do_not_authorize_an_unsupported_coverage_claim(self):
        from review import analyze,validate
        c=self.case()
        f=analyze(c,"A")["finding"]
        with self.assertRaisesRegex(store.Problem,"conclusion"):
            validate(c,"A",{**f,"claim":"The policy covers this six-week delay."})

    def test_stale_first_signature_is_rejected(self):
        domain.seed("original","harbour","UNSIGNED","Unsigned fixture")
        domain.command("harbour","UNSIGNED","intake.demo","ingest",{"type":"revision"})
        with self.assertRaisesRegex(store.Problem,"stale"):
            domain.command("harbour","UNSIGNED","senior.demo","approve",{"building":"A","revision":0,"reason":"Old file"})

    def test_sqs_double_delivery_is_idempotent(self):
        class Queue:
            def __init__(self):
                self.acks=[]
            def send_message(self,**params):
                return {}
            def receive_message(self,**params):
                return {"Messages":[{"Body":'["harbour","NQ"]',"ReceiptHandle":x} for x in ("first","redelivery")]}
            def delete_message(self,**params):
                self.acks.append(params["ReceiptHandle"])
            def put_metric_data(self,**params):
                return {}
        api=Queue()
        with patch.object(cloudio,"client",return_value=api),patch.object(cloudio,"sync"),patch.dict(os.environ,QUEUE_URL="test"):
            cloudio.cloud_tick(None)
        c=self.case()
        self.assertEqual(api.acks,["first","redelivery"])
        self.assertEqual(len(c["runs"]),1)
        self.assertEqual(len([t for t in c["buildings"]["A"]["tasks"].values() if t["owner"]=="Risk engineer"]),1)

    def test_embedding_quota_defers_ingestion_without_blocking_worker(self):
        class QuotaError(Exception):
            response = {"Error": {"Code": "ValidationException",
                                  "Message": "Embedding model: Too many requests. Status Code: 429"}}

        from unittest.mock import Mock
        agent = Mock()
        agent.start_ingestion_job.side_effect = QuotaError()
        with patch.object(cloudio, "client", return_value=agent), patch.dict(
            os.environ, SOURCE_BUCKET="test", KB_ID="kb", KB_SOURCE="source"
        ):
            cloudio.sync("harbour", "NQ")
            case = self.case()
            retry = case["ingestion_retry"]
            self.assertEqual(retry["owner"], "Intake")
            self.assertEqual(case["docs"][retry["doc"]]["cloud_status"], "Waiting for model quota")
            cloudio.sync("harbour", "NQ")
            agent.start_ingestion_job.assert_called_once()
            with store.tx(True) as db:
                case = store.get(db, "harbour", "NQ", True)
                case["ingestion_retry"]["after"] = store.now()
                store.save(db, case)
            agent.start_ingestion_job.side_effect = None
            agent.start_ingestion_job.return_value = {"ingestionJob": {"ingestionJobId": "recovered"}}
            cloudio.sync("harbour", "NQ")
            case = self.case()
            self.assertNotIn("ingestion_retry", case)
            self.assertEqual(case["docs"][retry["doc"]]["job"], "recovered")

    def test_ingestion_job_completion_and_failure(self):
        class Agent:
            status="IN_PROGRESS"
            def __init__(self):
                self.objects={}
            def put_object(self,**params):
                self.objects[params["Key"]]=params["Body"]
            def start_ingestion_job(self,**params):
                return {"ingestionJob":{"ingestionJobId":"test-job"}}
            def get_ingestion_job(self,**params):
                return {"ingestionJob":{"status":self.status}}
        api=Agent()
        with patch.object(cloudio,"client",return_value=api),patch.dict(os.environ,SOURCE_BUCKET="test",KB_ID="kb",KB_SOURCE="source"):
            cloudio.sync("harbour","NQ")
            first=next(d for d in self.case()["docs"].values() if d.get("job"))
            self.assertEqual(first["cloud_status"],"Indexing")
            self.assertTrue(any(k.startswith("originals/harbour/NQ/") for k in api.objects))
            api.status="COMPLETE"
            cloudio.sync("harbour","NQ")
            self.assertEqual(self.case()["docs"][first["id"]]["cloud_status"],"Complete")
            cloudio.sync("harbour","NQ")
            api.status="FAILED"
            cloudio.sync("harbour","NQ")
            self.assertTrue(any(d.get("cloud_status")=="Failed" for d in self.case()["docs"].values()))

