from __future__ import annotations

from datetime import date

from pydantic import Field

from .common import BaseSchema


class ExigenciaPausaRequest(BaseSchema):
    nome: str = Field(default="", max_length=60)
    a_partir_de_min: int = Field(default=0, ge=0, le=1440)
    tipo: str = Field(default="", max_length=20)
    quantidade: int = Field(default=0, ge=0, le=20)
    duracao_min: int = Field(default=0, ge=0, le=480)


class ContratoRequest(BaseSchema):
    operacao: str = Field(default="", max_length=60)
    codigo: str = Field(default="", max_length=30)
    nome: str = Field(default="", max_length=120)
    tipo: str = Field(default="", max_length=20)
    jornada_diaria_max_min: int = Field(ge=30, le=1440)
    interjornada_min_min: int = Field(ge=0, le=1440)
    max_dias_consecutivos: int = Field(ge=1, le=31)
    jornada_feriado_max_min: int | None = Field(default=None, ge=30, le=1440)
    jornada_semanal_max_min: int | None = Field(default=None, ge=60, le=10080)  # horas na semana; None = sem limite
    jornada_bloqueio_duro: bool = False
    exigencias_pausa: list[ExigenciaPausaRequest] = Field(default_factory=list, max_length=20)
    ativo: bool = True


class PersonalizacaoTurnoRequest(BaseSchema):
    operacao: str = Field(default="", max_length=60)
    entrada: str = Field(default="", max_length=5)
    saida: str = Field(default="", max_length=5)
    aplicar_lancados: bool = False  # também ajusta os dias já lançados de hoje em diante


class PausaTurnoRequest(BaseSchema):
    offset_min: int = Field(default=0, ge=0, le=1440)
    duracao_min: int = Field(default=1, ge=1, le=480)
    tipo: str = Field(default="", max_length=20)


class TurnoRequest(BaseSchema):
    operacao: str = Field(default="", max_length=60)
    id_contrato: int | None = None  # turno atrelado a um contrato: a saída = entrada + jornada do contrato
    id_supervisor: int | None = None  # supervisor responsável pelo turno (a equipe vem do supervisor)
    codigo: str = Field(default="", max_length=20)  # vazio = gerado automaticamente a partir do nome
    nome: str = Field(default="", max_length=120)
    tipo: str = Field(default="TRABALHO", max_length=12)
    cor: str = Field(default="#1f5fbf", max_length=9)
    entrada: str = Field(default="", max_length=5)
    saida: str = Field(default="", max_length=5)
    pausas: list[PausaTurnoRequest] = Field(default_factory=list, max_length=12)
    weekdays: list[int] | None = None  # 0 = segunda ... 6 = domingo; None = Seg a Sex (turno de trabalho novo)
    especial: bool = False  # Escala Especial: dias fora da escala tradicional; vale em qualquer dia e não conta no limite de escalas
    ativo: bool = True
    confirmar_mudanca_tipo: bool = False  # obrigatório para mudar o tipo de um turno já usado em escalas


class ImpactoDiasTurnoRequest(BaseSchema):
    operacao: str = Field(default="", max_length=60)
    weekdays: list[int] = Field(default_factory=list, max_length=7)


class ImpactoTipoTurnoRequest(BaseSchema):
    operacao: str = Field(default="", max_length=60)
    tipo: str = Field(default="", max_length=12)


class SkillRequest(BaseSchema):
    operacao: str = Field(default="", max_length=60)
    categoria: str = Field(default="", max_length=20)
    nome: str = Field(default="", max_length=120)
    ativo: bool = True


class StatusPresencaRequest(BaseSchema):
    """Status de presença personalizado da operação (V078). `codigo` só vale na criação (depois é imutável)."""

    operacao: str = Field(max_length=60)
    codigo: str = Field(default="", max_length=20)
    sigla: str = Field(default="", max_length=4)
    rotulo: str = Field(default="", max_length=60)
    categoria: str = Field(default="", max_length=20)
    ativo: bool = True


class SkillsOperadorRequest(BaseSchema):
    operacao: str = Field(default="", max_length=60)
    ids_skill: list[int] = Field(default_factory=list, max_length=50)


class ContratoOperadorRequest(BaseSchema):
    operacao: str = Field(default="", max_length=60)
    id_contrato: int
    vigencia_ini: date


