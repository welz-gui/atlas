"""Medida impossível não entra: o motor a compararia e diria "conforme" (§3.6).

`None` continua significando "não informado" e zero continua sendo medida. O
que se recusa é o que nenhuma obra pode ter.
"""

import json

import pytest

CORPO = {"name": "Obra", "zone": "Z2", "building_type": "residencial_unifamiliar"}

IMPOSSIVEIS = [
    ("lot_area", 0),
    ("lot_area", -400),
    ("built_area", -500),
    ("floors", -3),
    ("front_setback", -1.5),
    ("side_setback", -1),
    ("rear_setback", -1),
    ("permeability_rate", -1),
    ("permeability_rate", 100.1),
    ("parking_spaces", -1),
    ("front_setback", float("inf")),
    ("lot_area", float("nan")),
]


def _enviar(client, headers, caminho, corpo):
    # `json.dumps` escreve Infinity/NaN, que o parser do servidor aceita.
    return client.post(
        caminho,
        headers={**headers, "Content-Type": "application/json"},
        content=json.dumps(corpo),
    )


@pytest.mark.parametrize("campo, valor", IMPOSSIVEIS)
def test_cadastro_recusa_medida_impossivel(client, engineer_headers, seeded_catalog, campo, valor):
    response = _enviar(client, engineer_headers, "/api/v1/projects", {**CORPO, campo: valor})

    assert response.status_code == 422, response.text
    assert campo in response.text


def test_versao_nova_recusa_medida_impossivel(client, engineer_headers, project):
    response = _enviar(
        client,
        engineer_headers,
        f"/api/v1/projects/{project['id']}/versions",
        {"built_area": -500},
    )

    assert response.status_code == 422
    versoes = client.get(f"/api/v1/projects/{project['id']}/versions", headers=engineer_headers).json()
    assert len(versoes) == 1


def test_zero_e_ausencia_continuam_distintos(client, engineer_headers, seeded_catalog):
    response = _enviar(
        client, engineer_headers, "/api/v1/projects", {**CORPO, "front_setback": 0, "parking_spaces": 0}
    )

    assert response.status_code == 201, response.text
    versao = response.json()["current_version"]
    assert versao["front_setback"] == 0 and versao["parking_spaces"] == 0
    assert versao["rear_setback"] is None


def test_versao_antiga_com_medida_impossivel_pode_ser_corrigida(
    client, db_session, engineer_headers, project
):
    """O que entrou antes do limite não trava o empreendimento: a mensagem diz
    qual campo corrigir, e corrigi-lo funciona."""
    from app.models.domain import ProjectVersion

    versao = db_session.query(ProjectVersion).filter_by(project_id=project["id"]).one()
    versao.built_area = -500
    db_session.commit()
    caminho = f"/api/v1/projects/{project['id']}/versions"

    sem_corrigir = client.post(caminho, headers=engineer_headers, json={"floors": 1})
    assert sem_corrigir.status_code == 422
    assert "built_area" in sem_corrigir.text

    assert client.post(caminho, headers=engineer_headers, json={"built_area": 200}).status_code == 201


def test_recusa_nao_ecoa_o_que_foi_enviado(client):
    response = client.post("/api/v1/auth/login", json={"email": "sem-arroba", "password": ["senha-errada"]})

    assert response.status_code == 422
    assert "password" in response.text
    assert "senha-errada" not in response.text
