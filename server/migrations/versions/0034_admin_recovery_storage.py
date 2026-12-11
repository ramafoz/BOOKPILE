"""Add host-only recovery-code storage without enabling recovery."""

from alembic import op
import sqlalchemy as sa


revision = "0034_admin_recovery_storage"
down_revision = "0033_admin_security_cases"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "platform_admin_recovery_codes",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("code_hash", sa.LargeBinary(), nullable=False),
        sa.Column("role", sa.String(16), server_default="SYSTEM_ADMIN", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("user_id", "code_hash"),
        sa.ForeignKeyConstraint(
            ["user_id", "role"], ["platform_roles.user_id", "platform_roles.role"],
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("length(code_hash) = 32", name="ck_admin_recovery_hash_length"),
        sa.CheckConstraint(
            "consumed_at IS NULL OR consumed_at >= created_at",
            name="ck_admin_recovery_consumed_at",
        ),
    )
    # Override the public-schema default grants; the web runtime has no access.
    op.execute("REVOKE ALL ON public.platform_admin_recovery_codes FROM PUBLIC, bookpile_runtime")
    op.execute("""
        DO $backup$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bookpile_backup') THEN
                GRANT SELECT ON public.platform_admin_recovery_codes TO bookpile_backup;
            END IF;
        END
        $backup$;
    """)


def downgrade() -> None:
    op.execute("LOCK TABLE public.platform_admin_recovery_codes IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $downgrade$
        BEGIN
            IF EXISTS (SELECT 1 FROM public.platform_admin_recovery_codes) THEN
                RAISE EXCEPTION 'Cannot downgrade with administrator recovery code data';
            END IF;
        END
        $downgrade$;
    """)
    op.drop_table("platform_admin_recovery_codes")
