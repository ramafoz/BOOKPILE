# BOOKPILE master work plan

Status date: 2026-12-11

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
- Binding product and architecture decisions are indexed in the rulebook; their
  implementation and acceptance obligations remain unchecked until evidenced.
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

Current rules are in the [master rulebook](BOOKPILE_MASTER_RULEBOOK.md). This
plan records their implementation status and release gates.

## 3. Accepted baseline

- [x] BOOKPILE Local v1 is tagged, distributable and recoverable.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-01).
- [x] Server phases 1–8 are implemented, including shared libraries and portability.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-02).
- [x] All ten Server launch languages are implemented and manually accepted.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-03).
- [x] Staging runs over HTTPS with its separate database, storage, email and monitoring.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-04).
- [x] Phase 9D: encrypted backup, restore, 29-day retention and permanent expiry are proven.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-05).
- [x] Staging deployment includes backup, migration, health checks and assisted rollback.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-06).
- [x] Defensive inventory, trusted client identity and minimized request logging are accepted.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-07).
- [x] Import and export limits and fenced leases are enforced and rehearsed in staging.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-08).
- [x] The general API IP ceiling is enforced and rehearsed in staging.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-09).

## 4. Defensive security programme

Every item in this section is a **production blocker** unless explicitly marked
otherwise.

### D3-L — Log retention and safe investigation

- [x] Log retention, purpose and access rules are documented in one policy.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-10).
- [x] Time-based Caddy log expiry is configured and tested.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-11).
- [x] Journald retention and disk usage are bounded and checked.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-12).
- [x] Log privacy is tested against credentials, tokens, personal data and object keys.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-13).
- [x] Host-only raw-evidence access is bounded, fail-closed and audited.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-14).
- [x] The host evidence-access procedure was rehearsed with the A3 recorder in staging.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-15).
- [x] The console's single-event client-address reveal was audited and rehearsed.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-16).

### D4-G — General API IP ceiling

- [x] The general API ceiling runs in enforce mode in staging.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-17).
- [x] A 650-request staging rehearsal verified the API ceiling and privacy controls.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-18).
- [x] Normal use, excluded traffic and deep checks passed after the ceiling rehearsal.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-19).
- [x] Two concurrent API workers respected the shared ceiling.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-20).

### D4-M — Authenticated and library mutation ceilings

- [x] Authenticated-user mutation limit: 240 requests per 15 minutes.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-21).
- [x] Authorized-library mutation limit: 600 requests per 15 minutes.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-22).
- [x] Mutation-limit concurrency, privacy, error responses and rollback controls are tested.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-23).
- [x] Shared-IP users and co-Owners passed the correlated mutation-limit rehearsal.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-24).

### D4-S — Specific operation ceilings

- [x] Authorized-library bibliographic lookup limit: 360 per hour.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-25).
- [x] Authorized-library cover-upload limit: 120 per hour.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-26).
- [x] Rearrangement preview/apply thresholds and normal-interaction tests are in place.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-27).
- [x] Blocked lookups, uploads and rearrangements leave no persistent residue.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-28).

### D4-O — Abandoned private-object recovery

- [x] Abandoned-object dry-run respects grace periods and active leases.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-29).
- [x] Object cleanup is opt-in, bounded, auditable and fails closed.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-30).
- [x] Staging orphan detection, single-object cleanup and reconciliation passed.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-31).
- [x] Staging runs hourly orphan cleanup with a 24-hour grace and 25-object limit.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-32).
- [x] Hourly maintenance has an external health check and operator notification.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-33).
- [x] Orphan cleanup has a separate, tested disable switch.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-34).

### D5 — Aggregate detection and alerting

- [x] Privacy-safe aggregate security and operational metrics are available.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-35).
- [x] Metric thresholds, destinations, grouping and recovery notifications are defined.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-36).
- [x] Staging warning and critical alerts were tested for delivery and recovery.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-37).
- [x] Readiness failures use bounded, privacy-safe dependency labels.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-38).
- [x] The administration console displays sanitized operational aggregates.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-39).

### D6 — Edge defence before Python

