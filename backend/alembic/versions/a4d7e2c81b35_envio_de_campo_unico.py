"""O mesmo envio de campo não vira dois registros (§3.7).

A conferência por `client_token` era feita só pela aplicação: dois envios
simultâneos passavam por ela juntos e gravavam dois diários.

Registro duplicado que já exista **não é apagado** — diário de obra tem valor
probatório. As cópias só perdem a chave de idempotência.

Revision ID: a4d7e2c81b35
Revises: c93f5a71e2d8
Create Date: 2026-12-27
"""

from typing import Sequence, Union

from alembic import op


revision: str = "a4d7e2c81b35"
down_revision: Union[str, Sequence[str], None] = "c93f5a71e2d8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for table in ("daily_logs", "task_items"):
        op.execute(
            f"UPDATE {table} SET client_token = NULL "
            "WHERE client_token IS NOT NULL AND id NOT IN ("
            f"SELECT MIN(id) FROM {table} WHERE client_token IS NOT NULL "
            "GROUP BY project_id, client_token)"
        )
        op.create_index(
            f"uq_{table}_client_token", table, ["project_id", "client_token"], unique=True
        )


def downgrade() -> None:
    for table in ("daily_logs", "task_items"):
        op.drop_index(f"uq_{table}_client_token", table_name=table)
