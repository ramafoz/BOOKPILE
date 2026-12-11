# Historical Server infrastructure and account evidence

Archived from the master work plan on 2026-12-11. These are historical
observations, not current project status or operating instructions. Consult the
[master plan](../BOOKPILE_MASTER_WORK_PLAN.md) and current Server runbooks.
Addresses and backup identifiers are redacted; the original is retained in Git.

## Staging host maintenance

Evidence: the 2026-10-20 UTC maintenance window began from a clean checkout and
healthy revision `f306f30363358363d17d561268b548c2b908a8ff`. Verified backup
`[identifier redacted]` contained all 436 artefacts, and the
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

The host retained IPv4 `[address redacted]`, no global IPv6 address and no public
`AAAA` record. Host listeners and an independent workstation probe agreed that
TCP 22, 80 and 443 were reachable while 5432 and 8100 were closed/filtered; no
other public listener was present. Effective SSH policy remained public-key
authentication enabled with password and keyboard-interactive authentication
disabled.

Additional evidence: the 2026-11-21 UTC maintenance window began with verified
backup `[identifier redacted]`, containing all 433 private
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

## Deployment and housekeeping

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

## Account journey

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
