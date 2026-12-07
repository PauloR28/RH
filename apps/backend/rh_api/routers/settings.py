from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import Response

from ..auth import AuthenticatedUser
from ..dependencies import audit_action, get_current_user, get_repository, require_permissions
from ..rbac import ACCESS_DENIED_MESSAGE, ROLE_ADMIN, normalize_role_id
from ..repositories import DatabaseRepository
from ..schemas.auth import DecideEmailChangeRequest
from ..schemas.common import SuccessResponse
from ..schemas.modulos import ModulosValoresRequest
from ..schemas.security import (
    ConfigurationItemRequest,
    LgpdRequestCreate,
    LgpdRetencaoConfigRequest,
    LgpdRetencaoExecutarRequest,
    NotificationAutomationSettingsRequest,
    PerfilEdicaoRequest,
    PerfilNovoRequest,
    QuickTrainingUserCreateRequest,
    RolePermissionsUpdateRequest,
    TelaInicialConfigRequest,
    UserCreateRequest,
    UserMfaRequirementRequest,
    UserPasswordRequest,
    UserStatusRequest,
    UserUpdateRequest,
)
from ..services import acesso_cache, modulos_pessoa
from ..services.http_cache import aplicar_cache_http


def _require_catalog_write_access(tipo: str, user: AuthenticatedUser) -> None:
    """Correções.txt (24/set/2026, item 11): `operacoes.editar` só libera escrita
    no catálogo "operacoes" — as demais gavetas (etapas, motivos_eliminacao etc.)
    continuam exigindo a permissão ampla `configuracoes.editar`, senão um perfil
    com acesso só a Operações poderia editar qualquer catálogo pela mesma rota
    genérica /catalog/{tipo}."""
    if user.has_permission("configuracoes.editar"):
        return
    if tipo == "operacoes" and user.has_permission("operacoes.editar"):
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=ACCESS_DENIED_MESSAGE)


router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/security/roles", dependencies=[Depends(require_permissions("configuracoes.visualizar"))])
def get_roles(repository: DatabaseRepository = Depends(get_repository)):
    return repository.list_roles()


