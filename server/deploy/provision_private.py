"""Offline first installation only. No database or provider operations."""

from contextlib import ExitStack
import getpass
import hashlib
import ipaddress
import os
from pathlib import Path
import re
import runpy
import secrets
import stat
import sys
import warnings

DEPLOY = Path(__file__).resolve().parent
MONITORS = runpy.run_path(str(DEPLOY / "host-inventory.py"))["MONITORS"]
APP = "BOOKPILE_SERVER_"
SOURCE = APP + "PRIVATE_OBJECT_S3_"
DEST = APP + "OPERATIONAL_BACKUP_S3_"
DB = APP + "DATABASE_URL"
ROLES = ".env.database-roles"
RUNTIME = ".env.production.runtime"
AUDITS = {"writer": ".env.admin-audit", "verifier": ".env.admin-audit-verifier",
          "retention": ".env.admin-audit-retention"}
ENV_FILES = (ROLES, *AUDITS.values(), RUNTIME, ".env.backup", ".env.production")
KEY = "raw-evidence-hmac.key"
FILES = (*ENV_FILES, KEY, *("healthchecks-" + m + ".curl" for m in MONITORS))
RECEIPT = "private-configuration.sha256"
DOMAIN = r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}"
EMAIL = r"[^@\s<>]+@" + DOMAIN
UUID = r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}"


def require(condition):
    if not condition:
        raise ValueError("private configuration refused")


def hidden(label):
    # getpass normally falls back to echoing input if terminal control fails.
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass(label + " (hidden): ")


def parse(text):
    result = {}
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        key, value = line.split("=", 1)
        require(key not in result and re.fullmatch(r"BOOKPILE_[A-Z0-9_]+", key))
        result[key] = value.removeprefix("'").removesuffix("'")
    return result


def encode(values):
    lines = []
    for key, value in values.items():
        require(value and value.isprintable() and value == value.strip()
                and "'" not in value and "\\" not in value and "replace-" not in value.lower())
        if not re.fullmatch(r"[\w./:@+-]+", value):
            value = "'" + value + "'"
        lines.append(key + "=" + value + "\n")
    return "".join(lines).encode()


def database(login, password):
    return f"postgresql+psycopg://{login}:{password}@db:5432/bookpile"


