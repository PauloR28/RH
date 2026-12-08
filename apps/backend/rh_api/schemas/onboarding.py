from __future__ import annotations

from datetime import date, datetime

from pydantic import Field, field_validator, model_validator

from ..services.cv import is_valid_email
from .common import BaseSchema

DEFAULT_TEXTO_ENCERRAMENTO = (
    "Chegamos ao final deste treinamento. Agradecemos sua participação e atenção — o conteúdo "
    "apresentado é parte importante do seu desenvolvimento e do trabalho realizado no dia a dia. "
    "Em caso de dúvidas sobre o que foi tratado, procure seu supervisor ou o RH."
)

TIPOS_SAIBA_MAIS = ("dica", "link")

# Convite de calendário (Correções.txt): duração da ocorrência, em minutos —
# usada para calcular o horário de término do convite .ics do ministrante.
DURACOES_OCORRENCIA_MINUTOS = (10, 20, 30, 60, 90, 120)
DURACAO_OCORRENCIA_PADRAO_MINUTOS = 60


class SaibaMaisItemInput(BaseSchema):
    """Item da lista "Saiba +" (nível módulo ou treinamento): uma dica de texto OU um link externo."""

    tipo: str = "dica"
    texto: str = ""
    url: str = ""

    @field_validator("tipo")
    @classmethod
    def validate_tipo(cls, value: str) -> str:
        safe_value = str(value or "dica").strip().lower()
        if safe_value not in TIPOS_SAIBA_MAIS:
            raise ValueError(f"Tipo de item \"Saiba +\" inválido: {safe_value}.")
        return safe_value


class TabelaModuloInput(BaseSchema):
    colunas: list[str] = []
    linhas: list[list[str]] = []


class LinkExternoInput(BaseSchema):
    titulo: str = ""
    url: str = ""


class SaibaMaisTreinamentoInput(BaseSchema):
    texto_breve: str = ""
    links: list[LinkExternoInput] = []


class SecaoModuloInput(BaseSchema):
    """Bloco de conteúdo dentro do módulo: um subtítulo com seu texto e, opcionalmente,
    uma ou mais imagens — ao contrário do vídeo (um por módulo), o módulo pode ter
    nenhuma, uma ou várias imagens, distribuídas em vários subtítulos ao longo do
    conteúdo (Correções.txt, rodada de 08/set/2026).

    dica/link (Correções.txt, rodada de 17/set/2026): cada seção passa a ter seu
    próprio campo de dica e de link, além dos já existentes Dica/Saiba+ do módulo
    inteiro — aditivo, os campos de nível de módulo continuam existindo."""

    subtitulo: str = ""
    texto: str = ""
    imagens: list[str] = []
    dica: str = ""
    link: str = ""

    @field_validator("imagens")
    @classmethod
    def validate_imagens(cls, value: list[str]) -> list[str]:
        safe_urls = [str(item or "").strip() for item in (value or [])]
        safe_urls = [item for item in safe_urls if item]
        if len(safe_urls) > 4:
            raise ValueError("Limite de 4 imagens por seção do módulo.")
        return safe_urls


class QuestaoProvaInput(BaseSchema):
    enunciado: str = ""
    pontos: float = Field(default=1, ge=0, le=10)
    alternativas: list[str] = []
    correta: int = 0

    @model_validator(mode="after")
    def validate_questao(self):
        self.enunciado = self.enunciado.strip()
        self.alternativas = [str(texto or "").strip() for texto in self.alternativas]
        if not self.enunciado or len(self.enunciado) > 2000:
            raise ValueError("Escreva o enunciado de todas as questões (até 2000 caracteres).")
        if not 2 <= len(self.alternativas) <= 10 or not all(self.alternativas) or any(len(t) > 500 for t in self.alternativas):
            raise ValueError("Cada questão precisa de 2 a 10 alternativas preenchidas (até 500 caracteres).")
        if not 0 <= self.correta < len(self.alternativas):
            raise ValueError("Marque a alternativa correta de cada questão.")
        return self


