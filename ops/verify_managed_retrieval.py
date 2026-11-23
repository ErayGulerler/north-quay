"""Exercise the desk's metered AWS storage, queue and managed retrieval resources."""
import argparse
import email.policy
import json
import shutil
import subprocess
import tempfile
import time
import uuid
from email.parser import BytesParser
from pathlib import Path

import boto3
from botocore.config import Config

ROOT = Path(__file__).resolve().parents[1]
REGION = "us-east-1"
RESOURCES = {
    "aws_s3_bucket": ("main",),
    "aws_s3_bucket_public_access_block": ("main",),
    "aws_s3_bucket_server_side_encryption_configuration": ("main",),
    "aws_s3_bucket_policy": ("tls",),
    "aws_sqs_queue": ("main", "dlq"),
    "aws_s3vectors_vector_bucket": ("main",),
    "aws_s3vectors_index": ("main",),
    "aws_iam_role": ("kb",),
    "aws_iam_role_policy": ("kb",),
    "aws_bedrockagent_knowledge_base": ("main",),
    "aws_bedrockagent_data_source": ("main",),
}


def client(service):
    return boto3.client(service, region_name=REGION, config=Config(
        connect_timeout=5, read_timeout=30, retries={"total_max_attempts": 2}))


def exercise(outputs, report):
    s3, sqs = client("s3"), client("sqs")
    bucket = outputs["bucket"]
    mime = BytesParser(policy=email.policy.default).parsebytes(
        (ROOT / "fixtures/north-quay/revision.eml").read_bytes())
    attachment = next(p for p in mime.iter_attachments() if p.get_filename() == "schedule-v4.xlsx")
    original = attachment.get_payload(decode=True)
    key = "originals/harbour/NQ/schedule-v4.xlsx"
    s3.put_object(Bucket=bucket, Key=key, Body=original)
    assert s3.get_object(Bucket=bucket, Key=key)["Body"].read() == original
    report["original_bytes_verified"] = len(original)
    queue = outputs["queue"]
    message_id = sqs.send_message(QueueUrl=queue, MessageBody="NQ-retry")["MessageId"]
    for _ in range(12):
        batch = sqs.receive_message(QueueUrl=queue, WaitTimeSeconds=1).get("Messages", [])
        for msg in batch:
            assert msg["MessageId"] == message_id
            sqs.change_message_visibility(QueueUrl=queue, ReceiptHandle=msg["ReceiptHandle"], VisibilityTimeout=0)
        failed = sqs.receive_message(QueueUrl=outputs["dlq"], WaitTimeSeconds=1).get("Messages", [])
        if failed:
            assert failed[0]["Body"] == "NQ-retry"
            sqs.delete_message(QueueUrl=outputs["dlq"], ReceiptHandle=failed[0]["ReceiptHandle"])
            report["dead_letter_redrive"] = "passed"
            break
    else:
        raise RuntimeError("The test message did not reach the dead-letter queue")
    for tenant in ("harbour", "control"):
        key = f"passages/{tenant}/NQ/schedule-v4.txt"
        meta = {"tenant": tenant, "case_id": "NQ", "building": "A", "evidence_id": tenant + "-C2"}
        s3.put_object(Bucket=bucket, Key=key + ".metadata.json",
                      Body=json.dumps({"metadataAttributes": meta}).encode())
        s3.put_object(Bucket=bucket, Key=key, Body=b"schedule-v4.xlsx | Milestones!C2 | NQ-01\n2028-07-13")
    bedrock = client("bedrock-agent")
    ids = {"knowledgeBaseId": outputs["kb"], "dataSourceId": outputs["source"]}
    job = bedrock.start_ingestion_job(**ids)["ingestionJob"]["ingestionJobId"]
    for _ in range(48):
        result = bedrock.get_ingestion_job(**ids, ingestionJobId=job)["ingestionJob"]
        report["ingestion"] = {k: result[k] for k in ("status", "statistics", "failureReasons") if k in result}
        if result["status"] in ("COMPLETE", "FAILED", "STOPPED"):
            break
        time.sleep(5)
    else:
        bedrock.stop_ingestion_job(**ids, ingestionJobId=job)
        raise TimeoutError("Ingestion exceeded four minutes")
    if result["status"] != "COMPLETE" or result.get("statistics", {}).get("numberOfDocumentsFailed", 0):
        raise RuntimeError("Ingestion did not index every passage")
    import sys
    sys.path.insert(0, str(ROOT))
    import os
    os.environ.update(AWS_REGION=REGION, KB_ID=outputs["kb"])
    from cloudio import retrieve
    hits = retrieve({"tenant": "harbour", "id": "NQ"}, "A", ["harbour-C2", "control-C2"])
    if hits != ["harbour-C2"]:
        raise AssertionError(f"Incorrect scoped retrieval result: {hits}")
    report["managed_retrieve"] = hits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", required=True, help="Account explicitly authorized for the temporary run")
    parser.add_argument("--terraform", default="terraform")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if client("sts").get_caller_identity()["Account"] != args.account:
        raise SystemExit("Signed-in account differs from the authorized account")
    tf = shutil.which(args.terraform)
    if tf is None:
        raise SystemExit("Terraform executable unavailable")
    source = json.loads((ROOT / "infra/main.tf.json").read_text())
    work = Path(tempfile.mkdtemp(prefix="north-quay-managed-"))
    name = "nq-check-" + uuid.uuid4().hex[:8]
    print(f"Verification directory {work}, resource prefix {name}", flush=True)
    config = {k: source[k] for k in ("terraform", "provider", "data")}
    config["variable"] = {"name": {"type": "string", "default": name}}
    config["resource"] = {kind: {k: source["resource"][kind][k] for k in names} for kind, names in RESOURCES.items()}
    refs = {"bucket": "aws_s3_bucket.main.id", "queue": "aws_sqs_queue.main.url",
            "dlq": "aws_sqs_queue.dlq.url", "kb": "aws_bedrockagent_knowledge_base.main.id",
            "source": "aws_bedrockagent_data_source.main.data_source_id"}
    config["output"] = {k: {"value": "${" + v + "}"} for k, v in refs.items()}
    (work / "main.tf.json").write_text(json.dumps(config))
    def terraform(*cmd, capture=False):
        result = subprocess.run([tf, *cmd], cwd=work, text=True, capture_output=capture, check=True)
        return result.stdout
    report = {"region": REGION, "resource_prefix": name, "results": {}}
    terraform("init", "-input=false", "-no-color")
    try:
        terraform("apply", "-auto-approve", "-input=false", "-no-color")
        output = json.loads(terraform("output", "-json", capture=True))
        exercise({k: v["value"] for k, v in output.items()}, report["results"])
    except Exception as exc:
        report["error"] = str(exc)
        raise
    finally:
        try:
            terraform("destroy", "-auto-approve", "-input=false", "-no-color")
            report["teardown"] = "completed"
        finally:
            args.report.write_text(json.dumps(report, indent=2))
        if report.get("teardown") == "completed":
            shutil.rmtree(work)


if __name__ == "__main__":
    main()

