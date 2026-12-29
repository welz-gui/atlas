"""Gestão documental: upload seguro, versionamento e QR Code (§8.3, §6.6)."""

import hashlib
import os
from urllib.parse import unquote

import pytest

# A fixture `upload_dir` vive no conftest: storage é assunto de mais de um
# arquivo de teste desde a abstração de §6.6.


def _upload(client, headers, project_id, filename, content=b"%PDF-1.4 conteudo", **extra):
    data = {"title": "Prancha", "category": "projeto_arquitetonico", "version": "v1.0"}
    data.update(extra)
    return client.post(
        f"/api/v1/projects/{project_id}/documents/upload",
        headers=headers,
        data=data,
        files={"file": (filename, content, "application/pdf")},
    )


# --- Segurança do upload -----------------------------------------------------

def test_path_traversal_nao_escapa_do_diretorio(
    client, engineer_headers, project, upload_dir
):
    """Regressão: o protótipo montava o caminho com file.filename cru."""
    response = _upload(
        client, engineer_headers, project["id"], "../../../../tmp/atlas_escape.pdf"
    )
    assert response.status_code == 201, response.text

    stored = response.json()["file_path"]
    assert "/" not in stored and "\\" not in stored and ".." not in stored
    assert os.path.exists(os.path.join(upload_dir, stored))
    assert not os.path.exists("/tmp/atlas_escape.pdf")

    # O nome original é preservado como metadado, sem tocar o disco.
    assert response.json()["original_filename"] == "atlas_escape.pdf"


def test_path_traversal_windows_backslash_e_limpo(
    client, engineer_headers, project, upload_dir
):
    """Garante que path traversal do Windows seja tratado adequadamente."""
    response = _upload(
        client, engineer_headers, project["id"], "..\\..\\..\\etc\\passwd.pdf"
    )
    assert response.status_code == 201, response.text
    assert response.json()["original_filename"] == "passwd.pdf"

    # Testa também a injeção de headers
    response_quote = _upload(
        client, engineer_headers, project["id"], 'arquivo"malicioso.pdf'
    )
    assert response_quote.status_code == 201, response_quote.text
    assert response_quote.json()["original_filename"] == "arquivo_malicioso.pdf"


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer invalido"}])
def test_sem_sessao_o_arquivo_nem_e_lido(client, project, upload_dir, monkeypatch, headers):
    """O FastAPI grava o corpo em arquivo temporário antes de conferir o acesso."""
    from starlette import formparsers

    lidos = []
    original = formparsers.SpooledTemporaryFile

    def registra(*args, **kwargs):
        lidos.append(kwargs)
        return original(*args, **kwargs)

    monkeypatch.setattr(formparsers, "SpooledTemporaryFile", registra)

    response = _upload(client, headers, project["id"], "prancha.pdf")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert lidos == []


@pytest.mark.parametrize(
    "nome", ["prancha.pdf", "Planta – térreo.pdf", "obra 🏗.pdf", "100% final;v=2.pdf"]
)
def test_download_devolve_o_nome_original(
    client, engineer_headers, project, upload_dir, nome
):
    documento = _upload(client, engineer_headers, project["id"], nome).json()

    response = client.get(
        f"/api/v1/documents/{documento['id']}/download", headers=engineer_headers
    )

    assert response.status_code == 200
    tipo, _, codificado = response.headers["content-disposition"].partition("; filename*=UTF-8''")
    assert tipo == "attachment"
    assert codificado.isascii() and ";" not in codificado
    assert unquote(codificado) == nome


def test_qrcode_aceita_versao_com_qualquer_caractere(
    client, engineer_headers, project, upload_dir
):
    documento = _upload(
        client, engineer_headers, project["id"], "prancha.pdf", version="v2 – revisão"
    ).json()

    response = client.get(
        f"/api/v1/documents/{documento['id']}/qrcode", headers=engineer_headers
    )

    assert response.status_code == 200
    assert unquote(response.headers["x-atlas-document-version"]) == "v2 – revisão"


def test_extensao_fora_da_allowlist_e_recusada(
    client, engineer_headers, project, upload_dir
):
    response = _upload(
        client, engineer_headers, project["id"], "payload.sh", b"#!/bin/sh\nrm -rf /"
    )
    assert response.status_code == 415


def test_arquivo_sem_extensao_e_recusado(client, engineer_headers, project, upload_dir):
    assert _upload(client, engineer_headers, project["id"], "arquivo").status_code == 415


def test_arquivo_vazio_e_recusado(client, engineer_headers, project, upload_dir):
    assert _upload(
        client, engineer_headers, project["id"], "vazio.pdf", b""
    ).status_code == 400


