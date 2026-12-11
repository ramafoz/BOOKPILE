# Historical defensive programme evidence

Archived from the master work plan on 2026-12-11. These historical observations
are not current status or an operational runbook; the [master work plan](../BOOKPILE_MASTER_WORK_PLAN.md)
remains the only authority for current delivery. Addresses and opaque backup or
object identifiers are redacted; the original history remains in Git.

## d3-l evidence

Evidence: retention policy and runbook, staging rotation, redaction tests,
and staging rehearsals for both the host command and the
[mediated console path](../BOOKPILE_MASTER_WORK_PLAN.md#staging-security-incident-rehearsal).

Host-foundation evidence: `test_raw_evidence_access.py` proves audit-before-read,
audit-before-disclosure, exact single-event reveal, IP-free normalized listing,
bounded windows/results, strict active/compressed-roll validation, fixed source
and absence of arbitrary search/export controls. Staging revision
`55953a7e4eb12ddee0a8569960a7bae5f92dec44` installed the reviewed command and
root-only HMAC key on 2026-11-24. A one-event retained window returned an
IP-free normalized list, then revealed exactly that event without copying the
address into the acceptance transcript. The immutable chain advanced from
sequence 3 to 7 and verified all seven rows; an aggregate privacy query found
zero forbidden field names.

Retention-table evidence: commit `62a68f9` adds the binding field, purpose,
duration, deletion, role and legal-policy matrix. Staging revision
`a40add206581940bf3b386d4e2ae7a41a040873a` installed the host policy with
`MaxRetentionSec=14day`, `SystemMaxUse=512M`, `SystemKeepFree=1G`,
`SystemMaxFileSize=64M` and `MaxFileSec=1day`; controlled restart, rotation and
vacuum reduced journal use from 575.7 MiB to 188.0 MiB. All four long-lived
containers then reported the `journald` driver. The isolated deployed-image
Caddy rehearsal returned time rotation, legacy-roll migration, retained-new
fixture and expired-old-fixture results as true. The isolated PostgreSQL
rehearsal retained the error class while proving the synthetic private value
and SQL statement absent. Automated request-log fixtures cover cookies,
authorization and CSRF headers, reset/invitation tokens, bodies, email content,
object keys and catalogue values. The first staging query exposed that the
minimized Python logger had no production output handler; acceptance remained
open until corrective revision
`af10471343da73687cf7e4fd9b1139cd634f93d8` emitted real `http_request` rows
through journald with route templates, keyed 16-hex client pseudonyms and no
raw address, query, header, body or private catalogue content. The final deep
check reconciled 440 expected and stored private objects with zero missing,
mismatched or orphaned objects.

## d4-g evidence

Evidence: command output, event/bucket status, response headers, revision and
deep-check result. The enforce rehearsal returned 600 normal `404` responses
and 50 generic `429` responses in ten seconds; an additional blocked request
carried `Retry-After: 51`, `Cache-Control: no-store` and a request ID. The
shared bucket reached 651, its key was a 64-character HMAC, and exactly one
revision-labelled event with a null `ip_address` was written. Three live and
ready checks, the frontend and a built JavaScript asset left the bucket at 80;
normal login, catalogue, cover and map use passed. Both Uvicorn workers were
running, and the PostgreSQL integration gate starts two independent operating-
system processes, gives each its own configured API middleware stack and
database pool, releases both requests simultaneously against the same
`general_api_ip` key, and requires one `404` plus one generic `429`. The deep
check accounted for all 435 private objects with zero discrepancies.

## d4-m evidence

Evidence: migration if required, tests, staging observe/enforce rehearsal and
normal multi-owner functional test. The implementation uses the existing
PostgreSQL/HMAC bucket schema and therefore needs no migration. User and
library policies have separate mode switches and default to `off`. A matched
route dependency authenticates first and uses an explicit reviewed registry so
only state-changing routes count by user. A path-addressed library counts only
after the route's required member or Owner role is confirmed; public requests,
safe methods, read-only POST routes, absent libraries and unauthorized users do
not consume a library bucket. The PostgreSQL gate starts independent processes
with separate dependency stacks and pools for both user and co-Owner/library
races. Staging revision `f306f30363358363d17d561268b548c2b908a8ff` passed the
bounded observe rehearsal with exactly one correlated
`rate_limit_observed` event at 241 user attempts and 601 library attempts, then
passed the enforce rehearsal with exactly one correlated
`rate_limit_blocked` event at each threshold. A normal functional test with two
co-Owners behind the same client IP produced independent real user buckets
with counts 3 and 5 and one shared library bucket with count 4; every stored
mutation key was a 64-character HMAC rather than a raw identifier. Both
mutation policies are now in `enforce` on staging. Normal use remained correct
and the final deep operational check accounted for all 435 private objects
with zero discrepancies. This accepts the user and library portions of the
final gate. The correlated shared-IP rehearsal then recorded the same
`general_api_ip` HMAC bucket tag and the same
`2026-10-19 22:04:00.527734+00` window after each account acted: its count rose
from 6 to 13 by `22:04:21.839147+00`. This proves that the independent user
decisions and shared library decision coexist with one combined IP decision
for the two accounts. D4-M is accepted.

## d4-s evidence

Evidence: focused tests, staging status/events, one accepted normal workflow for
each operation and one bounded blocking rehearsal. Revision
`11ceb788b548fd76062df1638014e0171224376e` uses the shared PostgreSQL/HMAC
bucket infrastructure and independent `off/observe/enforce` switches; no
migration was required. Focused tests prove authorization precedes charging,
blocked provider calls and rearrangements cannot mutate state, blocked cover
uploads leave neither metadata nor private objects, and decision failures
return only generic `429` or fail-closed `503` responses. Observe rehearsal
`[identifier redacted]` emitted exactly one correlated
`rate_limit_observed` event for each new scope at 301 IP lookups, 361 library
lookups, 121 library cover uploads, 121 user rearrangements and 241 library
rearrangements. Normal staging use recorded one user, IP and library ISBN
lookup; four user and four library cover-upload attempts; and two user plus
three library rearrangement attempts. The rearrangement counts were below 25%
of both thresholds and no normal operation returned `429` or `503`. All three
policies were then changed to `enforce`. Blocking rehearsal
`[identifier redacted]` produced exactly one correlated
`rate_limit_blocked` decision for every new scope. The final deep check
accounted for all 440 private objects with zero missing, mismatched or orphaned
objects. D4-S is accepted.

## d4-o evidence

Evidence: tests for race/failure/grace-period cases and the staging injection,
cleanup and deep-check transcript. The implementation defaults to `off`, uses
a 24-hour grace and a 25-object batch limit, fails closed on unknown object age
or unavailable coordination, revalidates every candidate immediately before
exact-key deletion under PostgreSQL write-excluding decision locks, and records
only keyed object HMACs. Staging dry-run first reconciled 440 expected and 440
stored objects. Rehearsal object HMAC `[redacted]` was detected but
rejected during its one-hour acceptance grace, later became the sole candidate,
and was the sole deletion under a one-object cap. Deep reconciliation returned
440 expected, 440 stored, zero missing, mismatched or orphaned, and healthy.
Persistent `enforce` then completed through the hourly systemd service with
zero candidates or removals; the timer remained scheduled for minute 11. The
distinct `BOOKPILE staging - mantenimiento horario` UTC cron check uses a
30-minute grace. At 2026-10-24 10:45:51 UTC the complete systemd path recorded
both maintenance and protected `ExecStartPost` ping as `0/SUCCESS`; Healthchecks
turned green and the operator mailbox received its notification test. Daily
deep reconciliation remains the independent non-zero backlog alert. D4-O is
accepted and active in staging.

## d5 evidence

Evidence: metric catalogue, alert configuration and alert/recovery receipts.

Staging metric-source acceptance on 2026-10-28 deployed revision
`3aa18f68be231be8530a1a81bad8c9c1202338ad` after verified backup
`[identifier redacted]`. The root-owned 15-minute systemd
collector passed unit verification and two manual runs with `0/SUCCESS`; its
timer remained scheduled. The first run emitted all seven required metric
families with aggregate-only empty totals. One controlled `/.env` probe then
returned `404` and the next run emitted exactly one `scanner_probes` event with
fixed scope `scanner_probe` and the deployed revision. An independent parser
confirmed the exact seven-name set, 15-minute window, validation threshold of
five and absence of client keys, raw addresses, authorization/cookie/query
fields and user, library or object identifiers. Deep reconciliation remained
healthy at 438 expected and 438 stored objects with zero missing, mismatched or
orphaned objects. A zero `temporary_bans` total records that D6 has not enabled
that policy; it does not claim an active ban.

Staging alert acceptance on 2026-10-29 deployed revision
`b7d46d577c387e237151d1a06792369be2e56e2d`. The scheduled collector and
evaluator completed with `0/SUCCESS`, emitted all seven aggregate families and
reported healthy success signals to both dedicated Healthchecks channels. A
disposable warning was delivered exactly once; repeating the same warning
produced no second email. A disposable critical alert was likewise delivered
exactly once and produced no duplicate when repeated. Warning and critical
recovery notifications were received, and both checks were green after the
fixture returned to healthy. Inspection found none of the prohibited private
fields, deep reconciliation remained healthy and normal authenticated catalogue
use passed. The synthetic fixture changed no application or security data. The
remaining D5 work is the bounded readiness diagnostic above and the future
`SYSTEM_ADMIN` aggregate view.

On 2026-11-04 the warning channel detected one `/health/ready` `503` in a
15-minute window and recovered on the next evaluation. The request lasted
23.126 seconds while readiness requests from the same pseudonymous monitor
succeeded immediately before, during and after it; PostgreSQL, Docker and the
host journal recorded no corresponding warning. The 140-byte response proves
that exactly one of `database` or `private_objects` was unavailable, but the
accepted log schema could not distinguish which. This real incident creates
the bounded diagnostic task above; S3 delay/retry is a plausible inference,
not a recorded cause.

Staging readiness-diagnostic acceptance on 2026-11-05 deployed revision
`6b6a85a4637de7e10aec1706b70bdc1f37eb33b3` after verified backup
`[identifier redacted]`. The updated application emitted
request-log schema v2 and an ephemeral container using the deployed image
exercised database-only, private-object-only and combined synthetic readiness
failures independently. The installed host collector produced exactly
`readiness_database`, `readiness_private_objects` and
`readiness_database_private_objects`, each once and attributed to the deployed
revision. An independent assertion found no client key, request ID, failure
label, exception text, endpoint or credential in collector output. The
rehearsal disconnected no real dependency, sent no synthetic alert, changed no
application data and removed all temporary files. Public live/readiness, deep
reconciliation at 433 expected and 433 stored objects, and normal authenticated
catalogue use all passed afterward. The remaining D5 task is the future
`SYSTEM_ADMIN` aggregate view.

On 2026-11-25 the diagnostic contract separated an external availability
incident cleanly: every recorded application `503` was `/health/ready` with
scope `readiness_private_objects`; no database-readiness scope appeared.
Fifteen-minute windows ranged from 3 to 82 such responses and later returned to
zero. Sentry also recorded a public readiness timeout with no HTTP status,
TCP connection or TLS handshake during provider-reported DNS maintenance.
Those observations are compatible with one external name-resolution incident
affecting both public access and the object-store dependency, but do not prove a
single cause. Service recovered without application changes and subsequent
readiness and normal use passed.

