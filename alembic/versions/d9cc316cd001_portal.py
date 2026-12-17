"""Yandex identities and revocable browser sessions."""
from alembic import op
import sqlalchemy as sa

revision = "d9cc316cd001"
down_revision = "5cfae1470624"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("yandex_uid", sa.String(64), unique=True))
    op.add_column("users", sa.Column("yandex_login", sa.String(128)))
    op.add_column("users", sa.Column("admin_binding", sa.String(128), unique=True))
    op.add_column("users", sa.Column("last_login", sa.DateTime(timezone=True)))
    op.create_table("portal_sessions",
                    sa.Column("digest", sa.LargeBinary, primary_key=True),
                    sa.Column("user_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
                    sa.Column("expires", sa.DateTime(timezone=True), nullable=False, index=True))
    op.create_table("oauth_flows",
                    sa.Column("digest", sa.LargeBinary, primary_key=True),
                    sa.Column("screening_id", sa.Uuid, sa.ForeignKey("screening_sessions.id", ondelete="CASCADE")),
                    sa.Column("expires", sa.DateTime(timezone=True), nullable=False, index=True))


def downgrade():
    op.drop_table("oauth_flows")
    op.drop_table("portal_sessions")
    for field in ("last_login", "admin_binding", "yandex_login", "yandex_uid"):
        op.drop_column("users", field)