class ServicoFeriadoRequest(BaseSchema):
    id_turno: int | None = None
    entrada: str = Field(default="", max_length=5)  # vazio = horário do turno
    saida: str = Field(default="", max_length=5)
    ids_operadores: list[int] = Field(default_factory=list, max_length=500)


class EventoRequest(BaseSchema):
    operacao: str = Field(default="", max_length=60)
    tipo: str = Field(default="", max_length=20)
    data_ini: str = Field(default="", max_length=10)
    data_fim: str = Field(default="", max_length=10)
    descricao: str = Field(default="", max_length=200)
    id_turno: int | None = None
    entrada: str = Field(default="", max_length=5)
    saida: str = Field(default="", max_length=5)
    gera_servico: bool = False  # só feriado: True = quem trabalha vem de `servico`; False = Folga para todos
    servico: ServicoFeriadoRequest | None = None
    ativo: bool = True


class ItemEscalaRequest(BaseSchema):
    id_operador: int
    data: str = Field(max_length=10)
    id_turno: int | None = None  # None remove a marcação do dia
    versao_linha: int | None = None  # versão lida; exigida para editar linha existente
    manual: bool = False  # dia configurado à mão (fora dos dias do turno é sempre manual)
    ajustar_horario: bool = False  # True: `entrada`/`saida` vazias removem o horário combinado do dia
    entrada: str = Field(default="", max_length=5)
    saida: str = Field(default="", max_length=5)


class SalvarItensRequest(BaseSchema):
    operacao: str = Field(max_length=60)
    ano_mes: str = Field(max_length=7)
    itens: list[ItemEscalaRequest] = Field(default_factory=list)
    justificativa: str = Field(default="", max_length=400)


class PublicarRequest(BaseSchema):
    operacao: str = Field(max_length=60)
    ano_mes: str = Field(max_length=7)
    justificativa: str = Field(default="", max_length=400)


class DeclinarRequest(BaseSchema):
    operacao: str = Field(max_length=60)
    ano_mes: str = Field(max_length=7)
    justificativa: str = Field(default="", max_length=400)


class TipoEscalaRequest(BaseSchema):
    operacao_base: str = Field(default="TI", max_length=60)
    nome: str = Field(default="", max_length=120)
    descricao: str = Field(default="", max_length=200)
    ativo: bool = True


class ConfigEscalaRequest(BaseSchema):
    operacao: str = Field(max_length=60)
    nome_escala: str = Field(default="", max_length=120)
    perfis: list[str] = Field(default_factory=list, max_length=5)
    usuarios: list[int] = Field(default_factory=list, max_length=100)
    ativa: bool | None = None
    alterar_jornada: bool = False
    id_contrato: int | None = None
    troca_antecedencia_dias: int | None = Field(default=None, ge=0, le=30)
    max_escalas_operador: int | None = Field(default=None, ge=1, le=7)  # quantas escalas (turnos em dias diferentes) cada operador pode ter
    participantes_todos_perfis: bool | None = None  # V098: escala sem distinção de perfil dos participantes


class CriarEscalaRequest(BaseSchema):
    operacao_base: str = Field(max_length=60)
    nome: str = Field(max_length=120)


class DuplicarEscalaRequest(BaseSchema):
    operacao: str = Field(max_length=60)
    operacao_destino: str = Field(max_length=60)
    nome: str = Field(default="", max_length=120)


class DuplicarEscalaMesRequest(BaseSchema):
    operacao: str = Field(max_length=60)
    ano_mes: str = Field(max_length=7)
    ano_mes_destino: str | None = Field(default=None, max_length=7)  # sem valor = mês seguinte (comportamento anterior)
    manter_pausas: bool = False


class FecharRequest(BaseSchema):
    operacao: str = Field(max_length=60)
    ano_mes: str = Field(max_length=7)


class PresencaRequest(BaseSchema):
    operacao: str = Field(max_length=60)
    id_operador: int
    data: str = Field(max_length=10)
    status: str = Field(max_length=20)
    observacao: str = Field(default="", max_length=300)


class TurnoverRequest(BaseSchema):
    """Registrar Turnover (V081): irreversível. `confirmar_nome` é conferido no servidor contra o nome do operador."""

    operacao: str = Field(max_length=60)
    id_operador: int
    data: str = Field(max_length=10)
    confirmar_nome: str = Field(max_length=180)
    motivo: str = Field(default="", max_length=300)


