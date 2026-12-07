"""Apply account state and session changes with immutable audit."""

import sqlalchemy as sa
from alembic import op


revision = "0031_admin_account_actions"
down_revision = "0030_admin_invitation_creation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "platform_account_confirmations",
        sa.Column("operator_id", sa.Uuid(), sa.ForeignKey("platform_admin_access.user_id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("target_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("action", sa.String(24), nullable=False),
        sa.Column("reason", sa.String(24), nullable=False),
        sa.Column("session_hash", sa.String(64), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.execute("""
        REVOKE ALL ON public.platform_account_confirmations FROM PUBLIC;
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.platform_account_confirmations TO bookpile_runtime;
        DO $backup$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bookpile_backup') THEN
                GRANT SELECT ON public.platform_account_confirmations TO bookpile_backup;
            END IF;
        END
        $backup$;
        GRANT SELECT (id, state, email_verified_at), UPDATE (state, updated_at)
            ON public.users TO bookpile_admin_audit_owner;
        GRANT SELECT (user_id, revoked_at), UPDATE (revoked_at)
            ON public.user_sessions TO bookpile_admin_audit_owner;
        GRANT SELECT (user_id, role) ON public.platform_roles TO bookpile_admin_audit_owner;

        CREATE FUNCTION platform_actions.apply_account_action(
            p_operator uuid, p_target uuid, p_action text, p_reason text, p_authorized_until timestamptz
        ) RETURNS text
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog
        AS $function$
        DECLARE
            v_state text;
            v_verified_at timestamptz;
            v_now timestamptz;
        BEGIN
            IF p_operator IS NULL OR p_target IS NULL OR p_operator = p_target
                OR p_action IS NULL OR p_action NOT IN ('suspend', 'reactivate', 'revoke_sessions')
                OR p_reason IS NULL OR p_reason NOT IN ('account-security', 'policy-violation', 'support-request', 'review-complete')
                OR NOT EXISTS (
                    SELECT 1 FROM public.platform_roles WHERE user_id = p_operator AND role = 'SYSTEM_ADMIN'
                )
            THEN
                RETURN 'unavailable';
            END IF;

            SELECT state, email_verified_at INTO v_state, v_verified_at
              FROM public.users WHERE id = p_target FOR UPDATE;
            IF NOT FOUND OR v_verified_at IS NULL
                OR v_state <> (CASE WHEN p_action = 'reactivate' THEN 'suspended' ELSE 'active' END)
                OR EXISTS (SELECT 1 FROM public.platform_roles WHERE user_id = p_target AND role = 'SYSTEM_ADMIN')
            THEN
                RETURN 'unavailable';
            END IF;

            v_now := clock_timestamp();
            IF p_authorized_until IS NULL OR v_now >= p_authorized_until THEN
                RETURN 'expired';
            END IF;

            UPDATE public.user_sessions SET revoked_at = v_now
             WHERE user_id = p_target AND revoked_at IS NULL;
            IF p_action <> 'revoke_sessions' THEN
                UPDATE public.users
                   SET state = CASE WHEN p_action = 'suspend' THEN 'suspended' ELSE 'active' END,
                       updated_at = v_now
                 WHERE id = p_target;
            END IF;
            PERFORM admin_audit.append_entry(
                p_operator::text, 'account.' || p_action, p_target::text,
                p_reason, gen_random_uuid()::text, 'succeeded'
            );
            RETURN 'applied';
        END
        $function$;

        ALTER FUNCTION platform_actions.apply_account_action(uuid, uuid, text, text, timestamptz)
            OWNER TO bookpile_admin_audit_owner;
        REVOKE ALL ON FUNCTION platform_actions.apply_account_action(uuid, uuid, text, text, timestamptz) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION platform_actions.apply_account_action(uuid, uuid, text, text, timestamptz)
            TO bookpile_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DROP FUNCTION platform_actions.apply_account_action(uuid, uuid, text, text, timestamptz);
        REVOKE SELECT (id, state, email_verified_at), UPDATE (state, updated_at)
            ON public.users FROM bookpile_admin_audit_owner;
        REVOKE SELECT (user_id, revoked_at), UPDATE (revoked_at)
            ON public.user_sessions FROM bookpile_admin_audit_owner;
        REVOKE SELECT (user_id, role) ON public.platform_roles FROM bookpile_admin_audit_owner;
    """)
    op.drop_table("platform_account_confirmations")