def generate(previous, ask=hidden):
    """Replay only sealed blocks, deriving dependent values from their owners."""
    def fields(name):
        return parse(previous.get(name, b"").decode())

    def template(name):
        return parse((DEPLOY.parent / (name + ".example")).read_text(encoding="utf-8"))

    used = set()

    def unique(value):
        require(value and value not in used)
        used.add(value)
        return value

    def secret(old, key):
        return unique(old[key] if key in old else secrets.token_hex(32))

    def entry(old, key, pattern=r".+", label=None):
        value = old[key] if key in old else ask(label or key)
        if (not re.fullmatch(pattern, value) or not value.isprintable()
                or value != value.strip() or any(c in value for c in "'\\")
                or re.search(r"replace-|example\.(com|net|org)\b|\.invalid\b", value, re.I)):
            raise ValueError("invalid input for " + key)
        return value

    old = fields(ROLES)
    admin = old.get("BOOKPILE_DATABASE_MIGRATOR_URL")
    password = unique(admin.split(":", 2)[2].split("@")[0] if admin else secrets.token_hex(32))
    migrator = database("bookpile", password)
    roles = {"BOOKPILE_DATABASE_MIGRATOR_URL": migrator.replace("+psycopg", "")}
    for key in template(ROLES):
        if key.endswith("_PASSWORD"):
            roles[key] = secret(old, key)
    yield ROLES, encode(roles)
    for role, name in AUDITS.items():
        login = "bookpile_admin_audit_" + role + "_login"
        url = database(login, roles["BOOKPILE_DATABASE_ADMIN_AUDIT_" + role.upper() + "_PASSWORD"])
        yield name, encode({"BOOKPILE_ADMIN_AUDIT_DATABASE_URL": url})

    base = template(".env.production")
    old = fields(RUNTIME)
    runtime = {k: v for k, v in base.items() if k.startswith(APP)
               and k not in (APP + "APP_DATABASE_URL", APP + "MIGRATOR_DATABASE_URL")}
    revision = entry(old, APP + "DEPLOYMENT_REVISION", r"[a-f0-9]{40}")
    domain = entry(old, APP + "ALLOWED_HOSTS", DOMAIN, "Final bare production hostname")
    require(domain != "staging.bookpile.gal")
    proxy = entry(old, APP + "TRUSTED_PROXY_CIDRS", label="Reviewed private Docker network CIDR")
    network = ipaddress.IPv4Network(proxy)
    require(any(network.subnet_of(ipaddress.IPv4Network(block))
                for block in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
    app_url = database("bookpile_app", roles["BOOKPILE_DATABASE_APP_PASSWORD"])
    runtime.update({APP + "DEPLOYMENT_REVISION": revision, APP + "ALLOWED_HOSTS": domain,
                    APP + "PUBLIC_BASE_URL": "https://" + domain,
                    APP + "TRUSTED_PROXY_CIDRS": proxy, DB: app_url})
    for suffix in ("RATE_LIMIT_KEY_SECRET", "EMAIL_OUTBOX_ENCRYPTION_SECRET"):
        runtime[APP + suffix] = secret(old, APP + suffix)
    for suffix, pattern in (
        ("ERROR_REPORTING_DSN", r"https://[\w-]+@" + DOMAIN + r"/[0-9]+"),
        ("SMTP_HOST", DOMAIN), ("SMTP_USERNAME", r".+"), ("SMTP_PASSWORD", r".+"),
        ("SMTP_FROM_EMAIL", r"(?:" + EMAIL + "|[^<>]+ <" + EMAIL + ">)"),
        ("ADMIN_OPERATOR_EMAIL", EMAIL), ("ACCOUNT_REVIEW_EMAIL", EMAIL),
    ):
        runtime[APP + suffix] = entry(old, APP + suffix, pattern)
    unique(runtime[APP + "SMTP_PASSWORD"])

    def storage(values, old, prefix, label, credentials_only=False):
        if not credentials_only:
            for suffix, pattern in (("ENDPOINT_URL", "https://" + DOMAIN + "/?"),
                                    ("REGION", r"[\w-]+"), ("BUCKET", r"[a-z0-9.-]{3,63}")):
                values[prefix + suffix] = entry(old, prefix + suffix, pattern, label + " " + suffix)
        for suffix in ("ACCESS_KEY_ID", "SECRET_ACCESS_KEY"):
            values[prefix + suffix] = unique(entry(old, prefix + suffix, r"\S+", label + " " + suffix))

    storage(runtime, old, SOURCE, "Application S3")
    yield RUNTIME, encode(runtime)
    old = fields(".env.backup")
    backup = template(".env.backup")
    backup[APP + "DEPLOYMENT_REVISION"] = revision
    backup_password = old[DB].split(":", 2)[2].split("@")[0] if DB in old else secrets.token_hex(32)
    backup[DB] = database("bookpile_backup", unique(backup_password))
    for suffix in ("ENDPOINT_URL", "REGION", "BUCKET", "ADDRESSING_STYLE", "PREFIX"):
        backup[SOURCE + suffix] = runtime[SOURCE + suffix]
    storage(backup, old, SOURCE, "Read-only source S3", True)
    storage(backup, old, DEST, "Encrypted backup destination")
    require(backup[DEST + "ENDPOINT_URL"].rstrip("/") != runtime[SOURCE + "ENDPOINT_URL"].rstrip("/"))
    encryption = APP + "OPERATIONAL_BACKUP_ENCRYPTION_SECRET"
    backup[encryption] = secret(old, encryption)
    backup[APP + "OPERATIONAL_BACKUP_ENCRYPTION_KEY_ID"] = "production-" + revision[:12]
    yield ".env.backup", encode(backup)

    old = fields(".env.production")
    require(not old.get("BOOKPILE_REHEARSAL_HASH"))
    deploy = {k: v for k, v in base.items() if not k.startswith(APP)}
    # Persist immutable references for subsequent scheduled Compose jobs too.
    verifier = runpy.run_path(str(DEPLOY / "verify-acceptance.py"))
    for version in verifier["PINS"]:
        if version.endswith("-" + revision[:12]):
            raw = (DEPLOY / "acceptance" / (version + ".json")).read_bytes()
            record = verifier["verify"](version, raw)
            require(record["commit"] == revision)
            repository = runpy.run_path(str(DEPLOY / "fetch-release.py"))["IMAGE"]
            for service, digest_value in record["images"].items():
                deploy["BOOKPILE_" + service.upper() + "_IMAGE"] = repository + "@" + digest_value
    deploy.update({
        APP + "ENVIRONMENT": "production", APP + "DEPLOYMENT_REVISION": revision,
        APP + "PUBLIC_BASE_URL": "https://" + domain, DB: app_url,
        APP + "APP_DATABASE_URL": app_url, APP + "MIGRATOR_DATABASE_URL": migrator,
        "BOOKPILE_POSTGRES_PASSWORD": password, "BOOKPILE_A3_DATABASE_ROLES_ENABLED": "true",
        # Compose fallback for direct invocations. The wrapper alone exports
        # BOOKPILE_RUNTIME_ENV_FILE from the reviewed A3 selector.
        "BOOKPILE_ENV_FILE": RUNTIME, "BOOKPILE_A3_RUNTIME_ENV_FILE": RUNTIME,
        "BOOKPILE_SITE_ADDRESS": "https://" + domain,
        "BOOKPILE_TLS_EMAIL": entry(old, "BOOKPILE_TLS_EMAIL", EMAIL),
    })
    yield ".env.production", encode(deploy)
    yield KEY, previous[KEY] if KEY in previous else secrets.token_bytes(32)

    checks = {}
    for monitor in MONITORS:
        name = "healthchecks-" + monitor + ".curl"
        group = monitor.removesuffix("-open").removesuffix("-recovery")
        if group not in checks:
            if name in previous:
                identifier = re.search(rb"hc-ping.com/([a-f0-9-]+)", previous[name])[1].decode()
            else:
                identifier = ask("Healthchecks " + group + " UUID (without URL)")
            require(re.fullmatch(UUID, identifier))
            checks[group] = unique(identifier)
        source = (DEPLOY / (name + ".example")).read_text(encoding="utf-8")
        text, count = re.subn(r"(?<=hc-ping.com/)replace-[a-z-]+", checks[group], source)
        require(count == 1)
        yield name, text.encode()


def read_private(directory, name, uid, gid):
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as stream:
        meta = os.fstat(fd)
        require(stat.S_ISREG(meta.st_mode) and meta.st_nlink == 1
                and stat.S_IMODE(meta.st_mode) == 0o600 and meta.st_uid == uid
                and meta.st_gid == gid and 0 < meta.st_size <= 65536)
        return stream.read(65537)


def digest(content):
    return hashlib.sha256(content).hexdigest().encode() + b"\n"


def snapshot(private, destinations):
    receipt = read_private(private, RECEIPT, 0, 0) or b""
    previous = {}
    expected = b""
    for name in FILES:
        directory, uid, gid = destinations[name]
        data = read_private(directory, name, uid, gid)
        if data is not None:
            require(name == FILES[len(previous)])
            previous[name] = data
            expected += digest(data)
    require(expected == receipt)
    return previous


def save(private, destination, name, content):
    directory, uid, gid = destination
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    require(0 < len(content) <= 65536)
    fd = os.open(name, flags, 0o600, dir_fd=directory)
    with os.fdopen(fd, "wb") as stream:
        stream.write(content)
        stream.flush()
        os.fchown(fd, uid, gid)
        os.fsync(fd)
    os.fsync(directory)
    with os.fdopen(os.open(RECEIPT, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW,
                           0o600, dir_fd=private), "ab") as stream:
        stream.write(digest(content))
        stream.flush()
        os.fsync(stream.fileno())
    os.fsync(private)


def prepare(private, destinations, mode, ask=hidden):
    previous = snapshot(private, destinations)
    sequence = generate(previous, ask)
    for name, data in previous.items():
        require(next(sequence) == (name, data))
    for name in FILES:
        print("KEEP" if name in previous else "CREATE", name)
    if mode != "apply" or len(previous) == len(FILES):
        print("Verified private files:", len(previous), "of", len(FILES))
        return
    require(sys.stdin.isatty() and input("Type CONFIGURE PRODUCTION: ") == "CONFIGURE PRODUCTION")
    for name, content in sequence:
        require(snapshot(private, destinations) == previous)
        save(private, destinations[name], name, content)
        previous[name] = content
        require(snapshot(private, destinations) == previous)
        print("Verified block written:", name, flush=True)
    require(snapshot(private, destinations) == previous and len(previous) == len(FILES))
    print("Private files prepared. Provider and database checks remain separate.")


def configure(host, mode, target, user, *, after_check=None):
    import fcntl

    try:
        require(target == "production" and os.environ.get("SUDO_USER") == user.name)
        require(all(step.kind == "KEEP" for step in host.layout(target, user)))
        require(host.info(host.ROOT / "etc/bookpile/activation-started") is None)
        for suffix in ("staging.runtime", "staging.backup"):
            require(host.info(host.ROOT / "opt/bookpile/server" / (".env." + suffix)) is None)
        with ExitStack() as stack:
            def directory(path, uid):
                fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
                stack.callback(os.close, fd)
                meta = os.fstat(fd)
                require(meta.st_uid == uid and not meta.st_mode & 0o022)
                return fd

            private = directory(host.ROOT / "etc/bookpile", 0)
            fcntl.flock(private, fcntl.LOCK_EX | fcntl.LOCK_NB)
            checkout = directory(host.ROOT / "opt/bookpile", user.uid)
            server = os.open("server", os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY, dir_fd=checkout)
            stack.callback(os.close, server)
            meta = os.fstat(server)
            require(meta.st_uid == user.uid and not meta.st_mode & 0o022)
            destinations = {n: (server, user.uid, user.gid) if n in ENV_FILES else (private, 0, 0)
                            for n in FILES}
            prepare(private, destinations, mode)
            if after_check is not None:
                after_check(private, destinations)
    except (OSError, ValueError, KeyError, IndexError, TypeError, EOFError, getpass.GetPassWarning):
        raise host.Blocked("private configuration incomplete or inconsistent; inspect before retrying") from None
