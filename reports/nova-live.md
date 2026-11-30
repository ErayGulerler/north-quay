# North Quay live review

On 29 November 2026 the review worker ran in AWS CloudShell against Amazon Nova Lite 1.0, model `amazon/nova-lite-v1`, through OpenRouter. Both synthetic buildings reached **Waiting for reviewer** using local clause lookup. No human decision was signed.

| Building | Schedule change | Accepted action | Evidence returned by Nova |
|---|---|---|---|
| A | 1 June to 13 July 2028, 42 days | Refer to underwriter. Evidence of specified damage and causation is outstanding. | `schedule-v4-2c246bfe52.1`, `e01-c31fcb1f17.1` |
| B | 2 October 2028 in both versions, zero days | Retain provisional approval. No new dependency triggered. | `schedule-v4-2c246bfe52.2`, `e01-c31fcb1f17.1` |

The workbench checked each finding against the building, current schedule cell, effective clause, verified observation and allowed action. For each building, Nova called `compare_schedule`, `find_wording`, and `approval_dependencies`, then supplied the finding through `submit_finding`.

| Successful run | Input tokens | Output tokens | Model calls |
|---|---:|---:|---:|
| A | 4,691 | 534 | 4 |
| B | 4,663 | 527 | 4 |

In an earlier playground run Nova found the correct dates but omitted E01. In the first worker run, the model read the case tools and produced final text the JSON parser rejected. OpenRouter returned HTTP 404 for a forced, named tool request. The verified version exposes one submission tool for the final turn using automatic tool selection. Its arguments pass through the same local evidence checks.

Oregon Titan V2 previously returned a 256-dimensional embedding in a standalone probe. The separate case retrieval attempt was throttled. Combined Titan-plus-Nova retrieval and direct Bedrock inference in N. Virginia remain unverified.


## 1 December 2026 combined Titan and Nova verification

The packaged verification worker ran in AWS CloudShell against OpenRouter for both models. Titan returned 256-dimensional embeddings and identified itself as amazon.titan-embed-text-v2:0. The first run held both findings because the response used this Bedrock identifier. After accepting that exact alias alongside the requested OpenRouter identifier, the worker retrieved the required wording within its first three ranked passages. Both live findings passed the existing validator and the verification command exited zero.

| Building | Nova finding | Current cell and controlling clause |
| --- | --- | --- |
| A | Refer to underwriter. Service moved 42 days to 13 July 2028. Specified damage and causation remain outstanding. | schedule-v4-2c246bfe52.1 and e01-c31fcb1f17.1 |
| B | Retain provisional approval. Service remains 2 October 2028. | schedule-v4-2c246bfe52.2 and e01-c31fcb1f17.1 |

Both findings reached Waiting for reviewer. This two-building live check used application-side ranking. Direct ingestion into the Virginia Bedrock Knowledge Base remains blocked by quota.