class ProvaModuloInput(BaseSchema):
    """Prova do módulo (V092). `tem=False` desativa a prova; os demais campos são ignorados."""

    tem: bool = False
    nota_minima: float | None = Field(default=None, ge=0, le=10)
    tempo_minutos: int | None = Field(default=None, ge=1, le=600)
    questoes: list[QuestaoProvaInput] = []

    @model_validator(mode="before")
    @classmethod
    def ignorar_sem_prova(cls, value):
        return {"tem": False} if isinstance(value, dict) and not value.get("tem") else value

    @model_validator(mode="after")
    def validate_prova(self):
        if not self.tem:
            return self
        if self.nota_minima is None or self.tempo_minutos is None:
            raise ValueError("Informe a nota mínima e o tempo limite da prova.")
        if not 1 <= len(self.questoes) <= 100:
            raise ValueError("A prova precisa ter de 1 a 100 questões.")
        if sum(q.pontos for q in self.questoes) <= 0:
            raise ValueError("A soma dos pontos da prova precisa ser maior que zero.")
        return self


class ChamadaParticipanteInput(BaseSchema):
    id_onboarding: int
    presente: bool = False
    liberar_prova: bool = False


class ChamadaModuloRequest(BaseSchema):
    id_onboarding_ref: int
    data_modulo: date
    participantes: list[ChamadaParticipanteInput] = Field(min_length=1, max_length=1000)


class RespostasProvaRequest(BaseSchema):
    # Posição = questão; valor = alternativa marcada (None = em branco). A correção é sempre do servidor.
    respostas: list[int | None] = Field(default=[], max_length=100)
    saida: bool = False


class ProvaReferenciaInput(BaseSchema):
    id_item: int
    id_onboarding: int


class SegundaProvaRequest(BaseSchema):
    itens: list[ProvaReferenciaInput] = Field(min_length=1, max_length=500)
    disponivel_em: datetime | None = None


class OnboardingTrilhaItemInput(BaseSchema):
    id_item: int | None = None
    titulo: str = ""
    descricao: str = ""
    ordem: int = 0
    obrigatorio: bool = True
    tipo_conteudo: str = ""
    conteudo_url: str = ""
    # Prompt.txt (rodada 06/set/2026): campos ricos do módulo — ver
    # docs/central-treinamentos/01-plano-tecnico.md §1.2.
    subtitulo: str = ""
    texto_principal: str = ""
    tabela: TabelaModuloInput | None = None
    dica_texto: str = ""
    saiba_mais: list[SaibaMaisItemInput] = []
    # Correções.txt (rodada de 08/set/2026): imagens do módulo — zero, uma ou
    # várias, distribuídas em vários subtítulos ao longo do conteúdo (não um
    # único anexo no final, como o vídeo).
    secoes: list[SecaoModuloInput] = []
    # V091: módulo "Apenas documento complementar". None = quem grava não informou (a edição mantém o valor salvo).
    apenas_documento: bool | None = None
    # V092: None = quem grava não informou (a edição mantém a prova salva).
    prova: ProvaModuloInput | None = None

    @field_validator("titulo")
    @classmethod
    def validate_titulo(cls, value: str) -> str:
        safe_value = str(value or "").strip()
        if not safe_value:
            raise ValueError("Informe o título do item da trilha.")
        if len(safe_value) > 255:
            raise ValueError("O título do item deve ter no máximo 255 caracteres.")
        return safe_value


class ModuloImportSchema(OnboardingTrilhaItemInput):
    """Schema do JSON de módulo importável (botão "Baixar modelo JSON" / upload).

    Mesmos campos de `OnboardingTrilhaItemInput` — documentado separadamente em
    docs/central-treinamentos/schema-modulo.json para o usuário final."""


class OcorrenciaTreinamentoInput(BaseSchema):
    """Uma data/horário programado do treinamento (recorrência simples: N ocorrências
    explícitas, sem motor de RRULE — ver plano técnico §1.4)."""

    data_prevista: datetime | None = None
    sem_horario_definido: bool = False
    local: str = ""
    ministrante: str = ""
    # Convite de calendário (Correções.txt): opcional — se informado, o
    # ministrante recebe um convite .ics por e-mail para esta ocorrência.
    # Sem e-mail, o treinamento é criado normalmente e nenhum convite é
    # enviado (aditivo e degradável).
    ministrante_email: str = ""
    # Duração da ocorrência (select fechado: 10/20/30min, 1h, 1h30, 2h) —
    # define o horário de término do convite .ics enviado ao ministrante.
    duracao_minutos: int = DURACAO_OCORRENCIA_PADRAO_MINUTOS
    # Correções.txt (rodada 22/set/2026): checkbox explícito "Adicionar
    # lembrete no calendário do ministrante" — o convite .ics só é enviado se
    # marcado, mesmo com e-mail preenchido (a notificação in-app, essa sim,
    # é sempre enviada quando há e-mail).
    enviar_lembrete_calendario: bool = False

    @field_validator("ministrante_email")
    @classmethod
    def validate_ministrante_email(cls, value: str) -> str:
        safe_value = str(value or "").strip()
        if safe_value and not is_valid_email(safe_value):
            raise ValueError("E-mail do responsável por aplicar inválido.")
        return safe_value

    @field_validator("duracao_minutos")
    @classmethod
    def validate_duracao_minutos(cls, value: int) -> int:
        safe_value = int(value or DURACAO_OCORRENCIA_PADRAO_MINUTOS)
        if safe_value not in DURACOES_OCORRENCIA_MINUTOS:
            raise ValueError("Duração da ocorrência inválida.")
        return safe_value


