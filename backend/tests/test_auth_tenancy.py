"""Autenticação e isolamento entre organizações (§3.1, §12)."""

import pytest

from app.core.security import PERMISSIONS, hash_password, role_has_permission, verify_password
from app.models.domain import UserRole
from tests.conftest import TEST_PASSWORD, auth_headers, make_org, make_user

# Endpoints de negócio que jamais devem responder sem autenticação.
PROTECTED = [
    ("get", "/api/v1/projects"),
    ("post", "/api/v1/projects"),
    ("get", "/api/v1/catalog/rules"),
    ("get", "/api/v1/catalog/validation-queue"),
    ("post", "/api/v1/ai/chat"),
    ("get", "/api/v1/users"),
]


@pytest.mark.parametrize("method, path", PROTECTED)
def test_endpoints_de_negocio_exigem_autenticacao(client, method, path):
    kwargs = {"json": {}} if method == "post" else {}
    response = getattr(client, method)(path, **kwargs)
    assert response.status_code == 401, f"{method.upper()} {path} respondeu sem token"


def test_health_permanece_publico(client):
    assert client.get("/api/v1/health").status_code == 200


def test_login_e_me(client, engineer):
    headers = auth_headers(client, engineer.email)
    response = client.get("/api/v1/auth/me", headers=headers)

    assert response.status_code == 200
    assert response.json()["email"] == engineer.email
    assert "password_hash" not in response.json()


def test_senha_incorreta_e_email_inexistente_dao_a_mesma_resposta(client, engineer):
    errado = client.post(
        "/api/v1/auth/login", json={"email": engineer.email, "password": "senha-errada-x"}
    )
    inexistente = client.post(
        "/api/v1/auth/login",
        json={"email": "ninguem@atlas-qa.com", "password": TEST_PASSWORD},
    )

    assert errado.status_code == inexistente.status_code == 401
    assert errado.json()["detail"] == inexistente.json()["detail"]


def test_token_invalido_e_recusado(client):
    response = client.get(
        "/api/v1/projects", headers={"Authorization": "Bearer nao-e-um-token"}
    )
    assert response.status_code == 401


def test_usuario_desativado_perde_acesso(client, db_session, engineer):
    headers = auth_headers(client, engineer.email)
    assert client.get("/api/v1/projects", headers=headers).status_code == 200

    engineer.is_active = False
    db_session.commit()

    assert client.get("/api/v1/projects", headers=headers).status_code == 401


def test_reativar_devolve_o_acesso_mas_nao_a_sessao_antiga(client, db_session, org, engineer):
    dono = auth_headers(client, make_user(db_session, org, UserRole.OWNER).email)
    antiga = auth_headers(client, engineer.email)
    rota = f"/api/v1/users/{engineer.id}"

    assert client.patch(f"{rota}/deactivate", headers=dono).json()["is_active"] is False
    login = {"email": engineer.email, "password": TEST_PASSWORD}
    assert client.post("/api/v1/auth/login", json=login).status_code == 403

    assert client.patch(f"{rota}/reactivate", headers=dono).json()["is_active"] is True
    assert client.get("/api/v1/projects", headers=antiga).status_code == 401
    nova = auth_headers(client, engineer.email)
    assert client.get("/api/v1/projects", headers=nova).status_code == 200


def test_reativar_e_so_de_quem_gere_a_organizacao(client, db_session, org, engineer_headers):
    alvo = make_user(db_session, org, UserRole.INSPECTOR)
    alvo.is_active = False
    db_session.commit()
    vizinho = make_user(db_session, make_org(db_session, "Concorrente S.A."), UserRole.OWNER)
    rota = f"/api/v1/users/{alvo.id}/reactivate"

    assert client.patch(rota, headers=engineer_headers).status_code == 403
    assert client.patch(rota, headers=auth_headers(client, vizinho.email)).status_code == 404
    db_session.refresh(alvo)
    assert alvo.is_active is False


def test_ultimo_responsavel_nao_e_desativado(client, db_session, org):
    primeiro = make_user(db_session, org, UserRole.OWNER)
    # Responsável de outra organização, ou já desativado, não conta.
    make_user(db_session, make_org(db_session, "Concorrente S.A."), UserRole.OWNER)
    segundo = make_user(db_session, org, UserRole.OWNER, "segundo@atlas-qa.com")
    admin = auth_headers(client, make_user(db_session, org, UserRole.ADMIN).email)

    assert client.patch(f"/api/v1/users/{segundo.id}/deactivate", headers=admin).status_code == 200
    recusa = client.patch(f"/api/v1/users/{primeiro.id}/deactivate", headers=admin)
    assert recusa.status_code == 409
    db_session.refresh(primeiro)
    assert primeiro.is_active is True


