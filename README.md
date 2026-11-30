# North Quay underwriting workbench

[Read the case study](North-Quay-Case-Study.html) for the building decisions, source exhibits and evaluation.

## Verify the two model routes

For Titan Text Embeddings V2 and Nova Lite through OpenRouter, supply
`OPENROUTER_API_KEY` to the process and run `python ops/verify_router_review.py`.
This creates a temporary case and checks both buildings without signing a decision.
For the interactive worker set `QUAY_TITAN_PROVIDER=openrouter` before starting
the OpenRouter Compose configuration. The worker ranks authorized wording using
256-dimensional Titan vectors and requires the controlling wording in the top three.

The [live Nova report](reports/nova-live.md) records two successful findings using
local clause lookup. On 1 December 2026 the combined Titan and Nova route also passed live for both buildings in AWS CloudShell. See the same report for the evidence IDs and the model identifier returned by the embedding endpoint.
The [direct AWS report](reports/aws-verification.md) records the managed knowledge
base setup, quota failure and teardown, with the command for a new run.

Open [the broker revision](North-Quay-Revision.html) for the read-only exhibit. Expand a source to inspect the exact cell or clause and download the original. For the interactive desk on Windows, extract the complete ZIP and run `Start-North-Quay.cmd`.

Open **North Quay â†’ Revision â†’ Review Building A**. The broker moved customer service from 1 June to 13 July 2028. Both versions point to `Milestones!C2`. The original lender check depended on that date. Building Bâ€™s separate row still says 2 October, and its provisional approval survives.

# Start the desk

From the `workbench` directory, the reference runtime needs Python 3.12 and three document libraries. The executable entry point is `run.py`. The combined launcher starts the desk and worker together.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install openpyxl==3.1.5 pypdf==6.21.4 reportlab==4.4.9
.\.venv\Scripts\python run.py --with-worker
```

Open [the local desk](http://127.0.0.1:8765/). The reference runtime provides SQLite, deterministic review, two filesystem mailboxes and a separate case-register application. The demo role selector impersonates fictional accounts. Use it on a local machine with synthetic data.

On this Windows machine, the bundled Python runtime also contains the document libraries. In the project folder, this sequence starts the reference app without installing dependencies.

```powershell
$deps = (Get-Item (Get-Command node).Source).Directory.Parent.Parent.FullName
$quayPython = Join-Path $deps 'python/python.exe'
& $quayPython run.py --with-worker
```

For the supplied FastAPI, PostgreSQL, LangGraph and compiled React comparison screen, use `docker compose up --build -d`. Open the same address. `docker compose logs -f app worker` shows start-up. `docker compose exec app python run.py --seed` seeds missing cases. `docker compose down` retains data. To reset a disposable demo, run `docker compose down -v` and start it again. The volume reset deletes that deskâ€™s records. The five-service Compose configuration built and ran in AWS CloudShell. A separate clean Compose project ran the original-to-revision walkthrough over HTTP.

# Process a revised case

1. Open both schedule citations. Each source shows its building, original file, exact locator, version and arrival time. Expand **Original approval** to inspect the earlier evidence snapshot. The engineerâ€™s register connects Hall A and Phase 1 through NQ-01.

2. Read the base delay clause, its applicable replacement, the proposed inception and the lenderâ€™s checklist. Mechanical completion on 1 June is compatible with later customer service. The schedule establishes no physical-damage cause. Keep coverage and lender continuity open.

3. In Engineering, record the witnessed commissioning date and signed test reference as the risk engineer. In Inbox, the liaison edits the clarification. The senior reviewer authorizes the exact draft. The local provider delivers an original MIME message into a test mailbox. Replies link to the original clarification and building through message headers.

4. Open the senior decision in one tab. Receive the A endorsement in a second tab. Try the earlier signature, inspect the stale-review message, finish indexing, revisit the current sources and sign the referral. The referral reserves coverage and lender confirmation. Download the readable decision history from History.

5. Use the separate formatting and campus-condition examples in Inbox to check independent approvals. A shared condition reopens the buildings whose previous approvals referenced it. Use a fresh seed to compare the examples independently.

# Architecture and data

**Browser â†’ HTTP handlers â†’ case transaction â†’ outbox.** A separate worker reads the building revision, retrieves evidence, prepares a finding and pauses for a reviewer. After the human signs, the worker reloads the stored decision, authority and revision. PostgreSQL mode uses LangGraph checkpoints. SQLite reference mode uses durable review records. A changed revision supersedes the earlier run.


```mermaid
flowchart TD
    UI["Reviewer in browser"] --> API["FastAPI and role checks"]
    API --> DB["PostgreSQL decisions and outbox"]
    DB --> W["LangGraph worker"]
    W --> KB["Bedrock Converse and Retrieve"]
    KB --> S["S3 originals and vector index"]
    W --> X["Test case record and mailbox"]
    X --> API
