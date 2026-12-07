"""Link private notices to one suspension and record the resend cooldown."""

import sqlalchemy as sa
from alembic import op


revision = "0032_account_suspension_notice"
down_revision = "0031_admin_account_actions"
branch_labels = None
depends_on = None

OLD_PURPOSES = "'EMAIL_VERIFICATION', 'PASSWORD_RESET', 'ACCOUNT_DELETION_RECOVERY'"


def upgrade() -> None:
    op.create_table(
        "account_suspensions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  unique=True, nullable=False),
        sa.Column("reason", sa.String(24), nullable=True),
        sa.Column("last_notice_resent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reactivated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("email_outbox_messages", sa.Column("account_suspension_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_email_outbox_account_suspension", "email_outbox_messages", "account_suspensions",
                          ["account_suspension_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_email_outbox_messages_account_suspension_id", "email_outbox_messages", ["account_suspension_id"])
    op.drop_constraint("ck_email_outbox_purpose", "email_outbox_messages", type_="check")
    op.create_check_constraint("ck_email_outbox_purpose", "email_outbox_messages",
                               f"purpose IN ({OLD_PURPOSES}, 'ACCOUNT_SUSPENSION_NOTICE', 'ACCOUNT_REACTIVATION_NOTICE')")
    op.execute("""
        INSERT INTO public.account_suspensions (id, user_id, reason)
        SELECT gen_random_uuid(), u.id,
               CASE WHEN a.action = 'account.suspend' AND a.reason IN
                   ('account-security', 'policy-violation', 'support-request', 'review-complete')
                   THEN a.reason ELSE NULL END
        FROM public.users u
        LEFT JOIN LATERAL (
            SELECT action, reason FROM admin_audit.entries
             WHERE target_id = u.id::text AND result = 'succeeded'
               AND action IN ('account.suspend', 'account.reactivate')
             ORDER BY sequence_id DESC LIMIT 1
        ) a ON true
        WHERE u.state = 'suspended';

        REVOKE ALL ON public.account_suspensions FROM PUBLIC;
        GRANT SELECT, INSERT, UPDATE, DELETE ON public.account_suspensions TO bookpile_runtime;
        DO $backup$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bookpile_backup') THEN
                GRANT SELECT ON public.account_suspensions TO bookpile_backup;
            END IF;
        END
        $backup$;
    """)


def downgrade() -> None:
    op.execute("""
        DELETE FROM public.email_outbox_messages
         WHERE purpose IN ('ACCOUNT_SUSPENSION_NOTICE', 'ACCOUNT_REACTIVATION_NOTICE')
    """)
    op.drop_constraint("ck_email_outbox_purpose", "email_outbox_messages", type_="check")
    op.create_check_constraint("ck_email_outbox_purpose", "email_outbox_messages", f"purpose IN ({OLD_PURPOSES})")
    op.drop_index("ix_email_outbox_messages_account_suspension_id", table_name="email_outbox_messages")
    op.drop_constraint("fk_email_outbox_account_suspension", "email_outbox_messages", type_="foreignkey")
    op.drop_column("email_outbox_messages", "account_suspension_id")
    op.drop_table("account_suspensions")
