"""One-shot API image command. Configuration arrives only on standard input."""

import json
from pathlib import Path
import re
import runpy
import sys

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
import psycopg
from psycopg import sql
from sqlalchemy import create_engine, URL
from sqlalchemy.pool import NullPool

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "provision-bookpile-database-roles.py"
ROLES = runpy.run_path(str(SOURCE if SOURCE.exists() else "/usr/local/bin/bookpile-database-roles"))
GROUPS = {login: group for login, (_, group) in ROLES["ROLE_ENVIRONMENT"].items()}
GROUPS["bookpile_backup"] = "bookpile_admin_audit_backup"
FUNCTIONS = {
    "bookpile_admin_audit_writer_login": "append_entry(text,text,text,text,text,text)",
    "bookpile_admin_audit_verifier_login": "verify_chain()",
    "bookpile_admin_audit_retention_login": "prune_expired()",
}


def require(ok):
    if not ok:
        raise RuntimeError("database bootstrap refused")


def verify(cur, head):
    require(cur.execute("SELECT version_num FROM public.alembic_version").fetchall() == [(head,)])
    for login, group in GROUPS.items():
        flags = cur.execute(
            "SELECT rolcanlogin AND rolinherit AND NOT (rolsuper OR rolcreatedb OR "
            "rolcreaterole OR rolreplication OR rolbypassrls) FROM pg_roles WHERE rolname=%s",
            (login,),
        ).fetchone()
        require(flags == (True,))
        parents = cur.execute(
            "SELECT p.rolname, m.admin_option, m.inherit_option FROM pg_auth_members m "
            "JOIN pg_roles p ON p.oid=m.roleid WHERE m.member=%s::regrole", (login,)
        ).fetchall()
        require(parents == [(group, False, True)])
        # A harmless-looking direct membership must not inherit another role
        # through a group altered after installation.
        require(cur.execute(
            "SELECT NOT (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole OR "
            "rolreplication OR rolbypassrls) AND NOT EXISTS "
            "(SELECT 1 FROM pg_auth_members WHERE member=pg_roles.oid) "
            "FROM pg_roles WHERE rolname=%s", (group,)
        ).fetchone() == (True,))
        app, backup = login == "bookpile_app", login == "bookpile_backup"
        for schema in ("public", "admin_audit"):
            require(not cur.execute("SELECT has_schema_privilege(%s,%s,'CREATE')",
                                    (login, schema)).fetchone()[0])
        require(cur.execute("SELECT has_schema_privilege(%s,'admin_audit','USAGE')",
                            (login,)).fetchone() == (not app,))
        for table, read, write in (("public.books", app or backup, app),
                                   ("public.platform_roles", app or backup, False),
                                   ("admin_audit.entries", backup, False)):
            # Use OIDs so an absent schema privilege cannot mask a table grant.
            for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE"):
                expected = read if privilege == "SELECT" else write and privilege != "TRUNCATE"
                require(cur.execute("SELECT has_table_privilege(%s,%s::regclass,%s)",
                                    (login, table, privilege)).fetchone() == (expected,))
        for owner, signature in FUNCTIONS.items():
            require(cur.execute("SELECT has_function_privilege(%s,%s,'EXECUTE')",
                                (login, "admin_audit." + signature)).fetchone() == (owner == login,))
        if not app:
            require(not cur.execute(
                "SELECT EXISTS(SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname IN ('public','admin_audit') AND c.relkind IN ('r','p','S') "
                "AND (has_table_privilege(%s,c.oid,'INSERT,UPDATE,DELETE,TRUNCATE') "
                "OR has_table_privilege(%s,c.oid,'SELECT') <> %s))",
                (login, login, backup),
            ).fetchone()[0])


def install(url, passwords, marker, config, *, verify_only=False):
    require(set(passwords) == set(GROUPS) and re.fullmatch("[a-f0-9]{64}", marker))
    require(len(set(passwords.values()) | {url.password}) == len(GROUPS) + 1)
    require(all(re.fullmatch("[a-f0-9]{64}", v) for v in passwords.values()))
    head = ScriptDirectory.from_config(config).get_current_head()
    engine = create_engine(url, poolclass=NullPool, hide_parameters=True)
    with engine.begin() as conn:
        with conn.connection.driver_connection.cursor() as cur:
            require(cur.execute(
                "SELECT current_database(),current_user,rolsuper FROM pg_roles WHERE rolname=current_user"
            ).fetchone() == (url.database, url.username, True))
            require(cur.execute("SELECT pg_try_advisory_xact_lock(72461123)").fetchone()[0])
            existing = cur.execute(
                "SELECT shobj_description(oid,'pg_authid') FROM pg_roles WHERE rolname='bookpile_backup'"
            ).fetchone()
            if existing is None:
                require(not verify_only)
                require(not cur.execute(
                    "SELECT 1 FROM pg_roles WHERE rolname !~ '^pg_' AND rolname <> current_user "
                    "UNION ALL SELECT 1 FROM pg_namespace WHERE nspname !~ '^pg_' "
                    "AND nspname NOT IN ('information_schema','public') "
                    "UNION ALL SELECT 1 FROM pg_class WHERE relnamespace='public'::regnamespace "
                    "UNION ALL SELECT 1 FROM pg_proc WHERE pronamespace='public'::regnamespace "
                    "UNION ALL SELECT 1 FROM pg_type WHERE typnamespace='public'::regnamespace"
                ).fetchone())
                cur.execute(sql.SQL("CREATE ROLE bookpile_backup LOGIN INHERIT NOSUPERUSER "
                                    "NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}")
                            .format(sql.Literal(passwords["bookpile_backup"])))
                cur.execute(sql.SQL("COMMENT ON ROLE bookpile_backup IS {}").format(sql.Literal(marker)))
                cur.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO bookpile_backup")
                            .format(sql.Identifier(url.database)))
                cur.execute("GRANT USAGE ON SCHEMA public TO bookpile_backup")
                for kind in ("TABLES", "SEQUENCES"):
                    cur.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON {kind} "
                                "TO bookpile_backup")
                config.attributes["connection"] = conn
                command.upgrade(config, "head")
                ROLES["provision_logins"](cur, passwords, (False, True, True))
            else:
                require(existing == (marker,))
            verify(cur, head)
    # Verify actual logins after commit. A retry only verifies the sealed installation.
    for login, password in passwords.items():
        with psycopg.connect(host=url.host, port=url.port, dbname=url.database,
                             user=login, password=password, connect_timeout=5,
                             options="-c default_transaction_read_only=on") as session:
            require(session.execute("SELECT current_user").fetchone() == (login,))


if __name__ == "__main__":
    try:
        data = json.load(sys.stdin)
        admin = URL.create("postgresql+psycopg", username="bookpile", password=data["admin"],
                           host=data["host"], port=5432, database="bookpile")
        install(admin, data["passwords"], data["marker"], Config("/app/alembic.ini"),
                verify_only=data["verify_only"])
    except Exception:
        sys.exit("Database preparation failed. Inspect before retrying.")
    print("BOOKPILE_DATABASE_VERIFIED")
