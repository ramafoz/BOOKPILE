"""Add host-only recovery state without enabling recovery."""

from alembic import op
import sqlalchemy as sa


revision = "0035_admin_recovery_state"
down_revision = "0034_admin_recovery_storage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "platform_admin_recovery_state",
        sa.Column("user_id", sa.Uuid(), primary_key=True),
        sa.Column("role", sa.String(16), nullable=False, server_default="SYSTEM_ADMIN"),
        sa.Column("active_issuance", sa.Uuid()),
        sa.Column("failed_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("blocked_until", sa.DateTime(timezone=True)),
        sa.Column("email_failed_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("email_blocked_until", sa.DateTime(timezone=True)),
        sa.Column("pending_recovery", sa.Uuid()),
        sa.ForeignKeyConstraint(
            ["user_id", "role"], ["platform_roles.user_id", "platform_roles.role"], ondelete="CASCADE"
        ),
        sa.CheckConstraint("failed_attempts >= 0 AND failed_attempts <= 5", name="ck_admin_recovery_attempts"),
        sa.CheckConstraint("email_failed_attempts >= 0 AND email_failed_attempts <= 5", name="ck_admin_recovery_email_attempts"),
    )
    op.execute("REVOKE ALL ON public.platform_admin_recovery_state FROM PUBLIC, bookpile_runtime")
    op.execute("""
        DO $backup$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bookpile_backup') THEN
                GRANT SELECT ON public.platform_admin_recovery_state TO bookpile_backup;
            END IF;
        END
        $backup$;
    """)


def downgrade() -> None:
    op.execute("LOCK TABLE public.platform_admin_recovery_state IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $downgrade$
        BEGIN
            IF EXISTS (SELECT 1 FROM public.platform_admin_recovery_state) THEN
                RAISE EXCEPTION 'Cannot downgrade with administrator recovery state';
            END IF;
        END
        $downgrade$;
    """)
    op.drop_table("platform_admin_recovery_state")
