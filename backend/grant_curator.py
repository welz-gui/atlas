"""Concede ou retira o papel de curador do catálogo (§7.5).

O catálogo regulatório é um só para todas as organizações, e o cadastro é
aberto. Por isso o papel não se atribui pela API: quem opera a plataforma o
concede aqui, a alguém que já tem usuário.

Uso:
    python grant_curator.py pessoa@exemplo.com
    python grant_curator.py pessoa@exemplo.com --revoke

O papel **substitui** o que a pessoa tinha na organização; ao retirar, ela volta
como `validator`. Para publicar, ainda precisa de segundo fator ativo.
"""

import argparse

from app.core.database import SessionLocal
from app.models.domain import User, UserRole


def set_curator(db, email: str, revoke: bool = False) -> User:
    user = db.query(User).filter(User.email == email.lower()).first()
    if user is None:
        raise SystemExit(f"Nenhum usuário com o e-mail {email}.")
    if revoke and user.role != UserRole.CURATOR:
        raise SystemExit(f"{user.email} não é curador (papel atual: {user.role}).")

    user.role = UserRole.VALIDATOR if revoke else UserRole.CURATOR
    db.commit()
    return user


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("email")
    parser.add_argument("--revoke", action="store_true", help="retira o papel")
    args = parser.parse_args()

    with SessionLocal() as session:
        usuario = set_curator(session, args.email, revoke=args.revoke)
        print(f"{usuario.email}: {usuario.role}")
        if not args.revoke and not usuario.mfa_active:
            print("Segundo fator ainda não ativo: sem ele a publicação é recusada.")
