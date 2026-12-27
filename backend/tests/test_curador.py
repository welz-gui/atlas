"""O catálogo é de todas as organizações; quem o altera não vem de nenhuma (§7.5).

O cadastro é aberto e o primeiro usuário é `owner` da própria organização. Esse
papel governa a organização — não a lei que as outras aplicam.
"""

import pytest

from app.models.domain import RegulatoryRule, UserRole
from tests.conftest import auth_headers, make_org, make_user

DOCUMENTO = {"jurisdiction": "BR-RS-4311403", "title": "Norma", "doc_type": "lei"}


def _escritas_no_catalogo(rule_id):
    return (
        (f"/api/v1/catalog/rules/{rule_id}/validate", {"action": "revogar"}),
        ("/api/v1/catalog/documents", DOCUMENTO),
        ("/api/v1/catalog/import", None),
        ("/api/v1/catalog/jobs/discovery", None),
        ("/api/v1/ai/rule-drafts", {"legal_text": "Art. 1º O recuo frontal mínimo é de 4 metros."}),
    )


@pytest.mark.parametrize("papel", sorted(UserRole.ALL - {"curator"}))
def test_nenhum_papel_de_organizacao_escreve_no_catalogo(client, db_session, seeded_catalog, papel):
    usuario = make_user(db_session, make_org(db_session), papel, with_mfa=True)
    headers = auth_headers(client, usuario.email)
    regra = db_session.query(RegulatoryRule).first()
    estado = regra.state

    for caminho, corpo in _escritas_no_catalogo(regra.id):
        response = client.post(caminho, headers=headers, json=corpo)
        assert response.status_code == 403, (papel, caminho, response.text)

    db_session.refresh(regra)
    assert regra.state == estado


def test_curador_publica_e_le(client, curator_headers, seeded_catalog):
    assert client.get("/api/v1/catalog/rules", headers=curator_headers).status_code == 200
    response = client.post("/api/v1/catalog/documents", headers=curator_headers, json=DOCUMENTO)
    assert response.status_code == 201, response.text


def test_gestor_da_organizacao_nao_cria_curador(client, db_session, org):
    dono = make_user(db_session, org, UserRole.OWNER, "dono-curador@atlas-qa.com")

    response = client.post(
        "/api/v1/users",
        headers=auth_headers(client, dono.email),
        json={"name": "X", "email": "x@atlas-qa.com", "role": "curator", "password": "senha-de-teste-123"},
    )

    assert response.status_code == 422
    assert "curator" not in response.json()["detail"]


def test_proveniencia_da_ia_segue_com_a_gestao_da_organizacao(client, db_session, org, engineer_headers):
    """É dado da própria organização — não do catálogo."""
    dono = make_user(db_session, org, UserRole.OWNER, "dono-ia@atlas-qa.com")

    assert client.get("/api/v1/ai/interactions", headers=auth_headers(client, dono.email)).status_code == 200
    assert client.get("/api/v1/ai/interactions", headers=engineer_headers).status_code == 403


def test_script_concede_e_retira(db_session, validator):
    from grant_curator import set_curator

    set_curator(db_session, validator.email.upper())
    db_session.refresh(validator)
    assert validator.role == UserRole.CURATOR

    set_curator(db_session, validator.email, revoke=True)
    db_session.refresh(validator)
    assert validator.role == UserRole.VALIDATOR


def test_script_recusa_quem_nao_existe(db_session):
    from grant_curator import set_curator

    with pytest.raises(SystemExit):
        set_curator(db_session, "ninguem@atlas-qa.com")


def test_script_so_retira_de_quem_e_curador(db_session, engineer):
    """Sem esta guarda, `--revoke` no e-mail errado mudaria o papel de outra pessoa."""
    from grant_curator import set_curator

    with pytest.raises(SystemExit):
        set_curator(db_session, engineer.email, revoke=True)
    db_session.refresh(engineer)
    assert engineer.role == UserRole.ENGINEER