class OnboardingTrilhaCreateRequest(BaseSchema):
    nome: str = ""
    descricao: str = ""
    ativo: bool = True
    categoria: str = "Onboarding"
    id_operacao: int | None = None
    modalidade: str = ""
    local_padrao: str = ""
    # Correções.txt (rodada 22/set/2026): ministrante padrão (opcional) — ver
    # "Dados do Treinamento" no assistente de criação/edição.
    ministrante_padrao: str = ""
    ministrante_padrao_email: str = ""
    conteudo_json: str | None = None
    itens: list[OnboardingTrilhaItemInput] = []
    texto_encerramento: str = ""
    saiba_mais_treinamento: SaibaMaisTreinamentoInput | None = None
    tipo_obrigatorio: bool = False

    @field_validator("ministrante_padrao_email")
    @classmethod
    def validate_ministrante_padrao_email(cls, value: str) -> str:
        safe_value = str(value or "").strip()
        if safe_value and not is_valid_email(safe_value):
            raise ValueError("E-mail do ministrante padrão inválido.")
        return safe_value

    @field_validator("nome")
    @classmethod
    def validate_nome(cls, value: str) -> str:
        safe_value = str(value or "").strip()
        if not safe_value:
            raise ValueError("Informe o nome da trilha de onboarding.")
        if len(safe_value) > 255:
            raise ValueError("O nome da trilha deve ter no máximo 255 caracteres.")
        return safe_value

    @field_validator("conteudo_json")
    @classmethod
    def validate_conteudo_json(cls, value: str | None) -> str | None:
        if value is None:
            return value
        safe_value = str(value or "").strip()
        if len(safe_value) > 200000:
            raise ValueError("O conteúdo do treinamento é muito longo.")
        return safe_value

    @field_validator("texto_encerramento")
    @classmethod
    def validate_texto_encerramento(cls, value: str) -> str:
        safe_value = str(value or "").strip()
        return safe_value or DEFAULT_TEXTO_ENCERRAMENTO


class OnboardingTrilhaUpdateRequest(OnboardingTrilhaCreateRequest):
    pass


class TreinamentoWizardCreateRequest(OnboardingTrilhaCreateRequest):
    """Publicação final do wizard de criação de treinamento (todas as etapas).

    Cria a trilha + módulos e, para cada (ocorrência × participante), uma linha
    de atribuição (`onboarding_candidatos`) — ver plano técnico §1.4."""

    ocorrencias: list[OcorrenciaTreinamentoInput] = []
    participantes: list[int] = []
    # QA T2-TRE-01: usuários do sistema e operações inteiras (chave da operação).
    participantes_usuarios: list[int] = []
    operacoes: list[str] = []

    @field_validator("participantes")
    @classmethod
    def validate_participantes(cls, value: list[int]) -> list[int]:
        safe_ids = [int(item) for item in (value or []) if item]
        if len(safe_ids) > 500:
            raise ValueError("Limite de 500 participantes por treinamento.")
        return safe_ids

    @model_validator(mode="after")
    def validate_obrigatorios_da_criacao(self):
        # Datas são opcionais; operação e participantes esperados não (08/dez/2026).
        if not self.id_operacao:
            raise ValueError("Selecione a operação do treinamento.")
        if not (self.participantes or self.participantes_usuarios or [op for op in self.operacoes if str(op or "").strip()]):
            raise ValueError("Inclua ao menos um participante esperado.")
        return self


