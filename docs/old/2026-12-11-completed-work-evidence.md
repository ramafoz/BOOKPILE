# Historical completed-work detail

Archived from the master work plan on 2026-12-11 to keep the live plan concise.
These descriptions are historical evidence, not current status or operating
instructions. The [master plan](../BOOKPILE_MASTER_WORK_PLAN.md) is the sole
source of current status. Addresses and opaque identifiers are redacted; the
original record remains in Git.

## Completed 01

Historical section: 3. Accepted baseline

- [x] BOOKPILE Local v1 is independently tagged, distributable and recoverable.

## Completed 02

Historical section: 3. Accepted baseline

- [x] Server phases 1-8 are implemented, including identity, tenancy,
  Owner/Viewer roles, private covers, map, readings, loans, quota, deletion,
  Local ZIP import and portable Server export.

## Completed 03

Historical section: 3. Accepted baseline

- [x] The ten launch languages are implemented and manually accepted. The
  owner has accepted language switching, translated interface behaviour and
  staging use; internationalization implementation is closed.

## Completed 04

Historical section: 3. Accepted baseline

- [x] Staging is HTTPS-deployed with PostgreSQL, private object storage,
  transactional email, monitoring, scheduled maintenance and deep integrity
  checks.

## Completed 05

Historical section: 3. Accepted baseline

- [x] Phase 9D is closed: encrypted backups, restore, 29-day retention and
  exact-version permanent expiry are proven.

## Completed 06

Historical section: 3. Accepted baseline

- [x] Staging deployment performs preflight, optional/normal backup, immutable
  revision tagging, explicit migration, service recreation, public health
  checks, deep checks and assisted application rollback information.

## Completed 07

Historical section: 3. Accepted baseline

- [x] Defensive D1 inventory, D2 trusted client identity and the implemented D3
  privacy-minimized request logging/scanner responses are accepted.

## Completed 08

Historical section: 3. Accepted baseline

- [x] Costly-operation limits and renewable fenced leases are enforced for
  import preflight, import consolidation and portable export by user and
  library. Observe/enforce rehearsals and normal use passed at revision
  `6495d21b492dbdcaa55bf6aca0e00cf45483887e`.

## Completed 09

Historical section: 3. Accepted baseline

- [x] The general `/api/*` IP ceiling is enforced in staging at revision
  `b3700d2882fcde5c08a0ea69e585529880eaec06`. Observe and enforce rehearsals,
  privacy checks, excluded traffic, concurrent-worker decisions, normal use and
  the deep operational check passed on 2026-10-18.

## Completed 10

Historical section: D3-L — Log retention and safe investigation

- [x] Define one retention table covering Caddy edge events, application
  request events, security events, journald, Sentry and immutable admin audit.
  The table records fields retained, purpose, exact duration, deletion method,
  access role and legal-policy reference.

## Completed 11

Historical section: D3-L — Log retention and safe investigation

- [x] Configure strict time-based expiry for the active Caddy log. Prove with a
  disposable dated fixture that records older than the configured duration are
  absent after rotation while newer records remain readable.

## Completed 12

Historical section: D3-L — Log retention and safe investigation

- [x] Bound journald by both time and disk use; capture `journalctl --disk-usage`
  and effective configuration before and after a controlled service restart.

## Completed 13

Historical section: D3-L — Log retention and safe investigation

- [x] Verify that no retained event contains cookies, authorization headers,
  CSRF values, reset/invitation tokens, request bodies, email content, object
  keys or catalogue data.

## Completed 14

Historical section: D3-L — Log retention and safe investigation

- [x] Implement and test the host-only raw-evidence access boundary.
  `bookpile-raw-evidence-access.py` is fixed to the minimized D6 source, root
  execution, a maximum 15-minute window and at most 20 normalized results. It
  has no source-path, IP-search or output-file argument. Listing omits client
  addresses; revealing requires the keyed opaque ID of exactly one retained
  event. An immutable `attempted` record must succeed before the source is even
  opened and an immutable `succeeded` record must succeed before output; audit
  failure therefore discloses nothing. Installation remains conditional on the
  A3 insert-only audit recorder; staging now satisfies that prerequisite.