- [x] Caddy classifies health requests without retaining paths or queries.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-40).
- [x] Live and ready health-defence policies passed independent dry runs.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-41).
- [x] Health-defence activation decisions and safeguards were documented and rehearsed.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-42).
- [x] Only the minimized security-event log is exposed to the host defence service.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-43).
- [x] Separate persistent observation jails and independent disable controls were tested.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-44).
- [x] Persistent Fail2ban/nftables policy has independent enable/disable controls.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-45).
- [x] Scanner detection was observed and tested without blocking.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-46).
- [x] The ten-minute scanner ban, expiry, restart and emergency removal were tested.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-47).
- [x] The edge-volume threshold was observed and enabled in staging.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-48).
- [x] Authentication failures and ambiguous API responses remain alert-only.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-49).
- [x] Public IPv6 remains disabled until equivalent defences are implemented and rehearsed.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-50).

### D7 — Defensive regression harness

- [x] The defensive regression harness covers normal traffic, abuse, concurrency and privacy.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-51).
- [x] IP parsing tests include IPv4, mapped IPv4 and IPv6.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-52).
- [x] Revision-linked defensive scenarios passed before and after the staging enforcement change.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-53).

## 5. Owner/Viewer authorization audit

Completed; direct API authorization and unchanged state are required, not just
hidden controls. The [acceptance matrix](OWNER_VIEWER_AUTHORIZATION_MATRIX.json)
links each endpoint family to its tests and accepting revision. The
[historical audit evidence](old/2026-12-11-owner-viewer-evidence.md) preserves
the detailed results.

- [x] A1: Cross-library access tests cover Owners, both Viewer scopes and unrelated libraries.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-54).
- [x] A2: Catalogue, contributors, metadata and private covers were audited.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-55).
- [x] A3: Readings, perspectives, custody, statistics and loan privacy were audited.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-56).
- [x] A4: Physical hierarchy, map visibility and rearrangement were audited.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-57).
- [x] A5: Invitation and membership lifecycle, concurrency and final-Owner protection were audited.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-58).
- [x] A6: Local ZIP and Server portability authorization and failure residue were audited.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-59).
- [x] A7: Deletion, recovery, expiry, revoked sessions and cleanup were audited.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-60).
- [x] A8: Profiles, discovery, quota and administrative projections were audited.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-61).
- [x] A9: CSRF, session rotation and membership-removal boundaries were audited.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-62).
- [x] A10: The revision-linked authorization matrix has no unresolved defects.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-63).

## 6. `SYSTEM_ADMIN` console

This entire section is a **production blocker**.

### A1 — Authorization and enrolment

- [x] The platform-admin role is explicit and independent of library membership.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-64).
- [x] Host enrolment and revocation require confirmation and immutable audit.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-65).
- [x] Platform administrators without membership receive no private-library access.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-66).

### A2 — Strong authentication

- [x] Admin sessions require a normal account and a registered passkey or security key.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-67).
- [ ] Provide one-time hashed recovery codes generated at enrolment and require
  offline custody; one operator email confirms and warns of recovery. Code use
  is single-use and audited; no additional failure notice is required.
  Staging: issuance and recovery succeeded; reuse was rejected. Wider acceptance
  remains open. [Evidence](old/2026-12-12-recovery-rehearsal.md).
- [x] Admin sessions use separate protected cookies with idle and absolute expiry.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-68).
- [x] The admin page requires an eligible account and explicit platform assignment.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-69).
- [ ] Require a WebAuthn step-up performed within the previous five minutes for
  every destructive action. Closing an incident requires a valid admin
  session without additional step-up by operator decision.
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
  Full-set replacement and exceptional recovery were rehearsed on staging.
  [Evidence](old/2026-12-13-a2-staging-evidence.md). Review repeat host
  role-confirmation requests before changing their limits.
- [ ] Rate-limit admin login, WebAuthn assertions, recovery codes and email
  confirmations by the applicable trusted client/host and administrator
  identity; audit failed recovery-code attempts and alert on repeated step-up.
  The registration and sign-in flows enforce shared limits by validated IP
  and authenticated account. [D5](DEFENSIVE_METRIC_CATALOGUE.md) counts rejected
  step-up proofs panel-wide. Open incidents show a count for the selected
  interval. Staging delivery and recovery passed with synthetic metric values.
  The operator accepts that real rejected-proof alert testing does not block
  launch. Remaining limit verification is open.
  [Evidence](old/2026-12-13-a2-staging-evidence.md).

#### Staging passkey and session rehearsal — 2026-11-26

[Detailed staging evidence](old/2026-12-11-admin-console-evidence.md).

### A3 — Immutable audit

- [x] The immutable audit ledger uses isolated PostgreSQL roles and minimized records.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-70).
- [x] Audit entries are hash-chained, backed up and integrity-verified.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-71).
- [x] Audit writer, host bridge, verifier, retention and critical monitoring are implemented.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-72).
- [x] PostgreSQL tests cover audit concurrency, restricted access and tampering.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-73).
- [x] Staging adopted the restricted audit credentials and verified the host services.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-74).
- [x] The audited host evidence procedure and verifier were rehearsed in staging.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-75).

