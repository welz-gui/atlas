"""Autenticação, cadastro inicial e gestão de usuários (§8.1)."""

from datetime import datetime, timedelta
from typing import List

import qrcode
from fastapi import APIRouter, Depends, HTTPException, status
from qrcode.image.svg import SvgPathImage
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission, tenant_query
from app.core.config import settings
from app.core import mfa
from app.core.database import get_db
from app.core.security import (
    MFA_REQUIRED_PERMISSIONS,
    create_access_token,
    hash_password,
    role_has_permission,
    verify_password,
    waste_password_check,
)
from app.models.domain import (
    MFARecoveryCode,
    Organization,
    Project,
    ProjectClient,
    User,
    UserRole,
)
from app.schemas.domain import (
    ClientProjects,
    MFAActivateRequest,
    MFAActivateResponse,
    MFADisableRequest,
    MFAEnrollResponse,
    MFAStatusResponse,
    LoginRequest,
    OrganizationResponse,
    PasswordChange,
    PasswordReset,
    SignupRequest,
    Token,
    UserCreate,
    UserResponse,
)

router = APIRouter()

#: Senhas ou códigos errados seguidos antes de a conta esperar, e quanto espera.
MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 5


def _is_locked(user: User) -> bool:
    return user.locked_until is not None and user.locked_until > datetime.utcnow()


def _register_failure(db: Session, user: User) -> None:
    """Conta o erro. Do quinto em diante, cada um custa nova espera.

    Só o acerto zera a conta: vencida a espera, quem continua errando volta a
    esperar já no primeiro erro, em vez de ganhar mais cinco tentativas.
    """
    user.failed_logins += 1
    if user.failed_logins >= MAX_FAILED_LOGINS:
        user.locked_until = datetime.utcnow() + timedelta(minutes=LOCK_MINUTES)
    db.commit()


def _clear_failures(user: User) -> None:
    user.failed_logins = 0
    user.locked_until = None


def _hold_for_proof(db: Session, user: User) -> None:
    """Trava a linha de quem, já dentro, vai provar que é quem diz ser.

    Uma sessão roubada não pode servir para testar senha ou código à vontade.
    """
    db.refresh(user, with_for_update=True)
    if _is_locked(user):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Muitas tentativas erradas. Tente de novo em {LOCK_MINUTES} minutos.",
        )


def _issue_token(user: User) -> Token:
    return Token(
        access_token=create_access_token(
            user.id,
            user.organization_id,
            user.role,
            session_version=user.session_version,
        ),
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
    )


@router.post("/auth/signup", response_model=Token, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: Session = Depends(get_db)):
    """Cria uma organização e seu primeiro usuário, com papel `owner`."""
    email = payload.email.lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe um usuário com este e-mail.",
        )

    organization = Organization(
        name=payload.organization_name, document_number=payload.organization_document
    )
    db.add(organization)
    db.flush()

    user = User(
        organization_id=organization.id,
        name=payload.name,
        email=email,
        role=UserRole.OWNER,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    return _issue_token(user)


@router.post("/auth/login", response_model=Token)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    # A linha fica travada até a resposta: tentativas simultâneas passariam todas
    # pelo limite antes de a primeira ser contada.
    user = (
        db.query(User).filter(User.email == payload.email.lower()).with_for_update().first()
    )

    # Mesma resposta para e-mail inexistente, senha errada e conta bloqueada:
    # distingui-los entrega ao atacante a lista de e-mails cadastrados.
    if user and not _is_locked(user):
        accepted = verify_password(payload.password, user.password_hash)
        if not accepted:
            _register_failure(db, user)
    else:
        waste_password_check()
        accepted = False
    if not accepted:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=(
                f"E-mail ou senha inválidos. Depois de {MAX_FAILED_LOGINS} erros seguidos, "
                f"a conta só aceita nova tentativa após {LOCK_MINUTES} minutos."
            ),
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Usuário desativado."
        )

    # Segundo fator, para quem o tem ativo (§8.1, D2). Quem não cadastrou entra
    # normalmente — e esbarra na exigência ao tentar publicar regra ou gerir a
    # organização, que é onde ela recai.
    if user.mfa_active:
        if not payload.mfa_code:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Código do segundo fator é obrigatório para esta conta.",
                headers={"X-Atlas-MFA-Required": "true"},
            )
        if not consume_second_factor(db, user, payload.mfa_code):
            _register_failure(db, user)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Código do segundo fator inválido ou já utilizado.",
                headers={"X-Atlas-MFA-Required": "true"},
            )

    _clear_failures(user)
    user.last_login_at = datetime.utcnow()
    db.commit()
    db.refresh(user)
    return _issue_token(user)


