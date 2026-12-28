"""Quais empreendimentos cada cliente acompanha no portal (§8.22).

A tabela nasce vazia de propósito: o cliente já cadastrado não vê nenhuma obra
até ser vinculado em `PUT /users/{id}/projects`. Vincular todos a tudo manteria
um contratante vendo a obra do outro.

Revision ID: b7e3f1d92c46
Revises: a4d7e2c81b35
Create Date: 2026-12-27
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "b7e3f1d92c46"
down_revision: Union[str, Sequence[str], None] = "a4d7e2c81b35"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "project_clients",
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("project_id", sa.String(), sa.ForeignKey("projects.id"), primary_key=True),
        sa.Column(
            "organization_id", sa.String(), sa.ForeignKey("organizations.id"), nullable=False
        ),
    )
    op.create_index(
        "ix_project_clients_organization_id", "project_clients", ["organization_id"]
    )

    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("ALTER TABLE project_clients ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE project_clients FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY project_clients_tenant_isolation ON project_clients
        USING (organization_id = current_setting('atlas.organization_id', true))
        WITH CHECK (organization_id = current_setting('atlas.organization_id', true))
        """
    )


def downgrade() -> None:
    op.drop_table("project_clients")
