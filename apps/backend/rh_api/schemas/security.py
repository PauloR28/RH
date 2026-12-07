from __future__ import annotations

from pydantic import Field

from .common import BaseSchema


class UserCreateRequest(BaseSchema):
    nome: str = Field(default="")
    sobrenome: str = Field(default="")
    email: str = Field(default="")
    login: str = Field(default="")
    senha: str = Field(default="")
    perfil: str = Field(default="estagiario")
    cargo: str = Field(default="")
    status: str = Field(default="Ativo")
    provedor_autenticacao: str = Field(default="local")
    operacoes: list[str] = Field(default_factory=list)


class QuickTrainingUserCreateRequest(BaseSchema):
    """Botão "Criar usuário rápido" — nome, e-mail e senha, perfil fixo
    (Central de Treinamentos), sem atribuir treinamento."""

    nome: str = Field(default="")
    email: str = Field(default="")
    senha: str = Field(default="")


class UserUpdateRequest(BaseSchema):
    nome: str = Field(default="")
    sobrenome: str = Field(default="")
    email: str = Field(default="")
    login: str = Field(default="")
    perfil: str = Field(default="")
    cargo: str = Field(default="")
    status: str = Field(default="")
    provedor_autenticacao: str = Field(default="")
    operacoes: list[str] | None = Field(default=None)
    justificativa: str = Field(default="")


class UserPasswordRequest(BaseSchema):
    senha: str = Field(default="")
    justificativa: str = Field(default="")


class UserMfaRequirementRequest(BaseSchema):
    """TI: exigência de MFA da pessoa — padrao (do perfil), exigido ou dispensado (pede o motivo)."""

    exigencia: str = Field(default="padrao", max_length=12)
    justificativa: str = Field(default="", max_length=500)


class UserStatusRequest(BaseSchema):
    acao: str = Field(default="")
    justificativa: str = Field(default="")


class RolePermissionsUpdateRequest(BaseSchema):
    permissoes: list[str] = Field(default_factory=list)
    justificativa: str = Field(default="")


class ConfigurationItemRequest(BaseSchema):
    chave: str = Field(default="")
    nome: str = Field(default="")
    descricao: str = Field(default="")
    categoria: str = Field(default="")
    payload: dict = Field(default_factory=dict)
    ativo: bool = True
    justificativa: str = Field(default="")
    # Só para o catálogo `operacoes` (Unidade, V070). Vazio = não muda (quem não manda continua como antes).
    tipo_unidade: str = Field(default="")
    modulo: str = Field(default="")


class LgpdRequestCreate(BaseSchema):
    tipo_solicitacao: str = Field(default="")
    titular: str = Field(default="")
    email: str = Field(default="")
    descricao: str = Field(default="")


class NotificationAutomationSettingsRequest(BaseSchema):
    """Liga/desliga a automação de e-mail por etapa (roadmap: e-mails
    automáticos por etapa) e a automação de lembretes/alertas periódicos
    (roadmap: lembretes e alertas automáticos). Ambos default desligado — o
    RH precisa optar por ativar cada automação explicitamente."""

    email_automatico_ativo: bool = False
    lembretes_automaticos_ativos: bool = False



class TelaInicialBlocoInput(BaseSchema):
    id: str = Field(min_length=1, max_length=40)
    visivel: bool = True


class TelaInicialConfigRequest(BaseSchema):
    """Ordem e visibilidade dos blocos da tela inicial de um perfil."""

    blocos: list[TelaInicialBlocoInput] = Field(default_factory=list, max_length=40)
    # Início por sessões: atalhos escondidos do Início (só exibição, não tira acesso).
    atalhos_ocultos: list[str] = Field(default_factory=list, max_length=40)



class LgpdRetencaoConfigRequest(BaseSchema):
    """Retenção LGPD automática de candidatos (nasce desligada)."""

    ativo: bool = False
    meses_candidatura: int = Field(default=6, ge=1, le=120)
    meses_banco_talentos: int = Field(default=6, ge=1, le=120)
    dias_aviso: int = Field(default=7, ge=0, le=60)
    excluir_cvs_nao_vinculados: bool = True


class LgpdRetencaoExecutarRequest(BaseSchema):
    confirmacao: str = Field(default="", max_length=20)


class PerfilNovoRequest(BaseSchema):
    """Etapa 9: perfil criado pela janela Perfis (tela Acessos)."""

    nome: str = Field(min_length=2, max_length=80)
    descricao: str = Field(default="", max_length=500)
    funciona_como: str = Field(min_length=2, max_length=40)
    copiar_de: str = Field(default="", max_length=40)


class PerfilEdicaoRequest(BaseSchema):
    nome: str = Field(min_length=2, max_length=80)
    descricao: str = Field(default="", max_length=500)