@router.post("/auth/password", response_model=Token)
def change_password(
    payload: PasswordChange,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Troca a própria senha e encerra as outras sessões.

    Devolve um token novo, porque o que fez este pedido também deixa de valer.
    """
    _hold_for_proof(db, user)
    if not verify_password(payload.current_password, user.password_hash):
        _register_failure(db, user)
        # 400, e não 401: a sessão é válida, e 401 faria a tela encerrá-la.
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Senha atual incorreta."
        )

    user.password_hash = hash_password(payload.new_password)
    user.session_version += 1
    _clear_failures(user)
    db.commit()
    db.refresh(user)
    return _issue_token(user)


@router.get("/auth/me", response_model=UserResponse)
def read_current_user(user: User = Depends(get_current_user)):
    return user


@router.get("/auth/organization", response_model=OrganizationResponse)
def read_current_organization(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return db.query(Organization).filter(Organization.id == user.organization_id).one()


@router.get("/users", response_model=List[UserResponse])
def list_users(
    user: User = Depends(require_permission("org:manage")),
    db: Session = Depends(get_db),
):
    return tenant_query(db, User, user).all()


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    user: User = Depends(require_permission("org:manage")),
    db: Session = Depends(get_db),
):
    if payload.role not in UserRole.ASSIGNABLE:
        raise HTTPException(
            status_code=422,
            detail=f"Papel inválido. Válidos: {', '.join(sorted(UserRole.ASSIGNABLE))}",
        )

    email = payload.email.lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe um usuário com este e-mail.",
        )

    new_user = User(
        organization_id=user.organization_id,
        name=payload.name,
        email=email,
        role=payload.role,
        password_hash=hash_password(payload.password),
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user


def _get_user_or_404(db: Session, user_id: str, user: User) -> User:
    target = tenant_query(db, User, user).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Usuário não encontrado.")
    return target


@router.patch("/users/{user_id}/deactivate", response_model=UserResponse)
def deactivate_user(
    user_id: str,
    user: User = Depends(require_permission("org:manage")),
    db: Session = Depends(get_db),
):
    target = _get_user_or_404(db, user_id, user)
    if target.id == user.id:
        raise HTTPException(
            status_code=400, detail="Não é possível desativar o próprio usuário."
        )
    if target.role == UserRole.OWNER:
        # Trava os responsáveis ativos: dois que se desativassem ao mesmo tempo
        # veriam um ao outro, e a organização ficaria sem nenhum.
        owners = (
            tenant_query(db, User, user)
            .filter(User.role == UserRole.OWNER, User.is_active.is_(True))
            .order_by(User.id)
            .with_for_update()
            .all()
        )
        if all(owner.id == target.id for owner in owners):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "É o único responsável ativo da organização. "
                    "Cadastre outro antes de desativar."
                ),
            )

    target.is_active = False
    # Sem isto, a sessão antiga voltaria a valer quando a pessoa fosse reativada.
    target.session_version += 1
    db.commit()
    db.refresh(target)
    return target


@router.patch("/users/{user_id}/reactivate", response_model=UserResponse)
def reactivate_user(
    user_id: str,
    user: User = Depends(require_permission("org:manage")),
    db: Session = Depends(get_db),
):
    """Devolve o acesso com a senha, o segundo fator e as obras que a pessoa já tinha."""
    target = _get_user_or_404(db, user_id, user)
    target.is_active = True
    db.commit()
    db.refresh(target)
    return target


@router.put("/users/{user_id}/password", response_model=UserResponse)
def set_user_password(
    user_id: str,
    payload: PasswordReset,
    user: User = Depends(require_permission("org:manage")),
    db: Session = Depends(get_db),
):
    """Define a senha de quem esqueceu a sua e encerra as sessões abertas.

    O segundo fator da pessoa continua valendo: quem define a senha não entra
    no lugar dela só com isso.
    """
    target = _get_user_or_404(db, user_id, user)
    # Trava a linha: uma troca simultânea somaria a mesma versão de sessão.
    db.refresh(target, with_for_update=True)
    if target.id == user.id:
        # Uma sessão roubada trocaria a senha sem provar que conhece a atual.
        raise HTTPException(
            status_code=400, detail="Troque a própria senha em Segurança da conta."
        )
    if target.role == UserRole.OWNER and user.role != UserRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Só um responsável define a senha de outro responsável.",
        )
    if target.role == UserRole.CURATOR:
        # O curador publica regra para todas as organizações, não só para esta.
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="A senha do curador só é redefinida por quem opera a plataforma.",
        )

    target.password_hash = hash_password(payload.new_password)
    target.session_version += 1
    _clear_failures(target)
    db.commit()
    db.refresh(target)
    return target


def _get_client_or_404(db: Session, user_id: str, user: User) -> User:
    target = _get_user_or_404(db, user_id, user)
    if target.role != UserRole.CLIENT:
        raise HTTPException(
            status_code=422,
            detail="Só o papel 'client' é vinculado a empreendimento.",
        )
    return target


@router.get("/users/{user_id}/projects", response_model=ClientProjects)
def read_client_projects(
    user_id: str,
    user: User = Depends(require_permission("org:manage")),
    db: Session = Depends(get_db),
):
    target = _get_client_or_404(db, user_id, user)
    links = tenant_query(db, ProjectClient, user).filter(ProjectClient.user_id == target.id)
    return ClientProjects(project_ids=sorted(link.project_id for link in links))


@router.put("/users/{user_id}/projects", response_model=ClientProjects)
def set_client_projects(
    user_id: str,
    payload: ClientProjects,
    user: User = Depends(require_permission("org:manage")),
    db: Session = Depends(get_db),
):
    """Define a lista completa: o que não vier deixa de aparecer para o cliente."""
    target = _get_client_or_404(db, user_id, user)
    wanted = set(payload.project_ids)
    found = tenant_query(db, Project, user).filter(Project.id.in_(wanted)).count()
    if found != len(wanted):
        raise HTTPException(status_code=404, detail="Empreendimento não encontrado.")

    tenant_query(db, ProjectClient, user).filter(ProjectClient.user_id == target.id).delete()
    db.add_all(
        ProjectClient(
            user_id=target.id, project_id=project_id, organization_id=user.organization_id
        )
        for project_id in wanted
    )
    db.commit()
    return ClientProjects(project_ids=sorted(wanted))


# =============================================================================
# Segundo fator (§8.1, §12 — D2)
# =============================================================================


def consume_second_factor(db: Session, user: User, code: str) -> bool:
    """Confere um código TOTP ou de recuperação, consumindo o segundo.

    A ordem importa: tenta o TOTP primeiro, porque é o caminho comum e não
    gasta nada. Só depois procura entre os códigos de recuperação, e o que
    casar é marcado como usado na mesma transação — código de recuperação
    reutilizável é uma senha permanente com nome bonito.

    Quem chama travou a linha do usuário e faz o `commit`: soltá-la aqui
    deixaria dois pedidos simultâneos usarem o mesmo código.
    """
    secret = mfa.decrypt_secret(user.mfa_secret) if user.mfa_secret else None
    step = mfa.matching_step(secret, code, after=user.mfa_last_step) if secret else None
    if step is not None:
        user.mfa_last_step = step
        # Migra o segredo para a chave atual quando ele ainda estava na
        # anterior. É assim que a janela de rotação se fecha sozinha: cada
        # pessoa que entra leva o próprio segredo adiante, e `SECRET_KEY_PREVIOUS`
        # pode ser removida quando não restar quem dependa dela.
        recifrado = mfa.rotate_secret(user.mfa_secret)
        if recifrado and recifrado != user.mfa_secret:
            user.mfa_secret = recifrado
        return True

    for recovery in user.recovery_codes:
        if recovery.used_at is None and mfa.verify_recovery_code(
            code, recovery.code_hash
        ):
            recovery.used_at = datetime.utcnow()
            return True
    return False


@router.post("/auth/mfa/enroll", response_model=MFAEnrollResponse)
def enroll_mfa(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Gera um segredo TOTP. **Ainda não** ativa o segundo fator.

    Recadastrar sobrescreve o segredo anterior e só passa a valer após a
    confirmação — de modo que um cadastro interrompido não derrube o fator que
    já funcionava.
    """
    if user.mfa_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Segundo fator já está ativo. Remova-o em "
                "POST /auth/mfa/disable antes de cadastrar outro."
            ),
        )

    secret = mfa.generate_secret()
    user.mfa_secret = mfa.encrypt_secret(secret)
    user.mfa_activated_at = None
    db.commit()

    uri = mfa.provisioning_uri(secret, user.email)
    return MFAEnrollResponse(
        secret=secret,
        provisioning_uri=uri,
        qr_svg=qrcode.make(uri, image_factory=SvgPathImage).to_string(encoding="unicode"),
    )


