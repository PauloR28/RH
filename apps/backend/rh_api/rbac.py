from __future__ import annotations

import unicodedata
from dataclasses import dataclass, replace

from .modulos_catalogo import MODULO_CORE, MODULO_TECNOLOGIA, modulo_dono_padrao

ROLE_INTERN = "estagiario"
ROLE_DP = "dp"
ROLE_MANAGER = "gestor"
ROLE_RH = "rh"
ROLE_CANDIDATE = "candidato"
ROLE_ADMIN = "administrador"
ROLE_EMPLOYEE = "funcionario"
ROLE_SUPERVISOR = "supervisor"
ROLE_OPERATOR = "operador"
# Vertente Monitoria (promt.txt, rodada 20/set/2026): dois perfis novos.
ROLE_QUALIDADE = "qualidade"
ROLE_CONTROL_DESK = "control_desk"
# Setor de Tecnologia (TI): funciona como uma operação à parte (sem Supervisor nem Control Desk).
ROLE_TEC_JUNIOR = "tecnico_junior"
ROLE_TEC_PLENO = "tecnico_pleno"
ROLE_TEC_SENIOR = "tecnico_senior"
ROLE_ANALISTA_TI = "analista_ti"  # Gestor de TI: monta, aprova, publica e administra as escalas do TI


# Versão do catálogo de permissões embutido nos tokens. Muda quando perfis/permissões
# são reorganizados (ex.: vertente Monitoria, 20/set/2026): tokens emitidos antes
# são recusados (401) e a pessoa entra de novo já com as permissões atuais.
PERMISSIONS_VERSION = "2026-11-16-chat-hml"

ACCESS_DENIED_MESSAGE = "Você não possui permissão para acessar esta área ou executar esta ação."


@dataclass(frozen=True)
class PermissionDefinition:
    key: str
    module: str
    description: str
    critical: bool = False


@dataclass(frozen=True)
class RoleDefinition:
    id: str
    name: str
    level: str
    description: str
    # Perfis mantidos no código/banco por compatibilidade (ex.: o app usa
    # "funcionario") mas que não aparecem nas listas de criação de usuário nem
    # em Perfis e Permissões — o RH definiu o conjunto visível de níveis.
    hidden: bool = False


ROLE_DEFINITIONS: dict[str, RoleDefinition] = {
    ROLE_INTERN: RoleDefinition(
        id=ROLE_INTERN,
        name="Estagiário",
        level="Básico",
        description="Operação principal do processo seletivo.",
    ),
    ROLE_DP: RoleDefinition(
        id=ROLE_DP,
        name="Departamento Pessoal (DP)",
        level="Alto",
        description="Documentação, admissão e substituição operacional do processo seletivo.",
    ),
    ROLE_MANAGER: RoleDefinition(
        id=ROLE_MANAGER,
        name="Gestor",
        level="Avançado",
        description="Decisão, aprovação, análise e acompanhamento.",
    ),
    ROLE_RH: RoleDefinition(
        id=ROLE_RH,
        # Nome exibido "Analista" (o funcionário regular do RH). O identificador
        # interno continua "rh" para não quebrar usuários, tokens e permissões.
        name="Analista",
        level="Avançado",
        description="Operação completa do recrutamento e seleção.",
    ),
    ROLE_CANDIDATE: RoleDefinition(
        id=ROLE_CANDIDATE,
        name="Candidato",
        level="Portal",
        description="Acesso somente aos próprios fluxos públicos e de prova.",
        hidden=True,
    ),
    ROLE_ADMIN: RoleDefinition(
        id=ROLE_ADMIN,
        name="Administrador",
        level="Completo",
        description="Controle total do sistema.",
    ),
    ROLE_EMPLOYEE: RoleDefinition(
        id=ROLE_EMPLOYEE,
        name="Funcionário",
        level="Básico",
        description="Colaborador com acesso de autoatendimento e à Central de Treinamentos.",
        hidden=True,
    ),
    ROLE_SUPERVISOR: RoleDefinition(
        id=ROLE_SUPERVISOR,
        name="Supervisor",
        level="Intermediário",
        description="Acompanhamento de equipe, entrevistas e aplicação de treinamentos.",
    ),
    ROLE_OPERATOR: RoleDefinition(
        id=ROLE_OPERATOR,
        name="Operador",
        level="Básico",
        description="Colaborador operacional com acesso de autoatendimento, à Central de Treinamentos e às próprias monitorias.",
    ),
    ROLE_QUALIDADE: RoleDefinition(
        id=ROLE_QUALIDADE,
        name="Qualidade",
        level="Intermediário",
        description="Analista de Qualidade: realiza monitorias, aplica feedback e acompanha a qualidade das operações vinculadas.",
    ),
    ROLE_CONTROL_DESK: RoleDefinition(
        id=ROLE_CONTROL_DESK,
        name="Control Desk",
        level="Intermediário",
        description="Visualiza dashboards e relatórios de qualidade de todas as operações, cada uma identificada por tag.",
    ),
    ROLE_TEC_JUNIOR: RoleDefinition(
        id=ROLE_TEC_JUNIOR,
        name="Técnico Júnior",
        level="Básico",
        description="Técnico de TI (júnior): consulta a própria escala de plantão/sobreaviso e solicita trocas.",
    ),
    ROLE_TEC_PLENO: RoleDefinition(
        id=ROLE_TEC_PLENO,
        name="Técnico Pleno",
        level="Básico",
        description="Técnico de TI (pleno): consulta a própria escala de plantão/sobreaviso e solicita trocas.",
    ),
    ROLE_TEC_SENIOR: RoleDefinition(
        id=ROLE_TEC_SENIOR,
        name="Técnico Sênior",
        level="Básico",
        description="Técnico de TI (sênior): consulta a própria escala de plantão/sobreaviso e solicita trocas.",
    ),
    ROLE_ANALISTA_TI: RoleDefinition(
        id=ROLE_ANALISTA_TI,
        name="Analista de TI (Gestor de TI)",
        level="Alto",
        description="Gestor do setor de Tecnologia: cadastra, monta, aprova, publica e administra as escalas do TI (plantão de sábado, sobreaviso e as que criar).",
    ),
}


def _permission(
    key: str,
    module: str,
    description: str,
    *,
    critical: bool = False,
) -> PermissionDefinition:
    return PermissionDefinition(
        key=key,
        module=module,
        description=description,
        critical=critical,
    )


# Relatórios e Históricos (23/out/2026): UMA permissão por relatório. `RELATORIOS_HUB` = (chave, descrição, permissão de BASE, crítica).
# A de base continua sendo exigida pelo backend (a chave nova só liga o relatório na página); a semente copia o acesso que cada
# perfil já tem hoje (ver o fim do arquivo). Supervisor/Operador nunca recebem os logs: a base (logs.*) não é deles.
GRUPO_RELHUB = "Relatórios e Históricos"
GRUPO_DIARIO = "Diário de bordo"
GRUPO_CHAT = "Chat"
GRUPO_PAINEL = "Painel"
RELATORIOS_HUB: tuple[tuple[str, str, str, bool], ...] = (
    ("relhub.wfm.painel", "Painel de indicadores e gráficos de Turnos e Plantões.", "wfm.relatorios", False),
    ("relhub.wfm.resumo", "Relatório Resumo por operador (horas, presença e faltas) de Turnos e Plantões.", "wfm.relatorios", False),
    ("relhub.wfm.escalas", "Relatório de escalas publicadas e quem aprovou (Turnos e Plantões).", "wfm.relatorios", False),
    ("relhub.wfm.escalados", "Relatório Escalados: quem trabalhou em cada dia, em qual escala e se trocou com alguém (Turnos e Plantões).", "wfm.relatorios", False),
    ("relhub.wfm.presencas", "Relatório/histórico de presenças e faltas dia a dia (Turnos e Plantões).", "wfm.relatorios", False),
    ("relhub.wfm.trocas", "Relatório/histórico de trocas de plantão (pedidos, aprovações e reprovações).", "wfm.relatorios", False),
    ("relhub.wfm.aprovacoes", "Relatório de aprovações de escala (envio, aprovação, declínio e publicação).", "wfm.relatorios", False),
    ("relhub.wfm.historico", "Histórico/auditoria de Turnos e Plantões (quem fez o quê, quando, antes e depois).", "wfm.auditoria", True),
    ("relhub.monitoria.historico", "Histórico de monitorias realizadas.", "monitoria.relatorios", False),
    ("relhub.monitoria.qualidade", "Relatório de qualidade da Monitoria.", "monitoria.relatorios", False),
    ("relhub.monitoria.planos", "Relatório de planos de ação da Monitoria.", "monitoria.plano_acao_visualizar", False),
    ("relhub.monitoria.dashboard", "Dashboard da Monitoria.", "monitoria.dashboard", False),
    ("relhub.monitoria.logs", "Logs de auditoria da Monitoria.", "monitoria.logs", True),
    ("relhub.rh.processos", "Relatório de processos seletivos (Relatórios Gerais do RH).", "relatorios.visualizar", False),
    ("relhub.rh.candidatos", "Relatório de candidatos (Relatórios Gerais do RH).", "relatorios.visualizar", False),
    ("relhub.rh.ranking", "Ranking analítico de candidatos (Relatórios Gerais do RH).", "relatorios.visualizar", False),
    ("relhub.rh.funil", "Dashboard de funil de recrutamento.", "relatorios.visualizar", False),
    ("relhub.rh.exames", "Histórico de exames e provas.", "candidatos.consultar_historico", False),
    ("relhub.sistema.logs", "Logs de auditoria do sistema.", "logs.visualizar", True),
    ("relhub.diario.dias", "Diário de bordo: resumo por dia (turnos, tratadas, pendentes, NS, ABS, intercorrências, encerramento).", "diario.visualizar", False),
    ("relhub.diario.demandas", "Diário de bordo: demandas por tipo e por dia (início, tratadas e pendente).", "diario.visualizar", False),
    ("relhub.diario.intercorrencias", "Diário de bordo: intercorrências do período (ferramenta, canal, duração, ação e chamado).", "diario.visualizar", False),
    ("relhub.chat.conversas", "Conversas do Chat: ver por filtro e exportar (CSV ou TXT), com registro na Auditoria.", "chat.exportar", True),
    ("relhub.diario.alteracoes", "Diário de bordo: histórico de alterações (quem mudou o quê, antes, depois e motivo).", "diario.visualizar", True),
)
RELHUB_PERMISSAO_BASE: dict[str, str] = {chave: base for chave, _d, base, _c in RELATORIOS_HUB}


