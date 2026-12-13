# ADR 0018: Offline recovery of a platform passkey

## Status

The operator decisions below govern host recovery. Implementation and
acceptance are tracked in the [master work plan](../BOOKPILE_MASTER_WORK_PLAN.md).
The operator approved SSH-only lost-passkey recovery, invalidating all recovery
codes after restore, and a storage-first implementation on 2026-12-09. This
does not approve deployment, emergency use or the remaining detailed choices.
On 2026-12-11 the operator chose two offline copies of the same recovery codes:
an encrypted file outside BOOKPILE and a paper copy, and approved the proposed
SSH, recovery-code and independent-email confirmation flow. The operator also
approved keeping one exceptional SSH and independent-email recovery path when
the passkey and recovery codes are unavailable, including after a restore and
without requiring a restore. The operator chose a password-encrypted `age` file
for offline custody.
The operator decided that one email both warns of the initiated recovery and
provides its confirmation code, with no separate failed-attempt notices. The
same email authorizes replacement-passkey registration for ten minutes; after
expiry the operator can request another. The operator approved entering the
same email code once in SSH and once during browser registration. The master
plan and ADR 0017 record the notification decision. These approvals do not
authorize deployment or live recovery.
The operator chose ten single-use recovery codes and a 15-minute pause after
five incorrect recovery-code attempts. The file and paper contain identical
copies of the same set; neither copy creates additional uses.
This decision refines ADR 0017 and does not change its requirement for a normal
account and registered passkey before an administrative session is issued.

## Context

An operator can lose the registered passkey. An ordinary account session or a
recovery code alone must not become an administrative session. Recovery codes
also cannot be allowed to reappear as unused when an older backup is restored.

## Decision

1. Generate ten high-entropy, individually single-use recovery codes during the
   authorized offline enrolment workflow. Store only digests, reveal the codes
   once through an explicitly chosen protected offline delivery, and never put
   them in email, logs, URLs, audit fields or application responses. Existing
   enrolled operators need an explicit, audited issuance path.
2. Recovery is an interactive host-side operation. It requires the existing
   active, verified account and explicit platform assignment, a recovery code,
   an independently delivered short-lived operator-email confirmation and an
   exact typed host confirmation. It does not create an administrative session
   and does not grant library membership. Normal account authentication and a
   newly registered passkey are required before the console can be entered.
3. Serialize attempts for the target administrator. In one database transaction,
   verify and consume exactly one code, invalidate the old credential and all
   admin session/challenge/step-up state, prepare a time-limited first-passkey
   confirmation, and append the immutable audit result. An audit failure rolls
   back the credential change and code consumption. Concurrent use must yield
   at most one success. Reject expired, revoked or mismatched authorization.
   The same confirmed email authorizes the replacement-passkey registration
   for ten minutes, bound to the eligible account and recovery request. If it
   expires before registration, an authorized SSH operator may request a new
   email. Use audited reissue state so a consumed recovery code need not be
   reused, expired authorization cannot be replayed and incomplete recovery
   cannot create an administrative session. No additional confirmation email
   is needed when recovery finishes within the validity window. Cancelling
   before the host transaction commits leaves the recovery code unused;
   cancelling browser registration after commit does not undo consumption,
   and continuation uses the same incomplete-recovery reissue flow.
4. Send one confirmation email to the independent operator mailbox before a
   recovery code can be submitted. Its text also warns that recovery was
   requested; it does not claim that recovery succeeded. Without the delivered
   and correctly entered confirmation, recovery cannot proceed. Rejected codes,
   confirmations and delivery failures produce a committed immutable failure
   audit without changing credentials or consuming a valid recovery code.
   Audit failure denies recovery. No separate failed-attempt or outcome email
   is required. Do not treat SMTP acceptance alone as proof of delivery.
   Bound attempts by administrator identity and the applicable trusted host
   boundary. This design adds no web recovery endpoint. Any future web path
   requires a separate reviewed decision and ordinary-session, CSRF and
   validated-client-IP controls.
5. Regeneration is a separately confirmed, audited operation that invalidates
   the complete previous set atomically. Follow ADR 0017's five-minute passkey
   step-up and single-use ten-minute independent email confirmation for
   regeneration.
6. A database restore invalidates all restored recovery codes and temporary
   recovery state before service access resumes, so an older snapshot cannot
   resurrect a consumed code. When the passkey and recovery codes are
   unavailable, the separately authorized host emergency procedure may reset
   and prepare the credential using independent email confirmation and
   immutable audit, whether or not a restore occurred. It invalidates any old
   recovery codes. The operator then registers a new passkey and performs a
   fresh step-up before regenerating codes. Backups preserve the immutable
   audit and follow existing encryption rules.
7. Test generation and redaction, invalid and reused codes, confirmation expiry,
   role revocation, simultaneous consumption, transactional audit and delivery
   failure, and restore against disposable PostgreSQL databases ending in
   `_test`. Rehearse the full process on staging with synthetic identities and
   retain only redacted evidence before closing the corresponding A2 criteria.

