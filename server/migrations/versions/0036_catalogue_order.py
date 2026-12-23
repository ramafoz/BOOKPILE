"""Remember catalogue ordering for each library membership."""

from alembic import op
import sqlalchemy as sa


revision = "0036_catalogue_order"
down_revision = "0035_admin_recovery_state"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for name, length, default in (
        ("catalogue_sort_by", 32, "title"),
        ("catalogue_sort_order", 4, "asc"),
    ):
        op.add_column(
            "library_memberships",
            sa.Column(name, sa.String(length), nullable=False, server_default=default),
        )


def downgrade() -> None:
    op.drop_column("library_memberships", "catalogue_sort_order")
    op.drop_column("library_memberships", "catalogue_sort_by")
