# North Quay AWS verification

The verification ran in us-east-1 on 28 November 2026 UTC. It exercised the fictional North Quay case. The account authorized US$5 total and teardown immediately after testing. AWS Cost Explorer returned DataUnavailableException, so the billed amount remains unverified.

| Acceptance check | Observed result |
| --- | --- |
| Immutable original | Retrieved the uploaded 5,100-byte workbook byte for byte. |
| Queued work | A live SQS round trip passed in the first run. The repeat run also moved a failed message through the dead-letter redrive check. |
| Tenant isolation | A direct S3 Vectors query returned the permitted tenant’s C2 passage. Bedrock-managed retrieval is a separate outstanding check. |
| Knowledge base deployment | Terraform applied 12 resources, including the knowledge base, data source and vector index. Terraform subsequently reported all 12 destroyed. |
| Managed ingestion and retrieval | Starting the ingestion job returned a validation error wrapping a Titan embedding HTTP 429. The job never started, so the managed retrieval and citation assertions could not run. |
| Model-assisted review | Nova Lite regional and US inference profile calls and a Nova Micro probe returned throttling errors. Applied quotas showed zero requests per minute for regional and cross-region Nova Lite and for Titan Text Embeddings V2. The workbench’s live review preserved the evidence and routed the case to the senior underwriter. |
| AWS application image | Built the base and AWS container images in CloudShell. The AWS image identifier was `sha256:e47293537ae6c7a304173e68855f5d1ef0b4a53977305fd4e01359293d32dd21`. The verified build includes the quota-recovery change. |
| Private application deployment | The region had one default VPC, six public subnets, no NAT gateway and no ACM certificate. The Fargate application, private RDS initialization and authenticated HTTPS path through the internal load balancer remain unverified. The full Terraform plan proposed 44 additions using illustrative prerequisites. |

The prior run’s remaining queue, knowledge base, storage buckets and role were checked by prefix before the repeat run. The repeat run used the prefix recorded in the [machine-readable result](managed-retrieval.json). The release copy redacts the AWS account ID. Its SHA-256 is `5b28f666930e051d8eaf88e6d8aac1979d87ce878c22e4f8473e3a378a2d7424`.

## Worker recovery

An embedding quota failure previously interrupted the worker before it could process unrelated work. The worker now records a retry time, signals the intake owner and continues. A regression test exercises throttling, deferral, repeated polling and recovery. The 30-test suite passed on SQLite in 6.786 seconds and on PostgreSQL 16 in a disposable CloudShell Docker environment in 12.711 seconds. All seven Chromium journeys passed again on the Windows reference runtime with zero JavaScript errors. Successful live embedding and model inference still require usable Bedrock quota.

## Reproduce the managed check

Run from the project directory with credentials for the authorized sandbox. The script checks the account identity before creating resources, writes the service response and tears down the disposable stack. Preserve the JSON and Terraform output even when ingestion fails.

```sh
python ops/verify_managed_retrieval.py --account <authorized-account-id> --terraform /path/to/terraform --report managed.json
```

## 1 December 2026 direct Bedrock recheck

Using the signed-in CloudShell session in us-east-1, a short InvokeModel request to Titan Text Embeddings V2 returned ThrottlingException ("Too many requests"). A four-token Converse probe to the US Nova Lite inference profile returned ThrottlingException ("Too many tokens per day"). Both probes used one attempt. No verification stack was provisioned during this recheck.
