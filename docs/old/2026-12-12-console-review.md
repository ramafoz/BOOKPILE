# Server console evidence reviewed on 2026-12-12

The [master plan](../BOOKPILE_MASTER_WORK_PLAN.md) owns acceptance decisions.
Source inspection used main `14b6bc5`, alert change `1230d41` and incident
change `45742d5`. The last operator-confirmed staging image was `ae78435`.
These observations do not imply deployment of either change.

## Recovery and strong authentication

[Staging evidence](2026-12-12-recovery-rehearsal.md) covers initial issuance,
opening the encrypted file on Windows, activation, ordinary recovery, use of
the replacement passkey and refusal of a consumed code. The old credential
was rejected in a synthetic two-key test, without a direct device attempt.

[Recovery transaction tests](../../server/tests/test_platform_recovery.py)
exercise complete digest-set replacement, audit rollback, session and email
expiry, incorrect-code and incorrect-email pauses, reissue and exceptional
recovery. [PostgreSQL tests](../../server/tests/test_postgresql_integration.py)
cover concurrent consumption and restored state. These tests do not establish
a human regeneration, emergency or interrupted-recovery rehearsal.
[Host role changes](../../server/src/bookpile_server/cli/platform_admin.py)
use one timed email attempt per invocation. A fresh invocation can request a
new code. The two recovery counters do not govern role changes.
[Account changes](../../server/src/bookpile_server/api/routes/admin_account_actions.py)
use route limits and ten-minute confirmations for suspension and reactivation.

## Console capability review

The [registered-route inventory and matrix](../../server/tests/test_admin_access.py)
cover 19 routes. Review of the handlers found the following boundaries.

| Routes | Authority and evidence |
| --- | --- |
| Access (7) | WebAuthn options and verification for sign-in and step-up, session, logout and health. Origin, CSRF, challenge replay, session changes, role loss and expiry are exercised. [Health reports](../../server/src/bookpile_server/console_health.py) project fixed totals. There is no user-selected host command, Docker action, SQL statement, file or log path. |
| Accounts (5) | Directory, detail, capacity, confirmation and fixed actions. Target identifiers select accounts for these operations only. No sign-in as target, token lookup, mail-body retrieval or library content. The foreign-library membership request remains denied after admin sign-in. |
| Invitations (2) | [Creation and revocation](../../server/src/bookpile_server/api/routes/admin_invitations.py) expose a fresh invitation link only at issuance. The stored digest cannot be read back through an invitation retrieval route. |
| Incidents (5) | Query, open, close, review and reveal. [Review](../../server/src/bookpile_server/api/routes/admin_security_cases.py) uses the stored open interval and a fixed evidence broker. The aggregate has no reveal handle. Unknown or closed cases and unrelated event identifiers cannot authorize attribution. Closing requires the administrative session and CSRF. |

This review covers the exposed operations and tested denials. It does not
establish installed-host isolation or replace human acceptance.
[Earlier console evidence](2026-12-11-admin-console-evidence.md) distinguishes
keyboard and Narrator checks of invitations and directory navigation, narrow
Chrome, iPhone portrait use and passkeys from automated browser checks.
The operator also confirmed invitation revocation, suspension and reactivation
with email, session revocation and incident address reveal with step-up.
The two initial reactivation conflicts have no established cause.

## Staging storage

Operator report received on 2026-12-12. The previous manual cleanup removed
old build cache and 110 old image tags. Used space fell from 66 GB to 44 GB,
with 72 GB free. Web and console worked, the deep check passed and all three
current and three rollback images were present. No separate cleanup revision
was reported. This observation does not demonstrate automated retention.
