"""Limite de tentativas, código de uso único e troca de senha (§8.1, §12)."""

import time
from datetime import datetime, timedelta

import pyotp

from app.models.domain import UserRole
from tests.conftest import _MFA_SECRETS, TEST_PASSWORD, auth_headers, make_user

ERRADA = "senha-que-nao-e-esta"
NOVA = "senha-nova-456789"


def _login(client, email, password=TEST_PASSWORD, code=None):
    corpo = {"email": email, "password": password, **({"mfa_code": code} if code else {})}
    return client.post("/api/v1/auth/login", json=corpo)


def _trocar(client, headers, atual, nova=NOVA):
    return client.post(
        "/api/v1/auth/password",
        headers=headers,
        json={"current_password": atual, "new_password": nova},
    )


def _codigo(email, janela=0):
    """Código do usuário de teste; `janela=1` é o próximo que o aplicativo mostrará."""
    return pyotp.TOTP(_MFA_SECRETS[email]).at(int(time.time()) + 30 * janela)


def _codigo_errado(email):
    validos = {_codigo(email, janela) for janela in range(-2, 4)}
    return next(c for c in (f"{n:06d}" for n in range(10)) if c not in validos)


# --- Limite de tentativas ----------------------------------------------------


def test_cinco_erros_bloqueiam_ate_a_senha_certa_e_o_prazo_libera(client, engineer, db_session):
    for _ in range(5):
        assert _login(client, engineer.email, ERRADA).status_code == 401
    assert _login(client, engineer.email).status_code == 401

    # Tentar durante o bloqueio não o prolonga.
    db_session.refresh(engineer)
    assert engineer.locked_until <= datetime.utcnow() + timedelta(minutes=5)

    engineer.locked_until = datetime.utcnow() - timedelta(seconds=1)
    db_session.commit()
    assert _login(client, engineer.email).status_code == 200

    # Entrar zera a conta: um erro novo não volta a bloquear.
    assert _login(client, engineer.email, ERRADA).status_code == 401
    assert _login(client, engineer.email).status_code == 200


def test_bloqueio_nao_revela_quais_emails_existem(client, engineer):
    for _ in range(5):
        _login(client, engineer.email, ERRADA)
    bloqueada = _login(client, engineer.email)
    inexistente = _login(client, "ninguem@atlas-qa.com")

    assert bloqueada.status_code == inexistente.status_code == 401
    assert bloqueada.json() == inexistente.json()


def test_codigo_errado_tambem_conta(client, db_session, org):
    """Quem já tem a senha não pode testar os códigos à vontade."""
    dona = make_user(db_session, org, UserRole.OWNER)
    for _ in range(5):
        resposta = _login(client, dona.email, code=_codigo_errado(dona.email))
        assert resposta.status_code == 401
    assert _login(client, dona.email, code=_codigo(dona.email)).status_code == 401


def test_pedir_o_codigo_nao_conta_como_erro(client, db_session, org):
    """A tela envia primeiro só a senha: isso é o caminho normal, não um erro."""
    dona = make_user(db_session, org, UserRole.OWNER)
    for _ in range(6):
        assert _login(client, dona.email).headers["X-Atlas-MFA-Required"] == "true"
    assert _login(client, dona.email, code=_codigo(dona.email)).status_code == 200


def test_sessao_aberta_nao_serve_para_testar_senha_nem_codigo(client, db_session, org):
    dona = make_user(db_session, org, UserRole.OWNER)
    headers = auth_headers(client, dona.email)

    for _ in range(3):
        assert _trocar(client, headers, ERRADA).status_code == 400
    for _ in range(2):
        resposta = client.post(
            "/api/v1/auth/mfa/disable",
            headers=headers,
            json={"code": _codigo_errado(dona.email)},
        )
        assert resposta.status_code == 400

    assert _trocar(client, headers, TEST_PASSWORD).status_code == 429
    desativar = client.post(
        "/api/v1/auth/mfa/disable", headers=headers, json={"code": _codigo(dona.email, 1)}
    )
    assert desativar.status_code == 429
    # O bloqueio é das provas de identidade; a sessão continua trabalhando.
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200


# --- Código de uso único -----------------------------------------------------


def test_codigo_do_aplicativo_vale_uma_vez(client, db_session, org):
    dona = make_user(db_session, org, UserRole.OWNER)
    codigo = _codigo(dona.email)

    assert _login(client, dona.email, code=codigo).status_code == 200
    assert _login(client, dona.email, code=codigo).status_code == 401
    # O anterior também não: quem o viu na tela não pode usá-lo depois.
    assert _login(client, dona.email, code=_codigo(dona.email, -1)).status_code == 401
    assert _login(client, dona.email, code=_codigo(dona.email, 1)).status_code == 200


# --- Troca de senha ----------------------------------------------------------


def test_trocar_a_senha_encerra_as_outras_sessoes(client, engineer):
    aqui = auth_headers(client, engineer.email)
    outro_aparelho = auth_headers(client, engineer.email)

    resposta = _trocar(client, aqui, TEST_PASSWORD)
    assert resposta.status_code == 200, resposta.text

    renovada = {"Authorization": f"Bearer {resposta.json()['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=renovada).status_code == 200
    assert client.get("/api/v1/auth/me", headers=outro_aparelho).status_code == 401
    assert client.get("/api/v1/auth/me", headers=aqui).status_code == 401

    assert _login(client, engineer.email).status_code == 401
    assert _login(client, engineer.email, NOVA).status_code == 200


def test_trocar_a_senha_exige_a_atual_e_uma_nova_aceitavel(client, engineer):
    headers = auth_headers(client, engineer.email)
    assert _trocar(client, headers, ERRADA).status_code == 400
    assert _trocar(client, headers, TEST_PASSWORD, "curta").status_code == 422
    assert _login(client, engineer.email).status_code == 200
