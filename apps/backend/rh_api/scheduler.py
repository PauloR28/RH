from __future__ import annotations

import logging

from .areas import PROCESSOS, SUPORTE_TI, TREINAMENTOS, area_ativa
from .config import Settings

logger = logging.getLogger(__name__)


def _run_inactivity_reminder_job(settings: Settings) -> None:
    """Executado periodicamente pelo APScheduler dentro do próprio processo
    do backend (roadmap: "Lembretes e alertas automáticos"). Cria sua
    própria conexão/repositório a cada execução (não compartilha estado com
    requests HTTP) e nunca deixa uma exceção escapar — um job de background
    que derruba o processo do backend seria pior do que simplesmente pular
    uma execução.
    """
    try:
        # Import tardio para não acoplar o módulo do scheduler ao restante do
        # backend antes de sabermos que o job realmente vai rodar.
        from .repositories import DatabaseRepository

        repository = DatabaseRepository(settings)
        resultado = repository.run_scheduled_inactivity_reminders()
        logger.info("Job agendado de lembretes de inatividade executado: %s", resultado)
    except Exception:  # pragma: no cover - blindagem defensiva do job agendado
        logger.exception("Falha ao executar o job agendado de lembretes de inatividade.")


def _run_training_call_escalation_job(settings: Settings) -> None:
    """Escalonamento por chamada pendente da Central de Treinamentos (Prompt.txt,
    rodada 06/set/2026 — ver docs/central-treinamentos/01-plano-tecnico.md §6):
    3 dias sem chamada salva notifica RH/Gestor/ADM, 5 dias encerra a sessão
    automaticamente. Mesmo padrão defensivo do job de lembretes acima."""
    try:
        from .repositories import DatabaseRepository

        repository = DatabaseRepository(settings)
        resultado = repository.run_training_call_escalation()
        logger.info("Job agendado de escalonamento de chamada de treinamento executado: %s", resultado)
    except Exception:  # pragma: no cover - blindagem defensiva do job agendado
        logger.exception("Falha ao executar o job agendado de escalonamento de chamada de treinamento.")


def _run_monitoria_sla_job(settings: Settings) -> None:
    """SLAs da Monitoria (promt.txt §5.9): confirma automaticamente após 48h sem
    manifestação do operador, anula após 72h sem reanálise e conta feedbacks
    vencidos. Idempotente (ver mon_processar_slas). Mesma blindagem dos demais jobs."""
    try:
        from .repositories import DatabaseRepository

        resultado = DatabaseRepository(settings).mon_processar_slas()
        logger.info("Job de SLA da Monitoria executado: %s", resultado)
    except Exception:  # pragma: no cover - blindagem defensiva do job agendado
        logger.exception("Falha ao executar o job de SLA da Monitoria.")


def _run_chamados_prazos_job(settings: Settings) -> None:
    """Chamados (Suporte TI), a cada 15 min: encerra Resolvidos sem validação no prazo, avisa SLA estourado/prestes a
    vencer e remove anexos apagados há mais que a retenção. Idempotente; mesma blindagem dos demais jobs."""
    try:
        from .repositories import DatabaseRepository

        resultado = DatabaseRepository(settings).ch_processar_prazos()
        logger.info("Job de prazos dos Chamados executado: %s", resultado)
    except Exception:  # pragma: no cover - blindagem defensiva do job agendado
        logger.exception("Falha ao executar o job de prazos dos Chamados.")


def _run_log_archive_job(settings: Settings) -> None:
    """Compacta em ZIP e remove do banco os logs do sistema mais antigos que a retenção
    (Correções.txt 21/set/2026). Só remove depois de gravar e conferir o ZIP; os logs
    imutáveis da Monitoria ficam de fora. Mesma blindagem dos demais jobs."""
    try:
        from .repositories import DatabaseRepository
        from .services.log_archiver import arquivar_logs

        repository = DatabaseRepository(settings)
        resultado = arquivar_logs(repository._connect, settings)
        logger.info("Job de arquivamento de logs executado: %s", resultado)
    except Exception:  # pragma: no cover - blindagem defensiva do job agendado
        logger.exception("Falha ao executar o job de arquivamento de logs.")


def _run_lgpd_retention_job(settings: Settings) -> None:
    """Retenção LGPD de candidatos (Correções 27/set/2026). Só faz algo se a
    retenção estiver ATIVA em Configurações > LGPD e Retenção; blindado como
    os demais jobs."""
    try:
        from .repositories import DatabaseRepository

        resultado = DatabaseRepository(settings).executar_lgpd_retencao()
        logger.info("Job de retenção LGPD executado: %s", resultado)
    except Exception:  # pragma: no cover - blindagem defensiva do job agendado
        logger.exception("Falha ao executar o job de retenção LGPD.")


def _run_chat_retencao_job(settings: Settings) -> None:
    """Chat interno, Etapa 7: apaga as mensagens mais antigas que o prazo de guarda, depois de gravá-las (sem anexos)
    num ZIP de chat-arquivo, que entra no backup. Mesma blindagem dos demais jobs."""
    try:
        from .repositories import DatabaseRepository

        resultado = DatabaseRepository(settings).chat_executar_retencao()
        logger.info("Job de prazo de guarda do Chat executado: %s", resultado)
    except Exception:  # pragma: no cover - blindagem defensiva do job agendado
        logger.exception("Falha ao executar o job de prazo de guarda do Chat.")