PERMISSION_DEFINITIONS: dict[str, PermissionDefinition] = {
    item.key: item
    for item in (
        _permission("inicio.visualizar", "Geral", "Acessar página inicial e resumo do dia."),
        _permission("dashboard.visualizar", "Geral", "Visualizar dashboard e indicadores iniciais."),
        _permission("notificacoes.visualizar", "Notificações", "Visualizar notificações permitidas."),
        _permission(
            "notificacoes.configurar",
            "Notificações",
            "Configurar eventos, destinatários e regras de alerta.",
            critical=True,
        ),
        _permission("vagas.visualizar", "Vagas", "Visualizar vagas e processos seletivos."),
        _permission("vagas.solicitar_abertura", "Vagas", "Solicitar abertura de vaga."),
        _permission("vagas.criar", "Vagas", "Criar vaga ou processo seletivo.", critical=True),
        _permission("vagas.editar", "Vagas", "Editar vaga ou processo seletivo.", critical=True),
        _permission("vagas.editar_limitado", "Vagas", "Editar dados limitados da vaga."),
        _permission("vagas.pausar", "Vagas", "Pausar vaga.", critical=True),
        _permission("vagas.encerrar", "Vagas", "Encerrar vaga com confirmação.", critical=True),
        _permission("vagas.cancelar", "Vagas", "Cancelar vaga com justificativa.", critical=True),
        _permission("vagas.excluir", "Vagas", "Excluir vaga quando permitido.", critical=True),
        _permission("processos.visualizar", "Processos", "Visualizar processos seletivos."),
        _permission("processos.criar", "Processos", "Criar processo seletivo.", critical=True),
        _permission("processos.editar", "Processos", "Editar processo seletivo.", critical=True),
        _permission("processos.excluir", "Processos", "Excluir processo seletivo.", critical=True),
        _permission("candidatos.visualizar", "Candidatos", "Visualizar candidatos permitidos."),
        _permission("candidatos.criar", "Candidatos", "Cadastrar candidato manualmente."),
        _permission("candidatos.editar", "Candidatos", "Editar dados do candidato.", critical=True),
        _permission("candidatos.editar_basico", "Candidatos", "Editar dados básicos do candidato."),
        _permission("candidatos.editar_admissional", "Candidatos", "Editar dados admissionais do candidato."),
        _permission("candidatos.excluir", "Candidatos", "Excluir candidato quando permitido.", critical=True),
        _permission("candidatos.anonimizar", "Candidatos", "Anonimizar candidato.", critical=True),
        _permission("candidatos.avaliar_curriculo", "Candidatos", "Avaliar currículo e dar nota."),
        _permission("candidatos.baixar_curriculo", "Candidatos", "Baixar currículo quando permitido."),
        _permission("candidatos.consultar_historico", "Candidatos", "Consultar histórico do candidato."),
        _permission("candidatos.mover_etapa", "Candidatos", "Mover candidato entre etapas operacionais.", critical=True),
        _permission("candidatos.aprovar_operacional", "Candidatos", "Aprovar candidato para etapa operacional."),
        _permission("candidatos.aprovar_final", "Candidatos", "Aprovar candidato final.", critical=True),
        _permission("candidatos.eliminar", "Candidatos", "Eliminar candidato com motivo obrigatório.", critical=True),
        _permission("candidatos.reverter_eliminacao", "Candidatos", "Reverter eliminação com log.", critical=True),
        _permission("candidatos.alterar_nota", "Candidatos", "Alterar nota final consolidada.", critical=True),
        _permission("candidatos.dados_sensiveis", "Candidatos", "Acessar dados sensíveis autorizados."),
        _permission("entrevistas.visualizar", "Entrevistas", "Visualizar entrevistas."),
        _permission("entrevistas.criar", "Entrevistas", "Agendar entrevista."),
        _permission("entrevistas.editar", "Entrevistas", "Reagendar ou editar entrevista."),
        _permission("entrevistas.cancelar", "Entrevistas", "Cancelar entrevista com motivo.", critical=True),
        _permission("entrevistas.marcar_presenca", "Entrevistas", "Marcar presença ou ausência."),
        _permission("entrevistas.avaliar", "Entrevistas", "Avaliar entrevista e registrar parecer."),
        _permission("entrevistas.configurar", "Entrevistas", "Configurar tipos, horários e lembretes.", critical=True),
        _permission("provas.visualizar", "Provas", "Visualizar provas e resultados."),
        _permission("provas.enviar", "Provas", "Enviar prova ao candidato."),
        _permission("provas.corrigir", "Provas", "Corrigir prova manual quando permitido.", critical=True),
        _permission("provas.criar", "Provas", "Criar prova.", critical=True),
        _permission("provas.editar", "Provas", "Editar prova.", critical=True),
        _permission("provas.excluir", "Provas", "Excluir ou desativar prova.", critical=True),
        _permission("provas.questoes_criar", "Provas", "Criar questão.", critical=True),
        _permission("provas.questoes_editar", "Provas", "Editar questão.", critical=True),
        _permission("provas.questoes_excluir", "Provas", "Excluir ou desativar questão.", critical=True),
        _permission("provas.configurar_criterios", "Provas", "Alterar critérios de aprovação.", critical=True),
        _permission("provas.configurar_pesos", "Provas", "Alterar pesos de etapas e provas.", critical=True),
        _permission("documentos.visualizar", "Documentos", "Visualizar documentos permitidos."),
        _permission("documentos.solicitar", "Documentos", "Solicitar documentos usando pacotes prontos."),
        _permission("documentos.marcar_recebido", "Documentos", "Marcar documento como recebido ou pendente."),
        _permission("documentos.validar", "Documentos", "Validar documentos oficialmente.", critical=True),
        _permission("documentos.recusar", "Documentos", "Recusar documentos com motivo.", critical=True),
        _permission("documentos.reenvio", "Documentos", "Solicitar reenvio de documentos."),
        _permission("documentos.configurar", "Documentos", "Configurar tipos e pacotes documentais.", critical=True),
        _permission("emails.enviar_modelo", "E-mails", "Enviar e-mail usando modelos aprovados."),
        _permission("emails.enviar_livre", "E-mails", "Enviar e-mail livre quando permitido."),
        _permission("emails.configurar_modelos", "E-mails", "Configurar modelos de e-mail.", critical=True),
        _permission("onedrive.visualizar", "OneDrive", "Visualizar e navegar no repositório de arquivos M365."),
        _permission("onedrive.upload", "OneDrive", "Enviar (upload) arquivos para o repositório M365."),
        _permission("onedrive.excluir", "OneDrive", "Excluir arquivos ou pastas do repositório M365.", critical=True),
        _permission("configuracoes.visualizar", "Configurações", "Visualizar configurações globais."),
        _permission("configuracoes.editar", "Configurações", "Editar configurações globais.", critical=True),
        _permission("usuarios.visualizar", "Usuários", "Listar e consultar usuários."),
        _permission("usuarios.criar", "Usuários", "Cadastrar ou adicionar usuário.", critical=True),
        _permission("usuarios.editar", "Usuários", "Editar usuário.", critical=True),
        _permission("usuarios.excluir", "Usuários", "Excluir ou desativar usuário.", critical=True),
        _permission("usuarios.ativar", "Usuários", "Ativar usuário.", critical=True),
        _permission("usuarios.desativar", "Usuários", "Desativar usuário.", critical=True),
        _permission("usuarios.bloquear", "Usuários", "Bloquear usuário.", critical=True),
        _permission("usuarios.desbloquear", "Usuários", "Desbloquear usuário.", critical=True),
        _permission("usuarios.redefinir_senha", "Usuários", "Definir ou redefinir senha.", critical=True),
        _permission("usuarios.alterar_email", "Usuários", "Definir, alterar ou redefinir e-mail.", critical=True),
        _permission("usuarios.alterar_perfil", "Usuários", "Definir ou alterar perfil.", critical=True),
        _permission("usuarios.ver_logs", "Usuários", "Consultar logs de acesso de usuários."),
        _permission("lgpd.visualizar", "LGPD", "Consultar informações LGPD permitidas."),
        _permission("lgpd.registrar_solicitacao", "LGPD", "Registrar solicitação LGPD operacional.", critical=True),
        _permission("lgpd.configurar", "LGPD", "Configurar aviso de privacidade e retenção.", critical=True),
        _permission("lgpd.anonimizar", "LGPD", "Executar anonimização.", critical=True),
        _permission("lgpd.exportar_dados", "LGPD", "Exportar dados pessoais.", critical=True),
        _permission("logs.visualizar", "Logs", "Visualizar logs de auditoria."),
        _permission("logs.exportar", "Logs", "Exportar logs de auditoria.", critical=True),
        _permission("relatorios.visualizar", "Relatórios", "Visualizar relatórios."),
        _permission("relatorios.exportar", "Relatórios", "Exportar relatórios.", critical=True),
        _permission("etapas.configurar", "Etapas e Trilhas", "Configurar etapas do processo.", critical=True),
        _permission("trilhas.configurar", "Etapas e Trilhas", "Configurar trilhas de avaliação.", critical=True),
        _permission("politicas.visualizar", "Políticas", "Visualizar políticas institucionais cadastradas."),
        _permission(
            "politicas.editar",
            "Políticas",
            "Cadastrar ou editar políticas institucionais.",
            critical=True,
        ),
        _permission("calendario.visualizar", "Calendário", "Visualizar datas comemorativas cadastradas."),
        _permission(
            "calendario.editar",
            "Calendário",
            "Cadastrar, editar ou remover datas comemorativas.",
            critical=True,
        ),
        _permission("onboarding.visualizar", "Onboarding", "Visualizar trilhas de onboarding e o progresso do checklist do candidato."),
        _permission(
            "onboarding.editar",
            "Onboarding",
            "Cadastrar/editar trilhas de onboarding, iniciar onboarding e marcar itens do checklist.",
            critical=True,
        ),
        _permission(
            "onboarding.criar",
            "Onboarding",
            "Criar treinamentos novos pelo assistente da Central de Treinamentos.",
            critical=True,
        ),
        _permission(
            "onboarding.gerenciar",
            "Onboarding",
            "Acessar a área de Gestão de Treinamento (editar existentes, histórico de presença, relatórios).",
            critical=True,
        ),
        _permission(
            "onboarding.configurar_acesso",
            "Onboarding",
            "Configurar quem pode criar/gerenciar treinamentos na Central de Treinamentos.",
            critical=True,
        ),
        _permission(
            "onboarding.concluir_proprio",
            "Onboarding",
            "Marcar como concluído um módulo do próprio treinamento (app do colaborador).",
        ),
        _permission("treinamentos.visualizar", "Treinamentos", "Ver os treinamentos da operação e quem participa deles."),
        _permission("treinamentos.criar", "Treinamentos", "Criar treinamentos.", critical=True),
        _permission("treinamentos.editar", "Treinamentos", "Editar treinamentos e atribuir, reagendar ou encerrar participantes.", critical=True),
        _permission("treinamentos.presenca", "Treinamentos", "Lançar a presença nos treinamentos.", critical=True),
        _permission("documentos_templates.visualizar", "Templates de Documentos", "Visualizar templates e gerar documentos a partir deles."),
        _permission(
            "documentos_templates.editar",
            "Templates de Documentos",
            "Cadastrar ou editar templates de documentos.",
            critical=True,
        ),
        _permission(
            "documentos_biblioteca.visualizar",
            "Central de Ajuda",
            "Visualizar e baixar documentos da biblioteca (Central de Ajuda). Somente Administrador.",
            critical=True,
        ),
        _permission(
            "documentos_biblioteca.editar",
            "Central de Ajuda",
            "Cadastrar, editar ou remover documentos da biblioteca (Central de Ajuda). Somente Administrador.",
            critical=True,
        ),
        _permission("fit_cultural.visualizar", "Fit Cultural", "Visualizar valores da empresa e resultados de fit cultural dos candidatos."),
        _permission(
            "fit_cultural.editar",
            "Fit Cultural",
            "Cadastrar/editar valores e frases de fit cultural.",
            critical=True,
        ),
        _permission(
            "operacoes.visualizar",
            "Operações",
            "Visualizar operações cadastradas (usadas em processos, provas e treinamentos).",
        ),
        _permission(
            "operacoes.editar",
            "Operações",
            "Cadastrar, editar e inativar operações — sem precisar da permissão ampla de editar configurações.",
            critical=True,
        ),
        _permission("mural.visualizar", "Mural", "Visualizar o feed de avisos e comunicados do Mural."),
        _permission(
            "mural.criar",
            "Mural",
            "Criar publicações no Mural (texto, imagens e envio para intranets).",
            critical=True,
        ),
        _permission(
            "mural.editar",
            "Mural",
            "Editar, fixar/desafixar e arquivar publicações do Mural.",
            critical=True,
        ),
        _permission(
            "mural.excluir",
            "Mural",
            "Excluir publicações do Mural.",
            critical=True,
        ),
        _permission("sessao.curriculos.acessar", "Sessões", "Acessar a sessão Caixa de Currículos."),
        _permission("sessao.processos.acessar", "Sessões", "Acessar a sessão Processos."),
        _permission("sessao.provas.acessar", "Sessões", "Acessar a sessão Provas."),
        _permission("sessao.gestao.acessar", "Sessões", "Acessar a sessão Gestão."),
        _permission("sessao.drive.acessar", "Sessões", "Acessar a sessão Drive."),
        _permission("sessao.treinamentos.acessar", "Sessões", "Acessar a sessão Treinamentos."),
        _permission("sessao.configuracoes.acessar", "Sessões", "Acessar a sessão Configurações."),
        _permission("sessao.monitoria.acessar", "Sessões", "Acessar a sessão Monitoria."),
        _permission("monitoria.visualizar", "Monitoria", "Consultar monitorias dentro do escopo de operação/equipe do perfil."),
        _permission("monitoria.criar", "Monitoria", "Realizar (registrar) novas monitorias.", critical=True),
        _permission("monitoria.feedback_aplicar", "Monitoria", "Aplicar feedback em monitorias pendentes.", critical=True),
        _permission("monitoria.contestar", "Monitoria", "Confirmar, contestar e replicar as próprias monitorias (Operador).", critical=True),
        _permission("monitoria.reanalisar", "Monitoria", "Reanalisar contestações (manter ou anular a monitoria).", critical=True),
        _permission("monitoria.dashboard", "Monitoria", "Ver o dashboard de qualidade no escopo permitido."),
        _permission("monitoria.relatorios", "Monitoria", "Consultar relatórios de monitorias, qualidade e planos de ação."),
        _permission("monitoria.exportar", "Monitoria", "Exportar monitorias e relatórios (XLSX/CSV) e compartilhar por e-mail.", critical=True),
        _permission("monitoria.plano_acao", "Monitoria", "Criar e revisar planos de ação de operadores.", critical=True),
        _permission("monitoria.plano_acao_visualizar", "Monitoria", "Visualizar planos de ação dentro do escopo."),
        _permission("monitoria.logs", "Monitoria", "Consultar os logs de auditoria da Monitoria (escopo da operação).", critical=True),
        _permission("monitoria.matriz", "Monitoria", "Criar e editar formulários (matriz) versionados por operação.", critical=True),
        _permission("monitoria.equipes", "Monitoria", "Gerenciar equipes, turnos, canais e tipos de atendimento.", critical=True),
        _permission("monitoria.configurar", "Monitoria", "Acessar a Central de Monitoria nas Configurações (SLAs, guia, zona de risco).", critical=True),
        _permission("monitoria.usuarios", "Monitoria", "Criar/editar usuários subordinados na hierarquia da Monitoria.", critical=True),
        _permission("sessao.wfm.acessar", "Sessões", "Acessar a sessão Turnos e Plantões (WFM)."),
        _permission("wfm.escala.propria", "WFM", "Consultar a própria escala e o calendário mensal (Operador)."),
        _permission("wfm.escala.visualizar", "WFM", "Consultar a escala dentro do escopo de operação/equipe do perfil."),
        _permission("wfm.escala.editar", "WFM", "Editar a escala mensal (Supervisor: própria equipe; Control Desk: operações vinculadas).", critical=True),
        _permission("wfm.escala.criar", "WFM", "Criar, configurar, ativar/desativar, duplicar e excluir escalas (nome, aprovadores, jornada).", critical=True),
        _permission("wfm.escala.restaurar", "WFM", "Restaurar uma escala excluída em até 15 dias (somente perfis da Tecnologia).", critical=True),
        _permission("wfm.turnover.registrar", "WFM", "Registrar o Turnover (desligamento irreversível) de um operador na data informada: desativa o perfil e mantém o histórico.", critical=True),
        _permission("wfm.escala.publicar", "WFM", "Validar e publicar a escala (gera nova versão). Exige escala aprovada.", critical=True),
        _permission("wfm.escala.aprovar", "WFM", "Aprovar ou declinar (com justificativa) a escala enviada para aprovação antes da publicação.", critical=True),
        _permission("wfm.tipos_escala.editar", "WFM", "Cadastrar, editar e excluir tipos de escala do setor de TI (plantão de sábado, sobreaviso...).", critical=True),
        _permission("wfm.escala.publicar_com_violacao", "WFM", "Publicar escala com violação pendente, com justificativa em auditoria.", critical=True),
        _permission("wfm.escala.fechar", "WFM", "Fechar o período (mês) da escala.", critical=True),
        _permission("wfm.escala.corrigir_fechada", "WFM", "Corrigir escala após o fechamento do período, com justificativa.", critical=True),
        _permission("wfm.relatorios", "WFM", "Consultar e exportar os relatórios de Turnos e Plantões (escalas, presenças, trocas, aprovações e horas)."),
        _permission("wfm.presenca.lancar", "WFM", "Lançar presença/falta e registrar atestados (período, tipo e validador).", critical=True),
        _permission("wfm.cadastros.visualizar", "WFM", "Consultar contratos, turnos, skills e calendário especial."),
        _permission("wfm.cadastros.editar", "WFM", "Editar turnos-modelo, skills e calendário especial (feriados, datas, dias e horários especiais).", critical=True),
        _permission("wfm.presenca_status.editar", "WFM", "Criar, editar, desativar e excluir os status de presença personalizados da operação (siglas da Presença).", critical=True),
        _permission("wfm.contratos.editar", "WFM", "Editar contratos de jornada e limites do motor de regras.", critical=True),
        _permission("wfm.auditoria", "WFM", "Consultar a trilha de auditoria completa do WFM.", critical=True),
        _permission("wfm.troca.visualizar", "WFM", "Ver solicitações de troca de plantão (as próprias ou as do escopo)."),
        _permission("wfm.troca.solicitar", "WFM", "Solicitar troca de plantão e responder pedidos de colegas (Operador).", critical=True),
        _permission("wfm.troca.aprovar", "WFM", "Aprovar ou reprovar trocas de plantão (Supervisor, Control Desk, Gestor/RH).", critical=True),
        _permission("wfm.troca.desfazer", "WFM", "Desfazer uma troca já aprovada, com justificativa.", critical=True),
        # Controle de Equipes e Turnos (22/out/2026): visão do Supervisor sobre a própria equipe. Valores iniciais editáveis em Perfis e Permissões.
        _permission("sessao.equipe.acessar", "Sessões", "Acessar a sessão Controle de Equipes e Turnos."),
        _permission("equipes.controle.visualizar", "Equipes", "Abrir o Controle de Equipes e Turnos (equipe, turno, presença, monitorias, escala e horários da própria equipe)."),
        _permission("equipes.membros.editar", "Equipes", "Adicionar e remover operadores da própria equipe (reflete no cadastro do operador).", critical=True),
        _permission("equipes.mural.publicar", "Equipes", "Publicar no Mural direto nas intranets das operações da própria equipe.", critical=True),
        # Equipes na Tecnologia (24/nov/2026, V076): administração das equipes de todas as operações.
        _permission("equipes.visualizar", "Equipes", "Ver as equipes das operações (Tecnologia > Acessos > Equipes)."),
        _permission("equipes.administrar", "Equipes", "Criar, editar e desativar equipes (nome, supervisor responsável, apoio).", critical=True),
        _permission("equipes.mover", "Equipes", "Mover operadores entre equipes. O que está em aberto passa para o novo supervisor.", critical=True),
        _permission("equipes.exportar", "Equipes", "Exportar a lista de equipes e operadores."),
        # Ambiente > Segurança (senha) para usuários que não são da TI: a aba só aparece com esta chave.
        _permission("ambiente.seguranca", "Configurações", "Ver a aba Segurança (alterar senha) em Configurações > Ambiente."),
        # Chamados (Suporte TI), módulo Tecnologia. Nenhum perfil é fixo no código: estes são só os valores iniciais.
        _permission("chamados.abrir", "Chamados", "Ver o menu Suporte TI, abrir chamados e acompanhar os próprios."),
        _permission("chamados.ver_operacao", "Chamados", "Ver e comentar chamados de qualquer operação à qual o usuário pertence."),
        _permission("chamados.atender", "Chamados", "Ver a fila do Suporte, assumir, responder, mudar status e alterar urgência.", critical=True),
        _permission("chamados.atribuir", "Chamados", "Atribuir chamados a outros técnicos.", critical=True),
        _permission("chamados.dashboard", "Chamados", "Ver o dashboard de chamados."),
        _permission("chamados.configurar", "Chamados", "Gerenciar categorias, prazos de SLA, encerramento automático e limites de anexo.", critical=True),
        # Diário de bordo (08/nov/2026): registro do dia da operação por turno. Valores iniciais editáveis em Perfis e Permissões.
        _permission("sessao.diario.acessar", "Sessões", "Acessar a sessão Diário de bordo."),
        _permission("diario.visualizar", GRUPO_DIARIO, "Abrir o Diário de bordo e consultar dias, turnos, intercorrências e histórico das suas operações."),
        _permission("diario.preencher", GRUPO_DIARIO, "Preencher e concluir turnos, registrar intercorrências e parciais, corrigir o ABS e encerrar o dia.", critical=True),
        _permission("diario.reabrir", GRUPO_DIARIO, "Reabrir turno concluído ou dia encerrado do Diário de bordo, com motivo.", critical=True),
        _permission("diario.exportar", GRUPO_DIARIO, "Exportar o histórico do Diário de bordo e as alterações de um dia.", critical=True),
        _permission("diario.administrar", GRUPO_DIARIO, "Cadastros do Diário de bordo (tipos de demanda, canais, ferramentas) e importação dos registros antigos.", critical=True),
        _permission("diario.demandas.criar", GRUPO_DIARIO, "Criar e remover tipos de demanda direto no turno do Diário de bordo (sem acesso aos outros cadastros)."),
        _permission("diario.intercorrencias", GRUPO_DIARIO, "Consultar só as intercorrências do Diário de bordo (sem demandas, nível de serviço nem ABS)."),
        # Chat interno (13/nov/2026, Etapa 1): canais por Unidade. Valores iniciais editáveis em Perfis e Permissões.
        _permission("chat.usar", GRUPO_CHAT, "Usar o Chat: ler e escrever nos canais das Unidades a que a pessoa está vinculada."),
        _permission("chat.administrar", GRUPO_CHAT, "Administrar os canais do Chat (criar, renomear, desativar e definir quem envia).", critical=True),
        # Canais pela liderança (V089, 07/dez/2026): só nas Unidades da pessoa e com o Chat ligado nelas.
        _permission("chat.canais.criar", GRUPO_CHAT, "Criar canal."),
        _permission("chat.canais.proprios", GRUPO_CHAT, "Editar e arquivar os canais que criou."),
        # Moderação (V094, 13/dez/2026): aba Conversas em Tecnologia > Chat. Só o Administrador começa com elas.
        _permission("chat.exportar", GRUPO_CHAT, "Exportar conversas do Chat (CSV ou TXT), com registro na Auditoria.", critical=True),
        _permission("chat.moderar", GRUPO_CHAT, "Ver conversas do Chat, editar e excluir mensagens e fechar canais.", critical=True),
        # Painel (14/nov/2026): visão analítica por módulo e operação. A Tecnologia monta cada painel (métricas, forma, quem vê);
        # cada bloco ainda exige a permissão de base do módulo de origem (o painel não abre dado que a pessoa não podia ver).
        _permission("sessao.painel.acessar", "Sessões", "Acessar a sessão Painel."),
        _permission("painel.visualizar", GRUPO_PAINEL, "Ver os painéis liberados para o seu perfil, nas operações a que você tem acesso."),
        _permission("painel.configurar", GRUPO_PAINEL, "Criar e editar painéis: métricas, forma de mostrar, ordem, atualização e quem pode ver.", critical=True),
        # Relatórios e Históricos: a sessão (abre a página) e uma permissão por relatório.
        _permission("sessao.relatorios.acessar", "Sessões", "Acessar a sessão Relatórios e Históricos."),
        *(_permission(chave, GRUPO_RELHUB, descricao, critical=critica) for chave, descricao, _base, critica in RELATORIOS_HUB),
    )
}


