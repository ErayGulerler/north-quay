# Offline evaluation

126 held-out multi-document episodes, 6 separately hand-authored hard scenarios and 14 development examples. Each episode has two independently scored buildings. Development, held-out and hard campus names are disjoint. Held-out workbook headings are re-ordered and use three sheet templates absent from development. Policy language comes from the same synthetic clause family. Hard scenarios were authored for this project and have no independent professional adjudication.

|Split / method|Material found|Unchanged reopened|Ready despite missing evidence|Clause in top 3|Current version or correct hold|Cell + clause citation|Human referrals|Episode p50 / p95 ms|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|holdout / rules|108/108|36/144|0/108|243/243|216/252|198/243|144/252|43.9 / 71.7|
|holdout / workbench|108/108|0/144|0/108|243/243|252/252|243/243|108/252|54.2 / 80.1|
|hard / rules|4/4|4/8|0/4|11/11|8/12|6/11|8/12|50.6 / 60.6|
|hard / workbench|4/4|0/8|0/4|11/11|12/12|11/11|4/12|66.9 / 80.9|

## Reading the results

Timed episodes include parsing and local decision support, exclude fixture generation, and use one sequential process. The workbench also retains the originals. First-three retrieval is deterministic clause selection. Citation support checks the expected service cell and controlling clause by locator. Semantic entailment and professional judgment remain unmeasured. Pending clauses are excluded from retrieval/citation denominators and included in version/hold scoring. Missing evidence is the unresolved requirement for an affected approval. Both approaches see the same evidence and arrival metadata. The baseline uses stable asset IDs, exact date comparison and keyword search, and selects riders by arrival order.

All observed runs were offline. Model calls, model retries and Bedrock usage charges were zero. Generated referral counts describe software actions. Active professional review time, role waiting time, human correction time, total cost per professionally completed case and savings are unmeasured. The concurrent-labelled corpus episodes present the revision in the evidence stream; actual competing signatures and worker restarts are separately executed by the acceptance suite.

## Examples
- holdout-002, format, Building A, rules. Reopened False (expected False). Selected E01.pdf#Page 1 (expected E01.pdf#Page 1).
- holdout-002, format, Building A, workbench. Reopened False (expected False). Selected E01.pdf#Page 1 (expected E01.pdf#Page 1).
- holdout-005, old, Building A, rules. Reopened True (expected False). Selected E02.pdf#Page 1 (expected E01.pdf#Page 1).
- holdout-005, old, Building A, workbench. Reopened False (expected False). Selected E01.pdf#Page 1 (expected E01.pdf#Page 1).
- holdout-012, future, Building A, rules. Reopened True (expected False). Selected E02.pdf#Page 1 (expected E01.pdf#Page 1).
- holdout-012, future, Building A, workbench. Reopened False (expected False). Selected E01.pdf#Page 1 (expected E01.pdf#Page 1).
- holdout-010, pending, Building A, rules. Reopened True (expected True). Selected E02.pdf#Page 1 (expected HOLD).
- holdout-010, pending, Building A, workbench. Reopened True (expected True). Selected HOLD (expected HOLD).
- holdout-008, late, Building A, rules. Reopened True (expected False). Selected E01.pdf#Page 1 (expected E01.pdf#Page 1).
- holdout-008, late, Building A, workbench. Reopened False (expected False). Selected E01.pdf#Page 1 (expected E01.pdf#Page 1).
- holdout-006, alias, Building B, rules. Reopened True (expected True). Selected E01.pdf#Page 1 (expected E01.pdf#Page 1).
- holdout-006, alias, Building B, workbench. Reopened True (expected True). Selected E01.pdf#Page 1 (expected E01.pdf#Page 1).
- holdout-007, overlap, Building A, rules. Reopened True (expected True). Selected E01.pdf#Page 1 (expected E01.pdf#Page 1).
- holdout-007, overlap, Building A, workbench. Reopened True (expected True). Selected E01.pdf#Page 1 (expected E01.pdf#Page 1).