def _run_inatividade_job(settings: Settings) -> None:
    """Política de inatividade (Configurações › Segurança, Etapa 7b): bloqueia e exclui quem ficou sem acesso.
    Só age com a política ligada; blindado como os demais jobs."""
    try:
        from .repositories import DatabaseRepository
        from .services import inatividade

        inatividade.executar(DatabaseRepository(settings))
    except Exception:  # pragma: no cover - blindagem defensiva do job agendado
        logger.exception("Falha ao executar a política de inatividade.")


def _run_resumo_ti_job(settings: Settings) -> None:
    """Resumo do dia dos avisos de segurança ao TI (Notificações › Avançada, 26/nov/2026). Envia uma vez por dia, no
    horário escolhido na tela."""
    try:
        from .repositories import DatabaseRepository
        from .services import notificacao_ti

        notificacao_ti.enviar_resumo_se_hora(DatabaseRepository(settings))
    except Exception:  # pragma: no cover - blindagem defensiva do job agendado
        logger.exception("Falha ao enviar o resumo do dia ao TI.")


def start_scheduler(settings: Settings):
    """Inicia um `BackgroundScheduler` (APScheduler) com o job periódico de
    lembretes/alertas automáticos, se a biblioteca estiver disponível e a
    automação estiver habilitada.

    Infraestrutura leve e opcional/degradável (CLAUDE.md): se o APScheduler
    não estiver instalado, ou falhar ao iniciar por qualquer motivo, o
    restante do backend deve continuar funcionando normalmente — apenas os
    lembretes automáticos ficam indisponíveis, registrado em log.

    Retorna a instância do scheduler (para ser desligada no shutdown) ou
    `None` quando o scheduler não pôde ser iniciado.
    """
    if not getattr(settings, "scheduler_enabled", True):
        logger.info("Scheduler de lembretes automáticos desativado por configuração (RH_SCHEDULER_ENABLED).")
        return None

    try:
        from apscheduler.schedulers.background import BackgroundScheduler
    except ImportError:
        logger.warning(
            "APScheduler não está instalado; lembretes e alertas automáticos ficarão "
            "indisponíveis (o restante do backend continua funcionando normalmente). "
            "Instale a dependência 'apscheduler' para habilitar."
        )
        return None

    try:
        interval_hours = max(1, int(getattr(settings, "scheduler_inactivity_interval_hours", 1) or 1))
        scheduler = BackgroundScheduler(timezone="UTC")
        if area_ativa(PROCESSOS):
            scheduler.add_job(
                _run_inactivity_reminder_job,
                trigger="interval",
                hours=interval_hours,
                args=(settings,),
                id="lembretes_inatividade_processos",
                replace_existing=True,
                coalesce=True,
                max_instances=1,
            )
        if area_ativa(TREINAMENTOS):
            scheduler.add_job(
                _run_training_call_escalation_job,
                trigger="interval",
                hours=1,
                args=(settings,),
                id="escalonamento_chamada_treinamento",
                replace_existing=True,
                coalesce=True,
                max_instances=1,
            )
        scheduler.add_job(
            _run_monitoria_sla_job,
            trigger="interval",
            minutes=5,
            args=(settings,),
            id="sla_monitoria",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
        if area_ativa(SUPORTE_TI):
            scheduler.add_job(
                _run_chamados_prazos_job,
                trigger="interval",
                minutes=15,
                args=(settings,),
                id="prazos_chamados",
                replace_existing=True,
                coalesce=True,
                max_instances=1,
            )
        scheduler.add_job(
            _run_log_archive_job,
            trigger="cron",
            hour=6,  # 03:00 no horário de Brasília (o scheduler roda em UTC): fora do expediente
            minute=0,
            args=(settings,),
            id="arquivamento_logs",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
        scheduler.add_job(
            _run_lgpd_retention_job,
            trigger="cron",
            hour=6,  # 03:30 no horário de Brasília (UTC-3), depois do arquivamento de logs
            minute=30,
            args=(settings,),
            id="retencao_lgpd",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
        scheduler.add_job(
            _run_chat_retencao_job,
            trigger="cron",
            hour=4,  # 01:00 no horário de Brasília (UTC-3): o ZIP do dia já entra no backup das 02:00
            minute=0,
            args=(settings,),
            id="retencao_chat",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
        scheduler.add_job(
            _run_inatividade_job,
            trigger="cron",
            hour=7,  # 04:00 no horário de Brasília (UTC-3), depois da retenção LGPD
            minute=0,
            args=(settings,),
            id="politica_inatividade",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
        scheduler.add_job(
            _run_resumo_ti_job,
            trigger="interval",
            minutes=15,
            args=(settings,),
            id="resumo_seguranca_ti",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
        scheduler.start()
        logger.info(
            "Scheduler de lembretes automáticos iniciado (verificação a cada %s hora(s)).",
            interval_hours,
        )
        return scheduler
    except Exception:
        logger.exception(
            "Falha ao iniciar o scheduler de lembretes automáticos; o restante do backend "
            "continua funcionando normalmente."
        )
        return None


def stop_scheduler(scheduler) -> None:
    if scheduler is None:
        return
    try:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler de lembretes automáticos encerrado.")
    except Exception:  # pragma: no cover - blindagem defensiva no shutdown
        logger.exception("Falha ao encerrar o scheduler de lembretes automáticos.")