OPERATIONAL_SELECTION_PERMISSIONS = {
    "inicio.visualizar",
    "dashboard.visualizar",
    "notificacoes.visualizar",
    "vagas.visualizar",
    "processos.visualizar",
    "candidatos.visualizar",
    "candidatos.criar",
    "candidatos.editar",
    "candidatos.editar_basico",
    "candidatos.avaliar_curriculo",
    "candidatos.baixar_curriculo",
    "candidatos.consultar_historico",
    "candidatos.mover_etapa",
    "candidatos.aprovar_operacional",
    "candidatos.eliminar",
    "entrevistas.visualizar",
    "entrevistas.criar",
    "entrevistas.editar",
    "entrevistas.cancelar",
    "entrevistas.marcar_presenca",
    "provas.visualizar",
    "provas.enviar",
    "provas.corrigir",
    "documentos.visualizar",
    "documentos.solicitar",
    "documentos.marcar_recebido",
    "emails.enviar_modelo",
    "operacoes.visualizar",
    "mural.visualizar",
}


DOCUMENTATION_PERMISSIONS = {
    "documentos.visualizar",
    "documentos.solicitar",
    "documentos.marcar_recebido",
    "documentos.validar",
    "documentos.recusar",
    "documentos.reenvio",
    "candidatos.editar_admissional",
    "lgpd.visualizar",
    "lgpd.registrar_solicitacao",
    "relatorios.visualizar",
    "relatorios.exportar",
    "onedrive.visualizar",
    "onedrive.upload",
}