- [x] Application rollback and forward deployment were rehearsed in staging.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-76).

### A4 — Allowed console capabilities

- [x] Administrators can create and revoke account invitations.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-77).
- [x] Administrators can inspect minimal account state, suspend/reactivate and revoke sessions.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-78).
- [x] Administrators can inspect privacy-minimized storage entitlement and aggregate capacity.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-79).
- [x] Administrators can view service health and sanitized operational metrics.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-80).
- [x] Administrators can review bounded security cases and normalized events.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-81).
- [x] An incident-bound, passkey-verified single-event address reveal is audited.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-82).
- [ ] Provide no shell, Docker control, SQL console, secret viewer, raw-log
  browser, email body/token access, impersonation or private-library browsing.
  Only newly created invitation links may be delivered at issuance, with
  no later retrieval.
  [Route and evidence review](old/2026-12-12-console-review.md).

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

- [x] All currently registered admin routes have authorization-matrix coverage.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-83).

- [ ] Test CSRF, stolen normal session without WebAuthn, replayed assertion,
  expired email confirmation, consumed recovery code and direct object-ID
  manipulation.
- [ ] Complete keyboard, screen-reader, mobile and browser acceptance without
  weakening the authentication boundary.
  The operator confirmed on 2026-12-11 that the discussed keyboard, Windows
  Narrator, and Windows/mobile passkey checks were performed. The generic
  cancellation feedback was accepted on 2026-12-09. Do not request repetition
  of these confirmed checks solely because wider acceptance remains open.
  Group remaining accessible incident/count and health checks with D5
  delivery, escalation and recovery. Use separately authorized disposable
  accounts for regeneration, interrupted reissue and emergency recovery.
  [Detailed historical observations](old/2026-12-11-admin-console-evidence.md#historical-browser-and-accessibility-evidence)
  remain separate from the outstanding wider acceptance.

- [ ] Rehearse enrolment, normal use, emergency revocation and audit verification
  in staging.

## 7. Staging and production infrastructure

### I1 — Staging host maintenance

- [x] Staging security updates, reboot and post-maintenance checks were rehearsed.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-84).
- [x] Staging unattended-update and controlled-reboot policy is documented.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-85).
- [x] Staging public-port and IPv4/IPv6 state were verified after maintenance.
  [Evidence](old/2026-12-11-completed-work-evidence.md#completed-86).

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

Staging backup verification passed at `e26dfd6`; the retry case has a local
regression. [Manual cleanup](old/2026-12-12-console-review.md#staging-storage) was verified
by the operator. Safe automation and its rehearsal remain open.
[Historical evidence](old/2026-12-11-infrastructure-evidence.md#deployment-and-housekeeping).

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
  Staging exercised notices and reactivation on 2026-12-07. The two initial
  `409` responses remain unexplained; the operator deferred investigating them
  now. This does not close the overall account-journey acceptance.
  [Historical evidence](old/2026-12-11-infrastructure-evidence.md#account-journey).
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

Last verified staging revision: `ae78435`; both temporary administrator assignments remain until
their authorized closeout. A2, A4, A5 and production-readiness gates remain open.
Automated housekeeping remains an [I3 gate](#i3--immutable-promotion-pipeline).

### Implementation phase 1 — Complete the console route matrix

The current 19-route inventory and authorization matrix are complete; see
[A5](#a5--console-acceptance). New recovery routes must meet the same criterion.

### Implementation phase 2 — Finish strong authentication and recovery

Use the [A2 evidence review](old/2026-12-12-console-review.md) to verify
remaining host limits, recovery acceptance and D5 rollout. Preserve proven
issuance and recovery flows. Require separate authorization for host changes,
exceptional recovery and staging rehearsals.

### Implementation phase 3 — Accept and close the administrative console

Complete [A4](#a4--allowed-console-capabilities)'s prohibited-capability review
and the remaining A5 keyboard, screen-reader, mobile and browser journeys.
Rehearse enrolment, normal operation, emergency revocation and audit
verification in staging using the runbook. The operator deferred immediate
investigation of the unresolved reactivation `409` observations in section 11;
do not infer their cause from the later successful attempt. Keep automatic test
results separate from browser
and installed-host evidence. Retain both temporary staging assignments until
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