class HoraExtraRequest(BaseSchema):
    operacao: str = Field(max_length=60)
    id_operador: int
    data: str = Field(max_length=10)
    minutos: int = Field(ge=0, le=720)  # 0 remove o lançamento
    observacao: str = Field(default="", max_length=200)


class AtestadoRequest(BaseSchema):
    operacao: str = Field(max_length=60)
    id_operador: int
    data_ini: str = Field(max_length=10)
    data_fim: str = Field(max_length=10)
    tipo: str = Field(max_length=30)
    # Sem campo de arquivo nem CID: dado de saúde, guardamos só período, tipo e validador.


class TrocaSolicitarRequest(BaseSchema):
    operacao: str = Field(max_length=60)
    id_alvo: int
    data_a: str = Field(max_length=10)  # dia que o solicitante cede
    data_b: str = Field(default="", max_length=10)  # dia do colega que o solicitante assume (vazio = mesmo dia)
    motivo: str = Field(default="", max_length=300)


class TrocaResponderRequest(BaseSchema):
    aceitar: bool


class TrocaDecidirRequest(BaseSchema):
    aprovar: bool
    justificativa: str = Field(default="", max_length=400)


class TrocaDesfazerRequest(BaseSchema):
    justificativa: str = Field(max_length=400)


class PresencaLoteRequest(BaseSchema):
    operacao: str = Field(max_length=60)
    data: str = Field(max_length=10)
    status: str = Field(max_length=20)
    excecoes: list[int] = Field(default_factory=list, max_length=500)  # operadores que NÃO recebem o status


class CapacidadePausasRequest(BaseSchema):
    operacao: str = Field(max_length=60)
    pausas_simultaneas: int = Field(ge=1, le=200)


class PausaItemRequest(BaseSchema):
    ordem: int = Field(default=1, ge=1, le=6)
    tipo: str = Field(max_length=12)
    inicio: str = Field(max_length=5)
    duracao_min: int = Field(ge=1, le=120)


class PausasOperadorRequest(BaseSchema):
    id_operador: int
    pausas: list[PausaItemRequest] = Field(default_factory=list, max_length=6)


class SalvarPausasRequest(BaseSchema):
    operacao: str = Field(max_length=60)
    data: str = Field(max_length=10)
    itens: list[PausasOperadorRequest] = Field(default_factory=list, max_length=500)


class ReplicarPausasRequest(BaseSchema):
    operacao: str = Field(max_length=60)
    data_origem: str = Field(max_length=10)  # dia cujas pausas (já salvas) serão copiadas
    data_ini: str = Field(max_length=10)
    data_fim: str = Field(max_length=10)
    ids: list[int] | None = None
    dias_semana: list[int] | None = None  # 0 = segunda ... 6 = domingo; None = todos
    sobrescrever: bool = True


class AplicarPausasRequest(BaseSchema):
    operacao: str = Field(max_length=60)
    data_ini: str = Field(max_length=10)
    data_fim: str = Field(max_length=10)
    ids: list[int] = Field(min_length=1, max_length=500)
    pausas: list[PausaItemRequest] = Field(min_length=1, max_length=6)
    dias_semana: list[int] | None = None  # 0 = segunda ... 6 = domingo; None = todos
    sobrescrever: bool = True


class DistribuirPausasRequest(BaseSchema):
    operacao: str = Field(max_length=60)
    data: str = Field(max_length=10)
    ids: list[int] | None = None  # None = todos os escalados do escopo
    sobrescrever: bool = False
    data_fim: str = Field(default="", max_length=10)  # preenchido: distribui de `data` até `data_fim` (semana/mês)
    dias_semana: list[int] | None = None  # 0 = segunda ... 6 = domingo; None = todos os dias do período


class ExportarHistoricoRequest(BaseSchema):
    """Exportação do Histórico: mesmos filtros da tela + formato e escopo (tudo do filtro ou só os ids selecionados)."""

    formato: str = Field(default="xlsx", max_length=8)
    escopo: str = Field(default="filtro", max_length=16)
    ids: list[int] = Field(default_factory=list, max_length=1000)
    texto: str = Field(default="", max_length=120)
    operacao: str = Field(default="", max_length=60)
    entidade: str = Field(default="", max_length=40)
    operador: str = Field(default="", max_length=180)
    supervisor: str = Field(default="", max_length=180)
    data_ini: date | None = None
    data_fim: date | None = None