ROLE_PERMISSIONS: dict[str, set[str]] = {
    ROLE_INTERN: set(OPERATIONAL_SELECTION_PERMISSIONS),
    ROLE_DP: set(OPERATIONAL_SELECTION_PERMISSIONS) | set(DOCUMENTATION_PERMISSIONS),
    ROLE_MANAGER: {
        "inicio.visualizar",
        "dashboard.visualizar",
        "notificacoes.visualizar",
        "vagas.visualizar",
        "vagas.solicitar_abertura",
        "vagas.criar",
        "vagas.editar_limitado",
        "vagas.pausar",
        "vagas.encerrar",
        "vagas.cancelar",
        "processos.visualizar",
        "candidatos.visualizar",
        "candidatos.avaliar_curriculo",
        "candidatos.baixar_curriculo",
        "candidatos.consultar_historico",
        "candidatos.mover_etapa",
        "candidatos.aprovar_operacional",
        "candidatos.aprovar_final",
        "candidatos.eliminar",
        "candidatos.reverter_eliminacao",
        "entrevistas.visualizar",
        "entrevistas.criar",
        "entrevistas.editar",
        "entrevistas.cancelar",
        "entrevistas.avaliar",
        "provas.visualizar",
        "emails.enviar_modelo",
        "relatorios.visualizar",
        "relatorios.exportar",
        "lgpd.visualizar",
        "onedrive.visualizar",
        "operacoes.visualizar",
        "mural.visualizar",
        # Prompt.txt (rodada 06/set/2026): Gestor precisa ver e criar
        # treinamentos na Central de Treinamentos — faltava por completo
        # (achado da auditoria em docs/central-treinamentos/00-auditoria-inicial.md §3).
        "onboarding.visualizar",
        "onboarding.criar",
        "onboarding.gerenciar",
    },
    ROLE_RH: set(OPERATIONAL_SELECTION_PERMISSIONS)
    | {
        "candidatos.aprovar_final",
        "candidatos.reverter_eliminacao",
        "entrevistas.avaliar",
        "provas.criar",
        "provas.editar",
        "relatorios.visualizar",
        "relatorios.exportar",
        "notificacoes.configurar",
        "politicas.visualizar",
        "politicas.editar",
        "calendario.visualizar",
        "calendario.editar",
        "onboarding.visualizar",
        "onboarding.editar",
        "onboarding.criar",
        "onboarding.gerenciar",
        "documentos_templates.visualizar",
        "documentos_templates.editar",
        "fit_cultural.visualizar",
        "fit_cultural.editar",
        "provas.questoes_criar",
        "provas.questoes_editar",
        "provas.questoes_excluir",
        "onedrive.visualizar",
        "onedrive.upload",
        "onedrive.excluir",
        "emails.enviar_livre",
        "emails.configurar_modelos",
        "mural.criar",
        "mural.editar",
        "mural.excluir",
    },
    ROLE_CANDIDATE: set(),
    ROLE_ADMIN: set(PERMISSION_DEFINITIONS.keys()),
    ROLE_EMPLOYEE: {
        "inicio.visualizar",
        "notificacoes.visualizar",
        "onboarding.visualizar",
        # Promt.txt (app mobile "Conecta App"): colaborador conclui os
        # próprios módulos, nunca os de terceiros (auto-escopo na rota).
        "onboarding.concluir_proprio",
        "mural.visualizar",
    },
    # Correções.txt (22/set/2026): o Operador volta a acessar a Central de
    # Treinamentos, mas só como autoatendimento dos PRÓPRIOS treinamentos
    # atribuídos (mesmo nível do ROLE_EMPLOYEE acima) — sem onboarding.criar/
    # editar/gerenciar, que ficam exclusivos de quem administra a área. A
    # sessão-mestra "treinamentos" volta a ser concedida automaticamente pelo
    # loop de SESSION_MODULES logo abaixo. O front-end (Início por sessões e
    # app-treinamento-colaborador) só mostra a div/tela quando GET
    # /onboarding/meus-treinamentos devolve algum treinamento atribuído.
    ROLE_OPERATOR: {
        "inicio.visualizar",
        "notificacoes.visualizar",
        "mural.visualizar",
        "onboarding.visualizar",
        "onboarding.concluir_proprio",
    },
    ROLE_SUPERVISOR: {
        # Correções.txt (rodada 16/set/2026): visão do Supervisor é
        # obrigatoriamente a Central de Treinamentos — sem "inicio.visualizar"
        # nem "mural.visualizar" o topo do menu para de listar Início/Mural
        # (o link de Calendário já não era concedido a este perfil).
        "dashboard.visualizar",
        "notificacoes.visualizar",
        "candidatos.visualizar",
        "processos.visualizar",
        "entrevistas.visualizar",
        "entrevistas.marcar_presenca",
        "onboarding.visualizar",
        "onboarding.editar",
        "operacoes.visualizar",
    },
}


