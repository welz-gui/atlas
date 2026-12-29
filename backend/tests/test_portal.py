"""Portal do cliente (§8.22).

O portal é onde um vazamento seria mais caro: o que sai daqui vai para quem
contratou a obra e pode virar decisão comercial ou protocolo. Por isso a
linha de corte é testada, não apenas comentada.
"""

import re
from datetime import datetime

import pytest

from app.models.domain import (
    EAPItem,
    ProjectClient,
    RegulatoryRule,
    UserRole,
)
from app.regulatory.catalog import RuleState
from tests.conftest import auth_headers, make_org, make_user


@pytest.fixture
def client_user(db_session, org):
    return make_user(db_session, org, UserRole.CLIENT, "cliente-portal@atlas-qa.com")


@pytest.fixture
def client_headers(client, client_user, db_session, project):
    """Cliente já vinculado ao empreendimento de teste."""
    db_session.add(
        ProjectClient(
            user_id=client_user.id,
            project_id=project["id"],
            organization_id=client_user.organization_id,
        )
    )
    db_session.commit()
    return auth_headers(client, client_user.email)


@pytest.fixture
def admin_headers(client, db_session, org):
    admin = make_user(db_session, org, UserRole.ADMIN, "admin-portal@atlas-qa.com")
    return auth_headers(client, admin.email)


def _vincula(client, headers, user, *project_ids):
    return client.put(
        f"/api/v1/users/{user.id}/projects",
        headers=headers,
        json={"project_ids": list(project_ids)},
    )


