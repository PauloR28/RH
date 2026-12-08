"""Catálogo de módulos do Conecta (modularização, Etapa 3) — dados puros, sem importar `rbac`.

"Módulo" aqui é o novo conceito (core, rh, operacao, tecnologia). Não confundir com o campo
`PermissionDefinition.module` / `permissoes.modulo`, que é só o *grupo de exibição* ("Candidatos", "WFM"...).

O dono de cada permissão (`modulo_dono`) e se ela "abre" o módulo (`abre_modulo`) têm aqui o valor PADRÃO;
o valor vigente fica em `dbo.permissoes` e pode ser reatribuído em Tecnologia.
"""

from __future__ import annotations

MODULO_CORE = "core"
MODULO_RH = "rh"
MODULO_OPERACAO = "operacao"
MODULO_TECNOLOGIA = "tecnologia"

# Operação interna da equipe de TI no WFM (já semeada pela V051). A tela "Escalas e Plantões" do módulo tecnologia é a do WFM
# filtrada por esta operação; o isolamento real continua no servidor (vínculos em usuarios_operacoes + wfm_scope).
OPERACAO_TI = "TI"

# chave, nome, ordem, protegido (nunca desligável). core e tecnologia são protegidos (decisão 6).
MODULOS_PADRAO: tuple[tuple[str, str, int, bool], ...] = (
    (MODULO_CORE, "Conecta", 0, True),
    (MODULO_RH, "RH", 1, False),
    (MODULO_OPERACAO, "Operação", 2, False),
    (MODULO_TECNOLOGIA, "Tecnologia", 3, True),
)
MODULOS_VALIDOS = frozenset(chave for chave, *_ in MODULOS_PADRAO)
MODULOS_PROTEGIDOS = frozenset(chave for chave, _n, _o, protegido in MODULOS_PADRAO if protegido)

_DONO_POR_GRUPO = {
    "Geral": MODULO_CORE,
    "Notificações": MODULO_CORE,
    "Mural": MODULO_CORE,
    "Vagas": MODULO_RH,
    "Processos": MODULO_RH,
    "Candidatos": MODULO_RH,
    "Entrevistas": MODULO_RH,
    "Provas": MODULO_RH,
    "Documentos": MODULO_RH,
    "Etapas e Trilhas": MODULO_RH,
    "Fit Cultural": MODULO_RH,
    "Templates de Documentos": MODULO_RH,
    "E-mails": MODULO_RH,  # decisão do RH (D-3)
    "OneDrive": MODULO_RH,  # decisão do RH (D-3)
    "Calendário": MODULO_RH,
    "Políticas": MODULO_RH,
    "Onboarding": MODULO_RH,
    "Monitoria": MODULO_OPERACAO,
    "WFM": MODULO_OPERACAO,
    "Equipes": MODULO_OPERACAO,
    "Diário de bordo": MODULO_OPERACAO,  # 08/nov/2026: registro do dia da operação (TI não vê o conteúdo)
    "Treinamentos": MODULO_CORE,  # V090: como o autoatendimento (D-1), não depende do módulo RH
    "Chat": MODULO_CORE,  # 13/nov/2026: Chat interno é de todos os módulos; cada Unidade liga quando precisar
    "Painel": MODULO_CORE,  # 14/nov/2026: o painel mostra o módulo escolhido na própria tela (Operação ou RH)  # 08/nov/2026: registro do dia da operação (TI não vê o conteúdo)
    "Configurações": MODULO_TECNOLOGIA,
    "Usuários": MODULO_TECNOLOGIA,
    "Logs": MODULO_TECNOLOGIA,
    "Central de Ajuda": MODULO_TECNOLOGIA,
    "Operações": MODULO_TECNOLOGIA,
    "LGPD": MODULO_TECNOLOGIA,
    "Chamados": MODULO_TECNOLOGIA,
    "Relatórios": MODULO_TECNOLOGIA,  # decisão do RH (D-3); reatribuível, e não abre o módulo (D-8)
    "Relatórios e Históricos": MODULO_CORE,  # página central de relatórios (23/out/2026); cada perfil recebe só o que já via
}

