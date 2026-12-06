"""Anonymous visitors: a user row per visitor, identified by a hashed session token

Revision ID: 0025
Revises: 0024
Create Date: 2026-11-03

While sign-in is switched off (``AUTH_MODE=anonymous``) every visitor gets their own ``users`` row
with the new role ``anonymous``. Projects are owned by that row exactly as before, so the existing
owner-scoped queries and the 404 for somebody else's project keep isolating visitors from each
other. Nothing about Clerk users changes.

``users`` gains:

- ``anonymous_token_hash`` - SHA-256 of the visitor's session token. The token itself is never
  stored. A partial unique index finds the row from a presented token.
- ``last_seen_at`` - when the visitor was last seen, so idle visitors can be cleaned up.

Three CHECK constraints keep the two kinds of user apart: the ``anonymous`` role is allowed;
an ``anonymous`` row has a token hash and no Clerk identity; no other role carries a token hash.

``downgrade`` deletes anonymous users (their projects go with them, by the foreign keys' cascade)
and removes the columns and the role value.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE users ADD COLUMN anonymous_token_hash text;")
    op.execute("ALTER TABLE users ADD COLUMN last_seen_at timestamptz;")
    op.execute("ALTER TABLE users DROP CONSTRAINT ck_users_role;")
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT ck_users_role "
        "CHECK (role IN ('admin', 'employee', 'anonymous'));"
    )
    op.execute(
        """
        ALTER TABLE users ADD CONSTRAINT ck_users_anonymous_shape
            CHECK (
                (role = 'anonymous') = (anonymous_token_hash IS NOT NULL)
                AND (role <> 'anonymous' OR clerk_user_id IS NULL)
            );
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX uq_users_anonymous_token_hash
            ON users (anonymous_token_hash)
            WHERE anonymous_token_hash IS NOT NULL;
        """
    )
    op.execute(
        """
        CREATE INDEX ix_users_anonymous_last_seen
            ON users (last_seen_at)
            WHERE role = 'anonymous';
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_users_anonymous_last_seen;")
    op.execute("DROP INDEX IF EXISTS uq_users_anonymous_token_hash;")
    op.execute("DELETE FROM users WHERE role = 'anonymous';")
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_anonymous_shape;")
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_role;")
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT ck_users_role CHECK (role IN ('admin', 'employee'));"
    )
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS last_seen_at;")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS anonymous_token_hash;")