SCREEN_PERMISSIONS: dict[str, str] = {
    "screen-menu": "inicio.visualizar",
    "screen-email-inbox": "candidatos.criar",
    "screen-history": "candidatos.consultar_historico",
    "screen-process-create": "vagas.criar",
    "screen-processes": "vagas.visualizar",
    "screen-processes-open": "vagas.visualizar",
    "screen-processes-closed": "vagas.visualizar",
    "screen-process-decisions": "vagas.visualizar",
    "screen-candidates": "candidatos.visualizar",
    "screen-candidate-details": "candidatos.visualizar",
    "screen-candidate-pipeline": "candidatos.mover_etapa",
    "screen-process-details": "processos.visualizar",
    "screen-interviews": "entrevistas.visualizar",
    "screen-analysis-candidates": "relatorios.visualizar",
    "screen-talent-bank": "candidatos.visualizar",
    "screen-training": "onboarding.visualizar",
    "screen-training-trilhas": "onboarding.visualizar",
    "screen-training-mine": "onboarding.visualizar",
    "screen-training-assignments": "onboarding.visualizar",
    "screen-training-create": "onboarding.criar",
    "screen-training-manage": "onboarding.gerenciar",
    "screen-onedrive-files": "onedrive.visualizar",
    "screen-mural": "mural.visualizar",
    "screen-settings": "configuracoes.visualizar",
    "screen-settings-users": "usuarios.visualizar",
    "screen-settings-profiles": "configuracoes.visualizar",
    "screen-settings-logs": "logs.visualizar",
    "screen-settings-policies": "politicas.editar",
    "screen-settings-onboarding": "onboarding.editar",
    "screen-settings-document-templates": "documentos_templates.editar",
    "screen-settings-operations": "configuracoes.visualizar",
    "screen-settings-catalog": "configuracoes.visualizar",
    "screen-settings-administracao": "configuracoes.visualizar",
    "screen-provas-configuracao": "configuracoes.visualizar",
    "screen-generated-exams": "provas.visualizar",
    "screen-process-analytical-results": "provas.visualizar",
    "screen-config": "provas.enviar",
    "screen-candidate": "provas.enviar",
    "screen-exam": "provas.enviar",
    "screen-result": "provas.visualizar",
    "screen-thanks": "provas.enviar",
}


# ---------------------------------------------------------------------------
# Vertente Monitoria (promt.txt, rodada 20/set/2026)
# ---------------------------------------------------------------------------
# Permissões-base (escopo padrão) dos perfis na Central de Monitoria. Tudo é
# editável pelo Administrador em Perfis e Permissões; o que o docx chama de
# "conforme permissão" fica DESLIGADO por padrão.
_MONITORIA_READ = {"sessao.monitoria.acessar", "monitoria.visualizar", "monitoria.dashboard", "monitoria.relatorios", "monitoria.plano_acao_visualizar"}
_MONITORIA_ROLE_PERMISSIONS: dict[str, set[str]] = {
    # Gestor: leitura total + exportar (todas as operações; escopo aplicado no serviço).
    ROLE_MANAGER: _MONITORIA_READ | {"monitoria.exportar"},
    ROLE_SUPERVISOR: _MONITORIA_READ
    | {
        "inicio.visualizar",  # Início por sessões (Treinamentos + Monitorias)
        "monitoria.criar",
        "monitoria.feedback_aplicar",
        "monitoria.reanalisar",
        "monitoria.exportar",
        "monitoria.plano_acao",
        "monitoria.logs",
        "monitoria.equipes",
        "monitoria.usuarios",
        "operacoes.visualizar",
    },
    ROLE_QUALIDADE: _MONITORIA_READ
    | {
        "inicio.visualizar",
        "notificacoes.visualizar",
        "monitoria.criar",
        "monitoria.feedback_aplicar",
        "monitoria.exportar",
        "monitoria.plano_acao",
        "monitoria.usuarios",
        "operacoes.visualizar",
    },
    ROLE_CONTROL_DESK: _MONITORIA_READ
    | {
        "inicio.visualizar",
        "notificacoes.visualizar",
        "monitoria.exportar",
        "operacoes.visualizar",
    },
    # Correções.txt (21/set/2026): o Operador vê apenas "Minhas monitorias" e o histórico das
    # PRÓPRIAS monitorias — sem Dashboard nem Planos de ação.
    ROLE_OPERATOR: {
        "sessao.monitoria.acessar",
        "monitoria.visualizar",
        "monitoria.contestar",
    },
}
for _role_id, _perms in _MONITORIA_ROLE_PERMISSIONS.items():
    ROLE_PERMISSIONS.setdefault(_role_id, set()).update(_perms)

# V090 (07/dez/2026): Supervisor e Qualidade veem, criam, editam e lançam presença. Chaves próprias porque `onboarding.criar/
# editar` também abrem dados de processo seletivo. (perfil, chaves que começam ligadas); a V090 lê daqui.
CHAVES_TREINAMENTOS_V090 = ("treinamentos.visualizar", "treinamentos.criar", "treinamentos.editar", "treinamentos.presenca")
PERMISSOES_TREINAMENTOS_V090: tuple[tuple[str, tuple[str, ...]], ...] = (
    (ROLE_ADMIN, CHAVES_TREINAMENTOS_V090),
    (ROLE_SUPERVISOR, CHAVES_TREINAMENTOS_V090),
    # Qualidade não tinha a Central: recebe também o próprio autoatendimento (onboarding.visualizar sozinho = só o próprio).
    (ROLE_QUALIDADE, CHAVES_TREINAMENTOS_V090 + ("onboarding.visualizar", "onboarding.concluir_proprio", "sessao.treinamentos.acessar")),
)
for _role_id, _chaves in PERMISSOES_TREINAMENTOS_V090:
    ROLE_PERMISSIONS.setdefault(_role_id, set()).update(_chaves)
# Como as ações de treinamento passaram a exigir `treinamentos.*`, quem já tinha a chave antiga recebe a equivalente (no banco:
# mesma regra, em repositories/treinamentos_permissoes_schema.py). Operador/Candidato/Colaborador ficam de fora.
EQUIVALENCIAS_TREINAMENTOS_V090: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("onboarding.editar", CHAVES_TREINAMENTOS_V090),
    ("onboarding.criar", ("treinamentos.visualizar", "treinamentos.criar")),
    ("onboarding.gerenciar", ("treinamentos.visualizar",)),
)
PERFIS_SEM_EQUIVALENCIA_V090 = (ROLE_OPERATOR, ROLE_CANDIDATE, ROLE_EMPLOYEE)

# Sessões do Conecta (Perfis e Permissões: uma chave-mestra liga/desliga a
# sessão inteira para o nível). Perfis existentes recebem a chave das sessões
# em que já possuem alguma permissão (sem regressão de acesso); o Administrador
# ajusta depois.
SESSION_MODULES: dict[str, set[str]] = {
    "curriculos": {"Candidatos", "Vagas"},
    "processos": {"Processos", "Entrevistas", "Etapas e Trilhas"},
    "provas": {"Provas", "Fit Cultural"},
    "gestao": {"Relatórios", "Calendário"},
    "drive": {"OneDrive", "Documentos"},
    "treinamentos": {"Onboarding", "Treinamentos"},
    "equipe": {"Equipes"},
    "configuracoes": {"Configurações", "Usuários", "LGPD", "E-mails", "Templates de Documentos", "Central de Ajuda", "Logs", "Políticas"},
}
# O Supervisor trabalha em Treinamentos e Monitoria (promt.txt §3.3): as sessões de RH
# (Caixa de Currículos e Processos) não são liberadas por padrão; o Administrador pode ligar.
_SESSOES_NAO_PADRAO = {ROLE_SUPERVISOR: {"curriculos", "processos"}}
for _role_id, _perms in list(ROLE_PERMISSIONS.items()):
    if _role_id in (ROLE_ADMIN, ROLE_CANDIDATE):
        continue
    for _session_id, _modules in SESSION_MODULES.items():
        if _session_id in _SESSOES_NAO_PADRAO.get(_role_id, ()):
            continue
        if any(
            PERMISSION_DEFINITIONS[key].module in _modules
            for key in _perms
            if key in PERMISSION_DEFINITIONS
        ):
            _perms.add(f"sessao.{_session_id}.acessar")