# Exceções por chave (têm precedência sobre o grupo).
_DONO_POR_CHAVE = {
    # Dado de uso comum: todo perfil precisa listar operações.
    "operacoes.visualizar": MODULO_CORE,
    # Autoatendimento de Treinamentos (D-1) e aplicação pelo Supervisor (D-9): core. Criar/gerenciar = rh.
    "onboarding.visualizar": MODULO_CORE,
    "onboarding.concluir_proprio": MODULO_CORE,
    "onboarding.editar": MODULO_CORE,
    # LGPD operacional é do RH; configurar/anonimizar/exportar ficam em tecnologia.
    "lgpd.visualizar": MODULO_RH,
    "lgpd.registrar_solicitacao": MODULO_RH,
    # Sessões (chaves-mestras por perfil).
    "sessao.curriculos.acessar": MODULO_RH,
    "sessao.processos.acessar": MODULO_RH,
    "sessao.provas.acessar": MODULO_RH,
    "sessao.gestao.acessar": MODULO_CORE,
    "sessao.drive.acessar": MODULO_CORE,
    "sessao.treinamentos.acessar": MODULO_CORE,
    "sessao.monitoria.acessar": MODULO_OPERACAO,
    "sessao.wfm.acessar": MODULO_OPERACAO,
    "sessao.equipe.acessar": MODULO_OPERACAO,
    "sessao.diario.acessar": MODULO_OPERACAO,
    "painel.configurar": MODULO_TECNOLOGIA,  # quem monta os painéis é a Tecnologia
    "sessao.configuracoes.acessar": MODULO_TECNOLOGIA,
}

# Permissões que "abrem" o módulo: com elas (e módulo ativo) o usuário enxerga o módulo (regra D-12).
ABRE_MODULO_PADRAO: dict[str, str] = {
    "sessao.curriculos.acessar": MODULO_RH,
    "sessao.processos.acessar": MODULO_RH,
    "sessao.provas.acessar": MODULO_RH,
    "sessao.monitoria.acessar": MODULO_OPERACAO,
    "sessao.wfm.acessar": MODULO_OPERACAO,
    "configuracoes.visualizar": MODULO_TECNOLOGIA,
    # Chamados: quem abre ou atende enxerga o módulo Tecnologia (o menu é filtrado por permissão dentro dele).
    "chamados.abrir": MODULO_TECNOLOGIA,
    "chamados.atender": MODULO_TECNOLOGIA,
}


def modulo_dono_padrao(chave: str, grupo: str = "") -> str:
    """Dono padrão da permissão. Grupo desconhecido cai em `core` (nunca esconde algo por engano)."""
    if chave in _DONO_POR_CHAVE:
        return _DONO_POR_CHAVE[chave]
    if chave.startswith("sessao."):
        return MODULO_CORE
    return _DONO_POR_GRUPO.get(grupo, MODULO_CORE)


def abre_modulo_padrao(chave: str) -> bool:
    return chave in ABRE_MODULO_PADRAO


