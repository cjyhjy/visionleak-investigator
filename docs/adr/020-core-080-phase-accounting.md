# ADR 020 — Core 0.8.0 phased accounting

Date: 2026-11-08. Status: accepted; local acceptance recorded under reports/core-080-integration.

Use the fixed public v0.8.0 release at a66c773622b86d54b333e534900ef501a600a1c1,
not the upstream working tree. Keep the 0.6.0 installation and locks as provenance.

0.8.0 gives deterministic, perceptual and optional local stages independent limits.
Investigator retains a cumulative comparison budget: divide a reservation among
enabled stages and pass explicit `maxExactComparisons` and `maxComparisons`.
Never allow three stages to spend a reservation three times. Index reservations
cover the sum of enabled approximate stage caps times the declared multiplier.
Persist each phase's coverage even when the overall result is incomplete.

ORB is opt-in, with independent descriptor, directional pair, image and pixel caps.
The host chooses the Python interpreter; model actions cannot choose executables,
environment variables, cache paths or commands. Evidence remains `orb-candidate`.
ORB decoding also consumes the cumulative source-pixel budget. Unknown costs are
charged conservatively. Faults preserve a valid deterministic report when present.

The release actually includes fingerprint AND ORB feature/match caches. Bind cache
use to the installed Core/configuration and use reported logical work for charging;
never assume a warm cache makes comparisons, pixels or verification free.

Historical reports retain their original engine identity and lock. Reading validated
historical artifacts is permitted; replanning/revision under a changed lock is
rejected, requiring a new audit. No historical evidence is silently migrated.
