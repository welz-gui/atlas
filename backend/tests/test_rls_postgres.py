"""A RLS de verdade, contra Postgres (§3.1, §12 — item D1).

**Estes testes pulam quando `DATABASE_URL` não é Postgres**, e é de propósito:
a política é inerte no SQLite, então um teste verde lá provaria apenas o filtro
de aplicação. Verde no SQLite não prova nada — está escrito no roadmap e é a
razão de este arquivo existir separado.

Duas condições precisam valer juntas para a RLS ter efeito, e o arquivo verifica
as duas:

1. a política existe e as tabelas estão com `FORCE ROW LEVEL SECURITY`;
2. **a conexão não é de superusuário.** Superusuário e papel com `BYPASSRLS`
   ignoram a política sempre — inclusive com `FORCE`. Era assim que a CI
   conectava antes deste trabalho, e é o motivo de a política existir desde a
   Fase B sem nunca ter defendido nada.

Por isso a fixture cria um papel restrito e reconecta com ele. Testar com o
usuário do `docker-compose`, que é superusuário, daria verde e não significaria
nada.
"""

import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import sessionmaker

from app.core.database import register_tenant_listener
from app.core.tenant import organization_scope
from app.models.domain import Organization, Project

DATABASE_URL = os.environ.get("DATABASE_URL", "")
IS_POSTGRES = DATABASE_URL.startswith("postgresql")

pytestmark = pytest.mark.skipif(
    not IS_POSTGRES,
    reason="A RLS só existe no Postgres; no SQLite a política é inerte.",
)

APP_ROLE = "atlas_app_rls_test"
APP_PASSWORD = "rls-test"


