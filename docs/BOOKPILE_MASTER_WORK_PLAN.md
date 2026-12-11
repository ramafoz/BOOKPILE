# BOOKPILE master work plan

Status date: 2026-12-08

This is the single authoritative source for BOOKPILE delivery status, remaining
work and release gates. A task is complete only when its checkbox is marked and
the evidence named by that task exists. Historical plans under `docs/old/` are
context only. ADRs define accepted architecture; runbooks define procedures;
neither creates an additional work queue.

## 1. Status rules

- `[x]` means the implementation, automated checks and required acceptance
  evidence all exist.
- `[ ]` means at least one required result is absent. Partial work does not
  change the checkbox.
- `**DECIDED:**` records a binding product or architecture choice. It is not a
  completion marker; every implementation and acceptance obligation created by
  that decision remains unchecked in sections 4 through 12 until evidenced.
- Every completion change must name a commit or deployed revision and the
  retained evidence. A statement such as "works" without evidence is not a
  closure.
- A newly discovered release-blocking task must be added here before work on it
  starts. It must not be tracked only in a PR, ADR, chat or external checklist.
- Production may open only when every task in sections 4 through 12 is complete
  and the final go/no-go is recorded. Labels inside those sections are
  explanatory only and cannot weaken this rule. Section 13 is explicitly
  post-beta and is the only non-blocking task section.

## 2. Fixed product and operational decisions

- **DECIDED:** The invitation-only beta has ten launch languages: English,
  Galician, Spanish, Portuguese, Catalan/Valencian, Italian, Basque, French,
  Aranese Occitan and Simplified Chinese.
- **DECIDED:** The beta storage entitlement is exactly `100_000_000` bytes per
  account (decimal 100 MB). Entitlements remain rows in
  `account_storage_entitlements`, so a future operator may assign different
  limits or plan codes without changing catalogue ownership semantics.
- **DECIDED:** Staging and production contain independent databases, object
  buckets, backup repositories, SMTP credentials, monitoring projects, secrets
  and cookies. No database, account, library, book or object is copied from
  staging as part of deployment.
- **DECIDED:** A portable Server ZIP may be exported by an authorized Owner in
  staging and imported by an authorized Owner in production through the normal
  guarded import flow. This is user-directed data portability, not environment
  cloning.
- **DECIDED:** Production receives the same immutable application image digests
  already accepted in staging. Environment configuration and secrets differ;
  code and image contents do not.
- **DECIDED:** A web `SYSTEM_ADMIN` console is a production blocker. It is a
  separate authorization domain and never grants library membership or implicit
  access to private catalogues, maps, covers, readings, loans, exports or email
  bodies.
- **DECIDED:** Raw host, Docker, Caddy and application logs remain host-side. The
  admin console exposes normalized, minimized security and operational events
  and may reveal one retained client-IP field only through the mediated,
  incident-bound control in section 6. It does not expose raw logs, a shell, an
  arbitrary log reader, a filesystem browser or a secret viewer.
- **DECIDED:** The general API IP limit does not require representative public
  traffic in staging. Its rollout gate is deterministic: automated concurrency
  tests, a bounded observe-mode rehearsal, enforce-mode rehearsal, normal
  functional use and a deep operational check.

## 3. Accepted baseline

- [x] BOOKPILE Local v1 is independently tagged, distributable and recoverable.
- [x] Server phases 1-8 are implemented, including identity, tenancy,
  Owner/Viewer roles, private covers, map, readings, loans, quota, deletion,
  Local ZIP import and portable Server export.
- [x] The ten launch languages are implemented and manually accepted. The
  owner has accepted language switching, translated interface behaviour and
  staging use; internationalization implementation is closed.
- [x] Staging is HTTPS-deployed with PostgreSQL, private object storage,
  transactional email, monitoring, scheduled maintenance and deep integrity
  checks.
- [x] Phase 9D is closed: encrypted backups, restore, 29-day retention and
  exact-version permanent expiry are proven.
- [x] Staging deployment performs preflight, optional/normal backup, immutable
  revision tagging, explicit migration, service recreation, public health
  checks, deep checks and assisted application rollback information.
- [x] Defensive D1 inventory, D2 trusted client identity and the implemented D3
  privacy-minimized request logging/scanner responses are accepted.
- [x] Costly-operation limits and renewable fenced leases are enforced for
  import preflight, import consolidation and portable export by user and
  library. Observe/enforce rehearsals and normal use passed at revision
  `6495d21b492dbdcaa55bf6aca0e00cf45483887e`.
- [x] The general `/api/*` IP ceiling is enforced in staging at revision
  `b3700d2882fcde5c08a0ea69e585529880eaec06`. Observe and enforce rehearsals,
  privacy checks, excluded traffic, concurrent-worker decisions, normal use and
  the deep operational check passed on 2026-10-18.

## 4. Defensive security programme

Every item in this section is a **production blocker** unless explicitly marked
otherwise.

### D3-L — Log retention and safe investigation

- [x] Define one retention table covering Caddy edge events, application
  request events, security events, journald, Sentry and immutable admin audit.
  The table records fields retained, purpose, exact duration, deletion method,
  access role and legal-policy reference.
- [x] Configure strict time-based expiry for the active Caddy log. Prove with a
  disposable dated fixture that records older than the configured duration are
  absent after rotation while newer records remain readable.
- [x] Bound journald by both time and disk use; capture `journalctl --disk-usage`
  and effective configuration before and after a controlled service restart.
- [x] Verify that no retained event contains cookies, authorization headers,
  CSRF values, reset/invitation tokens, request bodies, email content, object
  keys or catalogue data.
- [x] Implement and test the host-only raw-evidence access boundary.
  `bookpile-raw-evidence-access.py` is fixed to the minimized D6 source, root
  execution, a maximum 15-minute window and at most 20 normalized results. It
  has no source-path, IP-search or output-file argument. Listing omits client
  addresses; revealing requires the keyed opaque ID of exactly one retained
  event. An immutable `attempted` record must succeed before the source is even
  opened and an immutable `succeeded` record must succeed before output; audit
  failure therefore discloses nothing. Installation remains conditional on the
  A3 insert-only audit recorder; staging now satisfies that prerequisite.
- [x] Rehearse the host procedure against retained staging evidence through the
  installed A3 recorder. The bounded list omitted client addresses and the
  reveal selected exactly one retained event by its keyed opaque identifier;
  attempted and succeeded rows were committed before disclosure.
- [x] Test the A4 console's mediated reveal of one retained client-IP field from
  one normalized security event. It must require operator, reason, incident,
  timestamp and result in the immutable audit, and permit no raw-log access,
  bulk IP listing, arbitrary search or export.