NOVA_SENHA = "senha-provisoria-1"


def _definir_senha(client, headers, alvo, senha=NOVA_SENHA):
    return client.put(
        f"/api/v1/users/{alvo.id}/password", headers=headers, json={"new_password": senha}
    )


def test_nova_senha_devolve_o_acesso_a_quem_esqueceu(client, db_session, org, engineer):
    admin = auth_headers(client, make_user(db_session, org, UserRole.ADMIN).email)
    antiga = auth_headers(client, engineer.email)
    login = {"email": engineer.email, "password": TEST_PASSWORD}
    # Quem esqueceu costuma chegar aqui já bloqueado por tentativas.
    for _ in range(5):
        client.post("/api/v1/auth/login", json={**login, "password": "chute-errado-1"})
    assert client.post("/api/v1/auth/login", json=login).status_code == 401

    resposta = _definir_senha(client, admin, engineer)
    assert resposta.status_code == 200, resposta.text
    assert "password" not in resposta.text and NOVA_SENHA not in resposta.text

    assert client.get("/api/v1/projects", headers=antiga).status_code == 401
    assert client.post("/api/v1/auth/login", json=login).status_code == 401
    nova = client.post("/api/v1/auth/login", json={**login, "password": NOVA_SENHA})
    assert nova.status_code == 200


def test_nova_senha_nao_dispensa_o_segundo_fator(client, db_session, org):
    dono = auth_headers(client, make_user(db_session, org, UserRole.OWNER).email)
    alvo = make_user(db_session, org, UserRole.ADMIN)

    assert _definir_senha(client, dono, alvo).status_code == 200
    login = client.post(
        "/api/v1/auth/login", json={"email": alvo.email, "password": NOVA_SENHA}
    )
    assert login.status_code == 401
    assert login.headers["X-Atlas-MFA-Required"] == "true"


@pytest.mark.parametrize(
    "ator, alvo, esperado",
    [
        (UserRole.ADMIN, UserRole.OWNER, 403),
        (UserRole.OWNER, UserRole.OWNER, 200),
        # O curador publica regra para todas as organizações, não só para a dele.
        (UserRole.OWNER, UserRole.CURATOR, 403),
        (UserRole.ENGINEER, UserRole.INSPECTOR, 403),
    ],
)
def test_quem_pode_definir_a_senha_de_quem(client, db_session, org, ator, alvo, esperado):
    quem = make_user(db_session, org, ator, "quem@atlas-qa.com")
    pessoa = make_user(db_session, org, alvo, "pessoa@atlas-qa.com")

    resposta = _definir_senha(client, auth_headers(client, quem.email), pessoa)
    assert resposta.status_code == esperado, resposta.text
    db_session.refresh(pessoa)
    assert verify_password(NOVA_SENHA, pessoa.password_hash) is (esperado == 200)


def test_nova_senha_recusa_a_propria_a_curta_e_a_de_outra_organizacao(
    client, db_session, org, engineer
):
    dono = make_user(db_session, org, UserRole.OWNER)
    vizinho = make_user(db_session, make_org(db_session, "Concorrente S.A."), UserRole.OWNER)
    headers = auth_headers(client, dono.email)

    # A própria passa pela troca que exige a senha atual.
    assert _definir_senha(client, headers, dono).status_code == 400
    assert _definir_senha(client, headers, engineer, "curta").status_code == 422
    assert _definir_senha(client, headers, vizinho).status_code == 404
    for pessoa in (dono, engineer, vizinho):
        db_session.refresh(pessoa)
        assert verify_password(TEST_PASSWORD, pessoa.password_hash)


def test_senha_nao_e_persistida_em_claro(db_session, engineer):
    assert engineer.password_hash != TEST_PASSWORD
    assert engineer.password_hash.startswith("$argon2")
    assert verify_password(TEST_PASSWORD, engineer.password_hash)


def test_hash_da_mesma_senha_difere_entre_usuarios():
    """Salt por hash: senhas iguais não podem gerar hashes iguais."""
    assert hash_password("mesma-senha-longa") != hash_password("mesma-senha-longa")