## Implementation boundaries

The isolated host command supports issuance, status, recovery, reissue and
emergency replacement. Browser registration uses the existing passkey route.
There is no web recovery command. See the [Server runbook](../server/SERVER_OPERATIONS_AND_SECURITY.md).

Recovery records belong to the explicit platform assignment, independently of
library membership. Revoking that assignment removes its recovery records;
re-enrolling the same account must not revive them. The application runtime
must have no direct read/write access to the recovery table. The isolated host
administration credential owns recovery transitions; encrypted backups retain
the table, but the restore compatibility procedure removes every restored
record before service access resumes. A downgrade must refuse to discard
nonempty recovery storage.

The existing first-passkey preparation command refuses to overwrite a
registered credential. Preserve that boundary. Recovery must be a separate
explicit operation, never an added fallback in ordinary registration/login.
Successful recovery must also clear pending account-action email confirmations,
not just the passkey challenge, administrative session and step-up fields.
Recheck the active account and platform assignment under the same lock used
for code consumption; a code by itself is never authorization.

## Recovery protocol

The host command runs interactively on the isolated platform-administration
service. It checks the environment, target account and explicit role, and
records an immutable attempt before sending a single warning/confirmation
email. A failed initial audit prevents the email and any recovery change.
The email contains one randomly generated confirmation secret and a reference;
its ten-minute deadline starts when it is issued, not when it is entered.
The secret never appears in logs, command arguments, audit fields or URLs.

The operator enters that confirmation secretly on the host. A correct,
unexpired confirmation permits one recovery-code attempt; an incorrect code,
expired confirmation, delivery failure or cancellation changes no credential
and consumes no valid recovery code. A new attempt requires a new email.
Only a protected terminal prompt receives the recovery code. The comparison is
against stored digests, and no secret is retained in plaintext.

Each code has at least 128 bits of cryptographic randomness and a separately
stored 32-byte digest. It may succeed once, across either offline copy, until
the set is revoked or replaced. Five incorrect recovery-code attempts for an
administrator cause a 15-minute pause measured from the fifth failure; a
blocked attempt must not consume a valid code or extend the pause. The shared
counter must persist across command restarts and concurrent workers, be scoped
to the explicit administrator and trusted host boundary, and fail closed if
the backing store is unavailable. The pause does not delete codes. Five incorrect host recovery email confirmations independently
trigger a 15-minute pause. WebAuthn remains subject to its own limits.

For a valid attempt, the host locks the account, role and relevant recovery
state in a consistent order, rechecks eligibility and commits code consumption,
credential/session/challenge/step-up invalidation, removal of pending account
action confirmations, the time-limited registration authorization and the
immutable success audit together. If any part fails, none of those changes
commit. Concurrent attempts must not both consume the same code. A rejected
attempt is committed as a separate failure audit when the audit database is
available; if it is unavailable the command fails closed and reports that the
audit could not be recorded. It must not claim an audit row exists.

Registration uses the existing normal sign-in and WebAuthn registration path.
The browser ceremony requires the **same emailed confirmation** again,
plus the authenticated account and an origin-bound WebAuthn challenge. The
confirmation has one use at the host stage and one use for this registration,
not an unrestricted reusable credential. Store only its digest and original
deadline, associate it with the target recovery and never create an admin
session until the replacement key has been registered and used for sign-in.
The operator approved this two-entry interaction on 2026-12-11.

If the deadline expires after the credential reset but before registration,
the host may send a fresh email for the same incomplete recovery. Reissue must
be explicitly requested, audited and limited to the same eligible account; it
invalidates the earlier confirmation and does not ask for a consumed recovery
code again. It cannot reset another credential, create an admin session, or
revive an authorization invalidated by role revocation or database restore.
The host stores the registration digest and deadline on the administrator
access record. The browser verifies the same confirmation through the existing
registration path. Reissue checks the pending recovery reference.

## Protected offline delivery