Evidence: retention policy and runbook, staging rotation, redaction tests,
and staging rehearsals for both the host command and the
[mediated console path](#staging-security-incident-rehearsal).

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

### D4-G — General API IP ceiling

- [x] Change `BOOKPILE_SERVER_GENERAL_API_LIMIT_MODE` from `observe` to
  `enforce` in staging and recreate only the API.
- [x] In a fresh fixed window, run a bounded 650-request rehearsal and prove
  that requests through the threshold retain their normal response, excess
  requests return generic `429` with `Retry-After`, exactly one
  `rate_limit_blocked` event is emitted and no raw IP is stored in the bucket or
  event.
- [x] Complete normal login, catalogue, cover and map use after the rehearsal;
  prove `/health/live`, `/health/ready`, frontend and static assets are not
  counted; run the deep operational check.
- [x] Exercise two API workers concurrently and prove that their combined
  decisions cannot exceed the configured shared threshold.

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

### D4-M — Authenticated and library mutation ceilings

- [x] Implement a PostgreSQL-backed `240/15 minutes` ceiling per authenticated
  user for state-changing API operations, independently configurable as
  `off/observe/enforce`.
- [x] Implement a PostgreSQL-backed `600/15 minutes` ceiling per authorized
  library for state-changing operations. An unauthorized or nonexistent
  library identifier must not consume a library bucket.
- [x] Prove atomic decisions across two workers, fixed-window reset,
  `Retry-After`, generic `429`, fail-closed generic `503`, HMAC key privacy and
  independent rollback switches.
- [x] Prove in one correlated rehearsal that two users behind one IP receive
  independent user decisions, two co-Owners in one library receive one shared
  library decision, and both users' requests consume the same IP bucket.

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

### D4-S — Specific operation ceilings

- [x] Add the authorized-library bibliographic lookup ceiling of `360/hour`
  alongside the existing client-IP and user controls.
- [x] Add the authorized-library cover-upload ceiling of `120/hour` alongside
  the existing `30/hour/user` control.
- [x] Add rearrangement preview/apply observation at `120/minute/user` and
  `240/minute/library`; enforce only after automated normal interaction remains
  below 25% of both thresholds.
- [x] Prove that rejected lookups, uploads and rearrangements leave no database
  or object residue and return only generic policy responses.

Evidence: focused tests, staging status/events, one accepted normal workflow for
each operation and one bounded blocking rehearsal. Revision
`11ceb788b548fd76062df1638014e0171224376e` uses the shared PostgreSQL/HMAC
bucket infrastructure and independent `off/observe/enforce` switches; no
migration was required. Focused tests prove authorization precedes charging,
blocked provider calls and rearrangements cannot mutate state, blocked cover
uploads leave neither metadata nor private objects, and decision failures
return only generic `429` or fail-closed `503` responses. Observe rehearsal
`1186b064-5f1b-4bf7-aeae-d966bfbef3c6` emitted exactly one correlated
`rate_limit_observed` event for each new scope at 301 IP lookups, 361 library
lookups, 121 library cover uploads, 121 user rearrangements and 241 library
rearrangements. Normal staging use recorded one user, IP and library ISBN
lookup; four user and four library cover-upload attempts; and two user plus
three library rearrangement attempts. The rearrangement counts were below 25%
of both thresholds and no normal operation returned `429` or `503`. All three
policies were then changed to `enforce`. Blocking rehearsal
`85f1877d-e092-4413-b4ab-ff99660d4ecc` produced exactly one correlated
`rate_limit_blocked` decision for every new scope. The final deep check
accounted for all 440 private objects with zero missing, mismatched or orphaned
objects. D4-S is accepted.

### D4-O — Abandoned private-object recovery

- [x] Implement a dry-run command that lists only private objects absent from
  committed metadata, older than a configured grace period and not protected
  by an active import/export lease or in-flight job.
- [x] Make deletion opt-in, bounded per run, exact-key based and auditable. A
  database or lease decision failure must stop deletion.
- [x] Run dry-run against staging, inject one disposable orphan, prove detection
  without touching any expected object, delete only the disposable orphan and
  pass deep reconciliation.
- [x] Keep the accepted 24-hour/25-object cleanup in persistent `enforce` mode
  under the hourly systemd timer and record a successful scheduled-path run.
- [x] Install the distinct external hourly-maintenance dead-man switch, prove a
  success ping and operator notification test, and retain daily deep
  reconciliation as the non-zero orphan-backlog alert.
- [x] Document and prove the independent disable switch: setting only
  `BOOKPILE_SERVER_PRIVATE_OBJECT_ORPHAN_CLEANUP_MODE=off` stops orphan recovery
  without disabling unrelated maintenance.

Evidence: tests for race/failure/grace-period cases and the staging injection,
cleanup and deep-check transcript. The implementation defaults to `off`, uses
a 24-hour grace and a 25-object batch limit, fails closed on unknown object age
or unavailable coordination, revalidates every candidate immediately before
exact-key deletion under PostgreSQL write-excluding decision locks, and records
only keyed object HMACs. Staging dry-run first reconciled 440 expected and 440
stored objects. Rehearsal object HMAC `e3b45afb8d66...f6a2ce77` was detected but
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

### D5 — Aggregate detection and alerting

- [x] Produce aggregate metrics for `429`, `503`, lease conflicts, scanner
  probes, temporary bans, repeated validation failures and `5xx`, labelled by
  policy/scope/revision but never by raw identity or request content.
- [x] Define exact warning and critical thresholds, alert destination, grouping
  window, recovery notification and owner for every metric.
- [x] Trigger one disposable warning and one disposable critical alert in
  staging; prove delivery, deduplication and recovery without exposing private
  data.
- [x] Label every `/health/ready` `503` with exactly one bounded dependency
  scope: `readiness_database`, `readiness_private_objects` or
  `readiness_database_private_objects`. Version the new request-log contract;
  reject missing labels from that version plus unexpected or out-of-context
  labels, while accepting unversioned evidence from the previous image only as
  `readiness_legacy_unknown`. Never retain exception text, endpoint or
  credentials. Deploy and prove each synthetic failure independently before
  acceptance.
- [x] Expose the same sanitized aggregates in the `SYSTEM_ADMIN` console.
  The Server operational-health view reads the existing collector's seven
  15-minute totals and the fixed readiness `503` breakdown. Automated
  [report tests](../server/tests/test_console_health.py) verify that fields
  outside the console contract are dropped and expired totals are withheld.
  The [staging operational-health rehearsal](#staging-operational-health-rehearsal)
  confirmed publication by the scheduled collector and display of all seven
  totals and the fixed readiness breakdown. The latest published report
  matched all seven totals for the same window in the installed collector's
  output. A retained window with one scanner probe also matched all seven
  totals when projected by the installed publisher into a temporary report.
  After installing the wrapper, a disposable fixture confirmed delivery,
  deduplication and recovery on both staging alert channels.

Evidence: metric catalogue, alert configuration and alert/recovery receipts.

Staging metric-source acceptance on 2026-10-28 deployed revision
`3aa18f68be231be8530a1a81bad8c9c1202338ad` after verified backup
`df837c4d-3eeb-43c7-9872-5e3b659ef4af`. The root-owned 15-minute systemd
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
`a153e9d6-db32-497f-9706-586bdf839395`. The updated application emitted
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

### D6 — Edge defence before Python

- [x] Make Caddy emit mutually exclusive fixed labels `health_class=live`,
  `health_class=ready` and `health_class=other`, deleting original URI and query
  data; prove one fixture cannot match two classes.
- [x] Rehearse the public health policies independently in dry-run: more than
  `120 /health/live` requests from one validated client IP in 60 seconds and
  more than `30 /health/ready` requests in 60 seconds must produce separate,
  correctly attributed decisions. Neither rehearsal may count the other health
  class, and the internal Docker liveness probe must bypass the public policy.
- [x] For each public health policy, record an explicit `ENABLE` or `REJECT`
  decision after validating normal external-monitor frequency and failure
  behaviour. An `ENABLE` decision must prove its configured temporary ban,
  expiration, restart persistence and monitor recovery. A `REJECT` decision
  must name the compensating control, retained alert and explicit owner
  approval; silence or an unbounded public endpoint is not a decision.
- [x] Expose only Caddy's minimized security-event log through a dedicated host
  directory readable by the host defence service and inaccessible to the web
  application.
- [x] Install the persistent observation-only Fail2ban foundation with separate
  `live` and `ready` jails, a persistent database, aggregate privacy-safe
  lifecycle events and independently verified disable/re-enable procedures.
  Prove that normal and emergency disable paths leave no active observation
  jail and never create or alter a BOOKPILE firewall policy.
- [x] Install a persistent Fail2ban/nftables BOOKPILE policy with a persistent
  database and an independent enable/disable procedure.
- [x] Run scanner detection in dry-run for at least 24 hours. A controlled 60
  scanner probes/minute fixture must be detected with the validated client IP
  and must not block traffic.
- [x] Enable only the 10-minute high-confidence scanner ban; prove ban,
  expiration, service restart persistence and emergency unban from the IONOS
  console.
- [x] Observe the `1,200 requests/minute/IP` edge-volume signal for seven days
  before deciding whether to enable its 10-minute ban. The staging decision is
  `ENABLE`, subject to the separately reviewed, reversible activation gate
  and real-ban rehearsal documented below.
- [x] Keep authentication and ambiguous API `401/404/422` signals alert-only.
  The completed Owner/Viewer audit and malformed-input baseline do not justify
  an IP ban: authentication failures and validation errors can be legitimate,
  several users can share one address, and a route-safe `404` is deliberately
  ambiguous. D5 may aggregate and alert on these outcomes, but D6 must not feed
  them to Fail2ban or nftables.
- [x] Reject public IPv6 for the beta. Staging has no global IPv6 address and
  the public origin has no `AAAA` record. Equivalent, independently rehearsed
  IPv6 sets and rules remain a hard prerequisite for any future enablement;
  assigning global IPv6 before that work must fail the D6 host checks.

Evidence: configuration, distinct health fixtures and decisions, dry-run counts,
ban/unban/restart transcript and health-monitor continuity.

The alert-only and IPv6 decisions above close D6 without claiming unsupported
IPv6 enforcement. **D6 is complete for the IPv4-only beta architecture.**

**D6 lote 1 staging evidence — 2026-11-02.** Revision
`31b8d665c61b0c06d4a4e5eed1487da4e1548b3a` emitted five schema-validated
events from public staging traffic: two `live`, two `ready` and one `other`.
The three controlled requests carried unique query markers; none survived in
the dedicated log, and all five events carried the deployed revision. The
deployed-image rehearsal returned `caddy_config_valid`,
`classes_mutually_exclusive`, `internal_probe_bypasses_caddy`,
`private_request_fields_absent` and `unexpected_labels_rejected` as true.
The host file was owned by UID/GID `10001:10001` with mode `0600`; only the web
container mounted `/var/log/bookpile`, while the API mounted no defensive-log
path and its Docker healthcheck continued to call
`http://127.0.0.1:8100/health/ready` directly. All Healthchecks remained green,
deep reconciliation reported 438 expected and 438 stored private objects with
no mismatch, missing or orphaned object, and normal authenticated web use
passed. No Fail2ban jail, nftables rule or automatic prohibition was installed
or enabled by this acceptance.

**D6 lote 2 dry-run staging evidence — 2026-11-03.** Revision
`c99668550dd17fdf0ca7ac880b32418c4388c381` passed the deployed-image fixture
with independent classes, exact-threshold allowance, internal-probe bypass and
absence of raw client addresses. Public staging then exercised two isolated
60-second windows from one client. Window one recorded 121 `live` and 30
`ready` attempts: only `live` produced `would_temporarily_ban`. Window two
recorded 120 `live` and 31 `ready` attempts: only `ready` produced
`would_temporarily_ban`. Both decisions were attributed to the deployed
revision, all requests retained their normal response, and Healthchecks stayed
green. Deep reconciliation remained healthy with 433 expected and 433 stored
private objects and zero missing, mismatched or orphaned objects; normal login,
catalogue and mutation use passed afterward. The evidence supports `ENABLE` as
the candidate decision for both 10-minute public-health policies. The formal
decision checkbox remains open until the separately reviewed host policy proves
real ban, expiration, restart persistence, emergency disable and monitor
recovery. No firewall rule or automatic prohibition was enabled by this
dry-run acceptance.

**D6 host-observation accepted foundation.** This acceptance stage installs
separate `live` and `ready` Fail2ban observation jails, backed by the
persistent host database and an independent disable procedure. Their action
may emit only aggregate `would_temporarily_ban` and neutral
`observation_released` lifecycle events and must not invoke nftables/iptables
or disclose the client address. A release may result from expiry or from a
jail/service stop and therefore is not evidence of natural expiry. Installation must be
manual, confirmed, fail closed on malformed evidence or globally scoped IPv6,
and remain absent from ordinary application deployment. Disable and re-enable
must be independent, confirmed where enabling, prove the exact jail set and
leave the stateless firewall policy unchanged. This paragraph records
the accepted observation foundation only; neither the persistent enforcement
policy checkbox nor either formal `ENABLE` decision is complete until the
separately reviewed real-enforcement evidence is recorded.

**D6 real-policy implementation gate.** The reviewed implementation defines a
dedicated `inet bookpile` table, independent `live` and `ready` IPv4 timeout
sets, ten-minute expiry and separate Fail2ban actions and switches. It matches
only forwarded TCP connections whose original public destination is 80/443,
so SSH and the direct internal container healthcheck are outside its scope.
Installation, per-policy enable/disable, complete disable, exact provenance
validation, IPv6 rejection and fail-open cleanup are explicit and idempotent.
Linux CI loads the actual policy in an isolated network namespace and validates
nftables' real JSON output. This implementation is deliberately dormant:
normal deployment does not install it, no staging firewall rule has been
activated, the persistent-policy checkbox remains open, and neither public
health policy has a formal `ENABLE` decision until staging proves real ban,
expiry, restart persistence, emergency disable and monitor recovery.

**D6 host-observation staging evidence — 2026-11-04.** Repository revision
`4a4fd244036f70bccd1c92df64eb543a90467875` migrated the installed v1 action
only after matching its exact archived content. Upgrade and `--check` retained
exactly the two approved observation jails, the persistent Fail2ban database
and an unchanged stateless nftables policy. A normal disable left zero jails;
re-enable restored exactly `bookpile-health-live-observe` and
`bookpile-health-ready-observe`. No `inet bookpile` table existed at any stage.

The emergency path was then exercised by deliberately drifting the installed
action file. `--disable-observe` rejected the mismatch with exit status `1`,
but its pre-armed fail-open cleanup still stopped and disabled Fail2ban and
removed the observation enable override. After restoring the exact reviewed
file, confirmed re-enable recovered from the inactive service, both jails were
active and `--check` passed. Public `live` and `ready` remained healthy on
application revision `c99668550dd17fdf0ca7ac880b32418c4388c381`; no
application image, migration or application data was changed. The host-only
acceptance therefore required no new database/private-object backup. This
evidence closes only the observation-foundation task above: all public-health
traffic continued to receive its normal response and no real ban was enabled.

**D6 public-health enforcement accepted — 2026-11-06.** Repository revision
`28db0b01c4b212116729dd6f6bad75a49df5d9e2` installed the reviewed host policy
without deploying an application image; the running application remained at
revision `6b6a85a4637de7e10aec1706b70bdc1f37eb33b3`. Dormant installation left
both policies in observation and no `inet bookpile` table. Staging then tested
each policy independently from one controlled external IPv4 client. At 121
`live` requests in one 60-second window, only `bookpile-health-live-enforce`
applied a real temporary ban; at 31 `ready` requests in an independent window,
only `bookpile-health-ready-enforce` did so. In both cases the next external
request timed out, SSH remained available, the other health policy was not
triggered, and direct VPS requests to both public health endpoints remained
healthy.

Each ten-minute ban survived a Fail2ban restart through its persistent
database, then expired automatically and restored an external HTTP `200`.
The privacy-safe journal recorded only the bounded policy lifecycle, including
`temporary_ban` and `temporary_ban_released`, without a client address. A
second controlled `ready` ban was removed immediately with `--disable-all`:
both observation jails returned, the dedicated nftables table disappeared and
the previously blocked external request immediately returned `200`. Final
activation left exactly `bookpile-health-live-enforce` and
`bookpile-health-ready-enforce`, `firewall=active`, `ssh_port_matched=false`
and both endpoints healthy. Healthchecks remained green throughout, normal
authenticated web use passed, and deep reconciliation reported 433 expected
and 433 stored private objects with no missing, mismatched or orphaned object.
The recorded decisions are therefore **`ENABLE` for `/health/live`** and
**`ENABLE` for `/health/ready`**, each with a ten-minute temporary ban and the
independently proven `--disable-all` fail-open procedure.

**D6 scanner-observation implementation gate.** The reviewed implementation
reuses Caddy's existing high-confidence scanner matcher for `.env`, `.git`,
WordPress login/administration and phpMyAdmin paths. Only the two fixed labels
`event_class=scanner_probe` and `policy_scope=scanner_probe` are added to the
minimized D6 event; the original path, query, headers, cookies, identity and
request body remain absent. A separate `bookpile-scanner-observe` Fail2ban jail
requires 60 matching events from one validated client address in 60 seconds
and invokes only the privacy-safe observation action. Its confirmed installer
accepts the exact reviewed files, preserves whichever `live` and `ready`
enforcement modes are active, and compares stateless nftables policy before
and after activation. It has no scanner firewall action and ordinary
deployment does not enable it.

**D6 scanner-observation staging acceptance.** Staging revision
`090e059c48edfa33805586f8771d157c324f810f` detected the controlled 60-probe
fixture, emitted one privacy-safe `would_temporarily_ban` lifecycle event and
continued returning the expected `404` without changing nftables. The accepted
real window ran from 2026-11-06 19:28:11 UTC through 2026-11-07 20:16:55 UTC
(24 hours 48 minutes). Ninety-nine scheduled D5 windows recorded zero scanner
probes and zero temporary bans; the exact-window Fail2ban lifecycle journal was
empty, so no real client reached the 60-probe/minute threshold. `live` and
`ready` enforcement remained active, the scanner remained observation-only,
Healthchecks stayed green, authenticated use passed, and deep reconciliation
reported 433 expected and 433 stored private objects with no missing,
mismatched or orphaned object. The observation result is **ACCEPT** with zero
false positives. Scanner enforcement remained separately gated until its
implementation and reversible staging rehearsal were reviewed.

**D6 scanner-enforcement implementation gate.** The repository now contains a
separate, disabled `bookpile-scanner-enforce` jail and privacy-safe nftables
action. It uses the accepted 60-in-60 threshold, a ten-minute timeout and a
third exact IPv4 set whose rule can match only forwarded public ports 80/443.
The migration from the deployed two-set health policy accepts only its reviewed
SHA-256 digests, requires every enforcement switch and the BOOKPILE table to be
absent, rolls back partial installation, and never enables the scanner jail.
The independent scanner switch replaces observation while active and restores
observation when disabled; `--disable-all` remains the complete fail-open path.
The implementation was subsequently accepted by the staging rehearsal below.

**D6 scanner-enforcement staging acceptance.** At staging application revision
`8974b9ef96be837abb89b2f1220d96c9a8d7eea4`, host-policy revision
`9583219da40e512dac1b7f2975464e9e705800a0` migrated the reviewed two-set
health policy to the three-set policy while every enforcement switch was
disabled, then restored `live` and `ready` enforcement with the scanner still
in observation. Enabling scanner enforcement at 2026-11-07 21:14:27 UTC and
sending exactly 60 high-confidence probes in 60 seconds returned the expected
60 `404` responses, inserted one client into the scanner set and caused its
next public web request to time out. SSH, direct VPS health requests, the other
policies and the application remained available.

The active scanner ban survived a Fail2ban restart at 21:19:00 UTC through the
persistent database, continued blocking the controlled external client, then
expired after ten minutes and restored HTTP `200`. D5 emitted one aggregate
critical scanner alert for exactly 60 probes and a recovery 15 minutes 8
seconds later, without exposing the client address. A second controlled ban
was removed immediately by the scanner-only fail-open switch while `live` and
`ready` remained enforced. Re-enabling enforcement restored the still-live
persistent ban; the same scanner-only switch was then successfully operated
from the out-of-band IONOS console and public access recovered immediately.
Final re-enablement reported all three jails in `enforce`, an empty scanner
set, `ssh_port_matched=false`, healthy public endpoints, healthy deep
reconciliation at 433 expected and 433 stored private objects, and successful
normal authenticated use. The formal decision is therefore **`ENABLE` for the
ten-minute high-confidence scanner ban**, with both its independent switch and
the IONOS console as proven recovery paths.

**D6 edge-volume observation implementation gate.** The repository now ships
a separate, disabled `bookpile-edge-volume-observe` jail. It accepts only
schema-valid events from the minimized D6 log, groups them by Fail2ban's
validated client address and reaches its observation state at 1,200 requests
in 60 seconds. The ten-minute state deduplicates repeated crossings but its
action can emit only the fixed, privacy-safe
`would_temporarily_ban policy=bookpile-edge-volume-observe` lifecycle event; it
has no nftables/iptables command and cannot block traffic. The confirmed,
independent installer validates exact file provenance, expected jail set and
an unchanged stateless firewall snapshot while preserving the active `live`,
`ready` and scanner modes. A staging-only external generator is fixed at 1,200
ordinary root requests, requires an explicit confirmation and returns only
aggregate status counts. Ordinary application deployment does not install or
enable the jail. The controlled rehearsal and seven-day decision that close
this observation gate are recorded immediately below.

**D6 edge-volume seven-day decision — `ENABLE`.** The accepted real window ran
from 2026-11-08 10:39:46 UTC through 2026-11-15 18:29:22 UTC. Across 703
scheduled D5 windows, 21 contained scanner probes (295 in total, maximum 62 in
one window), while Fail2ban recorded exactly one edge-volume threshold
crossing and one natural release. The only crossing occurred on 2026-11-12:
one client generated 1,512 public `other` events in 48.495 seconds, including
61 high-confidence scanner probes. That same client triggered the accepted
scanner ban, and both the scanner ban and edge-volume observation state
expired after ten minutes. No ordinary client reached the volume threshold,
the observer reported zero current bans at the end, health remained ready,
no systemd unit failed, and the host retained 63 GiB free disk and 2.5 GiB
available memory. The evidence therefore records **`ENABLE` for a ten-minute
edge-volume ban in staging**, with the existing independent observer retained
as the fail-open state. This decision does not itself activate enforcement.

**D6 edge-volume enforcement implementation gate.** The reviewed repository
policy adds a fourth exact IPv4 timeout set, `edge_volume_ipv4`, and a separate
disabled `bookpile-edge-volume-enforce` jail. It reuses the accepted 1,200 in
60 seconds filter and ten-minute timeout, matches only forwarded public ports
80/443, excludes SSH and the internal Docker healthcheck, and logs only fixed
`edge_volume` lifecycle labels. A confirmed migration accepts only the exact
deployed scanner-generation hashes, installs the policy while every
enforcement switch and the BOOKPILE nftables table are absent, and rolls back
partial changes. Enabling replaces only the volume observer; disabling flushes
only the volume set and restores observation, while `--disable-all` remains the
complete fail-open path. Normal deployment does not activate this policy.
The implementation and staging activation were subsequently accepted by the
rehearsal below.

**D6 edge-volume enforcement accepted — 2026-11-19/20.** Host-policy revision
`5faa9f0868f4bca1283e7ec0233c48940e7e37e5` migrated the deployed
scanner-generation policy while every enforcement switch and the BOOKPILE
nftables table were absent. It then restored `live`, `ready` and scanner
enforcement with volume still in observation. The application remained at
revision `8681becd72a70be69f96a781e442d06ff324434f`; no application image,
database migration or private data changed.

Volume enforcement was enabled at 2026-11-19 20:52:27 UTC. A controlled
external client completed 1,200 ordinary requests with HTTP `200` in 57.36
seconds; together with one preceding request, the enforcement jail recorded
1,201 failures, inserted exactly one address into `edge_volume_ipv4` and made
the next public request time out. The privacy-safe journal emitted only
`temporary_ban policy=edge_volume`. Requests originating on the VPS continued
to receive healthy `live` and `ready` responses, and SSH remained outside the
forwarded-port rule.

The active ban survived a Fail2ban restart at 2026-11-19 20:57:30 UTC through
the persistent database and continued blocking the external client. It then
expired after ten minutes, emptied the nftables set, emitted the fixed release
event and restored HTTP `200`. The repeated `temporary_ban` journal entry is
the expected replay of the same persistent ban during service restart, not a
second client or disclosed address.

A second controlled 1,200-request fixture completed in 56.0 seconds and
produced another real ban. `--disable-volume-enforcement` immediately removed
that address, restored `bookpile-edge-volume-observe`, left `live`, `ready` and
scanner enforcement active, and changed the external result from timeout to
HTTP `200`. After the persistent state had expired, final re-enablement on
2026-11-20 reported all four jails in enforcement, an empty volume set,
`ssh_port_matched=false`, healthy public endpoints and no failed systemd unit.
Deep reconciliation reported 433 expected and 433 stored private objects with
zero missing, mismatched or orphaned objects. Healthchecks stayed green and
normal login, navigation, book access and mutation all passed. The formal
staging decision is therefore **`ENABLE` for the ten-minute edge-volume ban**,
with `--disable-volume-enforcement` as the proven independent fail-open switch
and `--disable-all` retained as the complete recovery path.

### D7 — Defensive regression harness

- [x] Automate normal navigation, API burst, scanner paths, forged forwarding
  headers, fixed-window expiry, lease loss, slow/disconnected exports, multiple
  users per IP, multiple Owners per library, unauthorized IDs and secret
  redaction.
- [x] Cover IPv4, IPv4-mapped IPv6 and native IPv6 parsing even while public
  IPv6 remains disabled.
- [x] Run the harness before and after every enforcement-mode change and retain
  a machine-readable result tied to the deployment revision.

The revision-linked CI profile covers the first two items. On 2026-11-23 the
staging profile from harness revision
`2df848c5cd498b339599b37ff2e62305add2736f` ran against deployed revision
`ed20b1b3a8d59a1022e3353bcc3dd4e1685f4aca`. Its baseline and four reports
surrounding an `enforce -> observe -> enforce` edge-volume rehearsal each passed
all eight scenarios. The final state restored live, ready, scanner and volume to
`enforce`, with the exact four jails, healthy public endpoints, four running
containers, seven privacy-safe metrics, no failed host units and consistent
private objects. The root-owned evidence directory is mode `0700`; all five
revision-linked reports are mode `0600`. Healthchecks stayed green and the human
login, catalogue navigation and ordinary mutation check passed after recovery.
**D7 is complete.**

Evidence: CI job plus revision-linked staging reports with every scenario passing.

## 5. Owner/Viewer authorization audit

This entire section is a **production blocker**. Every test calls the API
directly; hiding a UI control is not evidence.

- [x] A1: Create two synthetic Owners, two Viewers with different scopes and
  two unrelated libraries. Attempt cross-library reads and writes using valid
  foreign UUIDs for every resource family; require generic denial and no state
  change.

  Evidence: `test_authorization_cross_library_matrix.py` creates the required
  two-library/four-actor topology and executes 84 direct API attempts across
  library deletion and membership, catalogue, private cover, reading, loan,
  physical hierarchy and placement, invitation, import-job and portable-export
  boundaries. Reads and Owner mutations receive resource-safe `404` responses;
  Viewer mutations may instead receive a role-safe `403`. Responses contain no
  foreign identifiers or private values. Both libraries contain retrievable
  private-cover metadata and stored bytes, and full before/after snapshots prove
  that neither those objects nor any other protected state or audit row changes.
- [x] A2: Audit catalogue CRUD, contributors, metadata options and private
  covers for Owner, catalogue-only Viewer and catalogue-and-map Viewer.

  Evidence: `test_catalogue_authorization_audit.py` exercises the complete
  Owner lifecycle for catalogue records, ordered contributors, metadata-option
  projection and private-cover upload, replacement, removal and restoration.
  Both Viewer scopes can read the same shared catalogue, contributor metadata,
  options and stored cover, but receive generic denial for create, update,
  delete, bibliographic lookup and cover mutation. Every rejected operation is
  followed immediately by an exact database, private-object and audit snapshot
  comparison, and responses expose no storage key, uploader ID, digest or
  authentication material.
- [x] A3: Audit personal readings, perspective selection, shared custody,
  statistics and loans; prove borrower/private notes never reach Viewers.
  `test_reading_loan_authorization_audit.py` now exercises two Owners plus
  `CATALOG_ONLY` and `CATALOG_AND_MAP` Viewers in one shared-library scenario.
  It proves that Owners can only mutate their own reading perspective, a
  concurrent active reader blocks a second Owner without partial state, and
  both Viewer scopes can select an Owner perspective and read its overview,
  Goodreads link and statistics without gaining write authority. Loans retain
  their deliberately shared Owner custody while every Viewer projection omits
  the borrower and private notes from per-book, overview and statistics
  responses. Each rejected Viewer mutation is followed immediately by exact
  membership-perspective, reading-session, personal-record, loan and audit-row
  snapshot comparison. Audit details are also checked against both private
  loan markers. Focused reading/loan coverage passes 8 tests and the complete
  server suite passes 467 tests with one environment-dependent skip.
- [x] A4: Audit bookcases, shelves, containers, map projections, physical
  positions and rearrangement preview/apply. The central
  `test_physical_library_authorization_audit.py` scenario now exercises two
  Owners plus `CATALOG_ONLY` and `CATALOG_AND_MAP` Viewers against one populated
  physical library. It proves shared Owner custody by previewing and applying a
  real rearrangement, proves preview is read-only, hides the map completely
  from catalogue-only membership, and exposes a non-editable projection to the
  map Viewer. Viewer attempts to create, update or delete furniture, move a
  book, save visual layout, or preview/apply rearrangement all receive generic
  denial and are followed immediately by exact book, hierarchy, visual-layout
  and audit-row snapshot comparison. Focused physical-library coverage passes
  11 tests and the complete server suite passes 468 tests with one
  environment-dependent skip.
- [x] A5: Audit library invitations, membership listing, map-scope changes,
  promotion, downgrade, removal and final-Owner protection, including stale and
  concurrent requests. `test_membership_authorization_audit.py` now exercises
  two Owners, both Viewer scopes and an invited non-member through the complete
  management lifecycle. Viewers receive only the catalogue-safe member summary
  and every attempted invitation or membership mutation is generically denied
  with exact library, membership, invitation and audit snapshots left
  unchanged. Owners are proven able to change scope, promote, downgrade,
  remove and revoke; a revoked invitation remains unusable, a removed Owner's
  still-authenticated session immediately loses authority, and the final Owner
  cannot remove itself. The PostgreSQL integration gate additionally launches
  reciprocal Owner removals in independent concurrent sessions and requires
  exactly one success, one safe rejection and exactly one surviving Owner.
  Focused API coverage passes 8 tests and the complete local server suite passes
  469 tests with only the environment-dependent PostgreSQL gate skipped; that
  concurrency assertion remains subject to the required CI PostgreSQL run.
- [x] A6: Audit Local ZIP preflight/consolidation and Server export/import,
  including cross-library job IDs, source identity mapping and failed-import
  residue. `test_import_export_authorization_audit.py` creates a valid Local ZIP
  job and portable export, then proves that both Viewer scope and an unrelated
  Owner receive generic denial for preflight, job lookup, cancellation, both
  consolidation variants and export. A valid job UUID paired with the foreign
  library remains unusable, and the original Owner's already-authenticated
  session loses every operation immediately after membership removal. Every
  rejection is followed by an exact database and staging/export byte snapshot.
  The Server ZIP round-trip additionally rejects an identity mapping to a
  non-Owner and an omitted personal-data mapping without adding books,
  readings or objects or changing the ready job; only an explicit mapping to a
  destination Owner succeeds. Focused coverage passes 2 tests and the complete
  local server suite passes 470 tests with one environment-dependent skip.
- [x] A7: Audit library and account deletion, 48-hour recovery, expired tokens,
  session revocation and final cleanup. The central
  `test_deletion_recovery_authorization_audit.py` scenario proves that a former
  Viewer and an unrelated user cannot restore a deleted library even with its
  valid deletion UUID, and that every rejected request leaves the complete
  recovery tombstone unchanged. The original Owner is also denied after the
  48-hour deadline. Account deletion revokes two already-established sessions
  immediately; the genuine recovery token becomes unusable after expiry and
  remains unconsumed. Finalization then deletes the user and private profile
  object and removes username, email, token hash, membership snapshot and
  object manifest from the retained tombstone. Existing positive-path tests
  continue to prove successful library and account recovery inside the window
  and single-use account tokens. Focused lifecycle coverage passes 20 tests;
  the complete local server suite passes 472 tests with one
  environment-dependent skip.
- [x] A8: Audit profiles, discoverability, quota projections and every
  administrative field for overexposure. The central
  `test_profile_storage_authorization_audit.py` coverage proves the exact
  profile projection seen by co-Owners, both Viewer scopes, a foreign Owner and
  an unrelated authenticated user for every explicit visibility group. A real
  stored profile image follows the same policy without exposing its object key
  or digest; private images and inactive-account profiles return the same 404
  shape as absent resources, and denied reads leave profile state unchanged.
  The intentionally authenticated custom-pronoun projection remains explicit.
  Anonymous callers cannot use account, profile or storage routes, and the
  private account endpoint returns only the current account's documented five
  identity fields. No global user-search endpoint exists: cross-account profile
  discovery requires a previously known UUID and never exposes email, account
  state, verification, session, entitlement or allocation data. Storage
  projections are private, aggregate ratios: Owners see only libraries they
  own, while Viewers and unrelated users receive no library allocations; raw
  byte counts, plan codes and foreign identities are absent. Focused profile
  and storage coverage passes 12 tests, and the complete local server suite
  passes 475 tests with one environment-dependent PostgreSQL skip.
- [x] A9: Audit CSRF, session fixation/rotation, revoked sessions, concurrent
  membership changes and requests issued after access removal. The central
  `test_session_membership_authorization_audit.py` coverage inventories every
  unsafe API route and requires each authenticated mutation to depend on CSRF;
  the seven public account-lifecycle operations and the authenticated,
  read-only rearrangement preview are the only explicit exceptions. A login
  replaces attacker-selected session and CSRF cookies without storing their
  values. The audit found and fixed root-path cookie shadowing: login and logout
  now expire any stale `/` session cookie while the genuine HttpOnly session
  remains restricted to `/api/v1`. Rotation revokes the old session, rejects
  old-session/new-CSRF and
  old-session/old-CSRF combinations, and rejects an old CSRF token paired with
  the new session. Revoking all sessions invalidates two independently
  established session/CSRF pairs before either can read or mutate again. A
  deterministic temporal interleaving authenticates an Owner request, removes
  that Owner's membership immediately before resource authorization, and
  proves the request receives a generic 404 without creating a book; the stale
  session remains a valid account session but has no library access, while the
  surviving Owner retains access. The existing PostgreSQL rehearsal continues
  to exercise reciprocal Owner removal in independent concurrent transactions.
  Focused authentication, membership and PostgreSQL coverage passes 12 tests
  with only the environment-dependent PostgreSQL gate skipped locally; the
  complete local server suite passes 479 tests with the same single skip.
- [x] A10: Convert every discovered defect into a regression test and publish a
  matrix containing endpoint, actor, expected result, actual result, revision
  and evidence. Zero unresolved authorization defects are permitted.

  Evidence: `docs/OWNER_VIEWER_AUTHORIZATION_MATRIX.json` publishes 28
  traceable rows covering A1-A9 against revision
  `4c09b58c28c7527c482b591891d3bdcde1d35671`. Every row names the endpoint or
  endpoint family, actor, expected and actual result, accepting revision and
  exact test function. Its findings ledger records the fixed root-cookie
  implementation defect and the two corrected audit-fixture defects; each has
  a live regression and the unresolved-defect list is empty.
  `test_authorization_audit_matrix.py` fails if an audit section disappears, a
  revision is not immutable, an evidence file/function no longer exists, a
  finding is not fixed or any unresolved authorization defect is added. The
  focused authorization suite and complete server suite are required to pass
  before this acceptance is merged. **The Owner/Viewer authorization audit is
  complete.**

## 6. `SYSTEM_ADMIN` console

This entire section is a **production blocker**.

### A1 — Authorization and enrolment

- [x] Add a platform-role model independent of library membership. No username,
  email address or library role may imply `SYSTEM_ADMIN`.
  Migration `0026_platform_roles` creates an empty assignment table keyed by
  user ID and role. The application runtime can read assignments. A populated
  table blocks migration downgrade. An assigned account can also hold its
  usual Owner or Viewer membership, which continues to govern library access.
- [x] Implement an offline host command that explicitly enrols or revokes an
  administrator and emits an immutable audit event.
  The isolated `platform-admin` command requires typed confirmation and a
  single-use code sent to the independent operator mailbox. The PostgreSQL
  gate verifies that assignment changes and A3 appends commit together,
  including during overlapping requests and rollback after an audit failure.
  The host procedure is in
  [Server operations and security](server/SERVER_OPERATIONS_AND_SECURITY.md#offline-platform-role-changes).
- [x] Prove that an administrator without membership receives the same denial
  as any other non-member for every private-library endpoint.
  `server/tests/test_authorization_cross_library_matrix.py` compares status
  and response body on every registered library-scoped route and on private
  library recovery. It checks that both non-members see empty library lists
  and that an existing Owner keeps the same access after explicit assignment.

### A2 — Strong authentication

- [x] Require a normal authenticated account plus a registered WebAuthn/FIDO2
  passkey or hardware security key before creating an admin session. SMS is not
  accepted as a factor. The first credential requires audited VPS preparation
  and a ten-minute, single-use operator-email confirmation. Tests verify signed
  assertions, challenge replay rejection (including concurrent PostgreSQL
  requests), explicit role assignment and unchanged Owner permissions.
- [ ] Provide one-time hashed recovery codes generated at enrolment and require
  offline custody; using a code revokes it and sends an operator alert.
- [x] Use a separate HttpOnly, Secure, SameSite=Strict admin-session cookie with
  CSRF protection, 15-minute inactivity expiry and 30-minute absolute expiry.
  Server tests verify both expiry boundaries, both CSRF tokens, and binding to
  the ordinary session. The HTTPS entry point is disabled by default.
- [x] Restrict the `/admin-access` browser page to active, verified accounts
  with an explicit `SYSTEM_ADMIN` assignment while admin access is enabled.
  Direct navigation must return an actual HTTP `404` with a generic not-found
  response when the visitor is signed out, lacks the role, has been revoked
  or admin access is disabled. Make the eligibility
  check on the server before serving the page and keep personalized responses
  out of shared caches. Preserve the ordinary session cookie's scope and keep
  independent authorization checks on the admin API. Test the HTTP status
  on direct requests and successful entry for an eligible account before
  WebAuthn registration or sign-in.
  The [HTTPS Caddy regression](../server/tests/test_admin_page.py) exercises
  direct 404 responses, eligible access and immediate denial after role
  revocation on a disposable database. The
  [WebAuthn regression](../server/tests/test_admin_access.py) checks eligibility
  before first registration and before sign-in with a registered key.
- [ ] Require a WebAuthn step-up performed within the previous five minutes for
  every destructive action.
  The reusable Server guard requires the ordinary session, explicit platform
  role and independent admin session, then checks a separate user-verified
  assertion with a strict five-minute cutoff. The
  [API regressions](../server/tests/test_admin_access.py) exercise the guard
  through a test-only route. The
  [PostgreSQL rehearsal](../server/tests/test_postgresql_integration.py) checks
  concurrent consumption under the runtime role and discards step-up state on
  restore. Account-invitation revocation applies the guard at its real entry
  point. Keep this criterion open until the remaining applicable A4 routes
  enforce it and pass acceptance through their actual entry points.
  A subsequent Server change invalidates an earlier grant as soon as a new
  reverification starts. The real incident reveal route regression checks that
  a pending or failed replacement assertion cannot use the old grant and that
  a fresh successful assertion permits one broker request. This is automated
  evidence only; the wider A2 criterion and staging acceptance remain open.
  On 2026-12-09, staging deployed revision `f7509e4` after a verified backup;
  readiness and deep reconciliation were healthy with 433 expected and stored
  private objects and no discrepancies. The operator signed into the console
  on mobile, created a disposable invitation, cancelled the passkey prompt for
  revocation and observed that it remained available; a subsequent successful
  passkey assertion revoked it. The cancellation displayed a generic error.
  This human check does not exercise reuse of an earlier step-up grant; that
  case remains evidenced by the automated regression above.
- [ ] For administrator enrolment/revocation, account suspension/reactivation
  and recovery-code regeneration, require an additional single-use confirmation
  sent to the separately configured operator email, expiring after ten minutes.
- [ ] Rate-limit admin login, WebAuthn assertions, recovery codes and email
  confirmations by validated IP and administrator identity; alert on every
  failed recovery-code or repeated step-up attempt.
  The registration and sign-in flows enforce shared limits by validated IP
  and authenticated account. Recovery and step-up alerting remain open.

#### Staging passkey and session rehearsal — 2026-11-26

Staging ran revision `d79995d0f1d5fd42582c393c9492a4a52a99d518`.
An active, verified test Owner received an explicit platform assignment via
the VPS workflow and registered a Windows passkey using the independent
operator-mailbox confirmation. An unauthenticated request returned `401` while
the feature was enabled. The test Owner's ordinary session could manage the
library but could not open an admin session until WebAuthn succeeded.

The operator created a book through the ordinary library session while the
admin session was active. The admin session was rejected after the 15-minute
idle window. In a separate session, a successful check extended the idle
window. Subsequent checks kept the same absolute deadline, and a check after
30 minutes was rejected despite recent activity. One sign-in retry after
expiry displayed a generic error. A subsequent assertion with the same
passkey succeeded; the cause of the earlier rejection was undetermined.

An audited VPS revocation invalidated an active admin session. The account
kept its Owner permissions. A3 verified all 16 rows at 21:39 UTC, and a scoped
lookup confirmed that row 16 was the successful revocation. The API returned
to healthy after disabling WebAuthn and the public probe returned `404`.
This rehearsal covers the Windows passkey and session slice. Physical-key
and full A5 acceptance remain open.

### A3 — Immutable audit

- [x] Implement the PostgreSQL A3 ledger behind fixed NOLOGIN owner, writer,
  reader, verifier and retention roles. The writer receives only the
  `append_entry` function; rows contain operator, allowlisted action, opaque
  target, reason, correlation ID, database UTC time and result, never secrets
  or private-library content.
- [x] Hash-chain every row under a serialized database lock. Encrypted
  PostgreSQL snapshots include the ledger, and the verifier rejects a changed
  hash, broken link, missing sequence or chain-state mismatch.
- [x] Implement the isolated writer service, root-only Unix-socket bridge,
  separate verifier/retention credentials, 15-minute verifier timer, dedicated
  critical Healthchecks signal and fixed 365-day prefix retention checkpoint.
- [x] Add PostgreSQL acceptance proving concurrent sequence continuity, writer
  denial for SELECT/UPDATE/DELETE/TRUNCATE, ordinary runtime denial for the
  audit schema, tamper detection and refusal to downgrade a non-empty ledger.
- [x] Perform the reviewed staging credential transition: migrate first,
  provision the fixed LOGIN identities, run API/worker as the non-superuser
  `bookpile_runtime` member, install/start the writer bridge and timers, and
  prove all process identities and encrypted backup inclusion on the real host.
- [x] Rehearse one D3-L list/reveal incident through the installed A3 recorder,
  verify attempted/result entries and critical-alert recovery, then record A3
  staging acceptance. No web console may consume the reader role before A4.

The host implementation remains disabled by default after merge. Staging was
enabled only through the reviewed transition below; production continues
through the compatibility database URL until
`BOOKPILE_A3_DATABASE_ROLES_ENABLED=true` is deliberately set with independent
credentials. This prevents an ordinary application deployment from changing a
live database trust boundary.

Staging accepted A3 on 2026-11-24 at revision
`55953a7e4eb12ddee0a8569960a7bae5f92dec44`. API and email worker both reported
`bookpile_app`, `superuser=false`, runtime membership and no audit-schema
access. The writer login could execute only `append_entry`; neither writer nor
runtime had SELECT, UPDATE, DELETE or TRUNCATE on the ledger. Three synthetic
rows plus the audited D3-L list/reveal produced a healthy seven-row chain with
zero forbidden privacy fields. Backup `2ae2a384-56d4-4be8-8f02-e6ad4539dadb`
was verified with all three audit tables in its authenticated manifest. The
dedicated critical check passed controlled DOWN/UP delivery, and verifier and
retention timers are active at the reviewed schedules. Deep reconciliation
remained healthy at 433 expected and stored objects, edge enforcement remained
active, systemd had no failed units and normal human use passed.

The first transition also exposed an operational hazard: after the deployment
had written a successful target marker, the printed multi-command recovery
recipe was plausibly pasted back into the shell with the deployment transcript,
restoring the previous environment and containers. No deployment defect was
established and no further causal investigation is required. The new identities
and images were independently validated, the non-secret release references
were realigned, and one controlled recreation completed acceptance. The raw
recipe is now replaced by `rollback-staging.sh`, which derives both revisions
from the protected deployment marker, validates the snapshots, displays the
transition and requires an exact interactive `ROLLBACK`. A failed confirmed
rollback restores the forward configuration.

- [x] Rehearse a confirmed application rollback and normal forward deployment
  on BOOKPILE Server staging. On 2026-11-25 the operator rolled back from
  `5f0fe5c` to `55953a7`, verified the restored revision and all 433 private
  objects, then redeployed `5f0fe5c`. All eight D7 baseline scenarios and the
  human checks passed. See the [staging rehearsal record](server/SERVER_OPERATIONS_AND_SECURITY.md#staging-rollback-and-forward-deployment-on-2026-11-25).
  This closes the staging rehearsal only. The production gates remain open.

### A4 — Allowed console capabilities

- [x] Create and revoke account invitations.
  The console creates a seven-day, single-use invitation with a current admin
  session and displays its private registration link on success. A second
  passkey check is required to revoke an unused invitation by ID, under the
  destructive-action rule in [ADR 0017](adr/0017-system-admin-console.md).
  Each operation commits with its immutable audit entry. The
  [PostgreSQL API regression](../server/tests/test_postgresql_integration.py)
  verifies registration, rejection of used, expired and revoked invitations,
  minimized audit fields, and rollback when audit fails for either operation.
  It also covers absent and expired step-up and replay for revocation. The
  [staging revocation rehearsal](#staging-invitation-revocation-rehearsal)
  covered browser revocation with a passkey. The
  [staging creation rehearsal](#staging-invitation-creation-rehearsal)
  covered creation, copying, registration and rejection on reuse. See the
  [operator instructions](server/SERVER_OPERATIONS_AND_SECURITY.md#create-an-account-invitation-from-the-console).
- [x] List the minimum account identity and state required for administration;
  suspend/reactivate an account and revoke its sessions with reason and step-up.
  The Server directory in `/admin-access` lists usernames, account states and
  explicit platform administrator assignments. The read-only detail adds the
  latest retained successful login and storage used versus quota. An absent
  record is shown as **No data**. Inactivity is not evidence of a test account.
  Books belong to libraries, which may have multiple Owners and Viewers, so
  the directory omits per-account book and library counts. See the
  [operator instructions](server/SERVER_OPERATIONS_AND_SECURITY.md#consult-the-account-directory).
  The account detail also offers suspension, reactivation and closing all
  sessions for eligible ordinary accounts. The operations require a reason and
  a current passkey reverification. Suspension and reactivation additionally
  require a ten-minute, one-use code sent to the configured, separate operator
  mailbox. Each successful action commits with its immutable audit row. See
  the [staging account actions rehearsal](#staging-account-actions-rehearsal).
- [x] Display storage entitlements, usage and aggregate capacity without
  exposing library names, book metadata or object keys.
  The account detail reports only the logical storage total and quota.
  Usage combines account data with the existing allocated shares of active
  libraries. Viewers receive no library storage charge. The
  [platform quota view](server/SERVER_OPERATIONS_AND_SECURITY.md#view-platform-storage-quotas)
  adds total assigned quota, charged usage and remaining logical quota.
  Service-wide display and authorization are covered by the
  [automated route tests](../server/tests/test_admin_access.py). On 2026-12-07,
  a separate local Chrome rehearsal with a disposable account and a virtual
  passkey verified the three values, refresh and removal on admin logout at
  390 pixels. On the same date, after public readiness confirmed staging
  revision `98db587ada459dc201009f42009542c170e94737`, the operator confirmed
  in the browser that all three figures were displayed and refreshed.
  The remaining figure is logical headroom within the assigned quotas.
  Provider capacity and load evidence remain tracked under
  [capacity and reliability](#8-capacity-and-reliability-evidence).
- [x] Display service/backup/email/deep-check health and D5 aggregates.
  The Server console adds a read-only operational-health view after passkey
  sign-in. It reuses readiness and reads bounded reports from the existing
  backup-freshness, email-queue, private-object reconciliation and D5 checks.
  The [operator instructions](server/SERVER_OPERATIONS_AND_SECURITY.md#view-operational-health-in-the-server-console)
  describe the report lifetime and host installation. Local automated checks
  on 2026-12-07 at implementation revision `302c22d` covered projection and
  expiry, backup age, failure summaries, the eight D7 scenarios and the
  API-only read-only mount. GitHub Actions run `47834888757` passed the Python
  and frontend suites, lint, both frontend builds, PostgreSQL rehearsal,
  staging deployment-script checks, D7 and production image builds. A
  separate local PostgreSQL test used a disposable `_test` database and
  confirmed the query works under `bookpile_runtime`. The
  [staging operational-health rehearsal](#staging-operational-health-rehearsal)
  confirmed host publication and display of all five sections.
- [x] Display filtered security cases and normalized events with time, event
  class, outcome, pseudonymous client correlation and deployment revision.
  The Server implementation opens and closes bounded D6 cases with an A3
  record, filters open and closed cases and associates reviewed opaque event
  identifiers with their case. The API obtains the IP-free projection from
  the dedicated host socket. The [staging rehearsal](#staging-security-incident-rehearsal)
  verified open/closed state and the minimized event fields on mobile.
- [x] Permit audited reveal of one retained client-IP field from one normalized
  security event only for an explicitly opened incident and after current
  WebAuthn step-up. The endpoint accepts the incident ID and event ID, not an IP
  search, and provides no bulk listing, export or access to the underlying raw
  request log.
  The Server implementation consumes one recent passkey reverification per
  host request and enforces the open case and reviewed event link. The
  existing host reader records the attempt and result through A3. This
  capability remains off by default. On 2026-12-07, automated route and
  host-adapter tests covered missing and expired reverification, closed and
  mismatched cases, denied audit writes and authorization replay. A separate
  local Chrome rehearsal at 390 pixels used a disposable incident, a virtual
  passkey, synthetic D6 data and a simulated A3 recorder. It verified the
  normalized list, selection of a reason, display and dismissal of one
  address, denial when the recorder rejected the result, and removal of the
  panel on admin logout. The [staging rehearsal](#staging-security-incident-rehearsal)
  verified the path with the installed host reader and A3 recorder.
  On 2026-12-07 staging readiness confirmed revision
  `54a4ad4625ba21bae47ffdd154070c3e485d9aa4`. The socket initially failed with
  `216/GROUP` because the host could not resolve the API container's group
  ID 10001. The operator created a dedicated host group at that ID and
  successfully started the socket. This covers host startup only.
- [ ] Provide no shell, Docker control, SQL console, secret viewer, raw-log
  browser, email body/token access, impersonation or private-library browsing.

#### Staging security incident rehearsal

On 2026-12-07 at revision `54a4ad4625ba21bae47ffdd154070c3e485d9aa4`, the
operator opened a disposable incident on mobile. The bounded host listing
identified the synthetic request generated locally by the staging VPS. Its
pseudonymous correlation matched one event in the panel. The normalized list
showed event time, class, outcome, correlation and revision without an address.

After correcting the staging reveal setting, the operator confirmed that
cancelling the passkey prompt disclosed nothing and that successful
reverification revealed one address for the selected event. The operator hid
the result, closed the incident, checked that the closed case offered no
reveal control, and ended the administrative session. For the synthetic
event, the scoped A3 query returned two attempts, two successes and zero
failures, with the first attempt preceding the first success. The installed
verifier reported `Result=success` and `ExecMainStatus=0`. Denial when the
recorder rejects an audit write was exercised separately with a simulated
recorder in local tests.

Later on 2026-12-07, the guarded deployment of
`d06987ed53ca8b71927755ac55718bfc1e80bee0` completed with a verified
pre-deployment backup. Public readiness confirmed that revision and deep
reconciliation found all 433 expected objects, with zero missing,
mismatched or orphaned objects. On mobile in Galician, the operator accepted
the five peer sections and the separate incident and invitation controls.
This closes D3-L and the incident review and single-IP capabilities in A4.
The broader A5 acceptance remains open.

#### Staging invitation revocation rehearsal

On 2026-11-27 the guarded deployment, including a verified pre-deployment
backup, completed at revision `d7dd905d1cc42e1e1d74fbd839f91099429ba166`.
An anonymous request to `/admin-access` returned HTTP `404` before the test.
The operator temporarily enrolled an active, verified test account, enabled
admin WebAuthn in the staging API, and registered a passkey using the
independent operator-mailbox confirmation. After opening the admin session,
the operator completed a second passkey prompt and the console confirmed
revocation of an unused synthetic account invitation. The staging A3 verifier
completed successfully after the action.

The operator then revoked the temporary platform assignment. With WebAuthn
still enabled and the ordinary session still open, the browser's network panel
showed HTTP `404` for `/admin-access`. The operator disabled admin WebAuthn,
recreated only the API, verified HTTPS readiness on the same revision, and
confirmed that admin access was disabled in the running API. The five-minute
boundary is covered by automated tests; this browser rehearsal exercised the
successful step-up path. A2 and A5 still require the remaining route coverage
and full console acceptance.

#### Staging account directory rehearsal

On 2026-11-27 the guarded deployment, including a verified pre-deployment
backup, completed at revision `3ac8e90315bd1ea4ab31045dd7455a6f86e7836a`.
An external HTTPS check confirmed readiness on that revision and a generic
HTTP `404` for anonymous access to `/admin-access`. The operator temporarily
enrolled a verified disposable account, enabled admin WebAuthn for the staging
API, registered a passkey and opened an administrative session.

The operator opened **View accounts** and checked the disposable account's
detail in the browser. The active state and administrator assignment matched
the account, the successful sign-in time matched the ordinary sign-in, and
the storage used and quota fields were present. The detail exposed no email
addresses, book titles or library names.

The operator revoked the temporary assignment and confirmed HTTP `404` with
the ordinary session still open and WebAuthn still enabled. After disabling
WebAuthn and recreating only the API, the operator confirmed that the running
API had admin access disabled and that the staging audit integrity verifier
completed successfully. External HTTPS readiness still reported the same
revision. This covers the directory's functional browser rehearsal and
leaves the wider A5 acceptance open.

#### Staging invitation creation rehearsal

On 2026-12-06, the operator reported a successful guarded deployment, verified
pre-deployment backup and successful audit integrity verification on revision
`72264e0511f7384d718ea62ca0450f0851efa7eb`. An external HTTPS check confirmed
readiness on that revision and HTTP `404` for anonymous `/admin-access`.

In the browser, the operator reported creating and copying an invitation,
registering a disposable account, and seeing registration rejected when the
same link was reused. The browser displayed the generic error; the exact
HTTP response for reuse was not captured in the staging evidence. The operator
also successfully revoked a separate disposable invitation. The PostgreSQL
regression checks the specific rejection response and audit failure rollback.

The operator then ended the administrative session and confirmed that the
create-invitation control disappeared. Signing back in with the same passkey
restored the control. The disposable administrator's assignment and the console
remained enabled for the same rehearsal batch. Closing the batch still requires
withdrawing the assignment, checking denial with the feature enabled, disabling
the console and verifying audit integrity and readiness again.

#### Staging account actions rehearsal

On 2026-12-07, the guarded deployment completed on revision
`4a1fd15530051e8d0c14ebea0a9d9fa4e2a8e273` after verifying the pre-deployment
backup. The deep check reported healthy, with all 433 expected private objects
present and zero missing, mismatched or orphaned objects. The operator reused
the existing staging administrator and iPhone passkey and configured the
separate operator mailbox for the new account actions.

In the browser, the operator closed all sessions for a separate, verified
disposable account and confirmed that the old session stopped working and a
fresh sign-in worked. The operator then suspended the same account using the
email code and Face ID. The directory showed the suspended state, the old
session stopped working and a sign-in was denied with the generic invalid
credentials message. The operator noted that the message could prompt an
unnecessary reset attempt. The password-reset service only issues a token for
an active account. Private communication of account state remains a product
decision.

Initial reactivation attempts returned HTTP `409` after successful passkey
reverification. A bounded database read showed a pending reactivation code for
the current admin session and an eligible target. The precise rejection cause
was not established. After requesting a fresh code, the operator confirmed
that the account returned to active and could sign in again. Automatic
PostgreSQL coverage also confirms that reactivation does not revive revoked
sessions.

The operator confirmed the audit integrity verifier returned `Result=success`
and `ExecMainStatus=0`. An external HTTPS check confirmed readiness on the
deployed revision after the rehearsal. The staging console and temporary
administrator assignment were retained for the ongoing rehearsal batch, which
still needs its operational closeout. This covers the A4 functional rehearsal
and leaves the broader A5 acceptance open.

On 2026-12-07, the operator reported a successful guarded deployment of
`ff113d227fec4ad19d8bc74dee35136451b9544f`. External HTTPS readiness confirmed
that revision. In the browser, suspension succeeded on the second attempt.
The operator reported that the code taken from screenshot text recognition
failed, and that copying the code directly from the same message in Mail's
reply view worked. This points to a transcription issue in this rehearsal.
The causes of the earlier `409` responses were not established.

For reactivation, the operator confirmed that the console and email references
matched, that directly copying the new code and confirming with Face ID
succeeded on the first attempt, and that the private reactivation notice
arrived. The operator confirmed that the staging audit verifier returned
`Result=success` and `ExecMainStatus=0`. This rehearsal leaves the operational
closeout and broader A5 acceptance open.

#### Staging operational-health rehearsal

On 2026-12-07, public readiness reported revision
`af043a8ba9716a0cc17bc61ea2096604d93f397f` with both dependencies ready after
the guarded staging deployment. The operator enabled report publication on the
existing checks. Backup freshness, lightweight operations, deep reconciliation
and the A3 verifier all reported `Result=success` and `ExecMainStatus=0`.
The scheduled D5 run at 14:49 UTC published the first D5 report after the
publication configuration was installed.

The operator opened the read-only console in a mobile browser in Galician.
The screenshots show all five sections, a current backup, zero failed or
overdue emails and 433 expected and stored private objects, with zero missing,
orphaned or mismatched objects. All seven D5 totals and the four readiness
`503` counts were zero for that 15-minute window. A separate read-only
comparison matched the published totals against the collector output for the
same window. Replaying a retained aggregate from 2026-12-06 at 20:19 UTC
through the installed publisher into a temporary directory preserved the one
scanner probe and matched all seven totals. The replay left the live report
and external monitoring intact. A separate disposable aggregate fixture
sent repeated warning and critical signals and explicit recovery signals.
The operator confirmed one notification and one recovery for each channel,
no duplicate notifications, and both staging monitors back to green. The
wider A5 acceptance and staging batch closeout remain open. The temporary
assignment stays in place for the remaining console rehearsals.

### A5 — Console acceptance

- [x] Test every route with ordinary user, Owner, Viewer, expired admin session,
  revoked administrator and valid administrator.
  On 2026-11-27, the [account directory route tests](../server/tests/test_admin_access.py)
  used disposable accounts and covered both queries for these roles, both
  expiry boundaries, origin, both CSRF tokens, ordinary-session binding,
  pagination, response fields, unknown IDs and missing data. They verified
  that a later failed login did not replace the latest successful login and
  that shared storage exposed only the account's allocated share.
  The [PostgreSQL rehearsal](../server/tests/test_postgresql_integration.py)
  also passed both queries under the restricted runtime role on a disposable
  database ending in `_test`.
  The [invitation creation route tests](../server/tests/test_admin_access.py)
  also cover signed-out, ordinary, Owner and Viewer accounts, lost assignments,
  both expiry boundaries, origin, both CSRF tokens and ordinary-session binding.
  The PostgreSQL regression verifies successful creation under the restricted
  runtime role with synthetic accounts on a disposable `_test` database.
  On 2026-12-07, the same
  [route test suite](../server/tests/test_admin_access.py) covered the health
  query for signed-out, ordinary, Owner, Viewer and valid administrator
  sessions, a revoked assignment, idle and absolute expiry, session binding,
  origin and both CSRF checks. It verified that the query does not renew
  the administrative session and reports unavailable dependencies without
  exception details.
  On 2026-12-08, the same route suite added a 75-case authorization matrix
  for the five incident endpoints used by `/admin-access`: query, open,
  close, events and reveal. It exercises the real HTTP routes and guards
  with synthetic accounts, incidents and event identifiers: signed out,
  ordinary account, Owner, Viewer, assigned administrator with only an
  ordinary session, revoked administrator, valid administrator, idle and
  absolute expiry, a different ordinary session, foreign origin, and missing
  or incorrect ordinary/admin CSRF headers. Denied requests do not reach
  the case-write or host-evidence adapters; valid requests reach the expected
  adapter and return non-cacheable responses.
  This is automated Server API evidence, not a browser or staging rehearsal.
  The matrix uses the existing in-memory database fixture and substitutes
  only the PostgreSQL case-write adapter and host evidence calls. The
  existing [PostgreSQL lifecycle test](../server/tests/test_postgresql_integration.py)
  remains responsible for real case writes and atomic audit under the runtime
  role. The existing reveal route regression covers fresh passkey step-up,
  five-minute expiry, assertion/authorization reuse, incident/event binding,
  and denial on evidence-service failure; the
  [host reader tests](../server/tests/test_raw_evidence_access.py) separately
  verify denial at either audit write before disclosure. These checks are
  reused rather than duplicated in the matrix.
  This first A5 increment does not close the all-route criterion, remaining
  authentication/recovery criteria or wider browser/accessibility acceptance.
  The temporary staging assignment remains in place for pending panel rehearsals.
  PR #206 merged as `f86c540` on 2026-12-08, incorporating the D3-L/A4 staging
  closeout; PR #207 then merged as `5517eaa`, incorporating this A5 matrix.
  The latter passed 130 targeted tests and the local Server suite (657 passed,
  four skipped because disposable PostgreSQL/Caddy were not configured).
  CI run `48054188590` passed all six gates, including PostgreSQL and Caddy,
  and Codex review reported no findings on `11ac616`. These merges did not
  deploy to staging or production and do not close the broader A5 criteria.
  The [account action route matrix](../server/tests/test_admin_access.py) adds
  synthetic HTTP coverage for confirmation requests (suspend/reactivate),
  applying suspend/reactivate/session revocation and invitation revocation.
  It exercises signed-out, ordinary, Owner, Viewer, normal-session-only,
  revoked and valid administrators, both admin-session expiry boundaries,
  normal-session binding, origin, both CSRF controls and missing step-up.
  Confirmation requests correctly remain available without step-up; protected
  actions require it. Valid requests exercise the routes with synthetic mail
  and substitute only the PostgreSQL action functions. The existing PostgreSQL
  integration test exercises actual actions, confirmation expiry/reuse, audit
  failure and rollback. This is automated API evidence, not a browser rehearsal;
  the broader all-route and other A5 criteria remain open.
  The same suite adds HTTP matrices for registration/sign-in options and
  verification, administrative session and logout, and both step-up routes.
  They cover signed-out, ordinary, Owner, Viewer, revoked and eligible accounts,
  origin and ordinary CSRF; the session-bound routes additionally cover an
  ordinary session alone, both admin expiry boundaries, a different ordinary
  session and admin CSRF. Successful verification uses a signed synthetic
  passkey, including a registered credential; logout is followed by replay of
  the old admin cookies, rejection and confirmation that the ordinary session
  survives. Existing tests separately exercise replay,
  challenge expiry, origin/RP validation and user verification. These are
  automated Server API checks, not browser or staging acceptance. The full A5
  criterion remains open until the route inventory and remaining evidence are
  reconciled.
  The registered Server API currently has 19 `/api/v1/admin/` routes. The
  [route inventory regression](../server/tests/test_admin_access.py) maps each
  registered path to its existing authorization test family and fails if the
  registered set changes without updating the mapping. This inventory does not
  itself prove every parameter or acceptance criterion; the page eligibility
  endpoint and Caddy navigation are covered separately by
  [admin page tests](../server/tests/test_admin_page.py). Review the mapping and
  outstanding evidence before closing the all-route criterion.
  On 2026-12-09 the route inventory was reconciled with the registered API
  endpoints and their test families. The separate page-eligibility regression
  was extended to reject both synthetic Owner and Viewer memberships without
  a platform assignment. A registration/sign-in request intentionally requires
  only an ordinary session and an explicit assignment: an admin session is
  created by that flow. A separate regression exercises a registered passkey
  sign-in after the previous administrative session reaches each expiry limit.
  Successful invitation creation and the transaction/audit effects of account
  actions are covered separately in the PostgreSQL rehearsal; the in-memory
  authorization matrices substitute those database functions. The API inventory
  guard checks route presence and test references, not individual parameter
  coverage. The complete local Server suite passed 821 tests with four skipped
  (PostgreSQL and Caddy unavailable locally). CI run `48379329566` passed all
  gates, including PostgreSQL and shipped Caddy, on revision `493f794`; Codex
  review completed with no findings on that revision. The additional
  expired-session sign-in coverage passed both cases locally; CI run
  `48380846695` passed all gates and Codex reviewed revision `75dab97` with no
  findings. This closes the current route-matrix criterion; new recovery routes
  must meet it too. Recovery and browser/staging acceptance remain separate.
- [ ] Test CSRF, stolen normal session without WebAuthn, replayed assertion,
  expired email confirmation, consumed recovery code and direct object-ID
  manipulation.
- [ ] Complete keyboard, screen-reader, mobile and browser acceptance without
  weakening the authentication boundary.
  On 2026-12-11 the operator confirmed that the previously discussed panel
  checks using keyboard and Windows Narrator, and passkey use in a Windows
  browser and on mobile, have already been performed. The dated evidence below
  records the specific earlier observations; the operator's clarification does
  not establish additional browser versions, device combinations or a complete
  release-wide accessibility matrix. Do not request repetition of these
  confirmed checks merely because this criterion remains open.
  The 2026-12-09 staging invitation rehearsal displayed a generic red error
  after a user-cancelled passkey prompt. The operator accepted this feedback
  for the administrator-only console on the same date; no message change is
  required. This acceptance does not close the wider accessibility or browser
  criteria, or the remaining A2/A5 authentication rehearsals.
  On 2026-12-07 a local Chrome rehearsal of the Server frontend in `3f536a2`
  at 390 pixels verified five sibling admin sections, separate incident and
  invitation controls, the synthetic single-IP flow and removal of controls
  at admin logout. In a separate staging mobile session on 2026-12-07 at
  revision `54a4ad4625ba21bae47ffdd154070c3e485d9aa4`, the browser listed
  minimized events and the operator matched the synthetic event through the
  bounded host listing. The initial session lacked the reveal control because
  the API setting was disabled. The later
  [staging rehearsal](#staging-security-incident-rehearsal) covers the successful
  mobile reveal and the updated panel layout. Wider keyboard, screen-reader
  and browser coverage remains open.
  On 2026-11-27, an automated local Chrome rehearsal of revision `956655a`
  used a virtual passkey and a disposable PostgreSQL `_test` database. It
  verified creation and clipboard copy, a prefilled registration form with the
  secret removed from the address bar, and rejection when the same link was
  reopened in the same tab after registration. It also verified passkey
  step-up, revocation of a second invitation and rejection of its link. The
  [staging creation rehearsal](#staging-invitation-creation-rehearsal) completed
  the functional browser path. On the same staging revision, the operator
  confirmed visible keyboard focus with Tab and Shift+Tab, opening and leaving
  the account directory by keyboard, and usable invitation controls in a
  narrow Chrome viewport. A Windows Narrator pass covered the invitation
  controls and navigation into and out of the account directory. On a physical
  iPhone, the operator reported registering a replacement passkey and opening
  the administrative session with Face ID. The operator confirmed that the
  account directory, account detail and invitation controls were usable in
  portrait orientation. Wider keyboard, screen-reader and device coverage
  remains open.
  On 2026-12-07 an automated local Chrome browser rehearsal used a disposable
  account, a virtual passkey and synthetic health reports. Anonymous access
  returned HTTP `404` and the health query returned `401` with only the
  ordinary session. After passkey sign-in, the Spanish console displayed the
  attention and stale states in a 390-pixel viewport, refreshed the reports,
  moved focus into the view and restored it on close. Ending the admin session
  hid the control. The later
  [staging operational-health rehearsal](#staging-operational-health-rehearsal)
  covered the mobile view with live reports. Screen-reader and wider keyboard
  and device coverage remain open.
- [ ] Rehearse enrolment, normal use, emergency revocation and audit verification
  in staging.

## 7. Staging and production infrastructure

### I1 — Staging host maintenance

- [x] Apply pending Ubuntu security updates in a documented maintenance window,
  perform the required reboot and verify SSH, firewall, Docker, Compose,
  systemd timers, API/web/worker health, external monitors and deep maintenance.
- [x] Record effective unattended-security-update and controlled-reboot policy.
- [x] Confirm only ports 22, 80 and 443 are public and record IPv4/IPv6 state
  after the reboot.

Evidence: the 2026-10-20 UTC maintenance window began from a clean checkout and
healthy revision `f306f30363358363d17d561268b548c2b908a8ff`. Verified backup
`bd4cabcb-edac-47a0-ab2c-c64fdbc7e595` contained all 436 artefacts, and the
pre-update deep check accounted for all 435 private objects. The host installed
35 package updates with zero removals or held packages, including Docker,
containerd, AppArmor, certificates and networking components, then rebooted at
19:14 UTC into Ubuntu 24.04.5 and kernel `6.8.0-147-generic`. Docker 29.9.1,
containerd 2.4.2 and Compose 5.6.0 recovered the database, API, email worker and
web service automatically. No package, boot-journal or systemd failure remained;
all six BOOKPILE timers were scheduled. Public live/readiness, Healthchecks and
the Sentry uptime monitor recovered. Sentry recorded one privacy-redacted email-
worker database connection error while Docker restarted at 19:10 UTC and no
later recurrence; it is accepted as a bounded maintenance interruption. The
post-reboot deep check again accounted for 435/435 objects with zero mismatch,
absence or orphan.

`unattended-upgrades` is enabled and active. APT refreshes package lists daily
and installs the configured Ubuntu base/security origins; `noble-updates`,
distribution upgrades and host reboots are not automatic. Required reboots are
performed manually in
an announced window only after a fresh verified backup, package simulation and
healthy pre-check, followed by the full I1 post-check recorded here.

The host retained IPv4 `31.70.142.191`, no global IPv6 address and no public
`AAAA` record. Host listeners and an independent workstation probe agreed that
TCP 22, 80 and 443 were reachable while 5432 and 8100 were closed/filtered; no
other public listener was present. Effective SSH policy remained public-key
authentication enabled with password and keyboard-interactive authentication
disabled.

Additional evidence: the 2026-11-21 UTC maintenance window began with verified
backup `25d0803a-c2c4-424a-8a03-03820b624c7f`, containing all 433 private
objects and a 263,670-byte database dump. The simulated and applied plan had no
held packages or removals: 24 packages were upgraded and six kernel packages
were added. Eleven phased `systemd`/`udev` updates were deliberately not forced.
Docker 29.10.0, containerd 2.4.2 and Compose 5.8.0 recovered the application at
revision `8681becd72a70be69f96a781e442d06ff324434f`; the controlled reboot at
10:35 UTC activated kernel `6.8.0-151-generic`. No reboot request or failed
systemd unit remained. All seven BOOKPILE timers were scheduled, all four D6
policies returned in enforce mode with the reviewed nftables rules, public
health and Healthchecks were green, normal login and mutation passed, and deep
reconciliation accounted for 433/433 objects without mismatch, absence or
orphan. Sentry grouped two handled email-worker connection failures at the
Docker restart and the host reboot; PostgreSQL was intentionally unavailable at
those instants, the durable outbox recovered, and no post-reboot recurrence was
observed.

### I2 — Reproducible production host

- [ ] Apply the checked-in idempotent host bootstrap to the production VPS from
  a supported clean Ubuntu 24.04 image; no manual undocumented package or
  configuration step is permitted.
- [ ] Compare package sources, Docker/Compose versions, users, permissions,
  firewall, networks, systemd units, log policy, directories and kernel/security
  update state with staging. Store a machine-readable difference report and
  resolve every unexplained difference.
- [ ] Provision production-only DNS/TLS, PostgreSQL, active-object bucket,
  backup bucket, SMTP credential, Sentry project, Healthchecks checks and
  application secrets. Prove staging credentials cannot reach them.
- [ ] Prove Local, CI and test configuration cannot resolve credentials or
  connect to production data services.

### I3 — Immutable promotion pipeline

- [ ] Make CI build API, web and backup images once per approved commit, scan
  them, generate an SBOM and publish immutable digest-addressed images to the
  selected private registry.
- [ ] Deploy those exact digests to staging and record the accepted release
  manifest. Production promotion consumes that manifest and never rebuilds.
- [ ] Implement production preflight, verified backup, explicit forward
  migration, service rollout, health/deep checks and automatic stop on failure.
- [ ] Implement configuration-first application rollback to the previous
  manifest. Database restoration remains a separately authorized disaster-
  recovery action; schema downgrade is never automatic.
- [ ] Rehearse a no-schema release, an additive-schema release, failed health
  rollout and application rollback in both staging and disposable production.
- [ ] Rehearse and schedule periodic Docker housekeeping before production.
  Set a local retention target in the range of 10–15 recent BOOKPILE
  revisions, counting each revision once across API, web and backup images.
  Always preserve images in use and the image sets required by the current
  release and its documented rollback, regardless of age. Set age and disk
  budgets for unused build cache. Preview the staging cleanup, measure disk
  use before and after, and verify that services are healthy and the rollback
  images remain available. Schedule the reviewed cleanup with safeguards
  against overlapping deployments, and keep persistent volumes and backup
  data outside its scope.

Staging evidence on 2026-11-27 at revision
`d7dd905d1cc42e1e1d74fbd839f91099429ba166`: the operator counted 39 other
BOOKPILE revisions with at least one local image. The one-off build-cache
cleanup reported 12.18 GB reclaimed, and the root filesystem showed 45% used
afterward. Image cleanup and periodic scheduling remain pending.

On 2026-12-07, a staging deployment attempt targeting `98db587` stopped
before application rollout when the off-site client failed while reading an
artefact during backup verification. The existing public revision remained
ready. A local regression recreated the SDK exception using a disposable
`503` response carrying an optional checksum header. With the compatibility
setting, the SDK retried the read, verified the intact artefact and rejected
different bytes without replacing the verified file. On 2026-12-07,
staging readiness reported `e26dfd679768541196136f026e6e566d0ced6a0b`
with database and private objects ready. The operator separately ran
verification with the new backup image against the backup referenced by the
deployment marker. It returned `verified: true` for 434 artefacts (the
database and 433 objects). The transient `503` retry itself was exercised
by the local automated fixture.

### I4 — Data separation and portability

- [ ] Prove deployment changes code/images/configuration only: create production
  data, promote a later staging-approved release and verify every production
  account, library, book, reading and object checksum remains unchanged.
- [ ] Export one entirely synthetic library from staging and import it into a
  distinct synthetic production account using the normal portable-ZIP flow;
  verify counts, checksums, identity mapping and isolation.
- [ ] Before opening production, destroy and recreate the production database
  and object namespace after acceptance testing, apply migrations to an empty
  database and prove zero accounts, invitations, libraries, books, sessions,
  jobs and private objects. Staging synthetic data is not copied or deleted.

## 8. Capacity and reliability evidence

This section is a **production blocker**. The private-beta acceptance envelope
is 50 invited accounts, 10 concurrent active users, 25,000 books and 5,000
private images.

- [ ] Generate a reproducible synthetic dataset matching the envelope without
  using personal staging data.
- [ ] Measure API latency, PostgreSQL connections/locks, worker queue age, CPU,
  peak resident memory, disk/inodes and object traffic during login, catalogue,
  map, cover, import and export workloads.
- [ ] Pass the envelope with zero unexpected `5xx`, zero integrity failures,
  no pool exhaustion, host memory below 80%, root disk below 70%, p95 ordinary
  reads below one second and p95 ordinary mutations below two seconds.
- [ ] Measure backup and restore at the envelope; retain RPO at or below 24
  hours and RTO at or below four hours.
- [ ] Configure alert thresholds below measured failure points and prove warning,
  critical and recovery delivery.
- [ ] Record monthly provider cost and storage/traffic headroom at the envelope.

## 9. Security maintenance and dependencies

- [ ] Review every open Dependabot PR against release notes, lockfile changes,
  compatibility and CI; merge accepted updates through normal review.
- [ ] Reach zero applicable critical or high GitHub security alerts. Record an
  owner, rationale and review date for every accepted exception; unresolved
  exploitable high/critical findings block production.
- [ ] Generate and retain dependency and container vulnerability reports for
  the exact production release manifest.
- [ ] Document monthly dependency review and emergency security-patch procedure.

## 10. Policies, legal text and user documentation

This section is a **production blocker**.

- [ ] Publish the 100 MB beta entitlement, what counts toward it, behaviour at
  the hard limit and the operator-controlled mechanism for future tiers.
- [ ] Publish backup scope, 29-day operational retention, recovery limitations
  and the distinction between operational backup and user portable export.
- [ ] Publish export/portability instructions and test them against the released
  interface.
- [ ] Publish account/library deletion, 48-hour recovery and permanent-cleanup
  behaviour. Name exactly which authenticated role may cancel a pending shared-
  library deletion and prove the published rule matches direct API tests.
- [ ] Publish privacy information covering controller/contact, purposes, legal
  bases, data categories, processors/subprocessors, EU locations, retention,
  security-event/IP use, international transfers if any and data-subject rights.
- [ ] Publish terms of use, acceptable-use/abuse rules, support and security
  contact, copyright/licensing and service limitations.
- [ ] Implement and record every required consent or acknowledgement with
  version, timestamp and withdrawal/update handling; do not use bundled consent
  where it is not legally appropriate.
- [ ] Review all public text against the implemented behaviour and provider
  contracts; record the review date and reviewer.

## 11. Final acceptance

- [ ] Run invitation, registration, verification, login/logout, password reset,
  deletion recovery and session-revocation journeys.
  Include the private suspension and reactivation notices and the review reply address. The
  password-reset page gives its usual generic response. A suspended account
  receives the notice again with a per-account resend cooldown.
  On 2026-12-07, staging completed the guarded deployment of
  `f0d92ad7265ad4fd418e492c4101f9f1964a3660` after a fresh backup passed
  verification on retry. External readiness confirmed that revision.
  The operator received the suspension notice with the correct reason, replied
  to the configured review address and confirmed receipt through forwarding.
  The password-reset page displayed its generic response and sent another
  suspension notice. The operator then confirmed reactivation and receipt of the
  separate notice. The initial two reactivation attempts returned HTTP `409`
  after successful passkey verification and separate code requests. The third
  attempt succeeded. The specific cause of the conflicts remains unresolved.
  On 2026-12-11 the operator chose not to prioritize investigation of these
  internal-console observations now. This does not establish their cause or
  close the broader account-journey acceptance criterion.
  The resend cooldown and sign-in link target were checked automatically.
  The operator confirmed that the staging audit verifier completed with
  `Result=success` and `ExecMainStatus=0` after the rehearsal.
- [ ] Record and verify the effective invitation, verification, password-reset,
  normal-session, remembered-session, deletion-recovery and admin-confirmation
  expiry periods against configuration, UI/email copy and boundary-time tests.
- [ ] Run a ten-language matrix covering preference change, reload, fresh
  browser, second device, auth links, email subjects/bodies, dates, numbers,
  accessibility names and mobile layout. The already accepted implementation
  remains closed; this is release-candidate regression evidence.
- [ ] Run import, export, restore, Owner/Viewer and concurrent-user journeys.
- [ ] Pass current Chrome, Firefox and Safari on desktop and mobile/tablet where
  available; record exact versions and exceptions.
- [ ] Pass mobile installation acceptance: install/add BOOKPILE to the home
  screen from current Android Chrome and iOS Safari, launch it from the icon,
  authenticate, retain the selected language, navigate catalogue and map, then
  deploy a newer compatible build and prove the installed entry is not stranded
  on stale assets. Document that the beta requires connectivity and makes no
  offline-availability promise.
- [ ] Pass keyboard-only use, visible focus, semantic labels, contrast and a
  basic screen-reader journey for authentication, catalogue, map and admin.
- [ ] Rehearse final production deployment, application rollback, total-host
  recovery and provider export with synthetic data.
- [ ] Confirm external monitoring, email reputation and bounce/failure visibility.

## 12. Phase 9G and private-beta opening

- [ ] Reconcile every active runbook and ADR with this plan; no active document
  may claim a conflicting quota, provider, domain, status or release gate.
- [ ] Verify every task in sections 4 through 12 is complete. No exception may
  be inferred from the absence of a local **production blocker** label.
- [ ] Record the exact production release manifest, SBOM, migration revision,
  provider inventory, costs, unresolved low-risk limitations and rollback
  references.
- [ ] Confirm production contains no synthetic users, invitations, libraries,
  books, sessions, jobs or objects.
- [ ] Implement, document and rehearse the SSH host-side creation procedure for
  `ramafoz`, the first production administrator, using synthetic accounts in a
  disposable environment for rehearsal. The existing `platform-admin` command
  assigns roles to an existing account; it does not create one. After the
  authorized production procedure creates the active, verified `ramafoz`
  account, use the approved offline procedure to assign `SYSTEM_ADMIN` explicitly
  and enrol the production passkey. Verify the audit record and administrative
  access before `GO`. The platform role grants no library membership or private
  library access. Account creation and host changes require explicit production
  authorization; this plan does not authorize them.
- [ ] Record an explicit signed go/no-go decision. Only `GO` authorizes creation
  of the first real invitation.

## 13. Post-beta work, not release blocking

Every item here is intentionally non-blocking for the invitation beta. An
evaluation task closes only with a committed decision record that says
`ACCEPTED` or `REJECTED`, names the evidence and, when accepted, creates the
implementation task in this section.

### P1 — Local maintenance and cross-edition physical parity

- [ ] Add Local interface localization in an isolated maintenance branch while
  preserving the English-only `v1.0.0` artifact; pass clean-install, backup,
  restore and desktop/mobile language acceptance before releasing it.
- [ ] Backport the accepted Server physical-geometry behaviour to Local using a
  verified ZIP, isolated worktree, additive rehearsed SQLite migration and the
  active geometry specification; never test against the populated Local data.
- [ ] Publish Local manual-recovery and safe-backup-storage instructions and
  rehearse them against an isolated installation.
- [ ] Group the BOOKPILE Local Windows scripts from the repository root in a
  dedicated directory (unscheduled Local maintenance). Verify installation,
  Start/Stop shortcuts and maintenance commands from a checkout and a freshly
  extracted release ZIP. This task is outside the Server production gates.
- [ ] Evaluate realistic supported-PILE tilt in both Local and Server with two
  contact points, rotated rendering, transformed hitboxes and collision rules;
  close with an accepted or rejected cross-edition geometry decision and
  prototype evidence.

### P2 — Capture and bibliographic enrichment

- [ ] Implement multi-source ISBN enrichment for Local and Server: normalize
  candidates from every configured provider, preserve provenance, display
  conflicts, merge genuine contributor roles without duplication and require
  explicit field-level review before saving.
- [ ] Evaluate continuous live barcode scanning over a trusted HTTPS/installable
  capture path. The prototype must stop camera streams, debounce repeated codes
  and retain typed ISBN/photo scanning as fallbacks; record `ACCEPTED` or
  `REJECTED` with mobile evidence.
- [ ] Evaluate advanced OCR only after measuring the current OCR workflow.
  Record accuracy, latency, supported devices and maintenance cost, then record
  `ACCEPTED` or `REJECTED`; no implementation follows without acceptance.
- [ ] Audit Local and Server parity for edition language versus original work
  language and ordered contributor roles. Implement every missing schema,
  details/edit/search/import/export and ISBN-review path, with lossless migration
  evidence in both editions.
- [ ] Inventory every user-visible bibliographic or domain vocabulary in Local
  and Server before adding further one-off translations. At minimum classify
  contributor roles, edition/original languages, genres, formats/bindings,
  reading and loan states, and physical-map terminology as either controlled,
  recognized free text or wholly user-authored text. Record the canonical
  source, ownership, editability, import/export representation and localization
  policy for each value; personal names and other user-authored prose must never
  be machine-translated merely because the interface locale changes.
- [ ] Implement one lossless semantic-localization mechanism for the recognized
  vocabularies, beginning with contributor roles and book languages and later
  admitting genres only after the genre taxonomy is frozen. A recognized value
  must have a stable canonical code plus labels in all ten launch languages and
  must change its displayed label immediately when the interface locale changes.
  Unknown, misspelled, historical, ambiguous or custom values must remain valid:
  preserve and display the user's original text in every locale without silently
  correcting it, inventing a code, rejecting it or showing a warning. Migration,
  search, filters, ISBN review, import/export and Local/Server round trips must
  preserve both recognized semantics and literal fallbacks without data loss.

### P3 — Rich metadata and discovery

- [ ] After the active defensive-security and authorization release blockers
  are closed, add composable advanced catalogue filters for physical location:
  bookcase, shelf and container. Options must be library-scoped and dependent
  (a shelf belongs to the selected bookcase and a container to the selected
  shelf), combine correctly with existing search, sorting and pagination, and
  preserve the existing Owner/Viewer map-visibility boundary.
- [ ] Add contextual “view in catalogue” links to the map inspection panels
  that currently show an individual book or the books in a selected container.
  The destination must open the catalogue with the corresponding physical-
  location filter applied, without exposing location identifiers from another
  library or granting map information to catalogue-only Viewers.
- [ ] Add structured subjects with versioned import/export and searchable,
  editable Local/Server projections.
- [ ] Replace interim free-text genre storage with structured genres through a
  lossless migration that preserves every existing value and exposes unresolved
  values for review. Freeze and version the accepted genre taxonomy before this
  implementation, then use the shared semantic-localization mechanism from P2;
  unresolved or custom genres remain literal fallbacks rather than invalid data.
- [ ] Add free-form tags with normalization, search, import/export and privacy-
  safe Server ownership semantics.
- [ ] Add an optional personal rating owned by the reader, never shared as
  library metadata; cover Local/Server migration, import/export and privacy.
- [ ] After ratings exist, add personal-rating map colouring with an accessible
  legend and missing-data state.
- [ ] Implement near-match suggestions only after committing a normalization
  strategy for free-text language and genre values; prove that suggestions do
  not silently rewrite metadata.
- [ ] Evaluate optional physical-move history with retention, storage and
  privacy costs; record `ACCEPTED` or `REJECTED` and, if accepted, add a separate
  implementation task.

### P4 — Later product policy

- [ ] Observe beta storage usage before defining paid plans. Record an accepted
  entitlement/tier decision; different byte limits and plan codes must not
  change library ownership semantics.
- [ ] Evaluate username-discovery opt-out with search-abuse and privacy evidence;
  record `ACCEPTED` or `REJECTED` before changing discovery.
- [ ] Consider friendship, blocking and public catalogues only after an accepted
  moderation, reporting and privacy design.
- [ ] Consider German, Japanese, Dutch, Greek, Arabic and Korean; each language
  requires the full launch-language contract and Arabic requires an RTL audit.
- [ ] Clean old merged branches while preserving branches with unique commits,
  open PRs and `release/local-v1`.

## 14. Execution order

The following implementation phases order the existing Server gates; they do
not create a second checklist or renumber the historical product phases 1-8
and Phase 9G. Completion remains recorded only in sections 4-12. Local work
and the product extensions in section 13 remain outside the Server beta gate.

As of 2026-12-08, `main` at `5517eaa` contains the accepted defensive programme,
the completed Owner/Viewer audit, A1/A3 foundations, D3-L/A4 incident acceptance
and the first A5 incident-route matrix. The console is functionally advanced,
but A2, A4's prohibited-capability check and A5 still have open criteria.
The production platform and release-readiness gates below remain open. Merged
code is not evidence of deployment: the last recorded panel staging revision
is `d06987e`, and its temporary assignment remains for pending rehearsals.

### Implementation phase 1 — Complete the console route matrix

Reconcile the registered admin routes, including authentication and logout,
against the existing route-family tests described in
[A5](#a5--console-acceptance). The account-action and authentication matrices
have been added since this phase was written. Review the route inventory and
its mapping, including the page eligibility boundary, before deciding whether
the all-route criterion has sufficient evidence. Reuse the PostgreSQL atomic
audit tests and distinguish HTTP authorization evidence from database and host
guarantees. Use synthetic records and disposable `_test` databases. Preserve
the accepted incident matrix and keep redesign/date-format work separate.

### Implementation phase 2 — Finish strong authentication and recovery

Complete the open [A2](#a2--strong-authentication) obligations in separate,
reviewable changes: one-time hashed recovery codes and offline custody,
recovery-use revocation/audit/alerting, destructive-action step-up coverage,
the remaining operator-email confirmation cases, and recovery/step-up rate
limits and alerts. Existing account-action confirmation and passkey code must
be extended only where evidence shows a gap. Cover expiry, reuse, concurrent
consumption and audit failure with the affected route/PostgreSQL gates before
claiming closure. Recovery is a dedicated security change, not part of the
phase 1 authorization-only PR.

### Implementation phase 3 — Accept and close the administrative console

Complete [A4](#a4--allowed-console-capabilities)'s prohibited-capability review
and the remaining A5 keyboard, screen-reader, mobile and browser journeys.
Rehearse enrolment, normal operation, emergency revocation and audit
verification in staging using the runbook. The operator has deferred immediate
investigation of the unresolved reactivation `409` observations in section 11;
do not infer their cause from the later successful attempt. Keep automatic test results separate from browser
and installed-host evidence. Retain the temporary staging assignment until
the panel rehearsals finish, then perform the explicitly authorized runbook
closeout. Exit requires the remaining section 6 criteria, not merely green CI.

### Implementation phase 4 — Build the production delivery path

Implement [I2-I4](#i2--reproducible-production-host): reproducible host setup,
independent production services and credentials, immutable scanned images with
SBOM and release manifest, promotion of the exact accepted staging digests,
preflight/backup/migration/health checks and application rollback. Include
guarded Docker housekeeping and its rehearsal. Prove releases preserve
production data and that portable-ZIP import remains a separate authorized
user operation. Host changes, deployments, recovery and destructive cleanup
require explicit operator authorization; this plan grants none. Complete the
documented synthetic-data cleanup before opening production, not by cloning
staging or erasing data as a side effect of deployment.

### Implementation phase 5 — Produce release-readiness evidence

Complete sections [8](#8-capacity-and-reliability-evidence),
[9](#9-security-maintenance-and-dependencies) and
[10](#10-policies-legal-text-and-user-documentation): measure the 50-account,
10-concurrent-user, 25,000-book and 5,000-image envelope, backup/restore targets,
alerts and costs; review dependencies and scan the exact release; publish
behaviour-matched policies, privacy/terms, support and required acknowledgements.
Dependency maintenance and document preparation can proceed alongside earlier
phases, but do not substitute for measurements on the release candidate or
the required policy review. No current alert count or capacity result is
assumed without evidence.

### Implementation phase 6 — Final acceptance and private-beta opening

Complete [section 11](#11-final-acceptance)'s end-to-end account, library,
portability and concurrent-user journeys, effective expiry checks, ten-language
regression, desktop/mobile browser and accessibility matrix, home-screen
installation/update checks, monitoring and recovery rehearsals. Then execute
[Phase 9G](#12-phase-9g-and-private-beta-opening): reconcile documentation,
verify every section 4-12 gate, record the exact release and rollback evidence,
prove absence of synthetic production data, rehearse the SSH account-creation
procedure with synthetic data, create the first production administrator
`ramafoz` through the separately authorized host procedure, assign the platform
role and enrol its passkey, and record the explicit signed `GO`/`NO-GO`. Only `GO` permits the first real
invitation. Post-beta product additions remain in section 13.

## 15. Legacy-roadmap disposition

The unchecked items from `old/TODO-legacy-2026-10-18.md` have the following
complete disposition. This table is an audit trail, not another task list.

| Legacy item | Authoritative disposition |
| --- | --- |
| Multilingual Local and Server interfaces | Server implementation accepted in section 3; release regression in section 11; Local work in P1. |
| Server-to-Local visual/geometry parity | Active specification plus P1. |
| Manual recovery and safe backup documentation | P1. |
| Multi-source ISBN enrichment | P2. |
| Continuous barcode scanning | P2 evaluation. |
| Advanced OCR | P2 evaluation. |
| Original/edition language, contributor-role parity and localized vocabularies | P2 parity audit plus the shared semantic-localization inventory and implementation; structured genres join only after their taxonomy is frozen. |
| Server canonical geometry | Completed baseline; Local backport in P1. |
| Supported PILE tilt | P1 evaluation. |
| Subjects, structured genres, tags and ratings | P3. |
| Rating map colouring | P3, ordered after ratings. |
| Near-match normalization/suggestions | P3. |
| Physical-move history | P3 evaluation. |
| Remaining multi-user decisions | Beta decisions are fixed in section 2 or covered by sections 4-12; discovery and monetization remain in P4. Portable exports are streamed and are not retained as user snapshots during the beta. |
| Viewer-safe authorization for every domain | Section 5. |
| Friendship, blocking and public catalogues | P4. |
| Phase 9 and 9G | Sections 4-12. |
| Server internationalization | Accepted baseline plus section 11 regression. |
| Production providers/adapters | Section 7. |
| Authorization checks | Section 5. |
| Platform administration | Section 6 and ADR 0017. |
| Defensive security | Section 4. |
| Storage, backup, deletion and export policies | Section 10. |
| Deployment and rollback | Section 7. |
| Responsive/accessibility/browser and mobile-installation acceptance | Section 11. |
| Terms, privacy and consent | Section 10. |