def test_upload_acima_do_limite_e_recusado(
    client, engineer_headers, project, upload_dir, monkeypatch
):
    from app.core.config import settings

    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 1)
    response = _upload(
        client, engineer_headers, project["id"], "grande.pdf", b"x" * (2 * 1024 * 1024)
    )

    assert response.status_code == 413
    # O arquivo parcial não pode ficar para trás.
    assert list(upload_dir.iterdir()) == []


def test_hash_e_tamanho_sao_registrados(client, engineer_headers, project, upload_dir):
    content = b"%PDF-1.4 conteudo para auditoria"
    body = _upload(client, engineer_headers, project["id"], "prancha.pdf", content).json()

    assert body["hash_sha256"] == hashlib.sha256(content).hexdigest()
    assert body["size_bytes"] == len(content)
    assert body["uploaded_by_id"] is not None


def test_upload_recusado_pelo_antivirus(
    client, engineer_headers, project, upload_dir, monkeypatch
):
    from app.services.antivirus import ScanResult, ScanStatus

    def mock_scan_file(*args, **kwargs):
        return ScanResult(
            status=ScanStatus.INFECTADO,
            signature="Eicar-Test-Signature",
        )

    class FakeScanner:
        def scan_file(self, *args, **kwargs):
            return mock_scan_file(*args, **kwargs)

    monkeypatch.setattr(
        "app.api.v1.endpoints.documents.get_scanner", lambda: FakeScanner()
    )

    response = _upload(
        client, engineer_headers, project["id"], "virus.pdf", b"infected content"
    )

    assert response.status_code == 422
    assert "recusado pelo antivírus" in response.json()["detail"]


def test_upload_antivirus_obrigatorio_falha(
    client, engineer_headers, project, upload_dir, monkeypatch
):
    from app.core.config import settings
    from app.services.antivirus import ScanResult, ScanStatus

    monkeypatch.setattr(settings, "ANTIVIRUS_REQUIRED", True)

    def mock_scan_file(*args, **kwargs):
        return ScanResult(
            status=ScanStatus.NAO_VERIFICADO,
            detail="Timeout na comunicação com o clamd.",
        )

    class FakeScanner:
        def scan_file(self, *args, **kwargs):
            return mock_scan_file(*args, **kwargs)

    monkeypatch.setattr(
        "app.api.v1.endpoints.documents.get_scanner", lambda: FakeScanner()
    )

    response = _upload(
        client, engineer_headers, project["id"], "planta.pdf", b"qualquer"
    )

    assert response.status_code == 503
    assert "obrigatória" in response.json()["detail"]
    assert "Timeout" in response.json()["detail"]


def test_upload_http_exception_aborta_escrita(
    client, engineer_headers, project, upload_dir, monkeypatch
):
    from app.services.storage import StorageWriter
    from fastapi import HTTPException

    def mock_commit(*args, **kwargs):
        raise HTTPException(status_code=500, detail="Mocked HTTP exception")

    monkeypatch.setattr(StorageWriter, "commit", mock_commit)

    response = _upload(client, engineer_headers, project["id"], "planta.pdf", b"qualquer")

    assert response.status_code == 500
    assert response.json()["detail"] == "Mocked HTTP exception"
    # The abort is tested implicitly by making sure the file isn't created in the storage dir
    assert list(upload_dir.iterdir()) == []



def test_upload_erro_inesperado_aborta_escrita(
    client, engineer_headers, project, upload_dir, monkeypatch
):
    from app.services.storage import StorageWriter

    def mock_commit(*args, **kwargs):
        raise RuntimeError("Erro inesperado no sistema de arquivos")

    monkeypatch.setattr(StorageWriter, "commit", mock_commit)

    with pytest.raises(RuntimeError) as exc_info:
        _upload(client, engineer_headers, project["id"], "planta.pdf", b"qualquer")

    assert "Erro inesperado" in str(exc_info.value)
    # The abort is tested implicitly by making sure the file isn't created in the storage dir
    assert list(upload_dir.iterdir()) == []


def test_cliente_nao_faz_upload(client, db_session, org, project, upload_dir):
    from app.models.domain import UserRole
    from tests.conftest import auth_headers, make_user

    cliente = make_user(db_session, org, UserRole.CLIENT, "cliente-doc@atlas-qa.com")
    headers = auth_headers(client, cliente.email)

    assert _upload(client, headers, project["id"], "prancha.pdf").status_code == 403


# --- Versionamento (§8.3) ----------------------------------------------------

def test_upload_supersedes_nao_encontrado(
    client, engineer_headers, project, upload_dir
):
    response = _upload(
        client,
        engineer_headers,
        project["id"],
        "planta.pdf",
        version="v2.0",
        supersedes_id="00000000-0000-0000-0000-000000000000",
    )
    assert response.status_code == 404
    assert "Documento a ser substituído não encontrado" in response.json()["detail"]


