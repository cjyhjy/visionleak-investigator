# ADR 021 — Explicit continuation and loopback workbench

Date: 2026-11-08. Status: accepted; real-Core/scripted and Chrome acceptance recorded separately.

Keep `resume --answers` as deterministic interpretation. An explicit
`--continue-investigation` starts a new immutable revision using the same executor,
tool gates, cumulative ledger, model ledger, input identity and verified Core evidence.
It reuses completed profiles rather than scanning base again. Goal and entity answers
are confirmed only by the validated user payload. Repeated requests are idempotent;
new rounds require a distinct request ID. Tool/request/token/action ceilings do not reset.
An outstanding identical clarification reuses its original request charge.

The default continuation uses local C_plus rules. Remote continuation additionally
requires `continuation_allowed: true`, a validated origin chain from the authorized task/registry (only goal/field answer revisions),
and the original provider session binding. This is an authorization contract,
not consent inferred from API-key availability. Scripted callbacks remain test-only.

The minimal local workbench uses Python's standard HTTP server bound to 127.0.0.1.
The operator supplies an existing runs directory; browser requests can choose only
registered direct child runs, never arbitrary filesystem paths. Reads use the same
integrity validator. Writes require exact loopback Origin/Host, a process-local
CSRF token, bounded JSON and a current report digest. Repeated request IDs return
their original revision. The UI uses textContent and a fixed asset whitelist.
Only local rules continuation is exposed in this first workbench; remote calls
remain an explicit CLI operation under the provider authorization contract.

Ordinary browsing does no work. Answer/review submissions create revisions; the
continuation button displays the scope and remaining budget before an explicit click.
No images are moved, removed or uploaded, and the static reports remain available.