# ---------------------------------------------------------------------------
# WFM — Turnos e Plantões (Fase 1, branch wfm)
# ---------------------------------------------------------------------------
# Perfis (decisões do RH): Gestor = "Gestor/RH"; Administrador = "Adm" (configuração,
# sem decisões operacionais); Control Desk = mesmas permissões do Supervisor.
_WFM_LEITURA = {"sessao.wfm.acessar", "wfm.escala.visualizar", "wfm.cadastros.visualizar"}
_WFM_EQUIPE = _WFM_LEITURA | {"wfm.escala.criar", "wfm.escala.editar", "wfm.escala.publicar", "wfm.escala.fechar", "wfm.presenca.lancar", "wfm.cadastros.editar"}
_WFM_ROLE_PERMISSIONS: dict[str, set[str]] = {
    ROLE_SUPERVISOR: set(_WFM_EQUIPE),
    ROLE_CONTROL_DESK: _WFM_EQUIPE | {"wfm.contratos.editar"},
    ROLE_QUALIDADE: set(_WFM_LEITURA),
    # Gestor/RH: sem lançamento de presença (Supervisor/Control Desk); publica com violação e corrige após fechamento.
    ROLE_MANAGER: _WFM_LEITURA
    | {"wfm.escala.editar", "wfm.escala.publicar", "wfm.escala.fechar", "wfm.escala.publicar_com_violacao", "wfm.escala.corrigir_fechada", "wfm.auditoria"},
    ROLE_OPERATOR: {"sessao.wfm.acessar", "wfm.escala.propria", "wfm.troca.visualizar", "wfm.troca.solicitar"},
}
# Trocas: aprovam/desfazem Supervisor, Control Desk e Gestor/RH (Adm não decide; Qualidade não vê).
for _papel in (ROLE_SUPERVISOR, ROLE_CONTROL_DESK, ROLE_MANAGER):
    _WFM_ROLE_PERMISSIONS[_papel] |= {"wfm.troca.visualizar", "wfm.troca.aprovar", "wfm.troca.desfazer"}
# Aprovação da escala antes de publicar: Gestor/RH e Supervisor (Control Desk só monta e envia).
for _papel in (ROLE_SUPERVISOR, ROLE_MANAGER):
    _WFM_ROLE_PERMISSIONS[_papel] |= {"wfm.escala.aprovar"}
# Setor de TI: Técnicos = Operador (própria escala + trocas); Analista de TI = Gestor de TI (monta, aprova a
# própria escala, publica com violação, fecha/corrige, cadastra tipos de escala, decide trocas).
WFM_PERFIS_PARTICIPANTES = frozenset({ROLE_OPERATOR, ROLE_TEC_JUNIOR, ROLE_TEC_PLENO, ROLE_TEC_SENIOR})
WFM_PERFIS_TI = frozenset({ROLE_TEC_JUNIOR, ROLE_TEC_PLENO, ROLE_TEC_SENIOR, ROLE_ANALISTA_TI})
for _papel in (ROLE_TEC_JUNIOR, ROLE_TEC_PLENO, ROLE_TEC_SENIOR):
    _WFM_ROLE_PERMISSIONS[_papel] = set(_WFM_ROLE_PERMISSIONS[ROLE_OPERATOR]) | {"inicio.visualizar", "notificacoes.visualizar"}
_WFM_ROLE_PERMISSIONS[ROLE_ANALISTA_TI] = (
    _WFM_EQUIPE
    | {"inicio.visualizar", "notificacoes.visualizar", "operacoes.visualizar","wfm.contratos.editar", "wfm.escala.publicar_com_violacao", "wfm.escala.corrigir_fechada", "wfm.escala.aprovar",
       "wfm.escala.propria",  # o Analista de TI também se inclui em escalas: tem a aba "Minhas escalas"
       "wfm.tipos_escala.editar", "wfm.troca.visualizar", "wfm.troca.aprovar", "wfm.troca.desfazer", "wfm.auditoria"}
)
# V078 (30/nov/2026): status de presença personalizados da operação. Valor inicial = quem administra os cadastros do WFM da
# Operação (Supervisor e Control Desk; o Administrador recebe o catálogo inteiro). O Analista de TI fica de fora do valor
# inicial pela regra D-10 (perfis de TI não ganham permissão nova de Operação); liga-se em Perfis e Permissões se preciso.
# (chave, descrição, crítica, perfis que começam com ela ligada). A V078 (repositories/wfm_schema_v078.py) lê daqui.
PERMISSOES_WFM_V078: tuple[tuple[str, str, bool, tuple[str, ...]], ...] = (
    ("wfm.presenca_status.editar", "Criar, editar, desativar e excluir os status de presença personalizados da operação (siglas da Presença).", True,
     (ROLE_ADMIN, ROLE_SUPERVISOR, ROLE_CONTROL_DESK)),
)
for _chave, _desc, _critica, _perfis in PERMISSOES_WFM_V078:
    for _perfil in _perfis:
        if _perfil != ROLE_ADMIN:  # o Administrador já tem o catálogo inteiro
            _WFM_ROLE_PERMISSIONS[_perfil] |= {_chave}
# V079 (01/dez/2026): restaurar escala excluída (janela de 15 dias). Valor inicial: só o Administrador (catálogo inteiro). Os perfis
# de TI ligam em Perfis e Permissões; além da chave, o servidor exige perfil da Tecnologia (`wfm_scope.pode_restaurar_escala`).
PERMISSOES_WFM_V079: tuple[tuple[str, str, bool, tuple[str, ...]], ...] = (
    ("wfm.escala.restaurar", "Restaurar uma escala excluída em até 15 dias (somente perfis da Tecnologia).", True, (ROLE_ADMIN,)),
)
# V081 (06/dez/2026): registrar Turnover (desligamento irreversível). Valor inicial: Supervisor (equipe) e Gestor/RH (operação); o
# Administrador recebe o catálogo inteiro. Além da chave, o servidor confere o escopo do operador (equipe/operação).
PERMISSOES_WFM_V081: tuple[tuple[str, str, bool, tuple[str, ...]], ...] = (
    ("wfm.turnover.registrar", "Registrar o Turnover (desligamento irreversível) de um operador na data informada: desativa o perfil e mantém o histórico.",
     True, (ROLE_ADMIN, ROLE_SUPERVISOR, ROLE_MANAGER)),
)
for _chave, _desc, _critica, _perfis in PERMISSOES_WFM_V081:
    for _perfil in _perfis:
        if _perfil != ROLE_ADMIN:
            _WFM_ROLE_PERMISSIONS[_perfil] |= {_chave}
# Relatórios (somente leitura): quem gere as escalas.
for _papel in (ROLE_SUPERVISOR, ROLE_CONTROL_DESK, ROLE_MANAGER, ROLE_ANALISTA_TI):
    _WFM_ROLE_PERMISSIONS[_papel] |= {"wfm.relatorios"}
# FASE DE TESTE do WFM: enquanto os participantes não forem liberados, a sessão Turnos e Plantões fica restrita a quem gere
# escalas (Control Desk, Supervisor, Gestor/RH, Analista de TI e Administrador). Operadores, Técnicos de TI e Qualidade não veem
# a aba e as rotas /wfm respondem 403 para eles. A liberação deixou de ser lida na importação: é decidida a cada uso por
# `services.acesso.wfm_participantes_liberado()` (configuração no banco, controlada por botão em Tecnologia; a variável de
# ambiente RH_WFM_LIBERAR_PARTICIPANTES, se definida, prevalece). ROLE_PERMISSIONS guarda o desenho COMPLETO; o filtro da fase
# de teste é aplicado na leitura (`get_role_permissions` / `aplicar_restricao_wfm_em_teste`).
WFM_PERFIS_EM_TESTE_FECHADO = frozenset({ROLE_OPERATOR, ROLE_QUALIDADE, ROLE_TEC_JUNIOR, ROLE_TEC_PLENO, ROLE_TEC_SENIOR})
for _role_id, _perms in _WFM_ROLE_PERMISSIONS.items():
    ROLE_PERMISSIONS.setdefault(_role_id, set()).update(_perms)
# Administrador: configuração geral + auditoria; sem decisões operacionais sobre a escala
# (editar/publicar/fechar/corrigir/presença). Reforçado também no servidor (wfm_scope).
WFM_PERMISSOES_OPERACIONAIS = frozenset(
    {
        "wfm.escala.criar",
        "wfm.escala.editar",
        "wfm.escala.publicar",
        "wfm.escala.publicar_com_violacao",
        "wfm.escala.fechar",
        "wfm.escala.corrigir_fechada",
        "wfm.escala.aprovar",
        "wfm.presenca.lancar",
        "wfm.troca.solicitar",
        "wfm.troca.aprovar",
        "wfm.troca.desfazer",
        "wfm.troca.visualizar",
        "wfm.escala.propria",  # Adm/Gestão não têm escala própria
    }
)
ROLE_PERMISSIONS[ROLE_ADMIN] -= WFM_PERMISSOES_OPERACIONAIS

