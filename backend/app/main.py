from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, IntegrityError

import logging
import time
import uuid

from app.core.config import settings
from app.core.logging import configure_logging, reset_request_id, set_request_id
from app.core.tenant import current_organization_id
from app.core.tenant import organization_scope

configure_logging(settings.LOG_LEVEL)
logger = logging.getLogger("atlas.api")
from app.api.v1.router import api_router

# O esquema é criado por migrations versionadas (alembic upgrade head),
# não em tempo de import. Ver backend/alembic/ e o README.

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    description=(
        "Atlas — plataforma para aprovação, planejamento, execução e gestão de "
        "empreendimentos. Todos os endpoints de negócio exigem autenticação "
        "Bearer e operam restritos à organização do usuário."
    ),
)

# CORS Middleware
#
# `allow_headers=["*"]` combinado com `allow_credentials=True` faz o Starlette
# espelhar de volta qualquer cabeçalho que o preflight pedir — origem já
# aprovada aceita cabeçalho customizado nenhum recusa. A API só usa dois:
# `Content-Type` e `Authorization`. `X-Request-Id` entra para o dia em que o
# frontend passar a propagar a correlação de requisição (§12).
#
# `allow_methods=["*"]` expande, dentro do Starlette, para o conjunto fixo de
# verbos HTTP — não é o problema. Mas a API não expõe `DELETE` hoje;
# declarar só o que existe é o que falha primeiro quando um endpoint novo
# esquecer de expor o próprio método.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[str(origin).rstrip("/") for origin in settings.BACKEND_CORS_ORIGINS],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Request-Id"],
    expose_headers=[
        "X-Atlas-Publishable",
        "X-Atlas-Content-Hash",
        "X-Atlas-Analysis-Run",
        "X-Atlas-Pdf-Sha256",
        "X-Atlas-Document-Status",
        "X-Atlas-Antivirus-Status",
        "X-Atlas-MFA-Required",
    ],
)


def _log_failure(request, inicio: float) -> None:
    logger.exception(
        "Requisição falhou",
        extra={
            "method": request.method,
            "path": request.url.path,
            "duration_ms": round((time.perf_counter() - inicio) * 1000, 1),
            "organization_id": current_organization_id(),
        },
    )


def _log_success(request, response, inicio: float) -> None:
    duracao = round((time.perf_counter() - inicio) * 1000, 1)
    nivel = logging.ERROR if response.status_code >= 500 else logging.INFO
    logger.log(
        nivel,
        "Requisição atendida",
        extra={
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "duration_ms": duracao,
            "organization_id": current_organization_id(),
        },
    )


#: A API só devolve dado: nada dela deve ser emoldurado nem ter o tipo adivinhado.
#: A CSP fica em `frame-ancestors` para não quebrar o `/docs`, que carrega de CDN.
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",
}


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    for nome, valor in SECURITY_HEADERS.items():
        response.headers.setdefault(nome, valor)
    # Só em produção, que é onde se sabe que o domínio é servido em HTTPS.
    if settings.ENVIRONMENT == "production":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return response


@app.middleware("http")
async def observability(request, call_next):
    """Correlaciona e registra cada requisição (§12 — observabilidade).

    O identificador vem do cliente quando ele manda `X-Request-Id` — assim uma
    chamada que atravessa serviços mantém o mesmo fio — e é gerado aqui quando
    não vem. Volta sempre no cabeçalho, para que o relato de quem viu o erro
    carregue a chave que acha a linha do servidor.

    O que se registra é a **forma** da requisição, nunca o conteúdo: método,
    rota, situação, duração e organização. Corpo e query string ficam de fora
    porque carregam dado pessoal (`docs/LGPD.md`).
    """
    request_id = request.headers.get("X-Request-Id") or uuid.uuid4().hex
    token = set_request_id(request_id)
    inicio = time.perf_counter()

    try:
        response = await call_next(request)
    except Exception:
        # Exceção não tratada precisa deixar rastro antes de virar 500 genérico.
        _log_failure(request, inicio)
        reset_request_id(token)
        raise

    response.headers["X-Request-Id"] = request_id

    # 5xx é problema nosso; 4xx é do pedido. O nível reflete isso, para que
    # alerta futuro possa filtrar por severidade sem ler mensagem.
    _log_success(request, response, inicio)

    reset_request_id(token)
    return response


@app.middleware("http")
async def tenant_scope(request, call_next):
    """Garante que a organização não sobreviva à requisição (§3.1, D1).

    `get_current_user` põe a organização em vigor e não a desfaz, porque ela
    precisa valer até o fim do tratamento. Quem desfaz é este middleware — em
    qualquer saída, inclusive erro.

    Sem isto, o contexto de execução reaproveitado pela requisição seguinte
    herdaria a organização anterior, que é precisamente o vazamento que a RLS
    existe para impedir.
    """
    with organization_scope(None):
        return await call_next(request)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    """O 422 padrão, sem ecoar o que foi enviado.

    O corpo recusado pode ser uma senha, e pode ser `Infinity` — que não cabe
    em JSON e transformava a recusa em 500.
    """
    erros = [{k: v for k, v in erro.items() if k != "input"} for erro in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(erros)})


@app.exception_handler(DataError)
@app.exception_handler(IntegrityError)
async def refused_by_database(request, exc):
    """O que o esquema não pegou e o banco recusou é do pedido, não do servidor.

    O log leva só o tipo: a mensagem do banco traz o valor recusado, que pode
    ser dado pessoal.
    """
    logger.warning(
        "Banco recusou a gravação: %s",
        type(exc.orig).__name__,
        extra={"method": request.method, "path": request.url.path},
    )
    repetido = getattr(exc.orig, "pgcode", None) == "23505" or "UNIQUE" in str(exc.orig)
    if repetido:
        return JSONResponse(
            status_code=409,
            content={"detail": "Outra gravação aconteceu ao mesmo tempo. Atualize e tente de novo."},
        )
    return JSONResponse(
        status_code=422,
        content={
            "detail": "Algum valor não cabe no campo: texto longo demais, número "
            "fora da faixa ou campo obrigatório vazio."
        },
    )


@app.exception_handler(ValueError)
async def nul_character(request, exc):
    """O psycopg2 recusa `\\x00` antes de falar com o banco, com um `ValueError`.

    Qualquer outro `ValueError` é defeito nosso e segue como 500.
    """
    if "NUL (0x00)" not in str(exc):
        raise exc
    return JSONResponse(
        status_code=422, content={"detail": "O texto enviado contém um caractere nulo."}
    )


app.include_router(api_router, prefix=settings.API_V1_STR)


@app.get("/")
def root():
    return {
        "name": settings.PROJECT_NAME,
        "docs": "/docs",
        "version": settings.VERSION,
        "message": "Atlas System Operational",
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
