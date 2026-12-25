# ADR-016: Frozen natural-photo live C/D pilot

Status: accepted for the owner-authorized local pilot, 2026-10-28.

The project previously had synthetic deterministic comparisons and two live DeepSeek functional trajectories. Neither established a natural-photo comparative result. The owner requested independent natural data and C/D evaluation, explicitly removing monetary calculations and asking to stop on provider balance failure.

The catalog runner now accepts an explicit provider configuration bound by the frozen protocol. Task/registry identities, model, endpoint, prompt, implementation, Core/runtime, policy and source/truth hashes remain frozen. D runs the actual DeepSeek provider through openJiuwen in an isolated worker. A/B/C retain deterministic behavior with the same TaskSpec and total resource limits. A separate evaluator scores validated claims; no truth path is passed to the worker or model. The boundary is application-level rather than an OS read sandbox.

Provider-balance-only sessions use request/token accounting without price arithmetic. Both TaskSpec and consent must select this policy. Request/output limits prevent unbounded loops; any provider exception halts the shared session and has no automatic retry. Historical capped receipts remain immutable.

The v1 data selection uses the first eligible entries from an official Open Images metadata prefix, distinct declared authors, recorded CC BY 2.0 metadata, and CVDF-distributed originals. Visual exclusions precede detector evaluation. Known Core historical hashes/URIs and declared ancestry/group overlap are rejected. This guards recorded source overlap, not physical identity or unknown model training contamination.

Twelve tasks use 24 natural originals and controlled copy/reencoding/rotation/mirror/crop relations. Development/validation/test task counts are 2/2/8. Each condition repeats twice. Four tasks have a predeclared tight comparison allowance. All requests are neutral without transform clues, and no entity metadata is supplied. This deliberately evaluates behavior without lexical hints; it is not a broad comparison of every capability of rules-v2. Fixed base A and fixed all B remain in the comparison to expose gains caused by scan coverage alone.

No prompt, policy or code changes follow the freeze. There is one final test attempt, and all PARTIAL/failed outcomes stay in the denominator. Report independent source components rather than presenting repeated pair counts as independent samples. Findings are descriptive pilot evidence, not general Agent superiority, natural business-leak discovery, or human time savings.