# Etapa 9 (21/nov/2026): janela Perfis da tela Acessos. Criar copia permissões, alcance, Início e módulos de outro perfil.
@router.post("/security/roles", dependencies=[Depends(require_permissions("configuracoes.editar"))])
def create_role(
    payload: PerfilNovoRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    resultado = repository.create_role(payload.model_dump(), actor=user)
    audit_action(repository, user, modulo="Acessos", acao="criar_perfil", entidade="perfil", entidade_id=resultado["id"], valor_novo={**payload.model_dump(), "id": resultado["id"]})
    return resultado


@router.put("/security/roles/{id_perfil}", dependencies=[Depends(require_permissions("configuracoes.editar"))])
def update_role(
    id_perfil: str,
    payload: PerfilEdicaoRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    resultado = repository.update_role(id_perfil, payload.model_dump(), actor=user)
    audit_action(repository, user, modulo="Acessos", acao="editar_perfil", entidade="perfil", entidade_id=id_perfil, valor_novo=payload.model_dump())
    return resultado


@router.delete("/security/roles/{id_perfil}", dependencies=[Depends(require_permissions("configuracoes.editar"))])
def delete_role(
    id_perfil: str,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    resultado = repository.delete_role(id_perfil, actor=user)
    audit_action(repository, user, modulo="Acessos", acao="apagar_perfil", entidade="perfil", entidade_id=id_perfil, valor_novo=resultado)
    return resultado


@router.get("/security/permissions", dependencies=[Depends(require_permissions("configuracoes.visualizar"))])
def get_permissions(repository: DatabaseRepository = Depends(get_repository)):
    return repository.list_permissions()


@router.put(
    "/security/roles/{id_perfil}/permissions",
    dependencies=[Depends(require_permissions("configuracoes.editar"))],
)
def update_role_permissions(
    id_perfil: str,
    payload: RolePermissionsUpdateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    resultado = repository.update_role_permissions(id_perfil, payload.model_dump(), actor=user)
    acesso_cache.invalidar()  # vale já no próximo pedido, sem relogin
    return resultado


@router.get("/tela-inicial", dependencies=[Depends(require_permissions("configuracoes.visualizar"))])
def list_tela_inicial_perfis(repository: DatabaseRepository = Depends(get_repository)):
    """Configuração dos blocos da tela inicial de todos os perfis."""
    return repository.list_tela_inicial_perfis()


@router.get("/tela-inicial/minha")
def get_minha_tela_inicial(
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    """Blocos da tela inicial do perfil do usuário logado (o front ainda aplica
    a permissão de cada bloco)."""
    return repository.get_tela_inicial_perfil(user.perfil)


@router.put("/tela-inicial/{id_perfil}", dependencies=[Depends(require_permissions("configuracoes.editar"))])
def save_tela_inicial_perfil(
    id_perfil: str,
    payload: TelaInicialConfigRequest,
    modulo: str = "rh",
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    """Salva o Início de UM módulo (rh, operacao ou tecnologia) do perfil; os outros módulos ficam como estavam."""
    result = repository.save_tela_inicial_perfil(id_perfil, payload.model_dump(), actor=user.username, modulo=modulo)
    parte = (result.get("modulos") or {}).get(modulo) or {}
    audit_action(
        repository,
        user,
        modulo="Configurações",
        acao="configurar_tela_inicial_perfil",
        entidade="perfil",
        entidade_id=id_perfil,
        valor_novo={"modulo": modulo, "blocos": parte.get("blocos"), "atalhos_ocultos": parte.get("atalhos_ocultos")},
    )
    return result


@router.get("/users", dependencies=[Depends(require_permissions("usuarios.visualizar"))])
def get_users(
    search: str = Query(default=""),
    perfil: str = Query(default=""),
    status_usuario: str = Query(default=""),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.list_system_users(search=search, perfil=perfil, status_usuario=status_usuario)


@router.post("/users", dependencies=[Depends(require_permissions("usuarios.criar"))])
def create_user(
    payload: UserCreateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.create_system_user(payload.model_dump(), actor=user)


@router.get("/users/bulk/template", dependencies=[Depends(require_permissions("usuarios.criar"))])
def baixar_modelo_usuarios_em_massa(
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return Response(
        content=repository.usuarios_massa_modelo(user),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="modelo-cadastro-usuarios.xlsx"'},
    )


@router.post("/users/bulk", dependencies=[Depends(require_permissions("usuarios.criar"))])
async def cadastrar_usuarios_em_massa(
    request: Request,
    arquivo: UploadFile = File(...),
    confirmar: bool = Form(default=False),
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    """Prévia (confirmar=false) ou criação (confirmar=true) dos usuários de uma planilha; linhas incompletas são ignoradas."""
    conteudo = await arquivo.read(2 * 1024 * 1024 + 1)
    return repository.usuarios_massa_processar(user, conteudo, confirmar=confirmar, ip=request.client.host if request.client else "")


@router.post("/users/quick", dependencies=[Depends(require_permissions("usuarios.criar"))])
def create_quick_training_user(
    payload: QuickTrainingUserCreateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.create_quick_training_user(payload.model_dump(), actor=user)


@router.put("/users/{id_usuario}", dependencies=[Depends(require_permissions("usuarios.editar"))])
def update_user(
    id_usuario: int,
    payload: UserUpdateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.update_system_user(id_usuario, payload.model_dump(), actor=user)


@router.post("/users/{id_usuario}/password", dependencies=[Depends(require_permissions("usuarios.redefinir_senha"))])
def reset_user_password(
    id_usuario: int,
    payload: UserPasswordRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.reset_system_user_password(id_usuario, payload.model_dump(), actor=user)


@router.post(
    "/users/{id_usuario}/mfa/reset",
    dependencies=[Depends(require_permissions("usuarios.redefinir_senha"))],
)
def reset_user_mfa(
    id_usuario: int,
    justificativa: str = Query(default=""),
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.reset_user_mfa(
        id_usuario,
        actor=user,
        reason=justificativa,
    )


@router.get(
    "/users/{id_usuario}/mfa",
    dependencies=[Depends(require_permissions("usuarios.redefinir_senha"))],
)
def get_user_mfa(
    id_usuario: int,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mfa_situacao_para_ti(id_usuario, actor=user)


@router.post(
    "/users/{id_usuario}/mfa/exigencia",
    dependencies=[Depends(require_permissions("usuarios.redefinir_senha"))],
)
def set_user_mfa_requirement(
    id_usuario: int,
    payload: UserMfaRequirementRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.set_user_mfa_requirement(
        id_usuario, payload.exigencia, actor=user, reason=payload.justificativa
    )


@router.post("/users/{id_usuario}/status")
def set_user_status(
    id_usuario: int,
    payload: UserStatusRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    action = (payload.acao or "").strip().lower()
    required_permission = {
        "ativar": "usuarios.ativar",
        "desativar": "usuarios.desativar",
        "bloquear": "usuarios.bloquear",
        "desbloquear": "usuarios.desbloquear",
    }.get(action, "usuarios.editar")
    if not user.has_permission(required_permission):
        from ..dependencies import ensure_user_permission

        ensure_user_permission(user, required_permission, repository=repository)
    return repository.set_system_user_status(id_usuario, payload.model_dump(), actor=user)


@router.delete("/users/{id_usuario}", dependencies=[Depends(require_permissions("usuarios.excluir"))])
def delete_user(
    id_usuario: int,
    justificativa: str = Query(default=""),
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.delete_system_user(id_usuario, actor=user, justificativa=justificativa)


@router.get(
    "/users/email-change-requests",
    dependencies=[Depends(require_permissions("usuarios.alterar_email"))],
)
def list_email_change_requests(repository: DatabaseRepository = Depends(get_repository)):
    return {"solicitacoes": repository.list_pending_email_change_requests()}


@router.post(
    "/users/email-change-requests/{id_solicitacao}/approve",
    dependencies=[Depends(require_permissions("usuarios.alterar_email"))],
)
def approve_email_change_request(
    id_solicitacao: int,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    result = repository.approve_email_change_request(id_solicitacao, decidido_por=user.username)
    audit_action(
        repository,
        user,
        modulo="Configurações",
        acao="aprovar_alteracao_email",
        entidade="solicitacao_alteracao_email",
        entidade_id=str(id_solicitacao),
    )
    return result


@router.post(
    "/users/email-change-requests/{id_solicitacao}/reject",
    dependencies=[Depends(require_permissions("usuarios.alterar_email"))],
)
def reject_email_change_request(
    id_solicitacao: int,
    payload: DecideEmailChangeRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    result = repository.reject_email_change_request(
        id_solicitacao, decidido_por=user.username, motivo=payload.motivo
    )
    audit_action(
        repository,
        user,
        modulo="Configurações",
        acao="rejeitar_alteracao_email",
        entidade="solicitacao_alteracao_email",
        entidade_id=str(id_solicitacao),
        valor_novo={"motivo": payload.motivo},
    )
    return result


@router.get("/audit-logs", dependencies=[Depends(require_permissions("logs.visualizar"))])
def get_audit_logs(
    limit: int = Query(default=100),
    modulo: str = Query(default=""),
    acao: str = Query(default=""),
    usuario: str = Query(default=""),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.list_audit_logs(limit=limit, modulo=modulo, acao=acao, usuario=usuario)


@router.get("/audit-logs/export", dependencies=[Depends(require_permissions("logs.exportar"))])
def export_audit_logs(repository: DatabaseRepository = Depends(get_repository)):
    filename, content = repository.export_audit_logs_csv()
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/catalog", dependencies=[Depends(require_permissions("configuracoes.visualizar"))])
def get_settings_catalog(
    request: Request,
    response: Response,
    repository: DatabaseRepository = Depends(get_repository),
):
    dados = repository.list_configuration_catalog()
    if aplicar_cache_http(request, response, dados):
        return Response(status_code=304, headers=dict(response.headers))
    return dados


@router.post("/catalog/{tipo}", dependencies=[Depends(require_permissions("configuracoes.editar", "operacoes.editar"))])
def create_settings_item(
    tipo: str,
    payload: ConfigurationItemRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    _require_catalog_write_access(tipo, user)
    return repository.upsert_configuration_item(tipo, payload.model_dump(), actor=user)


@router.put("/catalog/{tipo}/{id_item}", dependencies=[Depends(require_permissions("configuracoes.editar", "operacoes.editar"))])
def update_settings_item(
    tipo: str,
    id_item: int,
    payload: ConfigurationItemRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    _require_catalog_write_access(tipo, user)
    return repository.upsert_configuration_item(tipo, payload.model_dump(), id_item=id_item, actor=user)


@router.delete("/catalog/{tipo}/{id_item}", dependencies=[Depends(require_permissions("configuracoes.editar", "operacoes.editar"))])
def deactivate_settings_item(
    tipo: str,
    id_item: int,
    justificativa: str = Query(default=""),
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    _require_catalog_write_access(tipo, user)
    return repository.deactivate_configuration_item(tipo, id_item, actor=user, justificativa=justificativa)


@router.delete("/catalog/{tipo}/{id_item}/permanente", dependencies=[Depends(require_permissions("configuracoes.editar", "operacoes.editar"))])
def delete_settings_item_permanently(
    tipo: str,
    id_item: int,
    justificativa: str = Query(default=""),
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    _require_catalog_write_access(tipo, user)
    return repository.delete_configuration_item(tipo, id_item, actor=user, justificativa=justificativa)


def _sem_internos(dados: dict) -> dict:
    return {chave: valor for chave, valor in dados.items() if not chave.startswith("_")}


@router.get("/lgpd/retencao", dependencies=[Depends(require_permissions("lgpd.visualizar"))])
def get_lgpd_retencao(repository: DatabaseRepository = Depends(get_repository)):
    """Configuração e último resultado da retenção automática de candidatos."""
    return repository.get_lgpd_retencao_config()


@router.put("/lgpd/retencao", dependencies=[Depends(require_permissions("lgpd.configurar"))])
def save_lgpd_retencao(
    payload: LgpdRetencaoConfigRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    anterior = repository.get_lgpd_retencao_config()
    result = repository.save_lgpd_retencao_config(payload.model_dump(), actor=user.username)
    audit_action(
        repository,
        user,
        modulo="LGPD",
        acao="configurar_retencao_lgpd",
        entidade="lgpd_retencao_config",
        entidade_id="1",
        valor_anterior={k: anterior.get(k) for k in payload.model_dump()},
        valor_novo=payload.model_dump(),
    )
    return result


@router.get("/lgpd/retencao/simulacao", dependencies=[Depends(require_permissions("lgpd.visualizar"))])
def simular_lgpd_retencao(repository: DatabaseRepository = Depends(get_repository)):
    """Prévia (nada é apagado): quem seria avisado e quem seria excluído hoje."""
    return _sem_internos(repository.simular_lgpd_retencao())


@router.post("/lgpd/retencao/executar", dependencies=[Depends(require_permissions("lgpd.configurar", "lgpd.anonimizar"))])
def executar_lgpd_retencao(
    payload: LgpdRetencaoExecutarRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    """Executa agora (mesmas regras do job diário). Exige digitar EXCLUIR."""
    if payload.confirmacao.strip().upper() != "EXCLUIR":
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail='Digite EXCLUIR para confirmar.')
    return repository.executar_lgpd_retencao(forcar=True, actor=user)


@router.post("/lgpd/requests", dependencies=[Depends(require_permissions("lgpd.registrar_solicitacao"))])
def register_lgpd_request(
    payload: LgpdRequestCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.register_lgpd_request(payload.model_dump(), actor=user)


@router.get(
    "/automacao-notificacoes",
    dependencies=[Depends(require_permissions("notificacoes.configurar"))],
)
def get_notification_automation_settings(repository: DatabaseRepository = Depends(get_repository)):
    return repository.get_notification_automation_settings()


@router.put(
    "/automacao-notificacoes",
    dependencies=[Depends(require_permissions("notificacoes.configurar"))],
)
def update_notification_automation_settings(
    payload: NotificationAutomationSettingsRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    result = repository.update_notification_automation_settings(
        payload.model_dump(),
        actor=user.username,
    )
    audit_action(
        repository,
        user,
        modulo="Configurações",
        acao="atualizar_automacao_notificacoes",
        entidade="configuracoes_notificacoes_automaticas",
        valor_novo=payload.model_dump(),
    )
    return result


@router.get("/health", response_model=SuccessResponse)
def settings_health() -> SuccessResponse:
    return SuccessResponse(message="Modulo de configuracoes ativo.")


# ---------------------------------------------------------------- módulos por pessoa e por perfil (16/nov/2026)
@router.get("/users/{id_usuario}/modulos", dependencies=[Depends(require_permissions("usuarios.visualizar"))])
def ler_modulos_usuario(id_usuario: int, perfil: str = Query(default="", max_length=60)):
    """Bloco "Módulos" do cadastro: valor de cada módulo, de onde vem (perfil/pessoa/tirado) e se está desligado no Conecta.
    `perfil` = perfil escolhido no formulário ainda não salvo."""
    return modulos_pessoa.estado_usuario(id_usuario, perfil or None)


@router.put("/users/{id_usuario}/modulos", dependencies=[Depends(require_permissions("usuarios.editar"))])
def salvar_modulos_usuario(id_usuario: int, payload: ModulosValoresRequest, request: Request,
                           user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    resultado = modulos_pessoa.salvar_usuario(id_usuario, payload.modulos, autor=user.username)
    audit_action(repository, user, modulo="Sistema", acao="modulo_acesso_usuario_alterado", entidade="usuario", entidade_id=str(id_usuario),
                 valor_anterior={"modulos": resultado["anteriores"]}, valor_novo={"modulos": {m["chave"]: m["valor"] for m in resultado["modulos"]}},
                 justificativa=payload.justificativa, request=request)
    return resultado


@router.get("/security/roles/{id_perfil}/modulos", dependencies=[Depends(require_permissions("configuracoes.visualizar"))])
def ler_modulos_perfil(id_perfil: str):
    return modulos_pessoa.estado_perfil(id_perfil)


@router.put("/security/roles/{id_perfil}/modulos", dependencies=[Depends(require_permissions("configuracoes.editar"))])
def salvar_modulos_perfil(id_perfil: str, payload: ModulosValoresRequest, request: Request,
                          user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    resultado = modulos_pessoa.salvar_perfil(id_perfil, payload.modulos, autor=user.username)
    audit_action(repository, user, modulo="Sistema", acao="modulo_acesso_perfil_alterado", entidade="perfil", entidade_id=id_perfil,
                 valor_anterior={"modulos": resultado["anteriores"]}, valor_novo={"modulos": {m["chave"]: m["valor"] for m in resultado["modulos"]}},
                 justificativa=payload.justificativa, request=request)
    return resultado


# ── Configurações do Conecta › Segurança e Backup (reestruturação, Etapa 7b — 17/nov/2026) ──
@router.get("/seguranca", dependencies=[Depends(require_permissions("configuracoes.visualizar"))])
def get_seguranca():
    """Política global de senha, inatividade e sessão (as pessoais ficam no perfil de cada um)."""
    from ..config import get_settings
    from ..services import mfa_politica, seguranca_config

    dados = seguranca_config.ler()
    return {**dados, "sessao_maxima_servidor": get_settings().auth_token_ttl_minutes,
            "mfa_chave_configurada": mfa_politica.chave_configurada(get_settings()), "campos": {
        chave: {"padrao": v[0], "minimo": v[1], "maximo": v[2], "descricao": v[3]} for chave, v in seguranca_config.CAMPOS.items()
    }}


@router.put("/seguranca", dependencies=[Depends(require_permissions("configuracoes.editar"))])
def put_seguranca(
    payload: dict,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    from ..services import seguranca_config

    anterior = seguranca_config.ler()
    validos = {k: v for k, v in (payload or {}).items() if k in seguranca_config.CAMPOS or k in seguranca_config.LIGADOS
               or k in seguranca_config.LISTAS}
    # Quem é dispensado do MFA só o Administrador decide; os outros campos salvam normalmente.
    if normalize_role_id(user.perfil) != ROLE_ADMIN:
        validos = {k: v for k, v in validos.items() if k not in seguranca_config.LISTAS}
    conn = repository._connect()
    try:
        novos = seguranca_config.salvar(conn.cursor(), validos, ator=user.username)
        conn.commit()
    finally:
        conn.close()
    audit_action(
        repository, user, modulo="Configurações", acao="configurar_seguranca", entidade="seguranca", entidade_id="global",
        valor_anterior=anterior, valor_novo=novos,
    )
    return novos


@router.get("/seguranca/inatividade/previa", dependencies=[Depends(require_permissions("configuracoes.visualizar"))])
def get_previa_inatividade(repository: DatabaseRepository = Depends(get_repository)):
    """Quem seria bloqueado, excluído ou avisado hoje (não muda nada)."""
    from ..services import inatividade

    return inatividade.previa(repository)


@router.get("/backup", dependencies=[Depends(require_permissions("configuracoes.visualizar"))])
def get_backup(repository: DatabaseRepository = Depends(get_repository)):
    """Situação do backup (só leitura; quem faz o backup é a tarefa agendada do servidor)."""
    from ..services import backup_status

    return backup_status.situacao(repository)


@router.get("/seguranca/sessao")
def get_seguranca_sessao(user: AuthenticatedUser = Depends(get_current_user)):
    """Só o que o navegador precisa para sair sozinho sem uso (vale para todos que estão logados)."""
    from ..services import seguranca_config

    dados = seguranca_config.ler()
    return {"ociosa_minutos": dados["sessao_ociosa_minutos"], "aviso_minutos": dados["sessao_aviso_minutos"]}


# ── Configurações do Conecta › LGPD: todos os dados sensíveis num lugar só (Etapa 7c — 17/nov/2026) ──
def _lgpd_tipos_com_valores(cursor, repository) -> list[dict]:
    from ..config import get_settings
    from ..services import lgpd_catalogo as cat
    from ..services import seguranca_config
    from ..services.log_archiver import configuracao as config_logs

    proprios = cat.ler(cursor)
    candidatos = repository.get_lgpd_retencao_config()
    seg = seguranca_config.ler()
    logs = config_logs(get_settings())
    saida = []
    for tipo in cat.TIPOS:
        item = cat.descrever(tipo)
        if tipo.origem == "catalogo":
            item.update(proprios[tipo.id], unidade="meses")
        elif tipo.origem == "candidatos":
            meses = candidatos["meses_banco_talentos"] if tipo.id == "banco_talentos" else candidatos["meses_candidatura"]
            ativo = bool(candidatos["ativo"]) and (tipo.id != "cvs_email" or bool(candidatos["excluir_cvs_nao_vinculados"]))
            item.update(ativo=ativo, meses=meses, acao=tipo.acao, unidade="meses")
        elif tipo.origem == "seguranca":
            item.update(ativo=bool(seg["inatividade_ativa"]), meses=seg["inatividade_exclusao_dias"], acao=tipo.acao, unidade="dias")
        elif tipo.origem == "logs":
            item.update(ativo=bool(logs["habilitado"]), meses=logs["dias"], acao=tipo.acao, unidade="dias")
        else:
            item.update(ativo=False, meses=tipo.meses, acao=tipo.acao, unidade="meses")
        saida.append(item)
    return saida


@router.get("/lgpd/dados", dependencies=[Depends(require_permissions("lgpd.visualizar"))])
def get_lgpd_dados(repository: DatabaseRepository = Depends(get_repository)):
    """Todos os tipos de dado sensível do Conecta, com prazo e o que acontece depois."""
    conn = repository._connect()
    try:
        return {"tipos": _lgpd_tipos_com_valores(conn.cursor(), repository), "candidatos": repository.get_lgpd_retencao_config()}
    finally:
        conn.close()


@router.put("/lgpd/dados", dependencies=[Depends(require_permissions("lgpd.configurar"))])
def put_lgpd_dados(
    payload: dict,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    from ..services import lgpd_catalogo as cat

    mudancas = {k: v for k, v in ((payload or {}).get("mudancas") or {}).items() if isinstance(v, dict)}
    conn = repository._connect()
    try:
        cursor = conn.cursor()
        anterior = cat.ler(cursor)
        novos = cat.salvar(cursor, mudancas, ator=user.username)
        conn.commit()
    finally:
        conn.close()
    audit_action(
        repository, user, modulo="LGPD", acao="configurar_dados_sensiveis", entidade="lgpd", entidade_id="catalogo",
        valor_anterior=anterior, valor_novo=novos,
    )
    return {"tipos": novos}


@router.get("/lgpd/dados/simulacao", dependencies=[Depends(require_permissions("lgpd.visualizar"))])
def get_lgpd_dados_simulacao(repository: DatabaseRepository = Depends(get_repository)):
    """Quantos registros de cada tipo já passaram do prazo (só leitura, não apaga nada)."""
    from datetime import datetime

    from ..services import lgpd_catalogo as cat

    agora = datetime.now()
    conn = repository._connect()
    try:
        cursor = conn.cursor()
        valores = {t["id"]: t for t in _lgpd_tipos_com_valores(cursor, repository)}
        contagens = {}
        for tipo in cat.TIPOS:
            try:
                contagens[tipo.id] = cat.contar(cursor, tipo, valores[tipo.id]["meses"], agora)
            except Exception:  # noqa: BLE001 - coluna que ainda não existe neste banco: sem número
                contagens[tipo.id] = None
    finally:
        conn.close()
    return {"contagens": contagens}


# ---------------------------------------------------------------- Fluxo de senha (aprovado em 26/nov/2026)
@router.get("/users/senha-sugerida", dependencies=[Depends(require_permissions("usuarios.redefinir_senha"))])
def senha_sugerida():
    """Botão "Gerar outra" do Redefinir senha: senha temporária forte, já dentro da regra."""
    from ..services import senha_politica

    return {"senha": senha_politica.gerar_senha(), "validade_dias": senha_politica.TEMPORARIA_DIAS}


@router.get("/notificacao-ti", dependencies=[Depends(require_permissions("notificacoes.configurar"))])
def get_notificacao_ti():
    """Configurações do Conecta › Notificações › Avançada."""
    from ..services import notificacao_ti

    return {"config": notificacao_ti.ler(), "eventos": notificacao_ti.catalogo()}


@router.put("/notificacao-ti", dependencies=[Depends(require_permissions("notificacoes.configurar"))])
def put_notificacao_ti(
    payload: dict,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    from ..services import notificacao_ti

    anterior = notificacao_ti.ler()
    conn = repository._connect()
    try:
        cursor = conn.cursor()
        novo = notificacao_ti.salvar(cursor, payload.get("config") if isinstance(payload.get("config"), dict) else payload,
                                     ator=user.email or user.username)
        conn.commit()
    finally:
        conn.close()
    audit_action(
        repository, user, modulo="Configurações", acao="alterar_notificacao_ti", entidade="parametros_sistema",
        entidade_id=notificacao_ti.CHAVE, valor_anterior=anterior, valor_novo=novo,
    )
    return {"config": novo, "eventos": notificacao_ti.catalogo()}


@router.post("/notificacao-ti/teste", dependencies=[Depends(require_permissions("notificacoes.configurar"))])
def testar_notificacao_ti(
    payload: dict,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    """Enviar teste: manda o e-mail de teste e, se saiu, o endereço passa a receber os avisos."""
    from ..services import emails_senha, notificacao_ti

    email = str(payload.get("email") or "").strip().lower()
    alvo = next((d for d in notificacao_ti.ler()["destinatarios"] if d["email"] == email), None)
    if not alvo:
        raise HTTPException(status_code=404, detail="Salve o e-mail na lista antes de enviar o teste.")
    try:
        emails_senha.enviar(repository.settings, "teste_ti", [email], {"nome": alvo["nome"], "email": email}, esperar=True)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail="O e-mail de teste não saiu. Confira o endereço e tente de novo.") from exc
    conn = repository._connect()
    try:
        cursor = conn.cursor()
        config = notificacao_ti.marcar_testado(cursor, email, ator=user.email or user.username)
        conn.commit()
    finally:
        conn.close()
    audit_action(repository, user, modulo="Configurações", acao="testar_notificacao_ti", entidade="parametros_sistema",
                 entidade_id=email)
    return {"config": config, "eventos": notificacao_ti.catalogo()}


@router.get("/auditoria/senhas-acessos", dependencies=[Depends(require_permissions("logs.visualizar"))])
def get_senhas_acessos(
    tipo: str = Query(default=""),
    periodo: str = Query(default="7d"),
    resultado: str = Query(default=""),
    busca: str = Query(default="", max_length=120),
    pagina: int = Query(default=1, ge=1),
    tamanho: int = Query(default=20, ge=5, le=100),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.listar_senhas_acessos(tipo=tipo, periodo=periodo, resultado=resultado, busca=busca,
                                            pagina=pagina, tamanho=tamanho)


@router.get("/auditoria/senhas-acessos/export", dependencies=[Depends(require_permissions("logs.exportar"))])
def export_senhas_acessos(
    tipo: str = Query(default=""),
    periodo: str = Query(default="7d"),
    resultado: str = Query(default=""),
    busca: str = Query(default="", max_length=120),
    repository: DatabaseRepository = Depends(get_repository),
):
    filename, content = repository.exportar_senhas_acessos_csv(tipo=tipo, periodo=periodo, resultado=resultado, busca=busca)
    return Response(content=content, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})
