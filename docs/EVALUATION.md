# Frozen catalog evaluation

`eval-run` executes the selected partition of a frozen, registered catalog. A uses one real Core `base` scan, B one real `all` scan, and C the production rules workflow. Every condition receives the same confirmed TaskSpec, source registry, total limits, Core/runtime and input identity. D executes the authorized DeepSeek provider through openJiuwen when `--provider-config` matches the frozen task/registry, endpoint, model and prompt bindings. Without that explicit configuration D remains blocked; no scripted callback is substituted. E remains second phase.

C now uses `rules-v2`: base precedes charged context/metadata interpretation, then registered Markdown/TXT excerpts and the request select a fixed supplemental profile under remaining coverage/budget gates. Selection records and the policy snapshot are saved with each run. Literal clues and limited local negation are not semantic understanding; missed synonyms or distant negation remain limitations. No profile is selected from evaluator truth, image filenames, CSV entity values or candidate counts. A/B and explicit profile requests do not inherit this routing. See [ADR-012](adr/012-rules-context-routing.md). New v2 results require a new freeze and must not be pooled as unchanged-policy repetitions of v1.

## Reproduce the synthetic acceptance

```sh
.venv/bin/python scripts/catalog_smoke.py --tasks 12 --out runs/catalog-acceptance
```

This creates 12 new procedural tasks (10 development, one validation, one test), freezes them and executes 36 real A/B/C tasks. The partition labels exercise the executor and separation gates; they do **not** establish independent natural-image validation/test results. The final test task has a comparison budget of one; another task contains a deliberately invalid image. All PARTIAL results stay in the score denominators. Source seed, truth, task inputs, process invocations, Core evidence, score receipts and expected repeat rejection are preserved.

## Run a registered catalog

Use `eval-validate` and `eval-freeze` as described in the README. For execution the frozen protocol must use `metric_definition: "catalog-pairs-v1"`. Earlier freezes with descriptive metric strings remain configuration-gate artifacts and cannot silently become experiments. The implementation digest is frozen, so code changes require a new, explicitly identified freeze.

```sh
vli eval-freeze --catalog /absolute/suite/catalog.json --root /absolute/suite \
  --protocol /absolute/suite/protocol.json --out /absolute/evaluation/frozen.json
vli eval-run --catalog /absolute/suite/catalog.json --root /absolute/suite \
  --protocol /absolute/suite/protocol.json --frozen /absolute/evaluation/frozen.json \
  --partition development --out /absolute/evaluation/development-001
```

Use a new output directory, disjoint from the entire suite, freeze and registered documents. Tasks must have a host-confirmed goal. Local-only tasks run A/B/C with D blocked. For a live comparison, all four conditions use the same explicitly authorized aggregate-only TaskSpec and limits; only D calls the provider. Interaction experiments with unanswered goals use a separate protocol; this command does not infer answers or measure human time savings.

All pre-registered repetitions execute in fresh subprocesses, in fixed task/repetition/A/B/C/D order. OS caches are not flushed. Runs do not share fingerprints or learning state. Model declarations in a protocol do not authorize any call. D is `blocked` with no score when no matching provider configuration is supplied. Live D is scored from validated published claims with the same truth and denominators.

## Truth and metrics

Truth is evaluator-only JSON matching `contracts/evaluation-truth.schema.json`. It binds `task_id`, confirmed `goal`, and the complete dataset manifest digest. The catalog already freezes the truth file hash. `basis` records whether labels come from controlled generation or source annotations; that declaration is not an independent provenance audit.

The three axes are:

- `exact`: byte or normalized-pixel identity. Labels must be exhaustive because this set defines which pairs to exclude from approximate scoring.
- `related_excluding_exact`: same-source transformed pairs after excluding exact truth pairs. Predictions are validated perceptual/local candidate claims, not confirmed identity claims.
- `entity_goal_conflict`: cross-split pairs violating the confirmed new-entity goal. Predictions come only from validated metadata conflict claims. Other supported goals cannot have positive entity-overlap-conflict labels.

Each axis has `coverage`, `positive_pairs`, and `negative_pairs`. Each pair contains two registered relative image paths in different image splits; aliases are normalized using the actual input manifest. Duplicate, contradictory, unknown, within-split and exact-overlapping approximate labels are rejected.

- `exhaustive` is an explicit closed-world annotation: all eligible pairs outside `positive_pairs` are negatives, and `negative_pairs` must be empty.
- `partial` labels only the explicit positive/negative pairs. Unlisted predicted pairs remain unknown. Full precision, recall and F1 are null; the labeled subset and its denominators are separately visible. This mode is available for approximate and entity labels, not exact labels.

