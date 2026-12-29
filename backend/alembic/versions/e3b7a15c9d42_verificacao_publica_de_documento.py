"""Verificação pública de documento pelo QR Code (§8.3).

Revision ID: e3b7a15c9d42
Revises: d5a9c03e7f18
Create Date: 2026-12-29

A página aberta pelo QR não tem sessão, logo não tem organização, e a política
de `documents` nega tudo. Esta acrescenta uma segunda, **só de leitura**, que
libera a única linha cujo identificador a requisição declarou em
`atlas.verify_document_id`. Políticas permissivas somam-se; a de isolamento
continua igual.
"""

from typing import Sequence, Union

from alembic import op

revision: str = "e3b7a15c9d42"
down_revision: Union[str, Sequence[str], None] = "d5a9c03e7f18"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return

    op.execute(
        """
        CREATE POLICY documents_verificacao_publica ON documents FOR SELECT
        USING (id = current_setting('atlas.verify_document_id', true))
        """
    )


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return

    op.execute("DROP POLICY IF EXISTS documents_verificacao_publica ON documents")
