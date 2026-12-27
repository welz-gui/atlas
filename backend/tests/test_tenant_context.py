"""O contexto de organização que alimenta a RLS (§3.1, item D1).

Estes testes cobrem o **mecanismo** — a `ContextVar`, o escopo e a limpeza — e
rodam em qualquer banco. Eles não provam que a RLS funciona: isso exige
Postgres e está em `test_rls_postgres.py`.

A distinção importa. A política é inerte no SQLite, então um teste de
isolamento verde aqui provaria apenas que o filtro de aplicação funciona — que
é a primeira linha de defesa, não a segunda.
"""

import pytest

from app.core.tenant import (
    current_organization_id,
    organization_scope,
    reset_current_organization,
    set_current_organization,
)


def test_sem_contexto_nao_ha_organizacao():
    assert current_organization_id() is None


def test_escopo_vigora_e_desfaz():
    with organization_scope("org-a"):
        assert current_organization_id() == "org-a"
    assert current_organization_id() is None


def test_escopo_desfaz_mesmo_com_excecao():
    """Organização pendurada depois de um erro contaminaria o próximo trabalho."""
    with pytest.raises(ValueError):
        with organization_scope("org-a"):
            raise ValueError("falha no executor")

    assert current_organization_id() is None


def test_escopos_aninhados_devolvem_o_anterior():
    with organization_scope("org-a"):
        with organization_scope("org-b"):
            assert current_organization_id() == "org-b"
        assert current_organization_id() == "org-a"
    assert current_organization_id() is None


def test_token_permite_desfazer_manualmente():
    token = set_current_organization("org-a")
    assert current_organization_id() == "org-a"
    reset_current_organization(token)
    assert current_organization_id() is None


def test_escopo_nulo_e_valido():
    """Entrar sem organização é o estado do middleware antes da autenticação."""
    with organization_scope("org-a"):
        with organization_scope(None):
            assert current_organization_id() is None
        assert current_organization_id() == "org-a"


# --- Integração com a requisição ---------------------------------------------


def test_requisicao_autenticada_poe_a_organizacao_em_vigor(client, engineer_headers):
    """`get_current_user` publica a organização antes da primeira consulta."""
    response = client.get("/api/v1/projects", headers=engineer_headers)
    assert response.status_code == 200


def test_organizacao_nao_sobrevive_a_requisicao(client, engineer_headers):
    """O middleware limpa o contexto — senão a requisição seguinte o herdaria."""
    client.get("/api/v1/projects", headers=engineer_headers)
    assert current_organization_id() is None


def test_requisicao_sem_token_nao_deixa_organizacao(client):
    client.get("/api/v1/projects")
    assert current_organization_id() is None


def test_toda_transacao_da_requisicao_nasce_com_a_organizacao(
    client, db_session, engineer, engineer_headers, seeded_catalog
):
    """A dependência e o endpoint rodam em contextos copiados. A organização
    precisa valer nos dois: a transação que nasce depois de um `commit` do
    endpoint também passa pela política de RLS."""
    from sqlalchemy import event

    vistas = []

    def anotar(session, transaction, connection):
        vistas.append(current_organization_id())

    db_session.commit()
    esperado = engineer.organization_id
    db_session.commit()
    event.listen(db_session, "after_begin", anotar)
    try:
        response = client.post(
            "/api/v1/projects", headers=engineer_headers, json={"name": "Obra", "zone": "Z2"}
        )
    finally:
        event.remove(db_session, "after_begin", anotar)

    assert response.status_code == 201
    assert len(vistas) > 1, "o endpoint deveria abrir mais de uma transação"
    assert set(vistas) == {esperado}


def test_log_da_requisicao_traz_a_organizacao(client, engineer, engineer_headers, caplog):
    with caplog.at_level("INFO", logger="atlas.api"):
        client.get("/api/v1/projects", headers=engineer_headers)

    (registro,) = [r for r in caplog.records if r.message == "Requisição atendida"]
    assert registro.organization_id == engineer.organization_id


def test_executor_do_trabalho_abre_transacao_ja_com_a_organizacao(db_session, org, monkeypatch):
    from sqlalchemy import event

    from app.models.domain import JobRecord
    from app.workers import queue

    vistas = []

    def executor(db, record):
        db.query(JobRecord).count()  # abre (ou reaproveita) a transação do executor
        return {"ok": True}

    monkeypatch.setitem(queue.HANDLERS, "teste_tenant", executor)
    trabalho = JobRecord(organization_id=org.id, job_type="teste_tenant")
    db_session.add(trabalho)
    db_session.commit()
    esperado, job_id = org.id, trabalho.id

    def anotar(session, transaction, connection):
        vistas.append(current_organization_id())

    db_session.commit()
    event.listen(db_session, "after_begin", anotar)
    try:
        queue.run_job(db_session, job_id)
    finally:
        event.remove(db_session, "after_begin", anotar)

    # 1ª: leitura do registro (job_records não está sob RLS); 2ª: a do executor.
    assert vistas[1] == esperado