No predictions means precision N/A; no positive labels means recall N/A. Candidate burden counts the entire distinct accepted candidate set before exact-pair exclusion, alongside pending review pairs, known-invalid approximate candidates and unknown candidates. The scorer consumes validated published claims, never unverified raw exact evidence.

A failed worker has zero **usable published predictions**, not zero cost or zero risk. If the separate scorer can validate its truth, every positive remains an FN in the end-to-end denominator. If scoring itself fails, the condition aggregate is unavailable; scheduled known-positive counts remain visible. PARTIAL audits are scored against the whole truth, including unprocessed images. D has no predictions or score inferred from being blocked.

Pooled counts include repetitions and are descriptive. Per-repetition results and equal-task macro recall are also saved, with defined/undefined task counts. Independent source-component counts come from the catalog grouping gate. Pairs, repeated runs and task variants sharing sources are not independent samples; no confidence interval or significance claim is produced.

## Evidence and failure behavior

The audit worker receives only task path, registry path, new output, A/B/C/D condition and optional provider authorization. A different scoring subprocess receives truth and checks report/checkpoint/evidence identities, Core reports and deterministic claim support. No truth path or label is given to an audit tool or planner. This is an application boundary, not an OS filesystem sandbox against local administrators or modified code.

The runner checks the complete frozen catalog and runtime before/after every worker and scoring step. An input, truth, protocol, code, lock or environment change stops execution and suppresses quality aggregation. Already attempted work and its costs remain; unstarted tasks get `not_run`. Original logs, intermediate files and failures are retained.

Outputs include `evaluation_manifest.json` with the complete schedule, `frozen_config.json`, `source_split_manifest.json`, `per_run.jsonl`, `failures.jsonl`, `gate_checks.jsonl`, `comparison_checks.jsonl`, `metrics.json`, `costs.json`, `summary.md`, plus `runs/`, `processes/`, `scorers/` and `scores/`.

Each task retains whole-worker CPU/wall time and sampled process-tree RSS including Python and Core, with existing missing/partial-sample limitations. Scorer resources are separate. Runner CPU/wall accounting includes orchestration and waited children through pre-summary; whole-pipeline peak RSS is not measured. A missing measurement stays null. Resource differences are observations for this run, not hardware-independent performance claims.

## Test attempts and replay

The first test execution creates an exclusive claim next to the freeze (`frozen.json.executions/test.json`). A second unlabelled test run with that freeze is rejected. A deliberate replay must reference an existing attempt:

```sh
vli eval-run --catalog /absolute/suite/catalog.json --root /absolute/suite \
  --protocol /absolute/suite/protocol.json --frozen /absolute/evaluation/frozen.json \
  --partition test --out /absolute/evaluation/test-replay \
  --replay-of /absolute/evaluation/test-first
```

Replays are labelled and cannot be presented as new independent tests. The claim is a local guard; copying or editing a freeze is not cryptographically prevented. A process killed externally may leave a `running` schedule with partial artifacts: there is no automatic resumption or silent overwrite. Preserve that attempt and use a labelled replay to repeat it. Development/validation attempts also retain separate output directories.

Exit codes: 0 means the registered schedule completed (it may contain PARTIAL audits and blocked D); 2 means the schedule completed with worker/scorer failures; 1 means rejection or preflight failure. Inspect the per-run states rather than treating exit 0 as a fully complete scientific evaluation.


Interaction missingness uses a separate frozen C/D protocol and `eval-interaction`; it is not included in these detection metrics. See [INTERACTION_EVALUATION.md](INTERACTION_EVALUATION.md) for fixed answer permissions, independent scoring, failures and resource accounting.


## Natural-photo C/D pilot v1

`runs/natural-cd-v1` records a pre-registered pilot with 24 new Open Images/CVDF photographs from distinct declared authors, 12 tasks, development/validation/test task counts 2/2/8 and two repetitions of A/B/C/D. Official metadata and attribution links are saved. Original Open Images `validation` membership is unrelated to our benchmark partition. Three visual exclusions were recorded before any detector result. Source and author grouping plus the local Core history checks prevent known source reuse across benchmark partitions; this is not a proof of physical entity independence or unrecorded upstream training independence.

Exact labels use decoded RGB identity; approximate labels use controlled source lineage under reencoding, 90-degree rotation, mirroring and central cropping. These are natural original photographs with controlled relations, not independently annotated natural business leakage. One unrelated photograph per task provides a limited negative set. All tasks use the same neutral request, no contextual clue or entity metadata; this tests coverage decisions under incomplete transformation hints. It does not establish an advantage over the strong rules policy when useful clues are provided. Fixed `all` condition B is essential for distinguishing more scanning from adaptive decision benefit.

