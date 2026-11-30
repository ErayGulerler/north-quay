# North Quay | paused 27 November 2026

This historical checkpoint is superseded by the [resumed AWS run and teardown](aws-verification.md).

At the pause, the next action was to confirm the final Terraform destroy result for prefix `nq-check-88c31abd` in us-east-1. Teardown had already started. The S3 bucket, vector index and bucket, and IAM role had been deleted. Terraform was still waiting for the SQS queue deletion. Both disposable Compose projects were torn down. No ECS, ALB or RDS resources were applied. Actual billing was not observed. The authorized maximum for this verification was US$5 total.

## Completed

- In North Quay, v4 moved Building A customer service by 42 days. The browser reopened A, kept B's independent approval, rejected a stale signature and exported the final signed referral with its evidence.
- All 29 tests passed on SQLite and again on PostgreSQL 16. Seven Chromium journeys passed on the reference path and again over HTTP against FastAPI, compiled React and the PostgreSQL-backed worker, with zero browser JavaScript errors.
- Gitea and Mailpit verified one intended signed case marker, one authorized message and one threaded broker reply after replay. The independent case register and filesystem mailboxes also passed crash-after-acceptance tests.
- The held-out benchmark used 126 synthetic episodes. The workbench found 108/108 material changes and reopened 0/144 unaffected approvals. Rules alone reopened 36/144. Six hard cases and 14 development cases were separate. Human review time and savings are unmeasured.
- The original 5,100-byte workbook was retrieved byte-for-byte from AES256-encrypted S3. SHA-256 `2c246bfe520d64fa78331240b037b160027dcc3fd5a3029b28b9de7534112116`. A live SQS round trip succeeded. A live S3 Vectors query returned only the authorized tenant's C2 passage. The individual smoke resources were removed.
- Terraform 1.12.2 with AWS provider 6.74.0 caught an invalid vector index ARN attribute. The source now uses `index_arn`. The repaired full configuration validated. A plan with placeholder prerequisites proposed 44 additions. A separate disposable managed-retrieval run successfully applied 12 real resources, including a Bedrock knowledge base and data source.
- The Nova control plane listed the model as available. An initial Converse call returned an account-verification denial. The actual workbench subsequently received a throttling error, retained the evidence, and assigned the case to the senior underwriter. The Titan embedding call also throttled. There is no successful live-model finding to report.

## Resume

1. In the existing CloudShell terminal, the run directory was `/tmp/quay-check.gnh2JX`. Check `managed.log`, `managed.status` and `managed.json` for the precise ingestion, redrive, retrieval and final destroy results. If the shell has expired, verify resources by the unique prefix in the authorized account before any retry. The checked-in reproducer is `ops/verify_managed_retrieval.py`.
2. Collect `http-browser.json`, `pg-tests.log`, `external.log`, `live-agent.json`, `aws-report.json` and the managed report. Update README and release records with the final outcomes. The offline benchmark reports are included.
3. Full ECS/Fargate, private RDS, ALB/TLS and managed end-to-end inference remain unverified. The inspected region had no ACM certificates, and no subnets with automatic public IP assignment disabled. A private, routed deployment environment and working model quota are outstanding.

