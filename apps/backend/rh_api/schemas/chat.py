from __future__ import annotations

from pydantic import Field

from .common import BaseSchema


class ChatEnviarRequest(BaseSchema):
    # O limite de 4000 é conferido no serviço (mensagem clara); aqui só barra corpo absurdo antes de chegar lá.
    texto: str = Field(default="", max_length=20000)
    responde_a: int | None = None
    mencoes: list[int] = Field(default_factory=list, max_length=20)  # V096: ids das pessoas marcadas com @


class ChatLidoRequest(BaseSchema):
    ate_id: int | None = None


class ChatEditarRequest(BaseSchema):
    texto: str = Field(default="", max_length=20000)


class ChatCanalRequest(BaseSchema):
    """Configuração de canal (Etapa 2). `quem_ve` / `quem_envia`: lista de perfis, ou null = todos da Unidade."""

    nome: str = Field(default="", max_length=200)
    tipo: str = "conversa"
    quem_ve: list[str] | None = None
    quem_envia: list[str] | None = None
    permite_anexos: bool = True
    # V095: pessoas (id do usuário) e equipes (id da equipe) escolhidas, além dos cargos. Só valem com "Só quem eu escolher".
    ve_pessoas: list[int] = Field(default_factory=list)
    ve_equipes: list[int] = Field(default_factory=list)
    envia_pessoas: list[int] = Field(default_factory=list)
    envia_equipes: list[int] = Field(default_factory=list)


class ChatCanalNovoRequest(ChatCanalRequest):
    unidade: str


class ChatDmAbrirRequest(BaseSchema):
    id_usuario: int
    unidade: str | None = None


class ChatRegraDmRequest(BaseSchema):
    regra: str
    pessoas: list[int] | None = None  # "Pessoas específicas": quem pode conversar direto com qualquer pessoa da Unidade
    perfis: list[str] | None = None  # idem, por cargo (ex.: BKO)


class ChatIconeRequest(BaseSchema):
    icone: str


class ChatRetencaoRequest(BaseSchema):
    retencao_meses: int
    confirmar: bool = False