def test_verify_password_correct_password():
    password = "minha-senha-segura"
    hashed = hash_password(password)
    assert verify_password(password, hashed) is True


def test_verify_password_incorrect_password():
    password = "minha-senha-segura"
    hashed = hash_password(password)
    assert verify_password("senha-errada", hashed) is False


def test_verify_password_malformed_hash():
    password = "minha-senha-segura"
    assert verify_password(password, "isso-nao-e-um-hash-valido") is False


# --- Isolamento entre tenants ----------------------------------------------

def test_projeto_de_outra_organizacao_responde_404(client, db_session, project):
    outra_org = make_org(db_session, "Concorrente S.A.")
    intruso = make_user(db_session, outra_org, UserRole.OWNER, "intruso@atlas-qa.com")
    headers = auth_headers(client, intruso.email)

    # Existe, mas não para este tenant: 404, não 403 — dizer "existe, mas você
    # não pode ver" já é vazamento entre organizações.
    assert client.get(f"/api/v1/projects/{project['id']}", headers=headers).status_code == 404
    assert client.get(f"/api/v1/projects/{project['id']}/validations", headers=headers).status_code == 404
    assert client.get(f"/api/v1/projects/{project['id']}/documents", headers=headers).status_code == 404
    assert client.get(f"/api/v1/projects/{project['id']}/report/pdf", headers=headers).status_code == 404


def test_listagem_nao_vaza_projetos_de_outra_organizacao(client, db_session, project):
    outra_org = make_org(db_session, "Concorrente S.A.")
    intruso = make_user(db_session, outra_org, UserRole.OWNER, "intruso2@atlas-qa.com")

    assert client.get("/api/v1/projects", headers=auth_headers(client, intruso.email)).json() == []


def test_alteracao_em_projeto_de_outro_tenant_e_bloqueada(client, db_session, project):
    outra_org = make_org(db_session, "Concorrente S.A.")
    intruso = make_user(db_session, outra_org, UserRole.OWNER, "intruso3@atlas-qa.com")
    headers = auth_headers(client, intruso.email)

    assert client.patch(
        f"/api/v1/projects/{project['id']}", headers=headers, json={"name": "sequestrado"}
    ).status_code == 404
    assert client.post(
        f"/api/v1/projects/{project['id']}/evaluate", headers=headers
    ).status_code == 404


# --- Permissões -------------------------------------------------------------


def test_engenheiro_nao_publica_regra(client, db_session, engineer_headers, seeded_catalog):
    from app.models.domain import RegulatoryRule

    rule = seeded_catalog.query(RegulatoryRule).first()
    response = client.post(
        f"/api/v1/catalog/rules/{rule.id}/validate",
        headers=engineer_headers,
        json={"action": "publicar"},
    )
    assert response.status_code == 403


def test_engenheiro_nao_gerencia_usuarios(client, engineer_headers):
    assert client.get("/api/v1/users", headers=engineer_headers).status_code == 403


def test_matriz_de_permissoes_nao_inclui_o_cliente():
    """O cliente só vê o portal; ver `test_client_so_alcanca_o_portal`."""
    for permission in PERMISSIONS:
        assert role_has_permission(UserRole.CLIENT, permission) is False, permission


def test_signup_cria_organizacao_com_owner(client):
    response = client.post(
        "/api/v1/auth/signup",
        json={
            "organization_name": "Nova Construtora",
            "name": "Fundador",
            "email": "fundador@nova-qa.com",
            "password": "uma-senha-bem-longa",
        },
    )
    assert response.status_code == 201

    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    me = client.get("/api/v1/auth/me", headers=headers).json()
    assert me["role"] == UserRole.OWNER


def test_signup_recusa_email_duplicado(client, engineer):
    response = client.post(
        "/api/v1/auth/signup",
        json={
            "organization_name": "Outra",
            "name": "Alguém",
            "email": engineer.email,
            "password": "uma-senha-bem-longa",
        },
    )
    assert response.status_code == 409


def test_signup_recusa_senha_curta(client):
    response = client.post(
        "/api/v1/auth/signup",
        json={
            "organization_name": "Outra",
            "name": "Alguém",
            "email": "curta@nova-qa.com",
            "password": "123",
        },
    )
    assert response.status_code == 422
