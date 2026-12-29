"""Cabeçalhos de segurança da API. Os do site estão em `frontend/next.config.ts`."""

import pytest

from app.core.config import settings

ESPERADOS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",
}


@pytest.mark.parametrize("caminho", ["/", "/api/v1/projects", "/nao-existe"])
def test_toda_resposta_leva_os_cabecalhos(client, caminho):
    resposta = client.get(caminho)

    assert {nome: resposta.headers.get(nome) for nome in ESPERADOS} == ESPERADOS


@pytest.mark.parametrize("ambiente, enviado", [("production", True), ("development", False)])
def test_hsts_so_em_producao(client, monkeypatch, ambiente, enviado):
    monkeypatch.setattr(settings, "ENVIRONMENT", ambiente)

    assert ("Strict-Transport-Security" in client.get("/").headers) is enviado
