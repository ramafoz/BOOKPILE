"""Store bounded security incidents and reviewed opaque D6 event identifiers."""

import sqlalchemy as sa
from alembic import op


revision = "0033_admin_security_cases"
down_revision = "0032_account_suspension_notice"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "admin_security_cases",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("window_end", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "window_start < window_end AND window_end <= opened_at "
            "AND window_end - window_start <= interval '15 minutes'",
            name="ck_admin_security_case_window",
        ),
    )
    op.create_index("ix_admin_security_cases_window_end", "admin_security_cases", ["window_end"])
    op.create_table(
        "admin_security_case_events",
        sa.Column("case_id", sa.Uuid(), sa.ForeignKey("admin_security_cases.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("event_id", sa.String(64), primary_key=True),
        sa.CheckConstraint("event_id ~ '^[0-9a-f]{64}$'", name="ck_admin_security_case_event_id"),
    )
    op.execute("""
        GRANT SELECT, DELETE ON public.admin_security_cases TO bookpile_runtime;
        GRANT SELECT, INSERT ON public.admin_security_case_events TO bookpile_runtime;
        REVOKE UPDATE, DELETE ON public.admin_security_case_events FROM bookpile_runtime;
        GRANT SELECT, INSERT, UPDATE ON public.admin_security_cases TO bookpile_admin_audit_owner;
        REVOKE INSERT, UPDATE ON public.admin_security_cases FROM bookpile_runtime;
        DO $backup$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bookpile_backup') THEN
                GRANT SELECT ON public.admin_security_cases, public.admin_security_case_events TO bookpile_backup;
            END IF;
        END
        $backup$;
        CREATE FUNCTION platform_actions.change_security_case(
            p_operator uuid, p_case uuid, p_deadline timestamptz,
            p_start timestamptz, p_end timestamptz
        ) RETURNS text
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog
        AS $function$
        DECLARE
            v_now timestamptz;
            v_action text;
            v_reference text := 'INC-' || upper(p_case::text);
        BEGIN
            PERFORM pg_advisory_xact_lock(hashtextextended('security-case:' || p_case::text, 0));
            v_now := clock_timestamp();
            IF p_deadline IS NULL OR v_now >= p_deadline THEN
                RETURN 'expired';
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM public.platform_roles AS role
                JOIN public.users AS account ON account.id = role.user_id
                WHERE role.user_id = p_operator AND role.role = 'SYSTEM_ADMIN'
                  AND account.state = 'active' AND account.email_verified_at IS NOT NULL
            ) THEN
                RETURN 'unavailable';
            END IF;
            IF p_start IS NULL AND p_end IS NULL THEN
                UPDATE public.admin_security_cases SET closed_at = v_now
                 WHERE id = p_case AND closed_at IS NULL
                   AND window_start > v_now - interval '14 days';
                IF NOT FOUND THEN
                    RETURN 'unavailable';
                END IF;
                v_action := 'security_case.close';
            ELSIF p_start IS NULL OR p_end IS NULL OR p_end > v_now OR p_start >= p_end
                  OR p_start <= v_now - interval '14 days'
                  OR p_end - p_start > interval '15 minutes' THEN
                RETURN 'invalid';
            ELSE
                INSERT INTO public.admin_security_cases (id, opened_at, window_start, window_end)
                VALUES (p_case, v_now, p_start, p_end);
                v_action := 'security_case.open';
            END IF;
            PERFORM admin_audit.append_entry(
                p_operator::text, v_action, v_reference, 'defensive-investigation',
                v_reference, 'succeeded'
            );
            RETURN 'saved';
        END
        $function$;
        ALTER FUNCTION platform_actions.change_security_case(uuid, uuid, timestamptz, timestamptz, timestamptz)
            OWNER TO bookpile_admin_audit_owner;
        REVOKE ALL ON FUNCTION platform_actions.change_security_case(uuid, uuid, timestamptz, timestamptz, timestamptz)
            FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION platform_actions.change_security_case(uuid, uuid, timestamptz, timestamptz, timestamptz)
            TO bookpile_runtime;
    """)


def downgrade() -> None:
    op.execute("DROP FUNCTION platform_actions.change_security_case(uuid, uuid, timestamptz, timestamptz, timestamptz)")
    op.drop_table("admin_security_case_events")
    op.drop_table("admin_security_cases")