# Modularização (decisão 2 do RH): todos os perfis de TI recebem a administração completa do Conecta, isto é, o que o
# Administrador pode nos módulos core e tecnologia (inclusive Perfis e Permissões, que vale para TODOS os módulos). Não recebem
# as permissões operacionais de RH/Operação do Administrador: a TI controla QUEM tem o quê, não opera esses módulos.
# O que cada perfil de TI já tinha no WFM (Escalas e Plantões da equipe) permanece. Montar/criar escala continua só com o Analista.
PERFIS_TI = (ROLE_TEC_JUNIOR, ROLE_TEC_PLENO, ROLE_TEC_SENIOR, ROLE_ANALISTA_TI)
PERMISSOES_ADMINISTRACAO_TI = frozenset(
    chave
    for chave in ROLE_PERMISSIONS[ROLE_ADMIN]
    if modulo_dono_padrao(chave, PERMISSION_DEFINITIONS[chave].module) in (MODULO_CORE, MODULO_TECNOLOGIA)
    and not chave.startswith("chamados.")  # Chamados tem seed próprio (abaixo); a V057 já aplicada não pode mudar
    and not chave.startswith("relhub.") and chave != "sessao.relatorios.acessar"  # Relatórios: só pelo que o perfil já tem (semente no fim)
    and not chave.startswith("treinamentos.")  # V090: a TI não ganha chave nova da Operação (a V057 já aplicada não muda)
    and not chave.startswith("chat.")  # Chat (core): chat.usar vem da semente própria (abaixo); chat.administrar fica só com o Administrador
    and chave not in ("painel.visualizar", "sessao.painel.acessar")  # Painel: a TI configura (painel.configurar), não assiste
)
for _papel in PERFIS_TI:
    ROLE_PERMISSIONS.setdefault(_papel, set()).update(PERMISSOES_ADMINISTRACAO_TI)

# Chamados (Suporte TI): valor inicial editável em Perfis e Permissões. Supervisor abre chamados e acompanha os da operação;
# a TI (que já recebe tudo de Tecnologia acima) atende, atribui e vê o dashboard; Administrador recebe o catálogo inteiro.
ROLE_PERMISSIONS.setdefault(ROLE_SUPERVISOR, set()).update({"chamados.abrir", "chamados.ver_operacao"})
for _papel in PERFIS_TI:
    ROLE_PERMISSIONS.setdefault(_papel, set()).update({"chamados.atender", "chamados.atribuir", "chamados.dashboard"})

# Controle de Equipes e Turnos: Supervisor gere a própria equipe; Control Desk e Gestor/RH consultam (escolhem o supervisor).
_EQUIPES_LEITURA = {"sessao.equipe.acessar", "equipes.controle.visualizar"}
ROLE_PERMISSIONS.setdefault(ROLE_SUPERVISOR, set()).update(_EQUIPES_LEITURA | {"equipes.membros.editar", "equipes.mural.publicar"})
# V076: valores iniciais da função Equipes (o Administrador já recebe o catálogo inteiro). Liga/desliga na tela Acessos.
# (chave, descrição, crítica, perfis que começam com ela ligada). A V076 (repositories/equipes_admin_schema.py) lê daqui.
PERMISSOES_EQUIPES_V076: tuple[tuple[str, str, bool, tuple[str, ...]], ...] = (
    ("equipes.visualizar", "Ver as equipes das operações (Tecnologia > Acessos > Equipes).", False,
     (ROLE_ADMIN, ROLE_CONTROL_DESK, ROLE_SUPERVISOR, ROLE_MANAGER, ROLE_QUALIDADE)),
    ("equipes.administrar", "Criar, editar e desativar equipes (nome, supervisor responsável, apoio).", True, (ROLE_ADMIN, ROLE_CONTROL_DESK)),
    ("equipes.mover", "Mover operadores entre equipes. O que está em aberto passa para o novo supervisor.", True,
     (ROLE_ADMIN, ROLE_CONTROL_DESK, ROLE_SUPERVISOR)),
    ("equipes.exportar", "Exportar a lista de equipes e operadores.", False, (ROLE_ADMIN, ROLE_CONTROL_DESK, ROLE_SUPERVISOR, ROLE_MANAGER)),
)
for _chave, _desc, _critica, _perfis in PERMISSOES_EQUIPES_V076:
    for _perfil in _perfis:
        ROLE_PERMISSIONS.setdefault(_perfil, set()).add(_chave)
for _papel in (ROLE_CONTROL_DESK, ROLE_MANAGER):
    ROLE_PERMISSIONS.setdefault(_papel, set()).update(_EQUIPES_LEITURA)

# Diário de bordo (D2, 08/nov/2026): Supervisor preenche; Gestor consulta, reabre e exporta; Qualidade só lê as intercorrências;
# Administrador recebe o catálogo inteiro (inclui `diario.administrar`). Técnicos de TI não veem o conteúdo (grupo é do módulo Operação).
ROLE_PERMISSIONS.setdefault(ROLE_SUPERVISOR, set()).update({"diario.visualizar", "diario.preencher", "diario.demandas.criar"})
ROLE_PERMISSIONS.setdefault(ROLE_MANAGER, set()).update({"diario.visualizar", "diario.reabrir", "diario.exportar"})
ROLE_PERMISSIONS.setdefault(ROLE_QUALIDADE, set()).update({"diario.intercorrencias"})
# Chave-mestra da sessão (liga/desliga em Perfis e Permissões): quem recebe alguma chave do diário recebe a sessão.
for _papel, _perms in ROLE_PERMISSIONS.items():
    if any(p.startswith("diario.") for p in _perms):
        _perms.add("sessao.diario.acessar")

# Chat interno (13/nov/2026): o Chat é do core (todos os módulos). Todo perfil interno, TI incluída, recebe `chat.usar`;
# Candidato fica de fora. Quem decide se aparece é a Unidade: a função "chat" começa DESLIGADA em todas e cada uma liga.
# Administrador recebe o catálogo inteiro (inclui `chat.administrar`).
for _papel, _perms in ROLE_PERMISSIONS.items():
    if _papel != ROLE_CANDIDATE:
        _perms.add("chat.usar")
# V089: criar canal e cuidar dos próprios começa ligado na liderança (o Administrador já recebe o catálogo inteiro).
PERMISSOES_CHAT_CANAIS = ("chat.canais.criar", "chat.canais.proprios")
for _papel in (ROLE_SUPERVISOR, ROLE_MANAGER, ROLE_CONTROL_DESK):
    ROLE_PERMISSIONS.setdefault(_papel, set()).update(PERMISSOES_CHAT_CANAIS)
# Painel (14/nov/2026): o Gestor assiste; a TI (via administração herdada, acima) e o Administrador configuram.
ROLE_PERMISSIONS.setdefault(ROLE_MANAGER, set()).update({"sessao.painel.acessar", "painel.visualizar"})

# Relatórios e Históricos: cada perfil recebe a chave do relatório SE já tem a permissão de base (nada some, nada novo aparece);
# quem recebe ao menos um relatório recebe também a sessão. Roda por último de propósito: não entra na administração herdada da TI.
# Operador, Candidato e Colaborador ficam de fora por decisão do RH: quem precisar libera em Perfis e Permissões.
for _papel, _perms in ROLE_PERMISSIONS.items():
    if _papel in (ROLE_OPERATOR, ROLE_CANDIDATE, ROLE_EMPLOYEE):
        continue
    _hub = {chave for chave, base in RELHUB_PERMISSAO_BASE.items() if base in _perms}
    if _hub:
        _perms.update(_hub | {"sessao.relatorios.acessar"})

SCREEN_PERMISSIONS.update(
    {
        "screen-monitoria": "monitoria.visualizar",
        "screen-monitoria-nova": "monitoria.criar",
        "screen-monitoria-feedback": "monitoria.feedback_aplicar",
        "screen-monitoria-contestacoes": "monitoria.reanalisar",
        "screen-monitoria-minhas": "monitoria.contestar",
        "screen-monitoria-dashboard": "monitoria.dashboard",
        "screen-monitoria-relatorios": "monitoria.relatorios",
        "screen-monitoria-planos": "monitoria.plano_acao_visualizar",
        "screen-monitoria-formularios": "monitoria.matriz",
        "screen-settings-monitoria": "monitoria.configurar",
        "screen-settings-monitoria-equipes": "monitoria.equipes",
        "screen-settings-monitoria-logs": "monitoria.logs",
    }
)

SCREEN_PERMISSIONS.update(
    {
        "screen-equipes-controle": "equipes.controle.visualizar",
        "screen-wfm": "wfm.escala.visualizar",
        "screen-wfm-minha-escala": "wfm.escala.propria",
        "screen-wfm-presenca": "wfm.presenca.lancar",
        "screen-wfm-relatorios": "wfm.relatorios",
        "screen-wfm-cadastros": "wfm.cadastros.visualizar",
        "screen-wfm-jornadas": "wfm.cadastros.visualizar",
        "screen-wfm-auditoria": "wfm.auditoria",
        "screen-wfm-trocas": "wfm.troca.visualizar",
        "screen-relatorios": "sessao.relatorios.acessar",
        "screen-wfm-painel": "relhub.wfm.painel",
        "screen-wfm-dia": "wfm.presenca.lancar",
        "screen-diario": "diario.visualizar",
        "screen-diario-historico": "diario.visualizar",
        "screen-diario-cadastros": "diario.administrar",
        "screen-painel": "painel.visualizar",
        "screen-settings-paineis": "painel.configurar",
    }
)


SETTINGS_CATALOGS: dict[str, dict[str, str]] = {
    "geral": {"table": "configuracoes_sistema", "label": "Geral"},
    "lgpd": {"table": "configuracoes_lgpd", "label": "LGPD e Retenção"},
    "motivos_eliminacao": {"table": "motivos_eliminacao", "label": "Motivos de eliminação"},
    "modelos_email": {"table": "modelos_email", "label": "Modelos de e-mail"},
    "etapas": {"table": "etapas", "label": "Etapas do processo"},
    "operacoes": {"table": "operacoes", "label": "Operações"},
}
# Correções.txt item 5: "Status dos candidatos", "Tipos de documentos",
# "Pacotes documentais", "Trilhas de avaliação", "Questões" e "Regras de
# notificação" foram removidos deste catálogo — auditoria confirmou que
# nenhum tinha código lendo essas tabelas fora deste próprio mecanismo
# genérico (o bootstrap simplesmente para de criar/tocar essas tabelas;
# dados existentes não são apagados fisicamente). "lgpd", "motivos_
# eliminacao", "modelos_email" e "etapas" continuam aqui (mesmas tabelas,
# mesmos endpoints) mas ganharam páginas dedicadas no frontend — ver
# apps/frontend/fonte/features/catalogo-dedicado/index.js — em vez do
# switcher interno de Operações.