```

| Record | Identity and audit trail |
|---|---|
| Case | Tenant and case ID form the primary key. A transaction locks the case for writes. |
| Document | SHA-256 identifies immutable original bytes within the tenant. A document version retains effective and received dates. |
| Evidence | A document ID and passage number identify an email body, PDF page or sheet cell. Schedule evidence also carries asset code and alias. |
| Approval | Building revision, human actor, timestamp, reason, dependency keys, outstanding conditions and evidence IDs. |
| Referral | Per-building task ID, owner, status, original question and response reference. |
| Review | Case, building and reviewed revision. The trace records tool outcomes, latency, prompt/model identifiers and usage. |
| Outbox | Tenant and action ID have a uniqueness constraint. The decision and outgoing intent commit in the same transaction. |

# Run the checks

The [live Nova Lite case review](reports/nova-live.md) records accepted findings for both buildings, their evidence IDs, model usage, and the scope of the AWS verification.

For the synthetic case, the worker can call Nova Lite 1.0 through OpenRouter.
Set `OPENROUTER_API_KEY` in the worker environment and start
`docker compose -f compose.yaml -f compose.openrouter.yaml up --build -d`.
The Python launcher also supports `QUAY_MODE=openrouter` with the same key.
Use a fresh demo data directory or Compose project to review a new revision.
The trace identifies `amazon/nova-lite-v1` and records usage. Local clause lookup
is the default. To rank the case passages with Titan V2 in Oregon, set
`QUAY_TITAN_REGION=us-west-2` and supply boto3 and authorized AWS credentials
to the worker. The reviewer receives an indexing hold if the three highest-ranked
passages fail to include both the required base clause and the applicable wording.
Both services receive synthetic case evidence. The existing AWS deployment uses
Bedrock Converse and its managed knowledge base.

```powershell
python -m unittest discover -s tests -v
python evaluation/run.py
npm install
npx playwright install chromium
npm run test:browser
```

Run the evaluation with `DATABASE_URL` unset. The executed acceptance suite passed on local SQLite and on PostgreSQL 16 inside the Compose project. When DATABASE_URL is set, the tests create isolated PostgreSQL schemas. Set `PYTHON` to the interpreter with the three document packages if using a separate environment. `CHROMIUM` can point to an installed Chromium-family browser. `QUAY_EXPORT` sets the destination for the browser-generated HTML history.

All 30 tests passed on SQLite and PostgreSQL 16, including the embedding quota recovery check. Chromium exercised the Python route handlers through stdio on Windows, then opened the compiled React screen through FastAPI over HTTP on Linux. The browser completed original signatures, the revision, exact-cell navigation, an intervening endorsement, stale rejection, engineering reply, senior referral and history export. It also routed an ambiguous submission, replaced a specific unreadable page while preserving its original, and correlated an incoming reply to an authorized email. All seven journeys also passed over HTTP, including worker replacement with PostgreSQL checkpoints. Both browser runs recorded zero JavaScript errors.

| Offline result | Rules | Workbench |
|---|---:|---:|
| Held-out material building changes detected | 108/108 | 108/108 |
| Unaffected building approvals reopened | 36/144 | 0/144 |
| Ready despite required missing evidence | 0/108 | 0/108 |
| Controlling passage in first three | 243/243 | 243/243 |
| Correct effective version or indexing hold | 216/252 | 252/252 |
| Expected cell and clause cited | 198/243 | 243/243 |
| Episode latency p50 / p95 | 43.9 / 71.7 ms | 54.2 / 80.1 ms |
| Separate hard scenarios, unaffected approvals reopened | 4/8 | 0/8 |

The 126 held-out episodes and six separately authored hard scenarios are synthetic. Workbook layouts and campuses differ from development. Wording uses a single synthetic family. Citation matching checks exact locators. Independent assessment of meaning is pending. The rules baseline often retrieved the relevant clause but selected a later-arriving, superseded or future rider as controlling. `reports/predictions.csv` records every scored building.

## Verification records

- [Acceptance run](reports/acceptance.txt) and [seven Chromium journeys](reports/browser.json)
- [AWS verification, teardown and account limits](reports/aws-verification.md) and [managed service response](reports/managed-retrieval.json)
- [Case register and mailbox replay](reports/local-services.json)
- [Evaluation report](reports/evaluation.md) and [building-level predictions](reports/predictions.csv)
- [Decision history exported from the browser](reports/decision-history.html)

To exercise the container path on a Docker host, use an empty disposable Compose project on port 8765. The browser test signs the original approvals and then injects the revision. The test stops and restarts the worker during the flow.

```powershell
docker compose -p quay-browser-test -f compose.yaml -f compose.acceptance.yaml up --build -d
$env:QUAY_BROWSER_COMPOSE = '1'
node tests/browser.cjs
docker compose -p quay-browser-test -f compose.yaml -f compose.acceptance.yaml down -v
```

# Manual evaluation protocol

Use three disjoint, difficulty-matched case sets and rotate manual review, rules and workbench across reviewers in a balanced Latin square. Give everyone one practice campus per method outside the scored set. Each reviewer sees each scored campus once. Release the same files at the same simulated event times, conceal labels and prior decisions, and randomize case order within blocks.

Start the active timer when the reviewer opens the submission. Pause for broker or engineer waits, and record the owner and duration separately. Resume on each reply or correction. End after a final answer, citations and any external clarification have been checked. An independent underwriter adjudicates materiality, readiness, effective wording, scope and citation support while blinded to method. Include rework time for corrections. Report denominators, errors, incomplete cases and paired timing distributions. Human review time and savings are unmeasured.

# Operations

**Worker replacement.** Use `docker compose restart worker`. Keep PostgreSQL and its volumes. Reopen the interrupted case and compare the reviewed building revision with its current revision. A pending run resumes or becomes superseded. Inspect the History trace and outgoing action status before intervening.

**Uncertain delivery.** A worker marks an intent as possibly sent before contacting the provider. Reconciliation looks up the original Message-ID or case marker. A positive match closes the same intent. A negative or unavailable lookup leaves the action visible for investigation. Check the designated test mailbox or issue before authorizing any new message.

**Ingestion.** Open the exact unreadable page or pending document in Inbox. Obtain a legible replacement from the sender. In cloud mode, inspect the knowledge-base ingestion job and its failed-document count. Never force a signature through a missing or unindexed controlling clause. In Inbox, use Receive file on the unreadable-page task to supply a legible copy. The task records the page number, and the original and replacement retain reciprocal links. Pending local indexes can be completed in Inbox.

**Rollback.** Stop the worker, retain the DB volume and immutable originals, record the image digest and export current decisions. Restore a backup into a separate database, start the previous image against it and replay the acceptance case. Reconcile outgoing markers with their providers before enabling delivery. Do not replay externally accepted sends during a rollback.

# Integrations and cloud checks

Local live Bedrock mode uses `docker compose -f compose.yaml -f compose.live.yaml up --build -d` with an authorized AWS profile and `AWS_CONFIG_DIR` set. It uses local retrieval and direct Bedrock Converse. The AWS code targets us-east-1, a tool-capable Nova model, Bedrock Retrieve, S3 originals and exports, SQS, PostgreSQL, CloudWatch and ECS. The live verification record below distinguishes individual AWS API calls, ingestion, and the complete deployment.

For disposable external services, start `docker compose -f compose.yaml -f compose.integrations.yaml up --build -d`. Provision the demo Gitea user with `docker compose -f compose.yaml -f compose.integrations.yaml exec -T -u git gitea gitea admin user create --username desk-test --password local-test-only-6xk3 --email desk@quay.test --must-change-password=false`. Use the same two `-f` arguments for each Compose command. Run `python ops/integrations.py provision` and `python ops/integrations.py verify` inside the worker. The verification reads the exact test issue and Mailpit Message-ID after replay. The Gitea/Mailpit pair passed in Docker. The test read one signed marker from the intended issue, one authorized message from Mailpit, and one correctly threaded broker reply after replay. The separate local case-register and two Maildirs were exercised end to end using `python ops/verify_local_services.py`. Two simulated crashes after provider acceptance resulted in one signed case record, one outgoing MIME message, one correctly threaded reply and zero duplicates.

Full-stack AWS release checks still outstanding include TLS and authentication through the private load balancer, connectivity from ECS to private RDS, the ECS one-shot database initialization, and an end-to-end case with managed service credentials. See the attached run record for individual retrieval and queue results. The Terraform configuration is in `infra/main.tf.json`.

**Costs.** Offline inference and local retrieval make no metered service calls. AWS billing for the live checks was unavailable. The codeâ€™s editable Nova assumptions are $0.06 per million input tokens and $0.24 per million output tokens. Estimate model cost as input and output tokens times their respective rates. Calculate a full per-completion cost using allocated Fargate app and worker hours, RDS instance and storage, ALB, NAT or private endpoints, CloudWatch logs and metrics, S3 and vector storage, queue requests and embedding ingestion. These idle services accrue costs even with zero completions. For illustration, two continuously running Linux/x86 tasks at 0.25 vCPU and 0.5 GB each for 730 hours cost about $18.02/month for Fargate CPU and memory. Add the separate database, load balancer, networking, logs and storage charges before dividing by the number of completed reviews. This is a partial idle-cost estimate. A billing statement and human savings were unavailable. [AWS Fargate pricing](https://aws.amazon.com/fargate/pricing/) and [S3/Vectors pricing](https://aws.amazon.com/s3/pricing/).

# Context for the fictional file

Applied Digitalâ€™s 23 November 2026 announcement describes a 150 MW lease and about $5.4 billion of contracted base-term revenue. That describes commercial scale. North Quay assigns no insured value, policy limit or projected claim from that figure. [Applied Digital filing](https://www.sec.gov/Archives/edgar/data/1144879/000149315226054002/ex99-1.htm).

WTWâ€™s 9 November case describes lender requirements and delay-in-start-up analysis for a data centre. North Quayâ€™s wording, exhibits, parties and signatures are fictional. [WTW placement case](https://www.wtwco.com/en-sg/insights/2026/11/risk-led-insurance-strategy-cuts-costs-by-20-percent-for-major-data-centre-project).

## AWS deployment and teardown

The configuration in `infra/main.tf.json` describes an isolated demo stack in us-east-1 using existing private subnets, an ACM certificate, an ECR image and three pre-existing Secrets Manager records. The network must have outbound access to the relevant AWS APIs. The internal ALB requires a private DNS alias matching the certificate. Provide the ten required variables in `infra/terraform.tfvars`. Set name, private_subnets, vpc_id, allowed_cidr, certificate_arn, image, accounts_secret_arn, db_app_secret_arn, integrations_secret_arn and mailbox_cidr. Keep the app and worker disabled for the database initialization. The integrations secret supplies the tenant, test broker address, private TLS mailbox endpoint, HTTPS Mailpit and Gitea URLs, Gitea token, repository and a case-to-issue mapping. Terraform 1.12.2 and AWS provider 6.74.0 validated the configuration in us-east-1. A full planning run with illustrative prerequisite values proposed 44 additions, zero changes and zero deletions. The complete plan was never applied. Replace every prerequisite with an actual sandbox resource before deployment.

```powershell
# In the project, build and push the app to an authorized ECR repository.
docker build -t north-quay-app:latest .
docker build -f Dockerfile.aws --build-arg BASE_IMAGE=north-quay-app:latest -t $env:QUAY_ECR_IMAGE .
docker push $env:QUAY_ECR_IMAGE
# Set image in terraform.tfvars to the immutable digest in ECR.
terraform -chdir=infra init
terraform -chdir=infra validate
terraform -chdir=infra plan -out=quay.plan
terraform -chdir=infra apply quay.plan
$cluster = terraform -chdir=infra output -raw cluster
$init = terraform -chdir=infra output -raw init_task
$net = terraform -chdir=infra output -json network
[IO.File]::WriteAllText((Join-Path (Get-Location) "quay-network.json"), ($net -join [Environment]::NewLine))
$task = aws ecs run-task --region us-east-1 --cluster $cluster --launch-type FARGATE --task-definition $init --network-configuration file://quay-network.json --query 'tasks[0].taskArn' --output text
aws ecs wait tasks-stopped --region us-east-1 --cluster $cluster --tasks $task
aws ecs describe-tasks --region us-east-1 --cluster $cluster --tasks $task --query 'tasks[0].containers[0].[exitCode,reason]'
# After a zero init exit code
terraform -chdir=infra apply -var='enable_services=true'
# Teardown of the authorized disposable environment removes DB and bucket contents
terraform -chdir=infra destroy -var='enable_services=true'
```
