# BOOKPILE Server private-beta acceptance

## 6. Scope approved on 2026-12-13

This specification defines the evidence for the invitation beta under
[ADR 0019](../adr/0019-server-private-beta-architecture.md). Only the
[master plan](../BOOKPILE_MASTER_WORK_PLAN.md) records status and launch gates.
The reduced scope assumes a small group of trusted invitees. It confers no
permission to deploy, destroy data, restore backups or grant access.

## Representative capacity

Use synthetic data only. Exercise 10 registered accounts, four simultaneous
active users, 5,000 books and 1,000 private images in total. These are test
conditions, not hard application limits. Record revision, host, dataset,
elapsed times, peak memory, disk, database contention and queue behaviour
for sign-in, ordinary reads and writes, map, covers, import and export.
Check that concurrent activity remains responsive without unexpected server
errors, data loss, isolation failures, pool exhaustion or stuck jobs.

Investigate material slowdowns and pressure against the operating thresholds.
Retain the previous performance figures as diagnostic references rather than
mandatory percentile certification: ordinary reads under one second and
mutations under two seconds at p95, host memory below 80% and disk below 70%.
Measure backup size, duration, recovery time and provider headroom. Verify
a complete isolated restore, including object hashes and database counts.
Record any deviation from the four-hour recovery objective and its implications.
A timely verified daily backup and demonstrable recovery remain essential.

## Delivery rehearsal

Exercise normal and additive-schema updates, failed health checks and
compatible rollback on staging. On production with disposable
data, perform a normal promotion and application rollback. Exercise real
schema changes there when the candidate includes them. Preserve newly added
records across rollback. Compare accounts, libraries, books, readings and
private object checksums. Test portable ZIP transfer of a synthetic library
to a distinct account with explicit identity mapping and isolation checks.

Preview protected Docker cleanup on both hosts. Rehearse deletion on staging
with explicit authority and verify rollback assets and health afterwards.
Record the protected sets before scheduling. Validate external alerts,
mail delivery, bounce visibility and recovery without exposing secrets.

## Three operator sessions

Aim for at most three sessions. Reuse relevant recorded evidence by revision,
retesting changed paths or actual defects. Combine automated checks and
operator observations. Document what was simulated, omitted or unavailable.
A failed integrity or access check cannot pass merely to meet this time budget.

1. **Everyday use.** Invitation, registration, verification, login and logout,
   library creation, books, covers, readings, search, catalogue, map, language
   preferences and export. Check installation and update on iPhone.
2. **Sharing and account safety.** Invite a second user. Check Owner and
   Viewer permissions, foreign-library denial, concurrent use, password
   reset, session revocation and account and library deletion recovery.
   Include suspension, reactivation and the appeal reply address using prior
   evidence where applicable. Verify effective expiry times against settings,
   interface and email text with automated boundary tests. Preserve the two
   unexplained reactivation conflicts as deferred observations. Investigate
   recurrence during normal use.
3. **Operations.** Combine the delivery rehearsal with verified backup,
   isolated restoration, monitoring, recovery mail and data preservation.
   Validate release and rollback references before opening invitations.

### Language and device coverage

Run automated required-translation coverage across all ten languages.
Exercise complete journeys in Spanish and Galician, check English, inspect
long text in French or Portuguese and check Chinese rendering. Include
preference persistence, authentication links, email copy, dates and numbers
in representative checks. Correct errors that prevent essential actions or
understanding of rights before acceptance.

Use Windows Chrome and iPhone Safari for main journeys. Smoke-test Edge
and Firefox. Use Android Chrome when available and simulated tablet sizes.
Record versions and omissions. On iPhone install to the home screen, launch,
sign in, retain language, visit catalogue and map, then verify a compatible
update does not strand stale assets. Explain the connectivity requirement.
Check keyboard navigation, focus, accessible names, contrast and a basic
screen-reader journey. Reuse [console evidence](../old/2026-12-13-console-acceptance.md)
unless affected behaviour changed.

## Public information and release record

