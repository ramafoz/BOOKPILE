# Server console acceptance review, 2026-12-13

The [master plan](../BOOKPILE_MASTER_WORK_PLAN.md) owns release status.
This review covers source at `00e0789` and staging at `d638c55`. The difference
is the evidence added by PR #226. Older observations retain their own revisions.

## Authentication and recovery

- [Host enrolment and active-session revocation](2026-12-11-admin-console-evidence.md#staging-passkey-and-session-rehearsal--2026-11-26)
  on `d79995d` demonstrated separate sessions, ordinary library use, idle
  and absolute expiry, and denial after role removal. Audit verification
  covered all 16 entries, including the revocation. This exercises the
  emergency removal mechanism without claiming a real emergency.
- [The API tests](../../server/tests/test_admin_access.py) exercise origin,
  both CSRF checks, challenge consumption, replay, session and role binding
  and the five-minute boundary. Starting another challenge clears an earlier
  grant. The 2026-12-09 mobile check on `f7509e4` covered cancellation and
  subsequent invitation revocation. The old-grant check was automated.
- [Account operations and incident review](2026-12-12-console-review.md)
  cover suspension, reactivation, revocation of sessions and restricted
  address disclosure. The two early reactivation conflicts remain unexplained.
  [Role changes](../../server/src/bookpile_server/cli/platform_admin.py)
  accept one timed email attempt per invocation. A new invocation can
  request another email. Repetition can consume mail quota and obscure
  alerts but does not itself confer privileges.
- [Initial recovery](2026-12-12-recovery-rehearsal.md) on `ae78435` covered
  encrypted delivery, confirmation and refusal of a consumed code. Two
  synthetic keys covered rejection of the old credential. [Further staging
  evidence](2026-12-13-a2-staging-evidence.md) covers replacement of the
  entire set, rejection of an unused old code, emergency recovery and
  reissuance after registering the replacement key.
- [Recovery tests](../../server/tests/test_platform_recovery.py) cover
  stale confirmations, failed delivery, audit rollback, retry of incomplete
  registration and independent pauses after five wrong codes or email
  confirmations. [PostgreSQL tests](../../server/tests/test_postgresql_integration.py)
  exercise simultaneous consumption and a backup taken before consumption.
  Restoring removes codes and temporary recovery state.
- The [D5 rehearsal](2026-12-13-a2-staging-evidence.md) used synthetic totals
  of 5 and 10 and actual mail delivery through recovery. No real burst was
  induced. The [collector](../../server/tests/test_defensive_metrics.py) and
  [threshold tests](../../server/tests/test_defensive_alerts.py) cover the
  window, source validation and grouped alerts.

## Panel boundaries and user journeys

The [capability review](2026-12-12-console-review.md) maps the 19 routes to
their permitted operations. The registered-route test checks the inventory
against the application. The authorization tests exercise denied requests,
including ordinary sessions without WebAuthn, expired sessions, foreign
library identifiers, closed cases and unrelated event identifiers.
A new invitation link is returned only at creation. Closing a case requires
the administrative session and CSRF. An address reveal additionally requires
a linked event, reason, fresh passkey verification and audit.

The [browser evidence](2026-12-11-admin-console-evidence.md#historical-browser-and-accessibility-evidence)
distinguishes keyboard and Windows Narrator checks of invitation and directory
controls from Chrome automation and mobile passkey use. Both new counters
displayed zero on staging. Five failed reviews of the original incident
triggered a 503 alert. A separate shorter incident worked. The 20-event cap
is a possible cause, but no precise failure reason was recorded.

## Accepted scope

On 2026-12-13 the operator accepted the
representative checks without a physical USB key, full Narrator coverage,
manual interrupted reissue, forced exits around activation or simultaneous
generation of two replacement sets. None is claimed as performed.