The operator chose two copies of the same code set: a password-encrypted
[`age`](https://github.com/FiloSottile/age) file kept outside BOOKPILE and a
paper copy. Use the standard interoperable `age` passphrase format rather than
inventing a BOOKPILE-specific encryption format. Use the pinned `pyrage` implementation
on the host and a documented independent Windows decryptor;
opening the file must not require a working BOOKPILE server. The operator
chooses and enters a nonempty file passphrase in a protected interactive prompt;
it must not be sent by email or recorded in logs, audit, arguments or stored
configuration. Do not select `age`'s auto-generated passphrase mode, which
would display the generated passphrase in the terminal.

Generate the code set in memory and pass it directly to the encryptor. Never
write plaintext codes to server files, container logs or ordinary command
output. Export only the encrypted file through a temporary, operator-only host
location and encrypted SSH transfer; a failed write or transfer must not be
reported as a completed issuance. On the operator's computer, open the file
locally and make the paper copy; the operator is responsible for keeping the
file passphrase and both copies safe. The printed copy and any intentional
local display expose the codes to their surroundings and are not shared with
BOOKPILE.

Include the same non-secret issuance reference in the encrypted file and in
the host's confirmation prompt, so the operator can match the opened file to
the pending issuance without revealing any code. The temporary server-side
file is ciphertext only, accessible to the authorized operator, and is
removed after successful transfer/activation or by a bounded cleanup of an
abandoned issuance. A failed transfer, wrong passphrase or aborted prompt
cannot activate the set.

Issuance must not activate a new set or invalidate an existing one merely
because a file was produced. Require the operator to confirm that the file can
be opened and that both copies were saved. Only then activate the new hashes
and invalidate the old set in the same audited transaction; a failed audit
leaves the previous set unchanged. A staged set is never accepted for recovery.
If the process or connection ends before activation, it must be clear that the
new file is not active. If it ends after commit but before the success message,
provide an audited, secret-free status check identifying the active issuance
without redisplaying codes. Do not hold database locks throughout the manual
copy and paper-storage steps. Design the pending issuance and cleanup so
abandoned encrypted files, retries, or role revocation cannot activate a set
later without a new authorized confirmation.

## Exceptional SSH recovery

When the operator cannot use the passkey or any recovery code, the explicitly
chosen emergency action uses the existing authorized SSH host boundary and the
independent operator mailbox. A prior database restore is not a prerequisite.
This is one exceptional route, not another stack of recovery methods: if SSH or
the operator mailbox is also unavailable, it cannot complete. SSH alone or a
normal BOOKPILE session alone is insufficient.

Use the same single-email, ten-minute and two-entry flow described above, but
without asking for an unavailable recovery code. Before changing anything,
verify the active, verified account and explicit platform assignment and require
the exact typed host confirmation. In one transaction invalidate the old
passkey, administrative session/challenge/step-up state, pending account-action
confirmations and **all** old recovery codes; prepare the new registration and
append the immutable audit result. An audit failure rolls back the changes. The
operator registers a replacement passkey in the browser, signs in with it and
uses the separately confirmed regeneration flow to create a fresh code set.
This retains the ordinary account's existing library memberships and grants no
new ones. It does not silently bypass a failed code attempt: the operator must
choose the exceptional action explicitly and receive a new email confirmation.

## Acceptance requirements

- Verify the protected `age` delivery and activation protocol,
  including refusal to activate unconfirmed material, role revocation,
  readable Windows output and the ability to make the paper copy.
- Initial issuance, issuance for existing operators and regeneration need
  separate eligibility rules. Regeneration consumes current passkey step-up
  and independent operator-email confirmation and replaces the old set in one
  audited transaction. Host access alone does not waive either factor.
- The single recovery confirmation proves independent-mailbox access and also
  authorizes registration for ten minutes. Verify the two-stage binding and
  safe expiry, retry and reissue so one confirmed recovery cannot authorize
  another and a credential reset cannot strand the operator.
- The confirmation/start-warning email is sent before code entry. Accept at
  most one recovery-code attempt after each successful, unexpired email
  confirmation; a further attempt needs a new email and confirmation. Failure
  to deliver or confirm prevents code entry. Audit initiation and outcome;
  the email reports a request, not the result. Verify confirmation delivery,
  expiration and safe retry without treating SMTP acceptance as mailbox receipt.
- The exceptional host path requires explicit invocation, independent email
  confirmation and immutable audit. It is available for lost passkey and codes
  regardless of restore history; it is not an automatic fallback after an
  invalid code. Provider/host recovery remains protected by provider MFA under
  ADR 0017. This gives anyone controlling both SSH host administration and the
  operator mailbox the ability to reset a platform passkey; protect both.
- Verify lock ordering shared with role revocation, per-administrator and
  trusted-host attempt limits, and generic failure reporting in the host
  command. Cancellation before the host commit must not consume a
  code; cancellation after that commit retains the pending registration and
  never consumes a second code merely to continue it. Database/audit
  unavailability denies recovery and reports an operational failure; it cannot
  promise an audit row in an unavailable database.

Distinguish schema and transaction tests, real email delivery and operator
rehearsals. For private beta, verify delivery failure, retry, revoked roles,
stale confirmations, simultaneous use of one code and restoration of a backup
taken before consumption. Restored codes must be unusable. Automated reissue
coverage suffices for interrupted registration. The operator accepts this
scope without forced process exits around activation or simultaneous
regeneration trials. Atomic replacement and audit requirements still apply.

## Consequences

This design deliberately requires host access during lost-passkey recovery.
It avoids a code-only web login and keeps the existing passkey boundary. A
restore disables recovery codes until a separately authorized reissuance, so
the operator must preserve a tested host break-glass path and independent
mailbox. The host break-glass path needs a separate security review and
operational rehearsal. Detailed commands belong in the Server runbook.
