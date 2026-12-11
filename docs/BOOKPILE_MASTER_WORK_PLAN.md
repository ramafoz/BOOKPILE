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

Evidence: retention policy, redaction tests and staging rehearsals; host command
revision `55953a7` and retention policy revision `a40add2`. The
[mediated console rehearsal](#staging-security-incident-rehearsal) and
[historical detail](old/2026-12-11-defensive-evidence.md#d3-l-evidence) are retained.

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

Evidence: staging enforcement at `b3700d2`, concurrent-worker regression,
normal use and deep check. [Historical detail](old/2026-12-11-defensive-evidence.md#d4-g-evidence).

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

Evidence: observe/enforce rehearsals at `f306f30`, concurrent-worker and
shared-IP tests, normal use and deep check; both policies are enforced in
staging. [Historical detail](old/2026-12-11-defensive-evidence.md#d4-m-evidence).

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

Evidence: focused tests, staging blocking rehearsals and normal workflows.
[Historical detail](old/2026-12-11-defensive-evidence.md#d4-s-evidence).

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

Evidence: staging injection, cleanup, maintenance and deep checks. The 24-hour
grace and 25-object batch policy is enforced in staging.
[Historical detail](old/2026-12-11-defensive-evidence.md#d4-o-evidence).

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

Evidence: metric catalogue, synthetic alert/recovery receipts, staging
readiness diagnostics and console rehearsal. [Historical detail](old/2026-12-11-defensive-evidence.md#d5-evidence).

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

Historical D6 implementation and staging evidence is retained in the
[archived evidence record](old/2026-12-11-d6-evidence.md). Current acceptance
and applicable safeguards are the checked criteria above.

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

[Detailed staging evidence](old/2026-12-11-admin-console-evidence.md).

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

[Detailed staging evidence](old/2026-12-11-admin-console-evidence.md#staging-security-incident-rehearsal).

#### Staging invitation revocation rehearsal

[Detailed staging evidence](old/2026-12-11-admin-console-evidence.md#staging-invitation-revocation-rehearsal).

#### Staging account directory rehearsal

[Detailed staging evidence](old/2026-12-11-admin-console-evidence.md#staging-account-directory-rehearsal).

#### Staging invitation creation rehearsal

[Detailed staging evidence](old/2026-12-11-admin-console-evidence.md#staging-invitation-creation-rehearsal).

#### Staging account actions rehearsal

[Detailed staging evidence](old/2026-12-11-admin-console-evidence.md#staging-account-actions-rehearsal).

#### Staging operational-health rehearsal

[Detailed staging evidence](old/2026-12-11-admin-console-evidence.md#staging-operational-health-rehearsal).

### A5 — Console acceptance

- [x] Test every route with ordinary user, Owner, Viewer, expired admin session,
  revoked administrator and valid administrator.
  The current 19-route inventory and its authorization test families were
  reconciled on 2026-12-09; new recovery routes must meet the same criterion.
  [API route tests](../server/tests/test_admin_access.py) and the separate
  [PostgreSQL integration tests](../server/tests/test_postgresql_integration.py)
  cover complementary boundaries. The [historical route evidence](old/2026-12-11-admin-console-evidence.md#historical-route-matrix-evidence)
  records the revisions and scope; browser and recovery acceptance remain open.

- [ ] Test CSRF, stolen normal session without WebAuthn, replayed assertion,
  expired email confirmation, consumed recovery code and direct object-ID
  manipulation.
- [ ] Complete keyboard, screen-reader, mobile and browser acceptance without
  weakening the authentication boundary.
  The operator confirmed on 2026-12-11 that the discussed keyboard, Windows
  Narrator, and Windows/mobile passkey checks were performed. The generic
  cancellation feedback was accepted on 2026-12-09. Do not request repetition
  of these confirmed checks solely because wider acceptance remains open.
  [Detailed historical observations](old/2026-12-11-admin-console-evidence.md#historical-browser-and-accessibility-evidence)
  remain separate from the outstanding wider acceptance.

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
  On 2026-12-11 the operator chose not to prioritize investigating these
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
verification in staging using the runbook. The operator deferred immediate
investigation of the unresolved reactivation `409` observations in section 11;
do not infer their cause from the later successful attempt. Keep automatic test
results separate from browser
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
