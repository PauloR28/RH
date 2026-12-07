from __future__ import annotations

import re

from pydantic import Field, field_validator, model_validator

from .common import BaseSchema

_AVATAR_ILUSTRADO_PATTERN = re.compile(r"^avatar-(0[1-9]|[12]\d|3\d|40)$")


class LoginRequest(BaseSchema):
    usuario: str = Field(default="")
    senha: str = Field(default="")
    # Código do aplicativo (6 números) ou de recuperação (XXXXX-XXXXX).
    mfa_code: str = Field(default="", max_length=20)


class AppEmailLoginRequest(BaseSchema):
    """Correções.txt (rodada 16/set/2026): login do app-treinamento-
    colaborador — só e-mail, sem senha (ver routers/auth.py, login_app_email
    / repositories/security.py, authenticate_app_email)."""

    email: str = Field(default="", max_length=200)


class E2ETestLoginRequest(BaseSchema):
    """Achado QA-001/S-23: bypass de autenticação restrito à suíte E2E, nunca
    disponível em produção — ver routers/auth.py (`e2e_test_login`)."""

    secret: str = Field(default="", max_length=200)
    usuario: str = Field(default="e2e.teste", max_length=120)
    perfil: str = Field(default="administrador", max_length=40)


class MfaCodeRequest(BaseSchema):
    code: str = Field(min_length=6, max_length=20)


class MfaSetupRequest(BaseSchema):
    code: str = Field(default="", max_length=20)


class MfaSetupResponse(BaseSchema):
    secret: str
    provisioning_uri: str
    qr_svg: str = ""
    message: str = "Escaneie o QR code e confirme um código antes de ativar o MFA."


class MfaStatusResponse(BaseSchema):
    ativo: bool
    exigido: bool
    obrigatorio: bool
    estado: str
    chave_configurada: bool
    codigos_disponiveis: int = 0
    codigos_total: int = 8


class LoginResponse(BaseSchema):
    access_token: str
    token_type: str = "bearer"
    usuario: str
    nome: str = ""
    sobrenome: str = ""
    cargo: str = ""
    email: str = ""
    perfil: str = "administrador"
    papel: str = ""  # Etapa 9: perfil do código com que o perfil funciona
    perfil_nome: str = "Administrador"
    nivel: str = "Completo"
    permissoes: list[str] = []
    avatar_ilustrado: str = ""
    provedor_autenticacao: str = ""
    deve_trocar_senha: bool = False
    mfa_pendente: bool = False


class MfaRecoveryCodesResponse(BaseSchema):
    codigos_recuperacao: list[str]


class MfaEnableResponse(BaseSchema):
    success: bool = True
    message: str = "MFA ativado."
    codigos_recuperacao: list[str]
    # Só quando veio de um token restrito: a sessão completa, para entrar depois de guardar os códigos.
    sessao: LoginResponse | None = None


class SessionResponse(BaseSchema):
    authenticated: bool = True
    usuario: str
    nome: str = ""
    sobrenome: str = ""
    cargo: str = ""
    email: str = ""
    perfil: str = "administrador"
    papel: str = ""  # Etapa 9: perfil do código com que o perfil funciona
    perfil_nome: str = "Administrador"
    nivel: str = "Completo"
    permissoes: list[str] = []
    avatar_ilustrado: str = ""
    provedor_autenticacao: str = ""
    access_token: str = ""
    deve_trocar_senha: bool = False
    mfa_pendente: bool = False


class UpdateAvatarRequest(BaseSchema):
    avatar_ilustrado: str = Field(default="")

    @field_validator("avatar_ilustrado")
    @classmethod
    def validate_avatar(cls, value: str) -> str:
        safe_value = str(value or "").strip()
        if safe_value and not _AVATAR_ILUSTRADO_PATTERN.fullmatch(safe_value):
            raise ValueError("Avatar inválido.")
        return safe_value


class UpdateNameRequest(BaseSchema):
    nome: str = Field(default="")

    @field_validator("nome")
    @classmethod
    def validate_nome(cls, value: str) -> str:
        safe_value = str(value or "").strip()
        if not (2 <= len(safe_value) <= 120):
            raise ValueError("Informe um nome entre 2 e 120 caracteres.")
        return safe_value


class UpdateOwnPasswordRequest(BaseSchema):
    senha_atual: str = Field(default="")
    nova_senha: str = Field(default="")

    @field_validator("nova_senha")
    @classmethod
    def validate_nova_senha(cls, value: str) -> str:
        safe_value = str(value or "")
        if len(safe_value) < 8:
            raise ValueError("A nova senha deve ter pelo menos 8 caracteres.")
        return safe_value


class UpdateSurnameRequest(BaseSchema):
    sobrenome: str = Field(default="", max_length=180)


class UpdateCargoRequest(BaseSchema):
    cargo: str = Field(default="", max_length=180)


class RequestEmailChangeRequest(BaseSchema):
    email_novo: str = Field(default="")

    @field_validator("email_novo")
    @classmethod
    def validate_email_novo(cls, value: str) -> str:
        safe_value = str(value or "").strip()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", safe_value):
            raise ValueError("Informe um e-mail válido.")
        return safe_value


class DecideEmailChangeRequest(BaseSchema):
    motivo: str = Field(default="", max_length=500)


class ActivateLocalLoginRequest(BaseSchema):
    nova_senha: str = Field(default="")
    confirmar_senha: str = Field(default="")

    @field_validator("nova_senha")
    @classmethod
    def validate_nova_senha(cls, value: str) -> str:
        safe_value = str(value or "")
        if len(safe_value) < 8:
            raise ValueError("A nova senha deve ter pelo menos 8 caracteres.")
        return safe_value

    @model_validator(mode="after")
    def validate_confirmacao(self):
        if self.nova_senha != self.confirmar_senha:
            raise ValueError("A confirmação não corresponde à nova senha.")
        return self


class UpdateAuthProviderRequest(BaseSchema):
    provedor: str = Field(default="")

    @field_validator("provedor")
    @classmethod
    def validate_provedor(cls, value: str) -> str:
        safe_value = str(value or "").strip().lower()
        if safe_value not in {"local", "microsoft", "ambos"}:
            raise ValueError("Tipo de acesso inválido.")
        return safe_value


class RecuperarSenhaIniciarRequest(BaseSchema):
    """1º passo do "Esqueci a senha" (26/nov/2026): e-mail ou login."""

    identificador: str = Field(default="", max_length=255)


class RecuperarSenhaIniciarResponse(BaseSchema):
    tipo: str  # supervisor | ti | codigo
    email_mascarado: str = ""
    validade: str = ""
    validade_minutos: int = 0


class RecuperarSenhaConcluirRequest(BaseSchema):
    identificador: str = Field(default="", max_length=255)
    codigo: str = Field(default="", max_length=12)
    nova_senha: str = Field(default="", max_length=200)