Only the evaluator sees truth. All conditions receive identical inputs and total resource limits. Four predeclared tasks have a tight comparison limit. PARTIAL states and missed relations remain in denominators. Freeze the implementation, protocol and sources before any execution; the held-out test runs once with no post-test tuning. Pairs and repeated runs are not independent sample units. No general superiority or significance claim follows from this small pilot.

For this owner-authorized session, `billing_policy: provider_balance_only` records requests, tokens and resources without monetary estimation. Provider failures stop the shared session with no automatic retry. Finite request/output bounds remain to prevent loops. Use `--provider-config configs/natural-cd-v1.private.json` with each `eval-run`; the key is read privately from `.env.local`, never copied into evidence.

## Paired optimization pilot v2

`scripts/natural_cd_v2_dataset.py` excludes every author, origin URI and original SHA-256 in the v1 acquisition roster, then uses a new sequence of eligible CC BY 2.0 photographs. It creates the same 2/2/8 task split and two repetitions. Visual eligibility is fixed before detector results. Each TaskSpec and its resource limits is identical for both policies.

`scripts/natural_cd_v2_run.py freeze --root runs/natural-cd-v2` preregisters separate aggregate-v1 control and coverage-v2 freezes, bound together by `paired-freeze.json` and `paired-protocol.json`. `run` executes control then optimized for development, validation and test, without changes in between. Each freeze has one test attempt. The full schedules contain 192 workers, including 48 real D tasks; repeated A/B/C controls and pair counts do not increase the eight independent test source components. The v1 test is neither rerun nor used as the new test.

This controlled comparison changes the prompt, observation projection, host admission and completeness semantics together. Report missing-coverage PARTIAL separately from failed/blocked actions, since honest scope reporting can increase PARTIAL counts while reducing wasted scans. Compare detection using full truth denominators and include fixed all B. No significance or general Agent superiority is inferred. Fixed run order and unflushed OS cache limit timing comparisons. The old prompt remains byte-identical and is explicitly selected, not reconstructed from results.


## 2026-10-29: strong baseline and capacity results

An explicitly frozen detection protocol may use `[A,B,C,C_plus,D]`; C_plus implements shared coverage-v2 admission without model requests. The new natural study found identical C_plus/D test detection counts, profiles and state in 16/16 pairs. Scale probes show pessimistic admission can reject scans completed by fixed all, while high-resolution images separately hit per-audit pixel limits. These findings are retained; frozen policies/test data were not retuned. See [current results](../reports/next-stage-v1/README.md) and [scope/findings](NEXT_STAGE_FINDINGS.md). Live interaction is separate and uses real initial planning plus deterministic answer revisions, not full multi-turn model planning.


## 2026-10-29: goal-aware and bounded repairs, final acceptance

Implemented explicit coverage-v3 / coverage-rules-v3 goal prerequisites and bounded scan attempts under unchanged Core/task limits. First targeted testing found an incorrect assumption that 1000 comparisons would suffice; real Core correctly exhausted it. A 10000-comparison case (still below worst-case work) and the exhausted case both remain tested. First full regression passed 244.

First frozen same-new-input v2/v3 acceptance: 166 workers / 75 calls. Entity-field clarification fixed in two repeats and 30/96/300/600 small-image base+all scans completed. One model finalize used audit IDs as evidence IDs; host rejected it and kept PARTIAL. Added visible-evidence reference validation within the existing two output-validation attempts and original limits; API/dispatch failures never retry. Reference regression: 39 targeted / 246 full passed.

Second frozen new-seed acceptance: 86 workers / 29 calls. No repeated reference misuse; two prohibited requests after incomplete base (pixel/pair caps) were rejected before execution. Corrected a generated-report prose mistake which misattributed these two errors to references; original raw reports, metrics and ZIP unchanged. Added explicit blocked mode, available scan list and required stop/reason. Targeted regression 40 passed; final full regression 247 passed, zero skips.

Final fresh-seed, pre-frozen targeted schedule: 38 workers / 12 real model returns, all scores retained, zero output/dispatch failures. Both goal/field scenarios resolve in 4/4 C and 4/4 D runs. The feasible 300-image base+all scan completes twice; high-resolution and low-pair cases stop with base-only partial scope twice. All actual budgets, input/freeze/provider/report/claim/revision chains checked. No old natural hold-out reuse or mid-freeze policy edits. Total current work 290 runs / 116 calls; cumulative project 294.

Evidence in reports/goal-bounded-v1, goal-bounded-v2 and goal-bounded-final. Actual DeepSeek + openJiuwen; fixed scripted answers and deterministic host revisions, zero humans. Synthetic engineering acceptance only; no model superiority or business/human claim. Monetary estimation disabled; local/unpushed, current remote CI not_run, original Core and user proposal unmodified. Remaining work is model replanning after answers, independent business/human evaluation, and owner-controlled license/formal delivery.
