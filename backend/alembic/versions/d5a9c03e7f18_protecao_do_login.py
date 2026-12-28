"""Limite de tentativas, código TOTP de uso único e sessões revogáveis (§8.1, §12).

`session_version` nasce em zero, que é também o que se assume de token emitido
antes desta versão: ninguém é desconectado pelo deploy.

Revision ID: d5a9c03e7f18
Revises: b7e3f1d92c46
Create Date: 2026-12-28
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "d5a9c03e7f18"
down_revision: Union[str, Sequence[str], None] = "b7e3f1d92c46"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("failed_logins", sa.Integer(), nullable=False, server_default="0")
    )
    op.add_column("users", sa.Column("locked_until", sa.DateTime(), nullable=True))
    op.add_column("users", sa.Column("mfa_last_step", sa.Integer(), nullable=True))
    op.add_column(
        "users", sa.Column("session_version", sa.Integer(), nullable=False, server_default="0")
    )


def downgrade() -> None:
    for column in ("session_version", "mfa_last_step", "locked_until", "failed_logins"):
        op.drop_column("users", column)
