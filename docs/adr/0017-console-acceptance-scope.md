# Server console: private-beta acceptance scope

Decision of 2026-12-13, supplementing [ADR 0017](0017-system-admin-console.md)
and [ADR 0018](0018-platform-admin-recovery.md). The [master plan](../BOOKPILE_MASTER_WORK_PLAN.md)
alone tracks work and launch gates. This document explains the trade-offs
for the Server console at `d638c55`. See the [evidence review](../old/2026-12-13-console-acceptance.md)
for the distinction between automated checks and operator observations.

## What protects the panel

A password or stolen ordinary session alone cannot open the panel. The
[access handler](../../server/src/bookpile_server/api/routes/admin_access.py)
requires a signed-in account, an explicit platform role and a registered
passkey with user verification. It checks the origin and binds the separate
admin session to the ordinary session. Both CSRF checks apply to protected
requests. The admin session expires after 15 idle minutes or 30 minutes
in total. Revocation invalidated an active session in staging.

Sensitive operations require another passkey check valid for at most five
minutes. Beginning a replacement challenge cancels the previous grant.
Suspension, reactivation and recovery-code replacement also require independent
email confirmation. Closing an incident uses the existing admin session.
Role assignment and recovery stay outside the panel. Platform authority
does not confer library membership. The 19-route review found no arbitrary
command, database, log, mailbox, credential lookup or impersonation interface.

These checks reduce the impact of a stolen password. Someone controlling an
unlocked device with a live admin session may still exercise its available
permissions until expiry or revocation. Control of both host administration
and the independent mailbox can enable emergency passkey replacement.
Keep those channels independently protected. Low traffic alone provides no
protection against either scenario.

## Repeated role-confirmation emails over SSH

**Known gap.** A person able to run the privileged role command can start
fresh invocations without a shared resend delay. Repetition can exhaust mail
quota, bury a legitimate warning or delay an urgent revocation. A visitor to
the public site cannot trigger this command through the panel.

**Existing protection.** The [host command](../../server/src/bookpile_server/cli/platform_admin.py)
requires an eligible target, explicit typed confirmation and a fresh independent
email challenge. Each invocation accepts one attempt within ten minutes.
Role changes are audited. Requesting further messages grants no role by
itself. The separate recovery attempt counters do not cover role changes.

**Agreed future behaviour.** Apply one minute between sends per target and
action. After five wrong enrolment confirmations, pause enrolment for 15
minutes. Revocation has only its own one-minute resend delay. A repeated
urgent withdrawal could therefore wait up to one minute. Verify simultaneous
requests, persistence across restarts, delivery failures, cancellation,
expiry and separation of targets and actions. These limits are not active.

## Two simultaneous replacements of a recovery-code set

**Unverified case.** Overlapping issuance could leave an operator keeping
the wrong file or expecting both copies of a superseded set to work.
A concurrency defect could allow reuse of the same authorization.

**Existing protection.** [Activation](../../server/src/bookpile_server/platform_recovery.py)
locks the relevant rows, rechecks eligibility and session deadlines, consumes
the step-up grant and replaces hashes with the audit record in one transaction.
Tests cover replacement and rollback. PostgreSQL demonstrated that only one
of two simultaneous attempts could consume the same recovery code. That
exercise involved using an existing code, not issuing two sets.

**Additional evidence.** Race two activations sharing one grant on a
disposable database. Verify at most one success, one complete active set,
matching issuance reference and consistent audit outcomes.

## Interruption around activation

**Unverified case.** If the connection drops just before or after commit,
the operator might mistake a downloaded file for an active set or discard
the only valid copy. That could delay recovery or require emergency access.

**Existing protection.** Download alone does not activate codes. The operator
confirms both copies and proves passkey and mailbox access. Failed audit
rolls back replacement. The authorized host `status` action identifies the
active issuance without redisplaying codes. Compare that reference with
the offline copies before choosing which set to retain.

**Additional evidence.** Force exits either side of commit. Verify the old
set survives before commit and only the new one works after commit, even
if the success message was lost.

## Interrupted replacement-passkey registration

**Unverified manual journey.** After a successful reset, the consumed code
cannot be reused. Losing the registration window can leave an operator
temporarily unable to enter the panel.

**Existing protection.** The host can reissue a confirmation for the same
incomplete recovery. [Automated tests](../../server/tests/test_platform_recovery.py)
exercise binding and rollback on audit failure. Normal and emergency recovery
both worked in staging. A separate manual rehearsal would check expiration,
reissue and refusal of the earlier confirmation without consuming another code.

## Alert delivery from live rejected proofs

**Evidence limit.** A disconnect between stored rejections and actual
collection could hide a burst or delay an alert. The staging rehearsal
injected counts into the evaluator, bypassing that part of the path.

**Existing protection.** API, collector and evaluator tests exercise rejection
recording, revision validation, time boundaries and thresholds. Staging
showed both counters and delivered warning, critical and recovery mail.
The [D5 contract](../DEFENSIVE_METRIC_CATALOGUE.md) requires failure on invalid
sources. A voluntary cancellation or a local biometric failure may send no
proof. Neither demonstrates a server-side rejection. A live end-to-end
rehearsal would need independently confirmed rejected proofs.

## Device and accessibility coverage

**Evidence limit.** A physical USB key could expose a device-specific
compatibility issue. Unexamined screen-reader paths may hide controls or
feedback and hinder administration. These gaps do not establish an
authentication bypass.

**Existing protection.** Windows and mobile passkeys, keyboard navigation
and selected Narrator journeys were exercised. WebAuthn verification remains
mandatory when a device fails. Physical-key and exhaustive per-screen
Narrator exercises are outside this panel acceptance. The broader product
accessibility review remains part of final acceptance.
