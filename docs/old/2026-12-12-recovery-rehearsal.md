# Historical Server recovery rehearsal evidence

This document records historical observations; current status and remaining
gates belong only in the [master work plan](../BOOKPILE_MASTER_WORK_PLAN.md).

On 2026-12-12, staging deployed revision `ae78435` after a verified backup.
Readiness and deep reconciliation were healthy with no private-object
discrepancies. The existing temporary administrator assignment was retained.

Using a separate staging test account, the operator created an encrypted
recovery file, opened it on Windows, confirmed the copies, and completed the
passkey and independent-mail confirmation for activation. A recovery code and
the independent email confirmation then allowed registration of a replacement
passkey and access to the administration panel. Reusing the consumed recovery
code was rejected, and an iPhone Face ID passkey assertion continued to work.

Face ID was used for both the original and replacement credentials; the operator
could not identify which credential the phone selected in the last assertion.
This observation does not establish that the original credential was tested
or that it remained valid. A separate local automated test used two distinct
synthetic keys and verified that the old key was rejected and the new key was
accepted; it is not evidence of which key the iPhone selected. Additional
recovery acceptance remains governed by the master plan. No recovery codes,
email contents, account identifiers, network
addresses or private-object identifiers are included here.
