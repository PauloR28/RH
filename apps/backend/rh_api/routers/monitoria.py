"""Central de Monitoria — rotas (promt.txt, rodada 20/set/2026).

Toda rota passa por permissão de módulo E por escopo de operação/equipe/perfil
(services/monitoria_scope.py). Fluxo, matriz, dashboards e relatórios são
acrescentados nas fases seguintes (C2–C4) neste mesmo router."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response

from ..auth import AuthenticatedUser
from ..dependencies import exigir_logs_monitoria, exigir_relatorio_hub, get_current_user, get_repository, require_permissions
from ..repositories import DatabaseRepository
from ..schemas.monitoria import (
    AmbienteOperacaoRequest,
    CalcularRequest,
    CatalogoRequest,
    CompartilharRequest,
    ConfigMonitoriaRequest,
    ContestacaoRequest,
    DuplicarFormularioRequest,
    EquipeRequest,
    ExcluirMonitoriaRequest,
    FeedbackRequest,
    GuiaRequest,
    IdentidadeOperacaoRequest,
    MatrizConfigRequest,
    ModulosOperacaoRequest,
    MonitoriaCriarRequest,
    PlanoAcaoRequest,
    PlanoAcaoRevisaoRequest,
    RascunhoRequest,
    ReanaliseRequest,
    ReplicaRequest,
    RestaurarMonitoriaRequest,
    RestaurarVersaoRequest,
    RiscoRequest,
    TemaRequest,
    TipoAtendimentoRequest,
    TransferirOperacaoRequest,
    TransferirSupervisaoRequest,
    UsuarioMonitoriaRequest,
    VinculosMonitoriaRequest,
)
from ..services.http_cache import aplicar_cache_http

router = APIRouter(prefix="/monitoria", tags=["monitoria"], dependencies=[Depends(get_current_user)])

# Logo por operação: uma tag <img> não envia o Bearer (o token fica em sessionStorage),
# então a rota é pública. O nome do arquivo é um token aleatório, sem enumeração possível.
public_router = APIRouter(prefix="/monitoria", tags=["monitoria-logos-publicas"])


def client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


# ---------------------------------------------------------------------------
# Contexto / organização
# ---------------------------------------------------------------------------
@router.get("/contexto", dependencies=[Depends(require_permissions("sessao.monitoria.acessar", "monitoria.visualizar"))])
def get_contexto(user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    return repository.mon_contexto(user)


@router.put("/tema")
def escolher_tema(
    payload: TemaRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_set_tema(user, payload.operacao, ip=client_ip(request))


@router.get("/equipes", dependencies=[Depends(require_permissions("monitoria.equipes", "monitoria.visualizar"))])
def listar_equipes(
    request: Request,
    response: Response,
    operacao: str = "",
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    payload = {"itens": repository.mon_list_equipes(user, operacao)}
    if aplicar_cache_http(request, response, payload, max_age=60):
        return Response(status_code=304, headers=dict(response.headers))
    return payload


@router.post("/equipes", dependencies=[Depends(require_permissions("monitoria.equipes"))])
def criar_equipe(
    payload: EquipeRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_save_equipe(user, payload.model_dump(), ip=client_ip(request))


@router.put("/equipes/{id_equipe}", dependencies=[Depends(require_permissions("monitoria.equipes"))])
def atualizar_equipe(
    id_equipe: int,
    payload: EquipeRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_save_equipe(user, payload.model_dump(), id_equipe, ip=client_ip(request))


@router.get("/catalogo", dependencies=[Depends(require_permissions("sessao.monitoria.acessar", "monitoria.visualizar"))])
def listar_catalogo(
    request: Request,
    response: Response,
    tipo: str,
    operacao: str = "",
    incluir_inativos: bool = False,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    from ..services.monitoria_scope import pode_ver_operacao

    if operacao and not pode_ver_operacao(user.perfil, user.operacoes, operacao):
        return {"itens": []}
    payload = {"itens": repository.mon_list_catalogo(tipo, operacao, incluir_inativos=incluir_inativos)}
    if aplicar_cache_http(request, response, payload, max_age=60):
        return Response(status_code=304, headers=dict(response.headers))
    return payload


@router.post("/catalogo", dependencies=[Depends(require_permissions("monitoria.equipes"))])
def criar_item_catalogo(
    payload: CatalogoRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_save_catalogo(user, payload.model_dump(), ip=client_ip(request))


@router.put("/catalogo/{id_item}", dependencies=[Depends(require_permissions("monitoria.equipes"))])
def atualizar_item_catalogo(
    id_item: int,
    payload: CatalogoRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_save_catalogo(user, payload.model_dump(), id_item, ip=client_ip(request))


@router.get("/tipos-atendimento", dependencies=[Depends(require_permissions("monitoria.equipes"))])
def listar_tipos_atendimento(user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    return {"itens": repository.mon_list_tipos_atendimento(user)}


@router.post("/tipos-atendimento", dependencies=[Depends(require_permissions("monitoria.equipes"))])
def criar_tipo_atendimento(
    payload: TipoAtendimentoRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_save_tipo_atendimento(user, payload.model_dump(), ip=client_ip(request))


@router.put("/tipos-atendimento/{id_item}", dependencies=[Depends(require_permissions("monitoria.equipes"))])
def atualizar_tipo_atendimento(
    id_item: int,
    payload: TipoAtendimentoRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_save_tipo_atendimento(user, payload.model_dump(), id_item, ip=client_ip(request))


@router.delete("/tipos-atendimento/{id_item}", dependencies=[Depends(require_permissions("monitoria.equipes"))])
def excluir_tipo_atendimento(
    id_item: int,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_excluir_tipo_atendimento(user, id_item, ip=client_ip(request))


# ---------------------------------------------------------------------------
# Usuários (hierarquia da Monitoria) e supervisão
# ---------------------------------------------------------------------------
@router.get("/usuarios", dependencies=[Depends(require_permissions("monitoria.usuarios"))])
def listar_usuarios(user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    return {"itens": repository.mon_list_usuarios(user)}


@router.post("/usuarios", dependencies=[Depends(require_permissions("monitoria.usuarios"))])
def criar_usuario(
    payload: UsuarioMonitoriaRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_create_usuario(user, payload.model_dump(), ip=client_ip(request))


@router.put("/usuarios/{id_usuario}", dependencies=[Depends(require_permissions("monitoria.usuarios"))])
def atualizar_usuario(
    id_usuario: int,
    payload: UsuarioMonitoriaRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_update_usuario(user, id_usuario, payload.model_dump(exclude_unset=True), ip=client_ip(request))


@router.get("/usuarios/{id_usuario}/vinculos", dependencies=[Depends(require_permissions("monitoria.usuarios"))])
def ler_vinculos_usuario(id_usuario: int, repository: DatabaseRepository = Depends(get_repository)):
    """Operação(ões), equipe, turno e supervisores do usuário (formulário de usuário em Configurações)."""
    return repository.mon_get_vinculos(id_usuario)


@router.put("/usuarios/{id_usuario}/vinculos", dependencies=[Depends(require_permissions("monitoria.usuarios"))])
def salvar_vinculos_usuario(
    id_usuario: int,
    payload: VinculosMonitoriaRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_set_vinculos(user, id_usuario, payload.model_dump(exclude_unset=True), ip=client_ip(request))


@router.get("/operacoes/{chave}/ambiente", dependencies=[Depends(require_permissions("configuracoes.visualizar"))])
def ler_ambiente_operacao(
    chave: str,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    """Supervisores, Qualidade, flag "possui qualidade" e intranets (SharePoint) da operação."""
    return repository.mon_get_ambiente(user, chave)


@router.put("/operacoes/{chave}/ambiente", dependencies=[Depends(require_permissions("configuracoes.editar"))])
def salvar_ambiente_operacao(
    chave: str,
    payload: AmbienteOperacaoRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_set_ambiente(user, chave, payload.model_dump(exclude_unset=True), ip=client_ip(request))


@router.get("/operacoes/{chave}/modulos", dependencies=[Depends(require_permissions("configuracoes.visualizar"))])
def ler_modulos_operacao(
    chave: str,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    """Funções do menu da Operação ligadas nesta operação (item 16), com a situação de cada uma na tela Módulos."""
    return repository.mon_get_modulos_operacao(user, chave)


@router.put("/operacoes/{chave}/modulos", dependencies=[Depends(require_permissions("configuracoes.editar"))])
def salvar_modulos_operacao(
    chave: str,
    payload: ModulosOperacaoRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_set_modulos_operacao(user, chave, payload.funcoes, ip=client_ip(request))


@router.post("/usuarios/{id_usuario}/transferir-operacao", dependencies=[Depends(require_permissions("monitoria.usuarios"))])
def transferir_operacao_usuario(
    id_usuario: int,
    payload: TransferirOperacaoRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_transferir_operacao(
        user,
        id_usuario,
        origem=payload.origem,
        destino=payload.destino,
        supervisores=payload.supervisores,
        id_substituto=payload.id_substituto,
        justificativa=payload.justificativa,
        ip=client_ip(request),
    )


@router.post("/supervisao/transferir", dependencies=[Depends(require_permissions("monitoria.usuarios"))])
def transferir_supervisao(
    payload: TransferirSupervisaoRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_transferir_supervisao(
        user,
        operacao=payload.operacao,
        id_de=payload.id_de,
        id_para=payload.id_para,
        justificativa=payload.justificativa,
        ip=client_ip(request),
    )


@router.post("/usuarios/{id_usuario}/liberar-design", dependencies=[Depends(require_permissions("monitoria.configurar"))])
def liberar_troca_design(
    id_usuario: int,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_liberar_tema(user, id_usuario, ip=client_ip(request))


# ---------------------------------------------------------------------------
# Matriz de qualidade versionada
# ---------------------------------------------------------------------------
_LER_MATRIZ = require_permissions("monitoria.criar", "monitoria.matriz")


@router.get("/matriz", dependencies=[Depends(_LER_MATRIZ)])
def obter_matriz(operacao: str, em_uso: bool = False, user: AuthenticatedUser = Depends(get_current_user),
                 repository: DatabaseRepository = Depends(get_repository)):
    return repository.mon_get_matriz(user, operacao, em_uso=em_uso)


@router.get("/matriz/versoes", dependencies=[Depends(_LER_MATRIZ)])
def listar_versoes(operacao: str, id_matriz: int | None = None, user: AuthenticatedUser = Depends(get_current_user),
                   repository: DatabaseRepository = Depends(get_repository)):
    return {"itens": repository.mon_list_versoes(user, operacao, id_matriz)}


@router.get("/matriz/formularios", dependencies=[Depends(_LER_MATRIZ)])
def listar_formularios(operacao: str, user: AuthenticatedUser = Depends(get_current_user),
                       repository: DatabaseRepository = Depends(get_repository)):
    """Formulários da operação (o ativo e as cópias), com totais de versões e monitorias."""
    return {"itens": repository.mon_list_formularios(user, operacao)}


@router.get("/matriz/formularios-lista", dependencies=[Depends(_LER_MATRIZ)])
def listar_formularios_geral(operacao: str = "", situacao: str = "", busca: str = "", pagina: int = 1, por_pagina: int = 50,
                             user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    """Lista geral de formulários (todas as operações do escopo) com contadores por situação."""
    return repository.mon_listar_formularios_geral(
        user, {"operacao": operacao, "situacao": situacao, "busca": busca}, pagina=pagina, por_pagina=min(max(por_pagina, 1), 200),
    )


@router.post("/matriz/formularios/{id_matriz}/situacao/{acao}", dependencies=[Depends(require_permissions("monitoria.matriz"))])
def alterar_situacao_formulario(id_matriz: int, acao: str, request: Request, user: AuthenticatedUser = Depends(get_current_user),
                                repository: DatabaseRepository = Depends(get_repository)):
    """Desativar, arquivar ou restaurar (de arquivado) um formulário; grava auditoria."""
    return repository.mon_alterar_situacao_formulario(user, id_matriz, acao, ip=client_ip(request))


@router.post("/matriz/formularios/duplicar", dependencies=[Depends(require_permissions("monitoria.matriz"))])
def duplicar_formulario(payload: DuplicarFormularioRequest, request: Request, user: AuthenticatedUser = Depends(get_current_user),
                        repository: DatabaseRepository = Depends(get_repository)):
    return repository.mon_duplicar_formulario(
        user, payload.operacao, id_versao=payload.id_versao, nome=payload.nome, operacao_destino=payload.operacao_destino,
        ip=client_ip(request),
    )


@router.post("/matriz/formularios/{id_matriz}/ativar", dependencies=[Depends(require_permissions("monitoria.matriz"))])
def ativar_formulario(id_matriz: int, operacao: str, request: Request, user: AuthenticatedUser = Depends(get_current_user),
                      repository: DatabaseRepository = Depends(get_repository)):
    return repository.mon_ativar_formulario(user, operacao, id_matriz, ip=client_ip(request))


@router.post("/matriz/versoes/{id_versao}/restaurar", dependencies=[Depends(require_permissions("monitoria.matriz"))])
def restaurar_versao(id_versao: int, payload: RestaurarVersaoRequest, request: Request,
                     user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    """"Tornar esta versão a atual": cria uma nova versão com o conteúdo dela."""
    return repository.mon_restaurar_versao(user, id_versao, payload.observacao, ip=client_ip(request))


@router.get("/matriz/versoes/{id_versao}", dependencies=[Depends(_LER_MATRIZ)])
def obter_versao(id_versao: int, user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    return repository.mon_get_versao(user, id_versao)


@router.put("/matriz", dependencies=[Depends(require_permissions("monitoria.matriz"))])
def salvar_matriz(
    operacao: str,
    payload: MatrizConfigRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_save_versao(user, operacao, payload.config, payload.observacao, id_matriz=payload.id_matriz, ip=client_ip(request))


# ---------------------------------------------------------------------------
# Realização e consulta de monitorias
# ---------------------------------------------------------------------------
@router.post("/calcular", dependencies=[Depends(require_permissions("monitoria.criar"))])
def calcular_previa(payload: CalcularRequest, user: AuthenticatedUser = Depends(get_current_user),
                    repository: DatabaseRepository = Depends(get_repository)):
    return repository.mon_calcular(user, payload.operacao, payload.respostas)


@router.get("/operadores", dependencies=[Depends(require_permissions("monitoria.criar"))])
def listar_operadores(operacao: str, user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    return {"itens": repository.mon_operadores_elegiveis(user, operacao)}


@router.get("/rascunhos", dependencies=[Depends(require_permissions("monitoria.criar"))])
def listar_rascunhos(user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    return {"itens": repository.mon_rascunho_listar(user)}


@router.post("/rascunhos", dependencies=[Depends(require_permissions("monitoria.criar"))])
def criar_rascunho(payload: RascunhoRequest, user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    return repository.mon_rascunho_salvar(user, payload.operacao, payload.payload)


@router.put("/rascunhos/{id_rascunho}", dependencies=[Depends(require_permissions("monitoria.criar"))])
def atualizar_rascunho(
    id_rascunho: int,
    payload: RascunhoRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_rascunho_salvar(user, payload.operacao, payload.payload, id_rascunho)


@router.delete("/rascunhos/{id_rascunho}", dependencies=[Depends(require_permissions("monitoria.criar"))])
def descartar_rascunho(id_rascunho: int, user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    return repository.mon_rascunho_descartar(user, id_rascunho)


@router.post("/monitorias", dependencies=[Depends(require_permissions("monitoria.criar"))])
def realizar_monitoria(
    payload: MonitoriaCriarRequest,
    request: Request,
    id_rascunho: int = 0,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    dados = payload.model_dump()
    if id_rascunho:
        dados["id_rascunho"] = id_rascunho
    return repository.mon_criar_monitoria(user, dados, ip=client_ip(request))


@router.get("/monitorias", dependencies=[Depends(require_permissions("monitoria.visualizar"))])
def listar_monitorias(
    codigo: str = "",
    operacao: str = "",
    status: str = "",
    canal: str = "",
    id_operador: int = 0,
    id_avaliador: int = 0,
    id_equipe: int = 0,
    operador: str = "",
    avaliador: str = "",
    data_inicio: str = "",
    data_fim: str = "",
    somente_ncg: bool = False,
    pagina: int = 1,
    por_pagina: int = 25,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    filtros = {
        "codigo": codigo, "operacao": operacao, "status": status, "canal": canal, "id_operador": id_operador,
        "id_avaliador": id_avaliador, "id_equipe": id_equipe, "operador": operador, "avaliador": avaliador,
        "data_inicio": data_inicio, "data_fim": data_fim, "somente_ncg": somente_ncg,
    }
    return repository.mon_listar(user, filtros, pagina=pagina, por_pagina=por_pagina)


@router.get("/monitorias/{ref}", dependencies=[Depends(require_permissions("monitoria.visualizar"))])
def detalhe_monitoria(
    ref: str,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_detalhe(user, ref, ip=client_ip(request))


# ---------------------------------------------------------------------------
# Fluxo: feedback, confirmação, contestação, réplica, reanálise, evidências
# ---------------------------------------------------------------------------
@router.post("/monitorias/{ref}/excluir", dependencies=[Depends(require_permissions("monitoria.visualizar"))])
def excluir_monitoria(ref: str, payload: ExcluirMonitoriaRequest, request: Request,
                      user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    """Exclusão LÓGICA, somente Administrador (validado no repositório), com motivo e
    confirmação pelo ID da monitoria. Fica registrada em monitoria_logs."""
    return repository.mon_excluir_monitoria(user, ref, motivo=payload.motivo, confirmacao=payload.confirmacao, ip=client_ip(request))


@router.post("/monitorias/{id_monitoria}/restaurar", dependencies=[Depends(require_permissions("monitoria.visualizar"))])
def restaurar_monitoria(id_monitoria: int, payload: RestaurarMonitoriaRequest, request: Request,
                        user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    return repository.mon_restaurar_monitoria(user, id_monitoria, motivo=payload.motivo, ip=client_ip(request))


@router.get("/monitorias-excluidas", dependencies=[Depends(require_permissions("monitoria.visualizar"))])
def listar_monitorias_excluidas(user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    return {"itens": repository.mon_list_excluidas(user)}


@router.post("/monitorias/{ref}/feedback", dependencies=[Depends(require_permissions("monitoria.feedback_aplicar"))])
def aplicar_feedback(
    ref: str, payload: FeedbackRequest, request: Request,
    user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_aplicar_feedback(user, ref, payload.model_dump(), ip=client_ip(request))


@router.post("/monitorias/{ref}/confirmar", dependencies=[Depends(require_permissions("monitoria.contestar"))])
def confirmar_monitoria(
    ref: str, request: Request,
    user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_confirmar(user, ref, ip=client_ip(request))


@router.post("/monitorias/{ref}/contestar", dependencies=[Depends(require_permissions("monitoria.contestar"))])
def contestar_monitoria(
    ref: str, payload: ContestacaoRequest, request: Request,
    user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_contestar(user, ref, payload.model_dump(), ip=client_ip(request))


@router.post("/monitorias/{ref}/replica", dependencies=[Depends(require_permissions("monitoria.contestar"))])
def replicar_contestacao(
    ref: str, payload: ReplicaRequest, request: Request,
    user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_replicar(user, ref, payload.texto, ip=client_ip(request))


@router.post("/monitorias/{ref}/anexos", dependencies=[Depends(require_permissions("monitoria.contestar"))])
async def anexar_evidencia(
    ref: str, request: Request, arquivo: UploadFile = File(...),
    user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository),
):
    conteudo = await arquivo.read(11 * 1024 * 1024)
    return repository.mon_anexar_evidencia(user, ref, nome=arquivo.filename or "evidencia", conteudo=conteudo, ip=client_ip(request))


@router.get("/anexos/{id_anexo}", dependencies=[Depends(require_permissions("monitoria.visualizar"))])
def baixar_evidencia(id_anexo: int, user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    caminho, nome, mime = repository.mon_obter_anexo(user, id_anexo)
    return FileResponse(caminho, media_type=mime, filename=nome)


@router.post("/monitorias/{ref}/reanalise", dependencies=[Depends(require_permissions("monitoria.reanalisar"))])
def reanalisar_contestacao(
    ref: str, payload: ReanaliseRequest, request: Request,
    user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_reanalisar(user, ref, payload.model_dump(), ip=client_ip(request))


@router.post("/sla/processar", dependencies=[Depends(require_permissions("monitoria.configurar"))])
def processar_slas(user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    """Disparo manual/externo do job de SLA (o APScheduler já o executa a cada 5 min)."""
    return repository.mon_processar_slas()


# ---------------------------------------------------------------------------
# Planos de ação
# ---------------------------------------------------------------------------
@router.get("/planos", dependencies=[Depends(require_permissions("monitoria.plano_acao_visualizar", "monitoria.plano_acao"))])
def listar_planos(
    operacao: str = "", status: str = "", id_operador: int = 0, id_responsavel: int = 0, criterio: str = "",
    data_inicio: str = "", data_fim: str = "", vencidos: bool = False, pagina: int = 1, por_pagina: int = 25,
    user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository),
):
    filtros = {"operacao": operacao, "status": status, "id_operador": id_operador, "id_responsavel": id_responsavel,
               "criterio": criterio, "data_inicio": data_inicio, "data_fim": data_fim, "vencidos": vencidos}
    return repository.mon_plano_listar(user, filtros, pagina=pagina, por_pagina=por_pagina)


@router.get("/planos/{id_plano}", dependencies=[Depends(require_permissions("monitoria.plano_acao_visualizar", "monitoria.plano_acao"))])
def detalhe_plano(id_plano: int, user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    return repository.mon_plano_detalhe(user, id_plano)


@router.post("/planos", dependencies=[Depends(require_permissions("monitoria.plano_acao"))])
def criar_plano(payload: PlanoAcaoRequest, request: Request, user: AuthenticatedUser = Depends(get_current_user),
                repository: DatabaseRepository = Depends(get_repository)):
    return repository.mon_plano_criar(user, payload.model_dump(), ip=client_ip(request))


@router.put("/planos/{id_plano}", dependencies=[Depends(require_permissions("monitoria.plano_acao"))])
def revisar_plano(id_plano: int, payload: PlanoAcaoRevisaoRequest, request: Request,
                  user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    return repository.mon_plano_revisar(user, id_plano, payload.model_dump(), ip=client_ip(request))


# ---------------------------------------------------------------------------
# Dashboard, relatórios, exportação e compartilhamento
# ---------------------------------------------------------------------------
def _filtros(operacao, id_equipe, id_operador, id_avaliador, data_inicio, data_fim):
    return {"operacao": operacao, "id_equipe": id_equipe, "id_operador": id_operador, "id_avaliador": id_avaliador,
            "data_inicio": data_inicio, "data_fim": data_fim}


@router.get("/dashboard", dependencies=[Depends(require_permissions("monitoria.dashboard"))])
def dashboard(
    modo: str = "geral", top: int = 5, granularidade: str = "mes", operacao: str = "", id_equipe: int = 0, id_operador: int = 0,
    id_avaliador: int = 0, data_inicio: str = "", data_fim: str = "",
    user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_dashboard(user, _filtros(operacao, id_equipe, id_operador, id_avaliador, data_inicio, data_fim),
                                    modo=modo, top=top, granularidade=granularidade)


_RELATORIOS_MONITORIA = {"monitorias": "relhub.monitoria.historico", "qualidade": "relhub.monitoria.qualidade", "planos": "relhub.monitoria.planos"}


def _exigir_relatorio_monitoria(user: AuthenticatedUser, tipo: str) -> None:
    """Cada relatório da Monitoria é liberado separadamente em Perfis e Permissões (`relhub.monitoria.*`)."""
    chave = _RELATORIOS_MONITORIA.get(tipo)
    if chave:
        exigir_relatorio_hub(user, chave)


@router.get("/relatorios/{tipo}", dependencies=[Depends(require_permissions("monitoria.relatorios"))])
def relatorio(
    tipo: str, operacao: str = "", id_equipe: int = 0, id_operador: int = 0, id_avaliador: int = 0, data_inicio: str = "",
    data_fim: str = "", status: str = "", user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    _exigir_relatorio_monitoria(user, tipo)
    filtros = _filtros(operacao, id_equipe, id_operador, id_avaliador, data_inicio, data_fim)
    filtros["status"] = status
    return repository.mon_relatorio(user, tipo, filtros)


@router.get("/relatorios/{tipo}/exportar", dependencies=[Depends(require_permissions("monitoria.exportar"))])
def exportar_relatorio(
    tipo: str, request: Request, formato: str = "xlsx", operacao: str = "", id_equipe: int = 0, id_operador: int = 0,
    id_avaliador: int = 0, data_inicio: str = "", data_fim: str = "", status: str = "",
    user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository),
):
    _exigir_relatorio_monitoria(user, tipo)
    filtros = _filtros(operacao, id_equipe, id_operador, id_avaliador, data_inicio, data_fim)
    filtros["status"] = status
    conteudo, nome, mime = repository.mon_exportar(user, tipo, formato, filtros, ip=client_ip(request))
    return Response(content=conteudo, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{nome}"'})


@router.post("/exportar/monitorias", dependencies=[Depends(require_permissions("monitoria.exportar"))])
def exportar_monitorias(
    payload: CompartilharRequest, request: Request, formato: str = "xlsx",
    user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository),
):
    conteudo, nome, mime = repository.mon_exportar_monitorias(user, payload.ids, formato, ip=client_ip(request))
    return Response(content=conteudo, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{nome}"'})


@router.get("/destinatarios", dependencies=[Depends(require_permissions("monitoria.exportar"))])
def destinatarios_elegiveis(ids: str, user: AuthenticatedUser = Depends(get_current_user),
                            repository: DatabaseRepository = Depends(get_repository)):
    lista = [int(x) for x in ids.split(",") if x.strip().isdigit()]
    return {"itens": repository.mon_destinatarios_elegiveis(user, lista)}


@router.post("/compartilhar", dependencies=[Depends(require_permissions("monitoria.exportar"))])
def compartilhar(
    payload: CompartilharRequest, request: Request,
    user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository),
):
    return repository.mon_compartilhar(user, payload.ids, payload.destinatarios, payload.mensagem, ip=client_ip(request))


# ---------------------------------------------------------------------------
# Logs, guia, configurações, zona de risco e identidade por operação
# ---------------------------------------------------------------------------
@router.get("/logs", dependencies=[Depends(require_permissions("monitoria.logs")), Depends(exigir_logs_monitoria)])
def listar_logs(
    usuario: str = "", acao: str = "", entidade: str = "", operacao: str = "", resultado: str = "", perfil: str = "",
    data_inicio: str = "", data_fim: str = "", pagina: int = 1, por_pagina: int = 50,
    user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository),
):
    filtros = {"usuario": usuario, "acao": acao, "entidade": entidade, "operacao": operacao, "resultado": resultado,
               "perfil": perfil, "data_inicio": data_inicio, "data_fim": data_fim}
    return repository.mon_logs(user, filtros, pagina=pagina, por_pagina=por_pagina)


@router.get("/guia", dependencies=[Depends(require_permissions("sessao.monitoria.acessar", "monitoria.visualizar"))])
def listar_guia(todos: bool = False, user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    return {"itens": repository.mon_guia_listar(incluir_inativos=bool(todos and user.has_permission("monitoria.configurar")))}


@router.post("/guia", dependencies=[Depends(require_permissions("monitoria.configurar"))])
def criar_guia(payload: GuiaRequest, request: Request, user: AuthenticatedUser = Depends(get_current_user),
               repository: DatabaseRepository = Depends(get_repository)):
    return repository.mon_guia_salvar(user, payload.model_dump(), ip=client_ip(request))


@router.put("/guia/{id_guia}", dependencies=[Depends(require_permissions("monitoria.configurar"))])
def atualizar_guia(id_guia: int, payload: GuiaRequest, request: Request, user: AuthenticatedUser = Depends(get_current_user),
                   repository: DatabaseRepository = Depends(get_repository)):
    return repository.mon_guia_salvar(user, payload.model_dump(), id_guia, ip=client_ip(request))


@router.get("/config", dependencies=[Depends(require_permissions("monitoria.configurar"))])
def obter_config(repository: DatabaseRepository = Depends(get_repository)):
    return repository.mon_config_obter()


@router.put("/config", dependencies=[Depends(require_permissions("monitoria.configurar"))])
def salvar_config(payload: ConfigMonitoriaRequest, request: Request, user: AuthenticatedUser = Depends(get_current_user),
                  repository: DatabaseRepository = Depends(get_repository)):
    return repository.mon_config_salvar(user, payload.model_dump(), ip=client_ip(request))


@router.post("/risco/{acao}", dependencies=[Depends(require_permissions("monitoria.configurar"))])
def zona_de_risco(acao: str, payload: RiscoRequest, request: Request, user: AuthenticatedUser = Depends(get_current_user),
                  repository: DatabaseRepository = Depends(get_repository)):
    return repository.mon_risco_executar(user, acao, payload.operacao, payload.confirmacao, payload.justificativa, ip=client_ip(request))


@router.get("/identidade", dependencies=[Depends(require_permissions("monitoria.configurar"))])
def listar_identidade(user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    return {"itens": repository.mon_identidade_listar(user)}


@router.put("/identidade/{operacao}", dependencies=[Depends(require_permissions("monitoria.configurar"))])
def salvar_identidade(operacao: str, payload: IdentidadeOperacaoRequest, request: Request,
                      user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    return repository.mon_identidade_salvar(user, operacao, payload.cor_primaria, ip=client_ip(request))


@router.post("/identidade/{operacao}/logo", dependencies=[Depends(require_permissions("monitoria.configurar"))])
async def salvar_logo(operacao: str, request: Request, arquivo: UploadFile = File(...),
                      user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    conteudo = await arquivo.read(2 * 1024 * 1024)
    return repository.mon_logo_salvar(user, operacao, nome=arquivo.filename or "logo.png", conteudo=conteudo, ip=client_ip(request))


@public_router.get("/logos/{arquivo}")
def baixar_logo(arquivo: str, repository: DatabaseRepository = Depends(get_repository)):
    if not re.match(r"^[a-z0-9]{4,20}\.(png|jpg|jpeg)$", arquivo):
        raise HTTPException(status_code=404, detail="Logo não encontrada.")
    caminho, mime = repository.mon_logo_arquivo(arquivo)
    return FileResponse(caminho, media_type=mime)