@router.post("/auth/mfa/activate", response_model=MFAActivateResponse)
def activate_mfa(
    payload: MFAActivateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Confirma o cadastro com um código e entrega os códigos de recuperação.

    Os códigos aparecem **uma única vez**: o banco guarda apenas o hash.
    """
    if user.mfa_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Segundo fator já ativo."
        )
    if not user.mfa_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nenhum cadastro em andamento. Comece por POST /auth/mfa/enroll.",
        )

    secret = mfa.decrypt_secret(user.mfa_secret)
    if secret is None or not mfa.verify_code(secret, payload.code):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Código inválido."
        )

    user.mfa_activated_at = datetime.utcnow()

    # Cadastro novo zera os códigos anteriores: deixá-los válidos manteria de pé
    # a recuperação de um fator que já não existe.
    db.execute(delete(MFARecoveryCode).where(MFARecoveryCode.user_id == user.id))

    codigos = mfa.generate_recovery_codes()
    db.add_all(
        [
            MFARecoveryCode(user_id=user.id, code_hash=mfa.hash_recovery_code(codigo))
            for codigo in codigos
        ]
    )
    db.commit()

    return MFAActivateResponse(
        activated_at=user.mfa_activated_at, recovery_codes=codigos
    )


@router.get("/auth/mfa/status", response_model=MFAStatusResponse)
def mfa_status(user: User = Depends(get_current_user)):
    restantes = (
        sum(1 for c in user.recovery_codes if c.used_at is None)
        if user.mfa_active
        else None
    )
    return MFAStatusResponse(
        active=user.mfa_active,
        activated_at=user.mfa_activated_at,
        required_for_role=any(
            role_has_permission(user.role, p) for p in MFA_REQUIRED_PERMISSIONS
        ),
        recovery_codes_remaining=restantes,
    )


@router.post("/auth/mfa/disable", status_code=status.HTTP_204_NO_CONTENT)
def disable_mfa(
    payload: MFADisableRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove o segundo fator, exigindo prova de posse.

    Sem essa prova, uma sessão roubada bastaria para desligar o fator — o que
    tornaria o fator decorativo.
    """
    if not user.mfa_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Segundo fator não está ativo.",
        )
    _hold_for_proof(db, user)
    if not consume_second_factor(db, user, payload.code):
        _register_failure(db, user)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Código inválido ou já utilizado. Espere o próximo e tente de novo.",
        )

    _clear_failures(user)
    user.mfa_last_step = None
    user.mfa_secret = None
    user.mfa_activated_at = None
    db.execute(delete(MFARecoveryCode).where(MFARecoveryCode.user_id == user.id))
    db.commit()