def test_nova_versao_torna_a_anterior_obsoleta(
    client, engineer_headers, project, upload_dir
):
    """Duas versões vigentes do mesmo documento seriam ambíguas em obra."""
    v1 = _upload(client, engineer_headers, project["id"], "planta.pdf").json()
    assert v1["status"] == "vigente"
    assert v1["is_current"] is True

    v2 = _upload(
        client, engineer_headers, project["id"], "planta.pdf",
        version="v2.0", supersedes_id=v1["id"],
    ).json()

    assert v2["status"] == "vigente"
    assert v2["supersedes_id"] == v1["id"]

    documentos = client.get(
        f"/api/v1/projects/{project['id']}/documents", headers=engineer_headers
    ).json()
    anterior = next(d for d in documentos if d["id"] == v1["id"])
    assert anterior["status"] == "obsoleto"
    assert anterior["is_current"] is False
    assert anterior["superseded_at"] is not None


def test_listagem_pode_ocultar_obsoletos(client, engineer_headers, project, upload_dir):
    v1 = _upload(client, engineer_headers, project["id"], "planta.pdf").json()
    _upload(
        client, engineer_headers, project["id"], "planta.pdf",
        version="v2.0", supersedes_id=v1["id"],
    )

    vigentes = client.get(
        f"/api/v1/projects/{project['id']}/documents?include_obsolete=false",
        headers=engineer_headers,
    ).json()
    assert len(vigentes) == 1
    assert vigentes[0]["version"] == "v2.0"


def test_documento_obsoleto_nao_alimenta_analise(
    client, engineer_headers, project, upload_dir
):
    """§8.3 — bloqueio de versão obsoleta."""
    v1 = _upload(client, engineer_headers, project["id"], "planta.pdf").json()
    _upload(
        client, engineer_headers, project["id"], "planta.pdf",
        version="v2.0", supersedes_id=v1["id"],
    )

    response = client.post(
        f"/api/v1/projects/{project['id']}/documents/{v1['id']}/extract",
        headers=engineer_headers,
    )
    assert response.status_code == 409
    assert "obsoleto" in response.json()["detail"]


def test_documento_vincula_a_versao_do_projeto(
    client, engineer_headers, project, upload_dir
):
    body = _upload(client, engineer_headers, project["id"], "planta.pdf").json()
    assert body["project_version_id"] == project["current_version"]["id"]


def test_marcar_obsoleto_manualmente(client, engineer_headers, project, upload_dir):
    documento = _upload(client, engineer_headers, project["id"], "planta.pdf").json()
    response = client.post(
        f"/api/v1/documents/{documento['id']}/obsolete", headers=engineer_headers
    )

    assert response.status_code == 200
    assert response.json()["status"] == "obsoleto"


# --- QR Code (§8.3) ----------------------------------------------------------

