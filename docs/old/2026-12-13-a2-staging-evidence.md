# Staging A2 rehearsal evidence

Status and remaining acceptance belong to the [master plan](../BOOKPILE_MASTER_WORK_PLAN.md).

On 2026-12-12 staging deployed revision `d638c55` after a verified backup.
The deep check was healthy with 433 expected and stored objects. D5 host tools
were updated. Both the operational-health and incident counters showed zero.

On 2026-12-13 the operator activated a replacement recovery-code set, checked
encrypted and paper copies, and confirmed rejection of an unused old code.
The passkey still worked. Emergency recovery with independent email succeeded,
followed by registration and use of a new passkey and activation of another
recovery-code set after checking both copies.

Synthetic D5 metric values of five and ten triggered warning and critical
emails. Actual collected values then returned healthy and a recovery email
arrived. No synthetic rejection events were inserted, and this did not test
end-to-end ingestion of real rejected assertions.