class AtribuirTreinamentoUsuariosRequest(BaseSchema):
    """Atribui um treinamento existente a usuários do sistema e/ou a todos os
    usuários ativos de uma ou mais operações (QA T2-TRE-01)."""

    trilha_id: int
    ids_usuarios: list[int] = []
    operacoes: list[str] = []
    data_prevista: datetime | None = None
    local: str = ""
    ministrante: str = ""
    ministrante_email: str = ""
    duracao_minutos: int = DURACAO_OCORRENCIA_PADRAO_MINUTOS

    @field_validator("trilha_id")
    @classmethod
    def validate_trilha(cls, value: int) -> int:
        if not value or int(value) <= 0:
            raise ValueError("Identificador inválido.")
        return int(value)

    @field_validator("ids_usuarios")
    @classmethod
    def validate_usuarios(cls, value: list[int]) -> list[int]:
        ids = [int(item) for item in (value or []) if item]
        if len(ids) > 500:
            raise ValueError("Limite de 500 usuários por atribuição.")
        return ids

    @model_validator(mode="after")
    def validate_alvo(self):
        if not self.ids_usuarios and not [op for op in self.operacoes if str(op or "").strip()]:
            raise ValueError("Escolha ao menos um usuário ou uma operação.")
        return self


class OnboardingStartRequest(BaseSchema):
    id_registro: int
    trilha_id: int
    data_prevista: datetime | None = None
    local: str = ""
    ministrante: str = ""
    # Correções.txt (rodada 22/set/2026): notificação do ministrante e convite
    # de calendário opcional, iguais aos das ocorrências do wizard.
    ministrante_email: str = ""
    duracao_minutos: int = DURACAO_OCORRENCIA_PADRAO_MINUTOS
    enviar_lembrete_calendario: bool = False

    @field_validator("id_registro", "trilha_id")
    @classmethod
    def validate_ids(cls, value: int) -> int:
        if not value or int(value) <= 0:
            raise ValueError("Identificador inválido.")
        return int(value)

    @field_validator("ministrante_email")
    @classmethod
    def validate_ministrante_email(cls, value: str) -> str:
        safe_value = str(value or "").strip()
        if safe_value and not is_valid_email(safe_value):
            raise ValueError("E-mail do responsável por aplicar inválido.")
        return safe_value

    @field_validator("duracao_minutos")
    @classmethod
    def validate_duracao_minutos(cls, value: int) -> int:
        safe_value = int(value or DURACAO_OCORRENCIA_PADRAO_MINUTOS)
        if safe_value not in DURACOES_OCORRENCIA_MINUTOS:
            raise ValueError("Duração da ocorrência inválida.")
        return safe_value


class OnboardingItemToggleRequest(BaseSchema):
    concluido: bool = True


class OnboardingAssignmentUpdateRequest(BaseSchema):
    data_prevista: datetime | None = None
    local: str = ""
    ministrante: str = ""
    ministrante_email: str = ""
    status: str = "em_andamento"
    acesso_plataforma: bool = False
    metodo_login: str = ""


class OnboardingAttendanceEntry(BaseSchema):
    id_onboarding: int
    presente: bool = False


class OnboardingAttendanceRequest(BaseSchema):
    presencas: list[OnboardingAttendanceEntry] = []


class VincularTrilhaProcessoRequest(BaseSchema):
    id_processo: str = ""

    @field_validator("id_processo")
    @classmethod
    def validate_id_processo(cls, value: str) -> str:
        safe_value = str(value or "").strip()
        if not safe_value:
            raise ValueError("Selecione o processo seletivo.")
        return safe_value


class ProcessTrainingReleaseRequest(BaseSchema):
    candidatos: list[int] = []

    @field_validator("candidatos")
    @classmethod
    def validate_candidatos(cls, value: list[int]) -> list[int]:
        safe_ids = [int(item) for item in (value or []) if item]
        if not safe_ids:
            raise ValueError("Selecione ao menos um candidato para liberar o treinamento.")
        if len(safe_ids) > 200:
            raise ValueError("Limite de 200 candidatos por liberação.")
        return safe_ids


TERMO_LGPD_ANEXO_TREINAMENTO_VERSAO = "1.0-2026-09"
TERMO_LGPD_ANEXO_TREINAMENTO_TEXTO = (
    "Ao liberar este documento para download pelos alunos do treinamento, declaro que: (1) o "
    "arquivo não contém dados sensíveis, pessoais ou confidenciais da empresa em desacordo com a "
    "LGPD; (2) sou responsável pelo conteúdo publicado; (3) esta ação será registrada, com meu "
    "usuário e o horário, para fins de auditoria."
)


class AnexoDownloadToggleRequest(BaseSchema):
    permite_download: bool = False
    termo_aceito: bool = False

    @model_validator(mode="after")
    def validate_aceite(self) -> "AnexoDownloadToggleRequest":
        if self.permite_download and not self.termo_aceito:
            raise ValueError(
                "É necessário aceitar o termo de responsabilidade para liberar o download deste documento."
            )
        return self