# ---------------------------------------------------------------- funções por módulo (V062)
# "Função" = grupo do menu superior (o mesmo `id` de `MODULO_DO_GRUPO` no frontend). Cada módulo escolhe quais funções
# EXIBE no menu. É só visibilidade: as permissões do perfil continuam decidindo o que cada pessoa pode abrir/usar, e as
# telas seguem existindo (quem tem permissão abre pelo módulo onde a função estiver ligada). `inicio` e `treinamentos`
# (core) aparecem sempre e não entram aqui.
FUNCOES: dict[str, tuple[str, str]] = {
    "cx-curriculos": ("CX de Currículos", "Caixa de currículos e candidatos."),
    "processos": ("Processos", "Processos seletivos, vagas e entrevistas."),
    "provas": ("Conecta Provas", "Provas, testes comportamentais e resultados."),
    "gestao": ("Gestão", "Indicadores e acompanhamento do RH."),
    "drive": ("Drive", "Documentos e arquivos do Conecta."),
    "monitoria": ("Monitoria", "Central de Monitoria: avaliações, equipes e indicadores."),
    "wfm": ("Turnos e Plantões", "Escalas, presença, trocas e relatórios (WFM)."),
    "suporte": ("Suporte TI", "Chamados, fila, indicadores e configurações de TI."),
    "diario": ("Diário de bordo", "Registro do dia, demandas e intercorrências da operação."),
    "treinamentos": ("Treinamentos", "Trilhas e cursos da operação."),
    "chat": ("Chat", "Conversa interna da Unidade: canais e mensagens."),
    # Etapa 4 da reestruturação (17/nov/2026, aprovada pelo Paulo): 13 funções com tela e permissões próprias ganham
    # botão que desliga de verdade. Cada uma tem UM botão, no seu módulo de casa; desligada lá, fecha para todos.
    "equipes": ("Equipes", "Equipes da operação e seus integrantes."),
    "paineis": ("Painéis", "Painéis de TV por unidade."),
    "admissao": ("Admissão", "Onboarding de novos colaboradores."),
    "documentos": ("Documentos", "Documentos dos colaboradores."),
    "modelos_documentos": ("Modelos de documentos", "Modelos usados para gerar documentos."),
    "politicas": ("Políticas", "Políticas internas da empresa."),
    "relatorios": ("Relatórios", "Central de relatórios do Conecta."),
    "mural": ("Mural", "Avisos e comunicados do mural."),
    "emails": ("E-mails", "Modelos e envios de e-mail."),
    "lgpd": ("LGPD", "Pedidos e políticas de dados pessoais."),
    "notificacoes": ("Notificações", "Avisos dentro do Conecta."),
    "calendario": ("Calendário", "Calendário e eventos."),
    "ajuda": ("Central de Ajuda", "Base de conhecimento e arquivos de ajuda."),
}
# Funções base (Etapa 4, 17/nov/2026): sempre ligadas, sem botão, para o administrador nunca ficar trancado fora.
FUNCOES_SEMPRE_LIGADAS: frozenset[str] = frozenset(
    {"usuarios", "perfis", "modulos", "administracao", "unidades", "seguranca", "logs", "tela_inicial"}
)
_FUNCOES_MENU_LEGADO = ("cx-curriculos", "processos", "provas", "gestao", "drive", "monitoria", "wfm")
FUNCOES_POR_MODULO: dict[str, tuple[str, ...]] = {
    MODULO_RH: _FUNCOES_MENU_LEGADO + ("admissao", "documentos", "modelos_documentos", "politicas", "chat"),
    MODULO_OPERACAO: _FUNCOES_MENU_LEGADO + ("diario", "treinamentos", "equipes", "paineis", "chat"),
    MODULO_TECNOLOGIA: ("suporte", "wfm", "relatorios", "mural", "emails", "lgpd", "notificacoes", "calendario", "ajuda", "chat"),
}
_NOVAS_ETAPA4: dict[str, tuple[str, ...]] = {
    MODULO_RH: ("admissao", "documentos", "modelos_documentos", "politicas"),
    MODULO_OPERACAO: ("equipes", "paineis"),
    MODULO_TECNOLOGIA: ("relatorios", "mural", "emails", "lgpd", "notificacoes", "calendario", "ajuda"),
}
# Funções da Operação que cada operação pode desligar só para si (lista 10/11, item 16; tabela operacoes_modulos, V069).
FUNCOES_POR_OPERACAO: tuple[str, ...] = ("monitoria", "wfm", "diario", "treinamentos", "chat")
# Funções que começam DESLIGADAS em cada Unidade: sem linha em operacoes_modulos = desligada (as demais: sem linha = ligada).
# Chat (13/nov/2026, decisão do Paulo): de todos os módulos, mas cada operação/setor liga quando precisar.
FUNCOES_DESLIGADAS_POR_PADRAO_NA_UNIDADE: frozenset[str] = frozenset({"chat"})
# Padrão = o menu de hoje (nada muda até alguém mexer): RH mostra as funções de RH; Operação, Monitoria e WFM; Tecnologia, Suporte e Escalas.
FUNCOES_PADRAO_ATIVAS: dict[str, frozenset[str]] = {
    MODULO_RH: frozenset({"cx-curriculos", "processos", "provas", "gestao", "drive", *_NOVAS_ETAPA4[MODULO_RH], "chat"}),
    MODULO_OPERACAO: frozenset({"monitoria", "wfm", "diario", "treinamentos", *_NOVAS_ETAPA4[MODULO_OPERACAO], "chat"}),
    MODULO_TECNOLOGIA: frozenset({"suporte", "wfm", *_NOVAS_ETAPA4[MODULO_TECNOLOGIA], "chat"}),
}