@pytest.fixture(scope="module")
def restricted_url():
    """Cria um papel **sem** BYPASSRLS e devolve a URL para conectar com ele."""
    admin = create_engine(DATABASE_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP OWNED BY "{APP_ROLE}" CASCADE') if False else text("SELECT 1"))

        has_role = conn.execute(
            text("SELECT 1 FROM pg_roles WHERE rolname = :role"),
            {"role": APP_ROLE}
        ).scalar()

        if not has_role:
            conn.execute(
                text(f'CREATE ROLE "{APP_ROLE}" LOGIN PASSWORD :password'),
                {"password": APP_PASSWORD}
            )

        conn.execute(text(f'GRANT USAGE ON SCHEMA public TO "{APP_ROLE}"'))
        conn.execute(
            text(
                "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES "
                f'IN SCHEMA public TO "{APP_ROLE}"'
            )
        )
    admin.dispose()

    # Reescreve credenciais mantendo host, porta e banco.
    resto = DATABASE_URL.split("@", 1)[1]
    prefixo = DATABASE_URL.split("://", 1)[0]
    yield f"{prefixo}://{APP_ROLE}:{APP_PASSWORD}@{resto}"


@pytest.fixture
def duas_organizacoes():
    """Duas organizações com um projeto cada, criadas como administrador."""
    admin = create_engine(DATABASE_URL)
    Session = sessionmaker(bind=admin)
    session = Session()

    org_a = Organization(id=str(uuid.uuid4()), name="Construtora A")
    org_b = Organization(id=str(uuid.uuid4()), name="Construtora B")
    session.add_all([org_a, org_b])
    session.flush()

    for org, nome in ((org_a, "Obra da A"), (org_b, "Obra da B")):
        session.add(
            Project(
                id=str(uuid.uuid4()),
                organization_id=org.id,
                name=nome,
                city_ibge="BR-RS-4311403",
                city_name="Lajeado",
                state="RS",
            )
        )
    session.commit()
    ids = (org_a.id, org_b.id)
    session.close()
    admin.dispose()
    yield ids


def _sessao_restrita(url):
    """Sessão com o papel restrito **e** com o listener de tenant.

    O listener é o que emite `SET LOCAL`. Sem registrá-lo aqui, a sessão nunca
    publicaria a organização e todo teste concluiria que a política nega tudo —
    verde nos casos de negação, vermelho nos de permissão, e nenhuma conclusão
    válida sobre a RLS.
    """
    engine = create_engine(url)
    factory = sessionmaker(bind=engine)
    register_tenant_listener(factory)
    return factory(), engine


# --- A política está mesmo ativa ---------------------------------------------


def test_tabelas_de_negocio_estao_com_force_rls():
    engine = create_engine(DATABASE_URL)
    with engine.connect() as conn:
        linhas = conn.execute(
            text(
                "SELECT relname, relrowsecurity, relforcerowsecurity "
                "FROM pg_class WHERE relname IN "
                "('projects','documents','analysis_runs','daily_logs','project_clients')"
            )
        ).all()
    engine.dispose()

    assert linhas, "as tabelas não existem — migration não aplicada?"
    for nome, habilitada, forcada in linhas:
        assert habilitada, f"{nome}: RLS desabilitada"
        assert forcada, f"{nome}: sem FORCE — o dono da tabela escaparia"


def test_users_ficou_fora_da_politica():
    """Decidido em `a4d7e91c5b20`: login e cadastro precedem o tenant."""
    engine = create_engine(DATABASE_URL)
    with engine.connect() as conn:
        habilitada = conn.execute(
            text("SELECT relrowsecurity FROM pg_class WHERE relname = 'users'")
        ).scalar()
    engine.dispose()

    assert habilitada is False


# --- O isolamento, com papel restrito ----------------------------------------


def test_sem_organizacao_em_contexto_nada_e_visivel(restricted_url, duas_organizacoes):
    """Falhar fechado: sem `SET LOCAL`, a política nega tudo."""
    session, engine = _sessao_restrita(restricted_url)
    try:
        assert session.query(Project).count() == 0
    finally:
        session.close()
        engine.dispose()


def test_cada_organizacao_ve_apenas_o_proprio_projeto(
    restricted_url, duas_organizacoes
):
    org_a, org_b = duas_organizacoes
    session, engine = _sessao_restrita(restricted_url)
    try:
        with organization_scope(org_a):
            projetos = session.query(Project).all()
            assert [p.name for p in projetos] == ["Obra da A"]
        session.commit()

        with organization_scope(org_b):
            projetos = session.query(Project).all()
            assert [p.name for p in projetos] == ["Obra da B"]
    finally:
        session.close()
        engine.dispose()


def test_consulta_sem_filtro_de_aplicacao_nao_vaza(restricted_url, duas_organizacoes):
    """É a razão de a RLS existir: um `query()` sem filtro não vira vazamento.

    A consulta abaixo **não tem** `filter(organization_id=...)` — é exatamente o
    erro de programação que o §3.1 teme. A política corta assim mesmo.
    """
    org_a, _ = duas_organizacoes
    session, engine = _sessao_restrita(restricted_url)
    try:
        with organization_scope(org_a):
            todos = session.query(Project).all()
        assert len(todos) == 1
        assert todos[0].name == "Obra da A"
    finally:
        session.close()
        engine.dispose()


def test_escrita_para_outra_organizacao_e_recusada(restricted_url, duas_organizacoes):
    """`WITH CHECK` impede gravar linha de outro tenant."""
    org_a, org_b = duas_organizacoes
    session, engine = _sessao_restrita(restricted_url)
    try:
        with organization_scope(org_a):
            session.add(
                Project(
                    id=str(uuid.uuid4()),
                    organization_id=org_b,  # organização alheia
                    name="Invasão",
                    city_ibge="BR-RS-4311403",
                    city_name="Lajeado",
                    state="RS",
                )
            )
            with pytest.raises(ProgrammingError):
                session.commit()
    finally:
        session.rollback()
        session.close()
        engine.dispose()


# --- A API inteira, com papel restrito ---------------------------------------


@pytest.fixture
def api_restrita(restricted_url):
    """A aplicação de verdade falando com o banco pelo papel **sem** BYPASSRLS.

    Os testes acima abrem a sessão à mão, dentro de `organization_scope`, numa
    única transação. Uma requisição real abre várias — e é nelas que a
    organização precisa continuar valendo.
    """
    from fastapi.testclient import TestClient

    from app.core.database import get_db
    from app.main import app

    engine = create_engine(restricted_url)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    register_tenant_listener(factory)

    def sessao():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = sessao
    yield TestClient(app), factory
    app.dependency_overrides.clear()
    engine.dispose()


def _cadastrar(client, nome):
    response = client.post(
        "/api/v1/auth/signup",
        json={
            "organization_name": nome,
            "name": "Responsável",
            "email": f"{uuid.uuid4().hex}@atlas-qa.com",
            "password": "senha-de-teste-123",
        },
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_escrita_pela_api_funciona_com_papel_restrito(api_restrita):
    client, _ = api_restrita
    dono = _cadastrar(client, "Construtora C")
    vizinho = _cadastrar(client, "Construtora D")

    projeto = client.post(
        "/api/v1/projects", headers=dono, json={"name": "Obra da C", "zone": "Z2"}
    )
    assert projeto.status_code == 201, projeto.text
    pid = projeto.json()["id"]

    for caminho, corpo in (
        (f"/api/v1/projects/{pid}/daily-logs", {"date": "2026-08-14", "activities_done": "Laje."}),
        (f"/api/v1/projects/{pid}/tasks", {"title": "Conferir"}),
        (f"/api/v1/projects/{pid}/protocols", {"protocol_number": "1"}),
        (f"/api/v1/projects/{pid}/versions", {"front_setback": 4.5}),
    ):
        response = client.post(caminho, headers=dono, json=corpo)
        assert response.status_code == 201, (caminho, response.text)

    assert [p["name"] for p in client.get("/api/v1/projects", headers=dono).json()] == ["Obra da C"]
    assert client.get("/api/v1/projects", headers=vizinho).json() == []


def test_worker_enxerga_o_projeto_com_papel_restrito(api_restrita):
    from app.models.domain import JobRecord, JobStatus, JobType
    from app.workers.queue import run_job

    client, factory = api_restrita
    dono = _cadastrar(client, "Construtora E")
    projeto = client.post(
        "/api/v1/projects", headers=dono, json={"name": "Obra da E", "zone": "Z2"}
    ).json()

    session = factory()
    try:
        trabalho = JobRecord(
            organization_id=projeto["organization_id"],
            job_type=JobType.ANALISE_REGULATORIA,
            payload={"project_id": projeto["id"]},
            max_attempts=1,
        )
        session.add(trabalho)
        session.commit()
        resultado = run_job(session, trabalho.id)
        assert resultado.status == JobStatus.CONCLUIDO, resultado.error
    finally:
        session.close()


def _projeto(client, dono):
    response = client.post("/api/v1/projects", headers=dono, json={"name": "Obra", "zone": "Z2"})
    assert response.status_code == 201, response.text
    return f"/api/v1/projects/{response.json()['id']}"


def test_valor_que_nao_cabe_na_coluna_e_recusado(api_restrita):
    """O SQLite aceita qualquer tamanho; só aqui a recusa aparece."""
    client, _ = api_restrita
    dono = _cadastrar(client, "Construtora E")

    for corpo in (
        {"name": "x" * 300},
        {"name": "x", "state": "Rio Grande do Sul"},
        {"name": "x", "floors": 99999999999},
    ):
        response = client.post("/api/v1/projects", headers=dono, json=corpo)
        assert response.status_code == 422, (corpo, response.text)


def test_quem_perde_a_disputa_le_o_original_com_papel_restrito(api_restrita, monkeypatch):
    """Depois do `rollback` a transação é outra, e a organização precisa valer nela."""
    from app.api.v1.endpoints import daily_log

    client, _ = api_restrita
    dono = _cadastrar(client, "Construtora F")
    caminho = _projeto(client, dono) + "/daily-logs"
    corpo = {"date": "2026-12-01", "activities_done": "a", "client_token": "mesmo"}
    primeiro = client.post(caminho, headers=dono, json=corpo).json()

    # A primeira conferência não vê o outro envio, como na disputa real.
    conferir, vistas = daily_log.find_by_client_token, []

    def _cega_na_primeira(*args):
        vistas.append(1)
        return None if len(vistas) == 1 else conferir(*args)

    monkeypatch.setattr(daily_log, "find_by_client_token", _cega_na_primeira)
    segundo = client.post(caminho, headers=dono, json=corpo)

    assert segundo.status_code == 201, segundo.text
    assert segundo.json()["id"] == primeiro["id"]
    assert len(client.get(caminho, headers=dono).json()) == 1


def test_versoes_simultaneas_nao_viram_erro_interno(api_restrita):
    from concurrent.futures import ThreadPoolExecutor

    client, _ = api_restrita
    dono = _cadastrar(client, "Construtora G")
    caminho = _projeto(client, dono) + "/versions"

    with ThreadPoolExecutor(6) as pool:
        codigos = list(
            pool.map(
                lambda n: client.post(caminho, headers=dono, json={"floors": n}).status_code,
                range(6),
            )
        )

    assert 201 in codigos
    assert set(codigos) <= {201, 409}


def test_tentativas_simultaneas_nao_passam_do_limite(api_restrita):
    """Sem travar a linha, uma rajada leria a contagem antes de alguém gravá-la.

    Mora aqui porque o SQLite ignora `FOR UPDATE`.
    """
    from concurrent.futures import ThreadPoolExecutor

    from app.models.domain import User

    client, factory = api_restrita
    dono = _cadastrar(client, "Construtora H")
    email = client.get("/api/v1/auth/me", headers=dono).json()["email"]
    corpo = {"email": email, "password": "senha-errada"}

    with ThreadPoolExecutor(12) as pool:
        codigos = list(
            pool.map(
                lambda _: client.post("/api/v1/auth/login", json=corpo).status_code, range(12)
            )
        )

    assert set(codigos) == {401}
    with factory() as session:
        # Cinco contadas; as outras sete encontraram a conta já bloqueada.
        assert session.query(User).filter(User.email == email).one().failed_logins == 5


def test_dois_responsaveis_nao_se_desativam_ao_mesmo_tempo(api_restrita):
    """Sem travar as linhas, cada um veria o outro ativo e a organização ficaria sem nenhum."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from app.models.domain import User
    from tests.conftest import TEST_PASSWORD, activate_mfa, auth_headers

    client, factory = api_restrita
    primeiro = _cadastrar(client, "Construtora I")
    eu = client.get("/api/v1/auth/me", headers=primeiro).json()
    with factory() as session:
        activate_mfa(session, session.get(User, eu["id"]))
    outro = client.post(
        "/api/v1/users",
        headers=primeiro,
        json={
            "name": "Segundo",
            "email": f"{uuid.uuid4().hex}@atlas-qa.com",
            "role": "owner",
            "password": TEST_PASSWORD,
        },
    ).json()
    with factory() as session:
        activate_mfa(session, session.get(User, outro["id"]))
    segundo = auth_headers(client, outro["email"])
    ids = [eu["id"], outro["id"]]

    for _ in range(10):
        largada = Barrier(2)

        def desativar(quem, alvo):
            largada.wait()
            return client.patch(f"/api/v1/users/{alvo}/deactivate", headers=quem).status_code

        with ThreadPoolExecutor(2) as pool:
            codigos = list(pool.map(desativar, [primeiro, segundo], reversed(ids)))

        with factory() as session:
            donos = session.query(User).filter(User.id.in_(ids)).all()
            assert sum(d.is_active for d in donos) == 1, codigos
            for dono in donos:
                dono.is_active = True
                dono.session_version = 0
            session.commit()


# --- Verificação pública do QR: uma linha, só leitura ------------------------


def test_verificacao_publica_le_so_o_documento_do_qr(restricted_url, duas_organizacoes):
    from fastapi import Response

    from app.api.v1.endpoints.documents import verify_document
    from app.models.domain import Document

    admin = create_engine(DATABASE_URL)
    with sessionmaker(bind=admin)() as session:
        ids = []
        for org in duas_organizacoes:
            projeto = session.query(Project).filter_by(organization_id=org).one()
            documento = Document(
                organization_id=org, project_id=projeto.id, title="Prancha", file_path="x"
            )
            session.add(documento)
            session.flush()
            ids.append(documento.id)
        session.commit()
    admin.dispose()

    session, engine = _sessao_restrita(restricted_url)
    try:
        assert session.query(Document).count() == 0
        session.commit()

        assert verify_document(uuid.UUID(ids[0]), Response(), session).id == ids[0]
        # Na mesma transação: a permissão vale para aquela linha, e não grava.
        assert [d.id for d in session.query(Document).all()] == [ids[0]]
        assert session.execute(text("UPDATE documents SET title = 'x'")).rowcount == 0
        session.commit()

        # E acaba com a transação.
        assert session.query(Document).count() == 0
    finally:
        session.close()
        engine.dispose()


# --- Caractere nulo, com o driver de verdade ---------------------------------


def test_caractere_nulo_responde_422(api_restrita):
    client, _ = api_restrita
    cabecalhos = _cadastrar(client, "Construtora Nula")

    criar = client.post(
        "/api/v1/projects",
        headers=cabecalhos,
        json={"name": "a\x00b", "city_ibge": "BR-RS-4311403", "city_name": "Lajeado", "state": "RS"},
    )
    consultar = client.get("/api/v1/projects/a%00b", headers=cabecalhos)

    assert (criar.status_code, consultar.status_code) == (422, 422), (criar.text, consultar.text)