def test_qrcode_do_documento(client, engineer_headers, project, upload_dir):
    documento = _upload(client, engineer_headers, project["id"], "planta.pdf").json()
    response = client.get(
        f"/api/v1/documents/{documento['id']}/qrcode", headers=engineer_headers
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/svg+xml")
    assert response.headers["X-Atlas-Document-Status"] == "vigente"
    assert b"<svg" in response.content


def test_qrcode_de_outro_tenant_responde_404(
    client, db_session, engineer_headers, project, upload_dir
):
    from app.models.domain import UserRole
    from tests.conftest import auth_headers, make_org, make_user

    documento = _upload(client, engineer_headers, project["id"], "planta.pdf").json()

    outra_org = make_org(db_session, "Concorrente S.A.")
    intruso = make_user(db_session, outra_org, UserRole.OWNER, "intruso-qr@atlas-qa.com")

    response = client.get(
        f"/api/v1/documents/{documento['id']}/qrcode",
        headers=auth_headers(client, intruso.email),
    )
    assert response.status_code == 404


# --- Verificação pública, o destino do QR (§8.3) -----------------------------

def test_verificacao_sem_login_diz_so_o_que_a_prancha_precisa(
    client, engineer_headers, project, upload_dir
):
    documento = _upload(client, engineer_headers, project["id"], "planta.pdf").json()

    response = client.get(f"/api/v1/public/documents/{documento['id']}")

    assert response.status_code == 200
    # Lista fechada: nada de empreendimento, organização, arquivo ou autor.
    assert response.json() == {
        "title": "Prancha",
        "version": "v1.0",
        "status": "vigente",
        "superseded_at": None,
    }
    assert response.headers["cache-control"] == "no-store"


def test_verificacao_de_versao_substituida_avisa_que_saiu_de_uso(
    client, engineer_headers, project, upload_dir
):
    antiga = _upload(client, engineer_headers, project["id"], "planta.pdf").json()
    _upload(
        client, engineer_headers, project["id"], "planta2.pdf",
        version="v2.0", supersedes_id=antiga["id"],
    )

    corpo = client.get(f"/api/v1/public/documents/{antiga['id']}").json()

    assert corpo["status"] == "obsoleto"
    assert corpo["superseded_at"]


@pytest.mark.parametrize(
    "identificador, esperado",
    [("00000000-0000-0000-0000-000000000000", 404), ("qualquer-coisa", 422), ("a%00b", 422)],
)
def test_verificacao_de_identificador_que_nao_existe(client, identificador, esperado):
    assert client.get(f"/api/v1/public/documents/{identificador}").status_code == esperado


# --- Extração ----------------------------------------------------------------

def test_extracao_de_documento_inexistente_responde_404(
    client, engineer_headers, project
):
    response = client.post(
        f"/api/v1/projects/{project['id']}/documents/doc-nao-existe/extract",
        headers=engineer_headers,
    )
    assert response.status_code == 404
    assert "não encontrado" in response.json()["detail"].lower()


def test_extracao_de_documento_projeto_inexistente_responde_404(
    client, engineer_headers
):
    response = client.post(
        "/api/v1/projects/proj-nao-existe/documents/doc-id/extract",
        headers=engineer_headers,
    )
    assert response.status_code == 404


def test_extracao_de_documento_sem_texto_nao_inventa_valores(
    client, engineer_headers, project, upload_dir
):
    documento = _upload(
        client, engineer_headers, project["id"], "prancha.pdf", b"%PDF-1.4 sem texto"
    ).json()

    body = client.post(
        f"/api/v1/projects/{project['id']}/documents/{documento['id']}/extract",
        headers=engineer_headers,
    ).json()

    assert body["status"] == "nao_verificavel"
    assert all(value is None for value in body["extracted_parameters"].values())
    assert body["warnings"]


def test_download_documento_desaparecido_responde_404(
    client, engineer_headers, project, upload_dir
):
    """Binário sumiu do armazenamento sem explicação — incidente, não rotina (§8.3)."""
    from app.services.storage import get_storage

    documento = _upload(client, engineer_headers, project["id"], "planta.pdf").json()

    storage = get_storage()
    storage.delete(documento["file_path"])

    response = client.get(
        f"/api/v1/documents/{documento['id']}/download", headers=engineer_headers
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Arquivo não encontrado no armazenamento."


def test_extracao_arquivo_ausente_no_storage_responde_410(
    client, engineer_headers, project, upload_dir
):
    """Distinto do 404 do download: aqui o documento é sabidamente inextraível."""
    from app.services.storage import get_storage

    documento = _upload(
        client, engineer_headers, project["id"], "prancha.pdf", b"%PDF-1.4 sem texto"
    ).json()

    storage = get_storage()
    storage.delete(documento["file_path"])

    response = client.post(
        f"/api/v1/projects/{project['id']}/documents/{documento['id']}/extract",
        headers=engineer_headers,
    )

    assert response.status_code == 410
    assert "armazenamento" in response.json()["detail"].lower()


# --- Extração de ponta a ponta: PDF de verdade, parser de verdade -----------

def _pdf_com_texto(*linhas):
    import io

    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    y = 800
    for linha in linhas:
        pdf.drawString(50, y, linha)
        y -= 18
    pdf.save()
    return buffer.getvalue()


def test_extracao_devolve_o_que_o_documento_diz_e_so_isso(
    client, engineer_headers, project, upload_dir
):
    documento = _upload(
        client, engineer_headers, project["id"], "quadro.pdf",
        _pdf_com_texto(
            "QUADRO DE AREAS",
            "Area do Terreno: 512,40 m²",
            "Area Construida: 268,15 m²",
            "Recuo Frontal: 5,10 m",
            "N de Pavimentos: 3",
        ),
    ).json()

    response = client.post(
        f"/api/v1/projects/{project['id']}/documents/{documento['id']}/extract",
        headers=engineer_headers,
    )

    assert response.status_code == 200, response.text
    corpo = response.json()
    assert corpo["document_id"] == documento["id"]
    assert corpo["status"] == "extraido_parcial"
    assert (corpo["fields_found"], corpo["fields_expected"]) == (4, 6)
    assert corpo["extracted_parameters"] == {
        "lot_area": 512.40,
        "built_area": 268.15,
        "front_setback": 5.10,
        "rear_setback": None,
        "permeability_rate": None,
        "floors": 3,
    }
    # Cada campo ausente é dito, e cada valor cita o trecho de onde veio.
    assert any("Recuo dos Fundos" in aviso for aviso in corpo["warnings"])
    assert any("Area do Terreno: 512,40" in item for item in corpo["evidence"])