def normalize_role_id(value: str | None) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return ""

    normalized = "".join(
        char
        for char in unicodedata.normalize("NFD", text)
        if unicodedata.category(char) != "Mn"
    )
    normalized = normalized.replace(" ", "_").replace("-", "_")

    aliases = {
        "estagiario": ROLE_INTERN,
        "estagiario_nivel_basico": ROLE_INTERN,
        "dp": ROLE_DP,
        "departamento_pessoal": ROLE_DP,
        "gestor": ROLE_MANAGER,
        "administrador": ROLE_ADMIN,
        "admin": ROLE_ADMIN,
        "rh": ROLE_RH,
        "candidato": ROLE_CANDIDATE,
        "funcionario": ROLE_EMPLOYEE,
        "colaborador": ROLE_EMPLOYEE,
        "supervisor": ROLE_SUPERVISOR,
        "operador": ROLE_OPERATOR,
        "analista": ROLE_RH,
        "qualidade": ROLE_QUALIDADE,
        "analista_de_qualidade": ROLE_QUALIDADE,
        "control_desk": ROLE_CONTROL_DESK,
        "controldesk": ROLE_CONTROL_DESK,
        "tecnico_junior": ROLE_TEC_JUNIOR,
        "tecnico_jr": ROLE_TEC_JUNIOR,
        "tecnico_pleno": ROLE_TEC_PLENO,
        "tecnico_senior": ROLE_TEC_SENIOR,
        "analista_ti": ROLE_ANALISTA_TI,
        "analista_de_ti": ROLE_ANALISTA_TI,
        "gestor_ti": ROLE_ANALISTA_TI,
        "gestor_de_ti": ROLE_ANALISTA_TI,
    }
    return aliases.get(normalized, normalized)


def get_role_definition(role_id: str | None) -> RoleDefinition:
    chave = normalize_role_id(role_id)
    if chave in ROLE_DEFINITIONS:
        do_banco = _perfis_banco().get(chave)  # nome/descrição trocados pela tela (Etapa 9)
        if do_banco and (do_banco["nome"] != ROLE_DEFINITIONS[chave].name or (do_banco["descricao"] and do_banco["descricao"] != ROLE_DEFINITIONS[chave].description)):
            return replace(ROLE_DEFINITIONS[chave], name=do_banco["nome"], description=do_banco["descricao"] or ROLE_DEFINITIONS[chave].description)
        return ROLE_DEFINITIONS[chave]
    novo = perfis_criados().get(chave)
    if novo:
        base = ROLE_DEFINITIONS.get(novo["funciona_como"], ROLE_DEFINITIONS[ROLE_ADMIN])
        return RoleDefinition(id=chave, name=novo["nome"], level=base.level, description=novo["descricao"] or base.description)
    return ROLE_DEFINITIONS[ROLE_ADMIN]


# V090: equivalências de Treinamentos, depois de todas as sementes (inclusive a da TI).
for _role_id, _perms in ROLE_PERMISSIONS.items():
    if _role_id not in PERFIS_SEM_EQUIVALENCIA_V090:
        for _base, _novas in EQUIVALENCIAS_TREINAMENTOS_V090:
            if _base in _perms:
                _perms.update(_novas)


# ── Perfis no banco (reestruturação, Etapa 9 — amostra aprovada em 21/nov/2026) ──────────────────────────────────────
# Os 15 perfis acima continuam no código (mesmo id). Perfis criados pela tela ficam em dbo.perfis (sistema = 0) e dizem
# como o Conecta os trata nas regras sobre a PESSOA (quem lidera equipe, quem é avaliado na Monitoria, quem entra na
# escala): ``funciona_como`` = um dos perfis do código. ``papel(perfil)`` devolve esse perfil do código; as regras que antes
# perguntavam "é Supervisor?" perguntam ``papel(x) == ROLE_SUPERVISOR``. Perfil do código "apagado" pela tela fica com
# ativo = 0 (o bootstrap não o recria) e some das listas.
import logging as _logging  # noqa: E402
import threading as _threading  # noqa: E402
import time as _time  # noqa: E402

_logger_perfis = _logging.getLogger(__name__)
_TTL_PERFIS = 30.0
_lock_perfis = _threading.Lock()
_cache_perfis: tuple[float, dict] | None = None
_carregador_perfis = None
PERFIS_FIXOS = frozenset({ROLE_ADMIN, ROLE_CANDIDATE})  # não podem ser apagados nem renomeados


def _ler_perfis_do_banco() -> dict:
    from .config import get_settings
    from .db import get_connection

    conn = get_connection(get_settings(), autocommit=True)
    try:
        cursor = conn.cursor()
        cursor.execute(
            "IF COL_LENGTH('dbo.perfis', 'funciona_como') IS NOT NULL "
            "SELECT id_perfil, nome, descricao, ativo, sistema, funciona_como FROM dbo.perfis"
        )
        linhas = cursor.fetchall() if cursor.description else []
    finally:
        conn.close()
    return {
        str(i).strip().lower(): {"nome": str(n or i), "descricao": str(d or ""), "ativo": bool(a), "sistema": bool(si), "funciona_como": normalize_role_id(f)}
        for i, n, d, a, si, f in linhas
    }


def _perfis_banco() -> dict:
    global _cache_perfis
    agora = _time.monotonic()
    atual = _cache_perfis
    if atual is not None and atual[0] > agora:
        return atual[1]
    with _lock_perfis:
        try:
            dados = (_carregador_perfis or _ler_perfis_do_banco)()
        except Exception as exc:  # noqa: BLE001 - sem banco: só os perfis do código
            _logger_perfis.info("Perfis do banco indisponíveis (%s); usando só os do código.", exc)
            dados = {}
        _cache_perfis = (agora + _TTL_PERFIS, dados)
        return dados


def invalidar_perfis() -> None:
    global _cache_perfis
    with _lock_perfis:
        _cache_perfis = None


def definir_carregador_perfis(carregador) -> None:
    """Só para testes: função que devolve {id: {nome, descricao, ativo, sistema, funciona_como}}."""
    global _carregador_perfis
    _carregador_perfis = carregador
    invalidar_perfis()


def perfis_criados() -> dict[str, dict]:
    """Perfis criados pela tela (ativos), com ``funciona_como`` válido."""
    return {
        i: d for i, d in _perfis_banco().items()
        if not d["sistema"] and d["ativo"] and i not in ROLE_DEFINITIONS and d["funciona_como"] in ROLE_DEFINITIONS
    }


def perfil_removido(role_id: str | None) -> bool:
    """Perfil do código "apagado" pela tela (ativo = 0 no banco)."""
    d = _perfis_banco().get(normalize_role_id(role_id))
    return bool(d) and normalize_role_id(role_id) in ROLE_DEFINITIONS and not d["ativo"]


def papel(role_id: str | None) -> str:
    """Perfil do código com que este perfil funciona (o próprio, para os 15 do código)."""
    chave = normalize_role_id(role_id)
    if chave in ROLE_DEFINITIONS:
        return chave
    novo = perfis_criados().get(chave)
    return novo["funciona_como"] if novo else chave


def perfis_com_papel(*papeis: str) -> tuple[str, ...]:
    """Todos os perfis (do código e criados) que funcionam como algum destes. Para filtros SQL ``perfil_id IN (...)``."""
    alvo = set(papeis)
    return tuple(sorted(alvo | {i for i, d in perfis_criados().items() if d["funciona_como"] in alvo}))


def perfis_ativos() -> list[RoleDefinition]:
    """Perfis que aparecem nas listas: os do código (menos ocultos e apagados) e os criados."""
    lista = [r for r in ROLE_DEFINITIONS.values() if not perfil_removido(r.id)]
    return lista + [get_role_definition(i) for i in perfis_criados()]


def perfil_existe(role_id: str | None) -> bool:
    chave = normalize_role_id(role_id)
    return (chave in ROLE_DEFINITIONS and not perfil_removido(chave)) or chave in perfis_criados()


def wfm_participantes_liberado() -> bool:
    """Ponto único de leitura da liberação do WFM para Operador/Técnico/Qualidade (ver services/acesso.py)."""
    from .services.acesso import wfm_participantes_liberado as _liberado

    return _liberado()


def aplicar_restricao_wfm_em_teste(role_id: str | None, permissions) -> list[str]:
    """Na fase de teste do WFM, tira as permissões WFM de Operador/Técnico/Qualidade MESMO que estejam gravadas no banco
    (`perfil_permissoes`, semeado em rodadas anteriores) ou dentro de um token antigo. Não faz nada quando o WFM está liberado."""
    lista = list(permissions or [])
    if papel(role_id) not in WFM_PERFIS_EM_TESTE_FECHADO or wfm_participantes_liberado():
        return lista
    return [p for p in lista if not (p.startswith("wfm.") or p == "sessao.wfm.acessar")]


def get_role_permissions(role_id: str | None) -> set[str]:
    # Perfil criado pela tela: as permissões gravadas no banco valem (copiadas na criação); sem elas, as do perfil base.
    base = papel(role_id)
    return set(aplicar_restricao_wfm_em_teste(base, ROLE_PERMISSIONS.get(base, set())))


def is_known_permission(permission: str | None) -> bool:
    return str(permission or "").strip() in PERMISSION_DEFINITIONS


def is_critical_permission(permission: str | None) -> bool:
    definition = PERMISSION_DEFINITIONS.get(str(permission or "").strip())
    return bool(definition and definition.critical)


def sanitize_permissions(permissions: list[str] | set[str] | tuple[str, ...] | None) -> set[str]:
    return {
        item
        for item in (str(value or "").strip() for value in (permissions or []))
        if item in PERMISSION_DEFINITIONS
    }