## Completed 15

Historical section: D3-L — Log retention and safe investigation

- [x] Rehearse the host procedure against retained staging evidence through the
  installed A3 recorder. The bounded list omitted client addresses and the
  reveal selected exactly one retained event by its keyed opaque identifier;
  attempted and succeeded rows were committed before disclosure.

## Completed 16

Historical section: D3-L — Log retention and safe investigation

- [x] Test the A4 console's mediated reveal of one retained client-IP field from
  one normalized security event. It must require operator, reason, incident,
  timestamp and result in the immutable audit, and permit no raw-log access,
  bulk IP listing, arbitrary search or export.

Evidence: retention policy, redaction tests and staging rehearsals; host command
revision `55953a7` and retention policy revision `a40add2`. The
[mediated console rehearsal](../BOOKPILE_MASTER_WORK_PLAN.md#staging-security-incident-rehearsal) and
[historical detail](2026-12-11-defensive-evidence.md#d3-l-evidence) are retained.

## Completed 17

Historical section: D4-G — General API IP ceiling

- [x] Change `BOOKPILE_SERVER_GENERAL_API_LIMIT_MODE` from `observe` to
  `enforce` in staging and recreate only the API.

## Completed 18

Historical section: D4-G — General API IP ceiling

- [x] In a fresh fixed window, run a bounded 650-request rehearsal and prove
  that requests through the threshold retain their normal response, excess
  requests return generic `429` with `Retry-After`, exactly one
  `rate_limit_blocked` event is emitted and no raw IP is stored in the bucket or
  event.

## Completed 19

Historical section: D4-G — General API IP ceiling

- [x] Complete normal login, catalogue, cover and map use after the rehearsal;
  prove `/health/live`, `/health/ready`, frontend and static assets are not
  counted; run the deep operational check.

## Completed 20

Historical section: D4-G — General API IP ceiling

- [x] Exercise two API workers concurrently and prove that their combined
  decisions cannot exceed the configured shared threshold.

Evidence: staging enforcement at `b3700d2`, concurrent-worker regression,
normal use and deep check. [Historical detail](2026-12-11-defensive-evidence.md#d4-g-evidence).

## Completed 21

Historical section: D4-M — Authenticated and library mutation ceilings

- [x] Implement a PostgreSQL-backed `240/15 minutes` ceiling per authenticated
  user for state-changing API operations, independently configurable as
  `off/observe/enforce`.

## Completed 22

Historical section: D4-M — Authenticated and library mutation ceilings

- [x] Implement a PostgreSQL-backed `600/15 minutes` ceiling per authorized
  library for state-changing operations. An unauthorized or nonexistent
  library identifier must not consume a library bucket.

## Completed 23

Historical section: D4-M — Authenticated and library mutation ceilings

- [x] Prove atomic decisions across two workers, fixed-window reset,
  `Retry-After`, generic `429`, fail-closed generic `503`, HMAC key privacy and
  independent rollback switches.

## Completed 24

Historical section: D4-M — Authenticated and library mutation ceilings

- [x] Prove in one correlated rehearsal that two users behind one IP receive
  independent user decisions, two co-Owners in one library receive one shared
  library decision, and both users' requests consume the same IP bucket.

Evidence: observe/enforce rehearsals at `f306f30`, concurrent-worker and
shared-IP tests, normal use and deep check; both policies are enforced in
staging. [Historical detail](2026-12-11-defensive-evidence.md#d4-m-evidence).

## Completed 25

Historical section: D4-S — Specific operation ceilings

- [x] Add the authorized-library bibliographic lookup ceiling of `360/hour`
  alongside the existing client-IP and user controls.

## Completed 26

Historical section: D4-S — Specific operation ceilings

- [x] Add the authorized-library cover-upload ceiling of `120/hour` alongside
  the existing `30/hour/user` control.

## Completed 27

Historical section: D4-S — Specific operation ceilings

- [x] Add rearrangement preview/apply observation at `120/minute/user` and
  `240/minute/library`; enforce only after automated normal interaction remains
  below 25% of both thresholds.

## Completed 28

Historical section: D4-S — Specific operation ceilings

- [x] Prove that rejected lookups, uploads and rearrangements leave no database
  or object residue and return only generic policy responses.

Evidence: focused tests, staging blocking rehearsals and normal workflows.
[Historical detail](2026-12-11-defensive-evidence.md#d4-s-evidence).

## Completed 29

Historical section: D4-O — Abandoned private-object recovery

- [x] Implement a dry-run command that lists only private objects absent from
  committed metadata, older than a configured grace period and not protected
  by an active import/export lease or in-flight job.

## Completed 30

Historical section: D4-O — Abandoned private-object recovery

- [x] Make deletion opt-in, bounded per run, exact-key based and auditable. A
  database or lease decision failure must stop deletion.

## Completed 31

Historical section: D4-O — Abandoned private-object recovery

- [x] Run dry-run against staging, inject one disposable orphan, prove detection
  without touching any expected object, delete only the disposable orphan and
  pass deep reconciliation.

## Completed 32

Historical section: D4-O — Abandoned private-object recovery

- [x] Keep the accepted 24-hour/25-object cleanup in persistent `enforce` mode
  under the hourly systemd timer and record a successful scheduled-path run.

## Completed 33

Historical section: D4-O — Abandoned private-object recovery

- [x] Install the distinct external hourly-maintenance dead-man switch, prove a
  success ping and operator notification test, and retain daily deep
  reconciliation as the non-zero orphan-backlog alert.

## Completed 34

Historical section: D4-O — Abandoned private-object recovery

- [x] Document and prove the independent disable switch: setting only
  `BOOKPILE_SERVER_PRIVATE_OBJECT_ORPHAN_CLEANUP_MODE=off` stops orphan recovery
  without disabling unrelated maintenance.

Evidence: staging injection, cleanup, maintenance and deep checks. The 24-hour
grace and 25-object batch policy is enforced in staging.
[Historical detail](2026-12-11-defensive-evidence.md#d4-o-evidence).

## Completed 35

Historical section: D5 — Aggregate detection and alerting

- [x] Produce aggregate metrics for `429`, `503`, lease conflicts, scanner
  probes, temporary bans, repeated validation failures and `5xx`, labelled by
  policy/scope/revision but never by raw identity or request content.

## Completed 36

Historical section: D5 — Aggregate detection and alerting

- [x] Define exact warning and critical thresholds, alert destination, grouping
  window, recovery notification and owner for every metric.

## Completed 37

Historical section: D5 — Aggregate detection and alerting

- [x] Trigger one disposable warning and one disposable critical alert in
  staging; prove delivery, deduplication and recovery without exposing private
  data.

## Completed 38

Historical section: D5 — Aggregate detection and alerting

- [x] Label every `/health/ready` `503` with exactly one bounded dependency
  scope: `readiness_database`, `readiness_private_objects` or
  `readiness_database_private_objects`. Version the new request-log contract;
  reject missing labels from that version plus unexpected or out-of-context
  labels, while accepting unversioned evidence from the previous image only as
  `readiness_legacy_unknown`. Never retain exception text, endpoint or
  credentials. Deploy and prove each synthetic failure independently before
  acceptance.

## Completed 39

Historical section: D5 — Aggregate detection and alerting

- [x] Expose the same sanitized aggregates in the `SYSTEM_ADMIN` console.
  The Server operational-health view reads the existing collector's seven
  15-minute totals and the fixed readiness `503` breakdown. Automated
  [report tests](../../server/tests/test_console_health.py) verify that fields
  outside the console contract are dropped and expired totals are withheld.
  The [staging operational-health rehearsal](../BOOKPILE_MASTER_WORK_PLAN.md#staging-operational-health-rehearsal)
  confirmed publication by the scheduled collector and display of all seven
  totals and the fixed readiness breakdown. The latest published report
  matched all seven totals for the same window in the installed collector's
  output. A retained window with one scanner probe also matched all seven
  totals when projected by the installed publisher into a temporary report.
  After installing the wrapper, a disposable fixture confirmed delivery,
  deduplication and recovery on both staging alert channels.

Evidence: metric catalogue, synthetic alert/recovery receipts, staging
readiness diagnostics and console rehearsal. [Historical detail](2026-12-11-defensive-evidence.md#d5-evidence).

## Completed 40

Historical section: D6 — Edge defence before Python

- [x] Make Caddy emit mutually exclusive fixed labels `health_class=live`,
  `health_class=ready` and `health_class=other`, deleting original URI and query
  data; prove one fixture cannot match two classes.

## Completed 41

Historical section: D6 — Edge defence before Python

- [x] Rehearse the public health policies independently in dry-run: more than
  `120 /health/live` requests from one validated client IP in 60 seconds and
  more than `30 /health/ready` requests in 60 seconds must produce separate,
  correctly attributed decisions. Neither rehearsal may count the other health
  class, and the internal Docker liveness probe must bypass the public policy.

## Completed 42

Historical section: D6 — Edge defence before Python

- [x] For each public health policy, record an explicit `ENABLE` or `REJECT`
  decision after validating normal external-monitor frequency and failure
  behaviour. An `ENABLE` decision must prove its configured temporary ban,
  expiration, restart persistence and monitor recovery. A `REJECT` decision
  must name the compensating control, retained alert and explicit owner
  approval; silence or an unbounded public endpoint is not a decision.

## Completed 43

Historical section: D6 — Edge defence before Python

- [x] Expose only Caddy's minimized security-event log through a dedicated host
  directory readable by the host defence service and inaccessible to the web
  application.

## Completed 44

Historical section: D6 — Edge defence before Python

- [x] Install the persistent observation-only Fail2ban foundation with separate
  `live` and `ready` jails, a persistent database, aggregate privacy-safe
  lifecycle events and independently verified disable/re-enable procedures.
  Prove that normal and emergency disable paths leave no active observation
  jail and never create or alter a BOOKPILE firewall policy.

## Completed 45

Historical section: D6 — Edge defence before Python

- [x] Install a persistent Fail2ban/nftables BOOKPILE policy with a persistent
  database and an independent enable/disable procedure.

## Completed 46

Historical section: D6 — Edge defence before Python

- [x] Run scanner detection in dry-run for at least 24 hours. A controlled 60
  scanner probes/minute fixture must be detected with the validated client IP
  and must not block traffic.

## Completed 47

Historical section: D6 — Edge defence before Python

- [x] Enable only the 10-minute high-confidence scanner ban; prove ban,
  expiration, service restart persistence and emergency unban from the IONOS
  console.

## Completed 48

Historical section: D6 — Edge defence before Python

- [x] Observe the `1,200 requests/minute/IP` edge-volume signal for seven days
  before deciding whether to enable its 10-minute ban. The staging decision is
  `ENABLE`, subject to the separately reviewed, reversible activation gate
  and real-ban rehearsal documented below.

## Completed 49

Historical section: D6 — Edge defence before Python

- [x] Keep authentication and ambiguous API `401/404/422` signals alert-only.
  The completed Owner/Viewer audit and malformed-input baseline do not justify
  an IP ban: authentication failures and validation errors can be legitimate,
  several users can share one address, and a route-safe `404` is deliberately
  ambiguous. D5 may aggregate and alert on these outcomes, but D6 must not feed
  them to Fail2ban or nftables.

## Completed 50

Historical section: D6 — Edge defence before Python

- [x] Reject public IPv6 for the beta. Staging has no global IPv6 address and
  the public origin has no `AAAA` record. Equivalent, independently rehearsed
  IPv6 sets and rules remain a hard prerequisite for any future enablement;
  assigning global IPv6 before that work must fail the D6 host checks.

Evidence: configuration, distinct health fixtures and decisions, dry-run counts,
ban/unban/restart transcript and health-monitor continuity.

The alert-only and IPv6 decisions above close D6 without claiming unsupported
IPv6 enforcement. **D6 is complete for the IPv4-only beta architecture.**

Historical D6 implementation and staging evidence is retained in the
[archived evidence record](2026-12-11-d6-evidence.md). Current acceptance
and applicable safeguards are the checked criteria above.

## Completed 51

Historical section: D7 — Defensive regression harness

- [x] Automate normal navigation, API burst, scanner paths, forged forwarding
  headers, fixed-window expiry, lease loss, slow/disconnected exports, multiple
  users per IP, multiple Owners per library, unauthorized IDs and secret
  redaction.

## Completed 52

Historical section: D7 — Defensive regression harness

- [x] Cover IPv4, IPv4-mapped IPv6 and native IPv6 parsing even while public
  IPv6 remains disabled.

## Completed 53

Historical section: D7 — Defensive regression harness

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

## Completed 54

Historical section: 5. Owner/Viewer authorization audit

- [x] A1: Cross-library access with two Owners, two differently scoped Viewers and unrelated libraries.

## Completed 55

Historical section: 5. Owner/Viewer authorization audit

- [x] A2: Catalogue, contributors, metadata and private covers for Owner and both Viewer scopes.

## Completed 56

Historical section: 5. Owner/Viewer authorization audit

- [x] A3: Personal readings, perspectives, custody, statistics and loans; protect borrower and private notes.

## Completed 57

Historical section: 5. Owner/Viewer authorization audit

- [x] A4: Physical hierarchy, map visibility and rearrangement authorization.

## Completed 58

Historical section: 5. Owner/Viewer authorization audit

- [x] A5: Invitations and membership lifecycle, including stale/concurrent requests and final-Owner protection.

## Completed 59

Historical section: 5. Owner/Viewer authorization audit

- [x] A6: Local ZIP and Server import/export, cross-library jobs, identity mapping and failed-import residue.

## Completed 60

Historical section: 5. Owner/Viewer authorization audit

- [x] A7: Library/account deletion, 48-hour recovery, expiry, revoked sessions and final cleanup.

## Completed 61

Historical section: 5. Owner/Viewer authorization audit

- [x] A8: Profiles, discovery, quota and administrative projections.

## Completed 62

Historical section: 5. Owner/Viewer authorization audit

- [x] A9: CSRF, session fixation/rotation, revoked sessions and concurrent membership changes.

## Completed 63

Historical section: 5. Owner/Viewer authorization audit

- [x] A10: Regression tests and revision-linked acceptance matrix; zero unresolved authorization defects.

## Completed 64

Historical section: A1 — Authorization and enrolment

- [x] Add a platform-role model independent of library membership. No username,
  email address or library role may imply `SYSTEM_ADMIN`.
  Migration `0026_platform_roles` creates an empty assignment table keyed by
  user ID and role. The application runtime can read assignments. A populated
  table blocks migration downgrade. An assigned account can also hold its
  usual Owner or Viewer membership, which continues to govern library access.

## Completed 65

Historical section: A1 — Authorization and enrolment

- [x] Implement an offline host command that explicitly enrols or revokes an
  administrator and emits an immutable audit event.
  The isolated `platform-admin` command requires typed confirmation and a
  single-use code sent to the independent operator mailbox. The PostgreSQL
  gate verifies that assignment changes and A3 appends commit together,
  including during overlapping requests and rollback after an audit failure.
  The host procedure is in
  [Server operations and security](../server/SERVER_OPERATIONS_AND_SECURITY.md#offline-platform-role-changes).

## Completed 66

Historical section: A1 — Authorization and enrolment

- [x] Prove that an administrator without membership receives the same denial
  as any other non-member for every private-library endpoint.
  `server/tests/test_authorization_cross_library_matrix.py` compares status
  and response body on every registered library-scoped route and on private
  library recovery. It checks that both non-members see empty library lists
  and that an existing Owner keeps the same access after explicit assignment.

## Completed 67

Historical section: A2 — Strong authentication

- [x] Require a normal authenticated account plus a registered WebAuthn/FIDO2
  passkey or hardware security key before creating an admin session. SMS is not
  accepted as a factor. The first credential requires audited VPS preparation
  and a ten-minute, single-use operator-email confirmation. Tests verify signed
  assertions, challenge replay rejection (including concurrent PostgreSQL
  requests), explicit role assignment and unchanged Owner permissions.

## Completed 68

Historical section: A2 — Strong authentication

- [x] Use a separate HttpOnly, Secure, SameSite=Strict admin-session cookie with
  CSRF protection, 15-minute inactivity expiry and 30-minute absolute expiry.
  Server tests verify both expiry boundaries, both CSRF tokens, and binding to
  the ordinary session. The HTTPS entry point is disabled by default.

## Completed 69

Historical section: A2 — Strong authentication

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
  The [HTTPS Caddy regression](../../server/tests/test_admin_page.py) exercises
  direct 404 responses, eligible access and immediate denial after role
  revocation on a disposable database. The
  [WebAuthn regression](../../server/tests/test_admin_access.py) checks eligibility
  before first registration and before sign-in with a registered key.

## Completed 70

Historical section: A3 — Immutable audit

- [x] Implement the PostgreSQL A3 ledger behind fixed NOLOGIN owner, writer,
  reader, verifier and retention roles. The writer receives only the
  `append_entry` function; rows contain operator, allowlisted action, opaque
  target, reason, correlation ID, database UTC time and result, never secrets
  or private-library content.

## Completed 71

Historical section: A3 — Immutable audit

- [x] Hash-chain every row under a serialized database lock. Encrypted
  PostgreSQL snapshots include the ledger, and the verifier rejects a changed
  hash, broken link, missing sequence or chain-state mismatch.

## Completed 72

Historical section: A3 — Immutable audit

- [x] Implement the isolated writer service, root-only Unix-socket bridge,
  separate verifier/retention credentials, 15-minute verifier timer, dedicated
  critical Healthchecks signal and fixed 365-day prefix retention checkpoint.

## Completed 73

Historical section: A3 — Immutable audit

- [x] Add PostgreSQL acceptance proving concurrent sequence continuity, writer
  denial for SELECT/UPDATE/DELETE/TRUNCATE, ordinary runtime denial for the
  audit schema, tamper detection and refusal to downgrade a non-empty ledger.

## Completed 74

Historical section: A3 — Immutable audit

- [x] Perform the reviewed staging credential transition: migrate first,
  provision the fixed LOGIN identities, run API/worker as the non-superuser
  `bookpile_runtime` member, install/start the writer bridge and timers, and
  prove all process identities and encrypted backup inclusion on the real host.

## Completed 75

Historical section: A3 — Immutable audit

- [x] Rehearse one D3-L list/reveal incident through the installed A3 recorder,
  verify attempted/result entries and critical-alert recovery, then record A3
  staging acceptance. No web console may consume the reader role before A4.

The host implementation remains disabled by default after merge. Staging was
enabled only through the reviewed transition below; production continues
through the compatibility database URL until
`BOOKPILE_A3_DATABASE_ROLES_ENABLED=true` is deliberately set with independent
credentials. This prevents an ordinary application deployment from changing a
live database trust boundary.

Staging accepted A3 on 2026-11-24 at revision `55953a7`, including audit,
backup and verifier checks. The [historical record](2026-12-11-admin-console-evidence.md#historical-a3-staging-evidence)
retains the evidence and deployment-recovery observations.

## Completed 76

Historical section: A3 — Immutable audit

- [x] Rehearse a confirmed application rollback and normal forward deployment
  on BOOKPILE Server staging. On 2026-11-25 the operator rolled back from
  `5f0fe5c` to `55953a7`, verified the restored revision and all 433 private
  objects, then redeployed `5f0fe5c`. All eight D7 baseline scenarios and the
  human checks passed. See the [staging rehearsal record](../server/SERVER_OPERATIONS_AND_SECURITY.md#staging-rollback-and-forward-deployment-on-2026-11-25).
  This closes the staging rehearsal only. The production gates remain open.

## Completed 77

Historical section: A4 — Allowed console capabilities

- [x] Create and revoke account invitations.
  The console creates a seven-day, single-use invitation with a current admin
  session and displays its private registration link on success. A second
  passkey check is required to revoke an unused invitation by ID, under the
  destructive-action rule in [ADR 0017](../adr/0017-system-admin-console.md).
  Each operation commits with its immutable audit entry. The
  [PostgreSQL API regression](../../server/tests/test_postgresql_integration.py)
  verifies registration, rejection of used, expired and revoked invitations,
  minimized audit fields, and rollback when audit fails for either operation.
  It also covers absent and expired step-up and replay for revocation. The
  [staging revocation rehearsal](../BOOKPILE_MASTER_WORK_PLAN.md#staging-invitation-revocation-rehearsal)
  covered browser revocation with a passkey. The
  [staging creation rehearsal](../BOOKPILE_MASTER_WORK_PLAN.md#staging-invitation-creation-rehearsal)
  covered creation, copying, registration and rejection on reuse. See the
  [operator instructions](../server/SERVER_OPERATIONS_AND_SECURITY.md#create-an-account-invitation-from-the-console).

## Completed 78

Historical section: A4 — Allowed console capabilities

- [x] List the minimum account identity and state required for administration;
  suspend/reactivate an account and revoke its sessions with reason and step-up.
  The Server directory in `/admin-access` lists usernames, account states and
  explicit platform administrator assignments. The read-only detail adds the
  latest retained successful login and storage used versus quota. An absent
  record is shown as **No data**. Inactivity is not evidence of a test account.
  Books belong to libraries, which may have multiple Owners and Viewers, so
  the directory omits per-account book and library counts. See the
  [operator instructions](../server/SERVER_OPERATIONS_AND_SECURITY.md#consult-the-account-directory).
  The account detail also offers suspension, reactivation and closing all
  sessions for eligible ordinary accounts. The operations require a reason and
  a current passkey reverification. Suspension and reactivation additionally
  require a ten-minute, one-use code sent to the configured, separate operator
  mailbox. Each successful action commits with its immutable audit row. See
  the [staging account actions rehearsal](../BOOKPILE_MASTER_WORK_PLAN.md#staging-account-actions-rehearsal).

## Completed 79

Historical section: A4 — Allowed console capabilities

- [x] Display storage entitlements, usage and aggregate capacity without
  exposing library names, book metadata or object keys.
  The account detail reports only the logical storage total and quota.
  Usage combines account data with the existing allocated shares of active
  libraries. Viewers receive no library storage charge. The
  [platform quota view](../server/SERVER_OPERATIONS_AND_SECURITY.md#view-platform-storage-quotas)
  adds total assigned quota, charged usage and remaining logical quota.
  Service-wide display and authorization are covered by the
  [automated route tests](../../server/tests/test_admin_access.py). On 2026-12-07,
  a separate local Chrome rehearsal with a disposable account and a virtual
  passkey verified the three values, refresh and removal on admin logout at
  390 pixels. On the same date, after public readiness confirmed staging
  revision `98db587ada459dc201009f42009542c170e94737`, the operator confirmed
  in the browser that all three figures were displayed and refreshed.
  The remaining figure is logical headroom within the assigned quotas.
  Provider capacity and load evidence remain tracked under
  [capacity and reliability](../BOOKPILE_MASTER_WORK_PLAN.md#8-capacity-and-reliability-evidence).

## Completed 80

Historical section: A4 — Allowed console capabilities

- [x] Display service/backup/email/deep-check health and D5 aggregates.
  The Server console adds a read-only operational-health view after passkey
  sign-in. It reuses readiness and reads bounded reports from the existing
  backup-freshness, email-queue, private-object reconciliation and D5 checks.
  The [operator instructions](../server/SERVER_OPERATIONS_AND_SECURITY.md#view-operational-health-in-the-server-console)
  describe the report lifetime and host installation. Local automated checks
  on 2026-12-07 at implementation revision `302c22d` covered projection and
  expiry, backup age, failure summaries, the eight D7 scenarios and the
  API-only read-only mount. GitHub Actions run `47834888757` passed the Python
  and frontend suites, lint, both frontend builds, PostgreSQL rehearsal,
  staging deployment-script checks, D7 and production image builds. A
  separate local PostgreSQL test used a disposable `_test` database and
  confirmed the query works under `bookpile_runtime`. The
  [staging operational-health rehearsal](../BOOKPILE_MASTER_WORK_PLAN.md#staging-operational-health-rehearsal)
  confirmed host publication and display of all five sections.

## Completed 81

Historical section: A4 — Allowed console capabilities

- [x] Display filtered security cases and normalized events with time, event
  class, outcome, pseudonymous client correlation and deployment revision.
  The Server implementation opens and closes bounded D6 cases with an A3
  record, filters open and closed cases and associates reviewed opaque event
  identifiers with their case. The API obtains the IP-free projection from
  the dedicated host socket. The [staging rehearsal](../BOOKPILE_MASTER_WORK_PLAN.md#staging-security-incident-rehearsal)
  verified open/closed state and the minimized event fields on mobile.

## Completed 82

Historical section: A4 — Allowed console capabilities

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
  panel on admin logout. The [staging rehearsal](../BOOKPILE_MASTER_WORK_PLAN.md#staging-security-incident-rehearsal)
  verified the path with the installed host reader and A3 recorder.
  On 2026-12-07 staging readiness confirmed revision
  `54a4ad4625ba21bae47ffdd154070c3e485d9aa4`. The socket initially failed with
  `216/GROUP` because the host could not resolve the API container's group
  ID 10001. The operator created a dedicated host group at that ID and
  successfully started the socket. This covers host startup only.

## Completed 83

Historical section: A5 — Console acceptance

- [x] Test every route with ordinary user, Owner, Viewer, expired admin session,
  revoked administrator and valid administrator.
  The current 19-route inventory and its authorization test families were
  reconciled on 2026-12-09; new recovery routes must meet the same criterion.
  [API route tests](../../server/tests/test_admin_access.py) and the separate
  [PostgreSQL integration tests](../../server/tests/test_postgresql_integration.py)
  cover complementary boundaries. The [historical route evidence](2026-12-11-admin-console-evidence.md#historical-route-matrix-evidence)
  records the revisions and scope; browser and recovery acceptance remain open.

## Completed 84

Historical section: I1 — Staging host maintenance

- [x] Apply pending Ubuntu security updates in a documented maintenance window,
  perform the required reboot and verify SSH, firewall, Docker, Compose,
  systemd timers, API/web/worker health, external monitors and deep maintenance.

## Completed 85

Historical section: I1 — Staging host maintenance

- [x] Record effective unattended-security-update and controlled-reboot policy.

## Completed 86

Historical section: I1 — Staging host maintenance

- [x] Confirm only ports 22, 80 and 443 are public and record IPv4/IPv6 state
  after the reboot.

Evidence: verified backup, reboot and deep checks in staging maintenance windows
on 2026-10-20 and 2026-11-21. Security updates run automatically; reboots remain
manual after a verified backup and health checks. SSH remains key-only and only
ports 22, 80 and 443 are public. [Historical evidence](2026-12-11-infrastructure-evidence.md#staging-host-maintenance).