Keep four short public documents aligned with the actual service.

- **About** covers the personal project, invitation beta and contact.
- **Privacy** covers controller, purposes, legal bases, data, providers and
  subprocessors, processing locations and transfers, retention, security
  events, address use, rights and contact.
- **Terms** cover permitted use, abuse reporting, support, copyright,
  licensing, service limits, maintenance and availability.
- **Help and data management** covers the 100 MB allowance, accounting and
  hard limit, operator-managed tiers, tested export, connectivity, daily
  backups, 29-day retention, potential data loss and no individual book
  restoration. Explain permanent deletion, the 48-hour recovery window
  and exactly which role can cancel shared-library deletion. Check the
  published rule against direct API tests.

Review provider terms and implemented behaviour. Record reviewer and date.
Identify and implement required acknowledgements or consents with appropriate
version, timestamp, update and withdrawal records. Never assume a small
audience removes applicable duties.

For the exact candidate retain digests, SBOM, migration revision, security
reports, provider and cost inventory, known limitations and rollback references.
Review applicable high and critical findings and retain mitigation evidence.
Unresolved serious exploitable findings, unauthorized access or data loss
prevent opening. Record rationale, owner and review date for accepted lesser
risks. Review ordinary updates monthly and expedite urgent fixes.

## Controlled opening

After the authorized synthetic rehearsals, separately authorize production
cleanup. Recreate the database and object namespace, migrate from empty and
verify zero accounts, invitations, libraries, books, sessions, jobs and private
objects before creating the first real account. Preserve staging and backups.

Rehearse the reserved-name SSH creation procedure with disposable identities.
The existing role-assignment command requires an existing account. Separately
authorize creation of the verified production administrator, explicit platform
assignment and passkey enrolment. Verify audit, recovery readiness and access.
The login page is public from first startup. Keep registration invitation-only.
Start with operator-only use of private accounts after the prerequisites for
handling real data are met. Require signed GO before inviting one trusted
person. Observe normal use before expanding gradually. NO-GO keeps invitations
closed. Keep the two staging assignments until the permanent staging operator
has proven access and recovery. Each removal requires explicit authorization.

## Accepted limitations and safeguards

| Reduced requirement | Exposure | Protection and reason to revisit |
| --- | --- | --- |
| Smaller workload and no exhaustive stress campaign | Saturation or contention beyond the tested size may surprise users. | Quotas, operation limits, monitoring and staged invitations. Reassess before exceeding the measured scale or after degradation. |
| Targeted host comparison | Secondary configuration drift may escape inspection. | Repeatable setup, security and listener checks, explicit differences and common images. Automate exhaustive comparison if infrastructure grows. |
| Failure injection confined to staging | Production-specific failure handling may differ. | Same digests, preflight, backup and actual rollback rehearsal. Reconsider after delivery architecture changes. |
| Isolated restore instead of rebuilding a whole VPS and moving providers | Hidden dependencies or missing manual steps could delay recovery beyond four hours. | Independent kits, documented setup and six-monthly recovery rehearsals. Exercise a full rebuild in a later drill and provider transfer before migration. |
| Routine upgrades can wait | Older components can accumulate defects. | Candidate scans, monthly review, emergency patching and review of newly disclosed risks. |
| Representative language checks | Minor translation or layout defects can escape. | Ten-language completeness checks and targeted review. Expand with language usage or reports. |
| Selected browsers and devices | Device-specific installation, update and accessibility issues can escape. | Main journeys, assistive checks and recorded exceptions. Expand on demand and investigate barriers promptly. |
| No monthly summary at launch | Slow changes in cost or capacity can be missed. | Live alerts, monthly maintenance and quarterly cost review. Revisit if manual review becomes burdensome. |
| Gradual invitation beta | Limited early diversity may hide faults. | Observe first use and pause expansion on credible safety or reliability concerns. |

See the [console decision](../adr/0017-console-acceptance-scope.md) for the
separate panel-specific limits. No individual book recovery feature is promised.