def _portal(client, headers, project_id):
    response = client.get(f"/api/v1/portal/projects/{project_id}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


# =============================================================================
# A regra de publicabilidade vale no portal (§7.5)
# =============================================================================

def test_analise_nao_publicavel_nao_expoe_numeros(client, client_headers, project):
    """O catálogo semeado está todo em validação: nada de resultado."""
    body = _portal(client, client_headers, project["id"])

    conformidade = body["compliance"]
    assert conformidade["available"] is False
    assert "conferência técnica" in conformidade["reason"]
    # A existência da análise é reconhecida; os números, não.
    assert conformidade["analysed_at"] is not None
    assert conformidade["total_checks"] is None
    assert conformidade["blocking_count"] is None


def test_analise_publicavel_libera_o_resumo(
    client, client_headers, engineer_headers, db_session, project, validator
):
    """Publicada a regra, o resumo é liberado — e só então."""
    for regra in db_session.query(RegulatoryRule).all():
        regra.state = RuleState.VIGENTE
        regra.validated_by_name = validator.name
        regra.validated_by_id = validator.id
        regra.validated_at = datetime.utcnow()
        regra.source_article = "Art. 45"
    db_session.commit()

    client.post(f"/api/v1/projects/{project['id']}/evaluate", headers=engineer_headers)

    conformidade = _portal(client, client_headers, project["id"])["compliance"]
    assert conformidade["available"] is True
    assert conformidade["total_checks"] > 0
    assert conformidade["blocking_count"] is not None


def test_portal_nao_devolve_verificacao_individual(client, client_headers, project):
    """Só o agregado. Regra a regra é conversa entre técnicos."""
    body = _portal(client, client_headers, project["id"])
    texto = str(body)

    assert "lajeado_recuo_frontal_z2" not in texto
    assert "source_article" not in texto
    assert "rule_state" not in texto


# =============================================================================
# Documentos
# =============================================================================

def test_portal_mostra_apenas_documento_vigente(
    client, client_headers, engineer_headers, project, upload_dir
):
    from tests.test_documents import _upload

    v1 = _upload(client, engineer_headers, project["id"], "planta.pdf").json()
    _upload(
        client, engineer_headers, project["id"], "planta.pdf",
        version="v2.0", supersedes_id=v1["id"],
    )

    documentos = _portal(client, client_headers, project["id"])["current_documents"]
    assert len(documentos) == 1
    assert documentos[0]["version"] == "v2.0"


def test_portal_nao_expoe_caminho_nem_antivirus(
    client, client_headers, engineer_headers, project, upload_dir
):
    """Chave de armazenamento e situação de varredura são assunto interno."""
    from tests.test_documents import _upload

    _upload(client, engineer_headers, project["id"], "planta.pdf")
    documento = _portal(client, client_headers, project["id"])["current_documents"][0]

    assert "file_path" not in documento
    assert "antivirus_status" not in documento
    assert "hash_sha256" not in documento


# =============================================================================
# Tramitação e andamento
# =============================================================================

def test_portal_mostra_exigencias_abertas(
    client, client_headers, engineer_headers, project
):
    """O cliente precisa saber o que trava o processo dele."""
    protocolo = client.post(
        f"/api/v1/projects/{project['id']}/protocols",
        headers=engineer_headers,
        json={"protocol_number": "2026/00123", "agency": "Prefeitura de Lajeado"},
    ).json()

    client.post(
        f"/api/v1/protocols/{protocolo['id']}/requirements",
        headers=engineer_headers,
        json={"description": "Apresentar memorial de cálculo estrutural."},
    )

    protocolos = _portal(client, client_headers, project["id"])["protocols"]
    assert len(protocolos) == 1
    assert protocolos[0]["protocol_number"] == "2026/00123"
    assert len(protocolos[0]["open_requirements"]) == 1
    assert "memorial" in protocolos[0]["open_requirements"][0]["description"]


def test_exigencia_atendida_sai_da_lista(client, client_headers, engineer_headers, project):
    protocolo = client.post(
        f"/api/v1/projects/{project['id']}/protocols",
        headers=engineer_headers,
        json={"protocol_number": "2026/00124"},
    ).json()
    exigencia = client.post(
        f"/api/v1/protocols/{protocolo['id']}/requirements",
        headers=engineer_headers,
        json={"description": "Corrigir cota de soleira."},
    ).json()

    client.patch(
        f"/api/v1/requirements/{exigencia['id']}",
        headers=engineer_headers,
        json={"status": "atendida"},
    )

    protocolos = _portal(client, client_headers, project["id"])["protocols"]
    assert protocolos[0]["open_requirements"] == []


def test_progresso_fisico_vem_da_eap(client, client_headers, db_session, org, project):
    for code, name, pct in (("1", "Fundações", 100.0), ("2", "Estrutura", 40.0)):
        db_session.add(
            EAPItem(
                organization_id=org.id,
                project_id=project["id"],
                code=code,
                name=name,
                progress_percent=pct,
            )
        )
    db_session.commit()

    body = _portal(client, client_headers, project["id"])
    assert body["physical_progress_percent"] == 70.0
    assert len(body["milestones"]) == 2


def test_sem_eap_o_progresso_e_zero(client, client_headers, project):
    """Zero significa 'nada medido' — a interface é quem diz isso ao cliente."""
    body = _portal(client, client_headers, project["id"])
    assert body["physical_progress_percent"] == 0.0
    assert body["milestones"] == []


# =============================================================================
# Isolamento e papel
# =============================================================================

def test_cliente_nao_ve_empreendimento_de_outra_organizacao(
    client, db_session, project
):
    outra = make_org(db_session, "Concorrente S.A.")
    intruso = make_user(db_session, outra, UserRole.CLIENT, "cliente-intruso@atlas-qa.com")

    response = client.get(
        f"/api/v1/portal/projects/{project['id']}",
        headers=auth_headers(client, intruso.email),
    )
    assert response.status_code == 404

    listagem = client.get(
        "/api/v1/portal/projects", headers=auth_headers(client, intruso.email)
    ).json()
    assert listagem == []


def test_cliente_continua_sem_poder_escrever(client, client_headers, project):
    """O portal é leitura; o papel `client` não ganha nada com ele."""
    assert (
        client.post(
            f"/api/v1/projects/{project['id']}/evaluate", headers=client_headers
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/projects",
            headers=client_headers,
            json={"name": "Obra do cliente"},
        ).status_code
        == 403
    )


def test_equipe_tambem_acessa_o_portal(client, engineer_headers, project):
    """Útil para conferir o que o cliente está vendo antes de uma reunião."""
    body = _portal(client, engineer_headers, project["id"])
    assert body["name"] == "Residencial de Teste"


def test_portal_traz_a_ressalva(client, client_headers, project):
    body = _portal(client, client_headers, project["id"])
    assert "não substitui o projeto aprovado" in body["notice"]


def test_portal_lista_do_empreendimento_mais_novo_para_o_mais_antigo(
    client, client_user, client_headers, admin_headers, engineer_headers, project
):
    outro = client.post(
        "/api/v1/projects", headers=engineer_headers, json={"name": "Outro Empreendimento"}
    ).json()
    _vincula(client, admin_headers, client_user, project["id"], outro["id"])

    projetos = client.get("/api/v1/portal/projects", headers=client_headers).json()

    assert [p["id"] for p in projetos] == [outro["id"], project["id"]]


def test_cliente_so_ve_a_obra_a_que_foi_vinculado(
    client, client_user, client_headers, admin_headers, engineer_headers, project
):
    """Dois contratantes na mesma organização: um não vê a obra do outro."""
    alheio = client.post(
        "/api/v1/projects", headers=engineer_headers, json={"name": "Obra de outro cliente"}
    ).json()

    def visiveis():
        lista = client.get("/api/v1/portal/projects", headers=client_headers).json()
        return [p["id"] for p in lista]

    assert visiveis() == [project["id"]]
    url = f"/api/v1/portal/projects/{alheio['id']}"
    assert client.get(url, headers=client_headers).status_code == 404
    # A equipe continua conferindo qualquer obra da organização.
    assert client.get(url, headers=engineer_headers).status_code == 200

    # Trocar a lista tira o que não veio nela.
    assert _vincula(client, admin_headers, client_user, alheio["id"]).status_code == 200
    assert visiveis() == [alheio["id"]]
    lidos = client.get(f"/api/v1/users/{client_user.id}/projects", headers=admin_headers)
    assert lidos.json() == {"project_ids": [alheio["id"]]}

    assert _vincula(client, admin_headers, client_user).status_code == 200
    assert visiveis() == []


def test_vinculo_recusa_obra_ou_usuario_de_fora(
    client, db_session, engineer, client_user, admin_headers, engineer_headers, project
):
    outra = make_org(db_session, "Concorrente S.A.")
    admin_de_fora = make_user(db_session, outra, UserRole.ADMIN, "admin-fora@atlas-qa.com")
    headers_de_fora = auth_headers(client, admin_de_fora.email)
    cliente_de_fora = make_user(db_session, outra, UserRole.CLIENT, "cliente-fora@atlas-qa.com")

    assert _vincula(client, headers_de_fora, client_user, project["id"]).status_code == 404
    assert _vincula(client, headers_de_fora, cliente_de_fora, project["id"]).status_code == 404
    assert _vincula(client, admin_headers, client_user, "nao-existe").status_code == 404
    assert _vincula(client, admin_headers, engineer, project["id"]).status_code == 422
    assert _vincula(client, engineer_headers, client_user, project["id"]).status_code == 403
    assert db_session.query(ProjectClient).count() == 0


def test_portal_sem_analise_diz_que_nao_ha_em_vez_de_inventar_conformidade(
    client, client_headers, db_session, project
):
    from app.models.domain import AnalysisRun

    db_session.query(AnalysisRun).filter_by(project_id=project["id"]).delete()
    db_session.commit()

    conformidade = _portal(client, client_headers, project["id"])["compliance"]

    assert conformidade["available"] is False
    assert "Ainda não há pré-análise regulatória registrada" in conformidade["reason"]


#: O que o papel `client` alcança além do login. Rota nova fica de fora até
#: alguém decidir o contrário aqui.
ROTAS_DO_CLIENTE = {
    "/api/v1/portal/projects",
    "/api/v1/portal/projects/{project_id}",
    "/api/v1/auth/me",
    "/api/v1/auth/organization",
    "/api/v1/auth/password",
    "/api/v1/auth/mfa/enroll",
    "/api/v1/auth/mfa/activate",
    "/api/v1/auth/mfa/status",
    "/api/v1/auth/mfa/disable",
}
ROTAS_PUBLICAS = {
    "/",
    "/api/v1/health",
    "/api/v1/health/ready",
    "/api/v1/auth/login",
    "/api/v1/auth/signup",
    # Destino do QR Code: aberta a qualquer um, com resposta de quatro campos.
    "/api/v1/public/documents/{document_id}",
}


def test_client_so_alcanca_o_portal(client, client_headers):
    """O portal filtra o que pode ser entregue; outra rota entregaria o resto."""
    alcancadas = []
    for path, metodos in client.app.openapi()["paths"].items():
        if path in ROTAS_DO_CLIENTE | ROTAS_PUBLICAS:
            continue
        url = re.sub(r"\{\w+\}", "x", path)
        for metodo in metodos:
            resposta = client.request(metodo.upper(), url, headers=client_headers)
            if resposta.status_code != 403:
                alcancadas.append(f"{metodo.upper()} {path} -> {resposta.status_code}")

    assert alcancadas == []