# Módulo DONO de cada função (o mesmo de `MODULO_DO_GRUPO` no frontend). Uma função pode ser exibida em outro módulo
# (tela Módulos), mas continua sendo do dono: com o dono DESATIVADO ela some de todos os módulos, e a chave de sessão dela
# deixa de valer (menu, Início, atalhos e acesso direto por URL). Regra central em `services/acesso.py`.
MODULO_DONO_DA_FUNCAO: dict[str, str] = {
    "cx-curriculos": MODULO_RH,
    "processos": MODULO_RH,
    "provas": MODULO_RH,
    "gestao": MODULO_RH,
    "drive": MODULO_RH,
    "monitoria": MODULO_OPERACAO,
    "wfm": MODULO_OPERACAO,
    "suporte": MODULO_TECNOLOGIA,
    **{f: m for m, fs in _NOVAS_ETAPA4.items() for f in fs},
}
# Chave de sessão que abre cada função (algumas são do `core` por padrão, por isso precisam ser ligadas ao dono aqui).
SESSAO_DA_FUNCAO: dict[str, str] = {
    "cx-curriculos": "sessao.curriculos.acessar",
    "processos": "sessao.processos.acessar",
    "provas": "sessao.provas.acessar",
    "gestao": "sessao.gestao.acessar",
    "drive": "sessao.drive.acessar",
    "monitoria": "sessao.monitoria.acessar",
    "wfm": "sessao.wfm.acessar",
    "equipes": "sessao.equipe.acessar",
    "paineis": "sessao.painel.acessar",
    "relatorios": "sessao.relatorios.acessar",
}


def funcao_padrao_ativa(modulo: str, funcao: str) -> bool:
    return funcao in FUNCOES_PADRAO_ATIVAS.get(modulo, frozenset())


def funcao_ligada_por_padrao_na_unidade(funcao: str | None) -> bool:
    """Valor de uma função numa Unidade que ainda não tem linha em operacoes_modulos."""
    return funcao not in FUNCOES_DESLIGADAS_POR_PADRAO_NA_UNIDADE


# Central de Acessos, Etapa 4: função de cada permissão (camada "função" da regra única). Desde 17/nov/2026 vem do
# catálogo ÚNICO (`acesso_catalogo`): cada função do catálogo com `motor` empresta seus prefixos e chaves ao motor.
# Permissão de função sem motor (ex.: `candidatos.`, Relatórios) fica sem função e a camada não fecha nada para ela.
from .acesso_catalogo import motor_da_permissao, prefixos_do_motor  # noqa: E402

PREFIXOS_DA_FUNCAO: dict[str, tuple[str, ...]] = prefixos_do_motor()


def funcao_da_permissao(chave: str) -> str | None:
    return motor_da_permissao(chave)
