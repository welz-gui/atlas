"""O que só o banco recusa vira resposta ao cliente, não 500.

Os casos que dependem do Postgres — texto além do limite da coluna, disputa
entre requisições simultâneas — estão em `test_rls_postgres.py`.
"""

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.domain import DailyLog

DIARIO = {"date": "2026-12-01", "activities_done": "Turno da manhã.", "client_token": "mesmo"}


def test_apagar_campo_obrigatorio_e_recusado(client, db_session, engineer_headers, project):
    response = client.patch(
        f"/api/v1/projects/{project['id']}", headers=engineer_headers, json={"name": None}
    )
    db_session.rollback()

    assert response.status_code == 422, response.text


@pytest.mark.parametrize("limite", [0, -1])
def test_limite_que_nao_limita_e_recusado(client, engineer_headers, limite):
    assert client.get(f"/api/v1/jobs?limit={limite}", headers=engineer_headers).status_code == 422


def test_banco_nao_aceita_o_mesmo_envio_duas_vezes(client, db_session, engineer_headers, project):
    """A conferência no endpoint não basta: duas requisições passam por ela juntas."""
    caminho = f"/api/v1/projects/{project['id']}/daily-logs"
    primeiro = client.post(caminho, headers=engineer_headers, json=DIARIO).json()
    original = db_session.get(DailyLog, primeiro["id"])

    db_session.add(
        DailyLog(
            organization_id=original.organization_id,
            project_id=original.project_id,
            date=original.date,
            activities_done="x",
            client_token="mesmo",
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


@pytest.mark.parametrize(
    "modulo, rota, corpo",
    [
        ("daily_log", "daily-logs", DIARIO),
        ("plan", "tasks", {"title": "Concretagem", "client_token": "mesmo"}),
    ],
)
def test_quem_perde_a_disputa_recebe_o_registro_original(
    client, engineer_headers, project, monkeypatch, modulo, rota, corpo
):
    from app.api.v1.endpoints import daily_log, plan

    alvo = {"daily_log": daily_log, "plan": plan}[modulo]
    caminho = f"/api/v1/projects/{project['id']}/{rota}"
    primeiro = client.post(caminho, headers=engineer_headers, json=corpo)

    # A primeira conferência não vê o outro envio, como na disputa real.
    conferir, vistas = alvo.find_by_client_token, []

    def _cega_na_primeira(*args):
        vistas.append(1)
        return None if len(vistas) == 1 else conferir(*args)

    monkeypatch.setattr(alvo, "find_by_client_token", _cega_na_primeira)
    segundo = client.post(caminho, headers=engineer_headers, json=corpo)

    assert segundo.status_code == 201, segundo.text
    assert segundo.json()["id"] == primeiro.json()["id"]
    assert len(vistas) == 2


def _imitar_o_driver_do_postgres(db_session):
    """O SQLite grava `\x00`; o psycopg2 recusa com `ValueError` antes de enviar."""
    from psycopg2.extensions import QuotedString
    from sqlalchemy import event

    def recusar(conn, cursor, statement, parameters, context, executemany):
        for valor in parameters:
            if isinstance(valor, str) and "\x00" in valor:
                QuotedString(valor).getquoted()

    event.listen(db_session.get_bind(), "before_cursor_execute", recusar)


def test_caractere_nulo_e_erro_do_pedido(client, db_session, engineer_headers, project):
    _imitar_o_driver_do_postgres(db_session)

    response = client.patch(
        f"/api/v1/projects/{project['id']}", headers=engineer_headers, json={"name": "a\x00b"}
    )
    db_session.rollback()

    assert response.status_code == 422, response.text
    assert "caractere nulo" in response.json()["detail"]


def test_outro_value_error_continua_sendo_erro_do_servidor(
    client, engineer_headers, project, monkeypatch
):
    from app.api.v1.endpoints import projects

    def quebrar(*args, **kwargs):
        raise ValueError("defeito nosso")

    monkeypatch.setattr(projects, "get_project_or_404", quebrar)

    with pytest.raises(ValueError, match="defeito nosso"):
        client.get(f"/api/v1/projects/{project['id']}", headers=engineer_headers)
