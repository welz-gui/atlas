"""Organização corrente da requisição, para a RLS (§3.1, §12 — item D1).

A política de RLS compara `organization_id` com `current_setting(
'atlas.organization_id')`. Alguém precisa preencher esse ajuste por transação, e
esse alguém é este módulo: uma `ContextVar` que a camada de API preenche a
partir do token e o worker preenche a partir do registro do trabalho.

**Por que `ContextVar` e não uma variável global.** O FastAPI atende requisições
concorrentes na mesma thread, alternando entre elas nos pontos de espera. Uma
global vazaria a organização de uma requisição para outra — que é exatamente o
vazamento que a RLS existe para impedir. `ContextVar` isola por contexto de
execução.

**Por que um objeto dentro da `ContextVar`, e não o valor.** O FastAPI executa
cada dependência e cada endpoint síncronos numa thread, sobre uma **cópia** do
contexto. Trocar a `ContextVar` dentro de `get_current_user` alteraria só a
cópia dela: o endpoint não veria organização nenhuma, e a transação que ele
abrisse depois de um `commit` seria negada pela política. A cópia, porém,
aponta para o mesmo objeto — por isso o middleware abre o escopo e
`bind_current_organization` preenche o que já está aberto.

**Limpar é obrigatório.** Um contexto que termina sem `reset` deixa a
organização pendurada para o próximo trabalho que reaproveitar aquele contexto.
Use `organization_scope`, que garante o `reset` mesmo em caso de exceção.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Iterator, Optional


@dataclass
class _Scope:
    organization_id: Optional[str]


_current_scope: ContextVar[Optional[_Scope]] = ContextVar(
    "atlas_current_organization", default=None
)


def current_organization_id() -> Optional[str]:
    """Organização em vigor, ou `None` quando não há contexto de tenant."""
    scope = _current_scope.get()
    return scope.organization_id if scope else None


def set_current_organization(organization_id: Optional[str]):
    """Abre um escopo novo com a organização e devolve o token para desfazer."""
    return _current_scope.set(_Scope(organization_id))


def bind_current_organization(organization_id: Optional[str]) -> None:
    """Preenche o escopo **já aberto**, para que todos os que o compartilham vejam.

    É o que a autenticação usa. Sem escopo aberto (chamada fora de uma
    requisição), abre um.
    """
    scope = _current_scope.get()
    if scope is None:
        set_current_organization(organization_id)
    else:
        scope.organization_id = organization_id


def reset_current_organization(token) -> None:
    _current_scope.reset(token)


@contextmanager
def organization_scope(organization_id: Optional[str]) -> Iterator[None]:
    """Vigora a organização no bloco e a desfaz ao sair, inclusive em exceção."""
    token = set_current_organization(organization_id)
    try:
        yield
    finally:
        reset_current_organization(token)
