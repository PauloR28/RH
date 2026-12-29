"""Chat interno, Etapa 1 (13/nov/2026) — rotas HTTP e tempo real (/chat/ws). Regras em repositories/chat.py e
services/chat_regras.py; hub em services/chat_hub.py.

Tempo real: o navegador abre `/chat/ws` e, na PRIMEIRA mensagem, manda `{"tipo": "auth", "token": "<o mesmo token da sessão>"}`
(navegador não põe cabeçalho Authorization em WebSocket, e token na URL vazaria para logs de proxy). Sem sessão válida em
10 s, ou sem `chat.usar`, ou com o Chat desligado em todas as Unidades da pessoa, o servidor fecha a conexão (4401 / 4403). A cada 60 s a conexão revalida a sessão (token revogado
ou vencido = fecha) e recalcula os canais da pessoa (vínculo de Unidade e função ligada mudam sem precisar reconectar).
Enviar mensagem é sempre pelo HTTP (mesmas checagens das outras rotas); o WebSocket só avisa: `mensagem` (nova),
`editada` (texto novo), `curtida` (nova contagem) e `canais` (a configuração mudou: a tela relê os canais e manda `sync`).
"""

from __future__ import annotations

import asyncio
import logging
import time
from urllib.parse import quote, urlsplit

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import Response, StreamingResponse
from starlette.concurrency import run_in_threadpool

from ..auth import AuthenticatedUser
from ..config import get_settings
from ..dependencies import audit_action, get_current_user, get_repository, require_permissions, usuario_do_token
from ..repositories import DatabaseRepository
from ..repositories.chat import analisar_anexo
from ..schemas.chat import (
    ChatCanalNovoRequest,
    ChatCanalRequest,
    ChatDmAbrirRequest,
    ChatEditarRequest,
    ChatEnviarRequest,
    ChatIconeRequest,
    ChatLidoRequest,
    ChatRegraDmRequest,
    ChatRetencaoRequest,
)
from ..services import chat_anexos as anexos
from ..services import chat_limites as limites
from ..services import chat_moderacao as moderacao
from ..services import chat_regras as r
from ..services import relatorio_exportacao as exportacao
from ..services.chat_hub import Conexao, hub
from ..services.operacao_escolhida import CABECALHO_OPERACAO
from ..task_queue import enfileirar

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])

def operacao_ativa(request: Request) -> str:
    """Operação escolhida no seletor do Conecta (mesmo cabeçalho das telas da Operação). O servidor SEMPRE confere se está
    no escopo da pessoa (fora = 404); vazio = só vale se a pessoa tem uma única Unidade com Chat (nunca mistura operações)."""
    return (request.headers.get(CABECALHO_OPERACAO) or "").strip()


_USAR = r.PERMISSAO_USAR
_ADMIN = r.PERMISSAO_ADMINISTRAR
# Canais (V089): basta UMA das chaves na porta; o repositório confere Unidade, função ligada e quem criou o canal.
_CRIAR = r.PERMISSAO_CRIAR_CANAL
_PROPRIOS = r.PERMISSAO_CANAIS_PROPRIOS
PRAZO_AUTENTICAR_SEGUNDOS = 10.0
REVALIDAR_A_CADA_SEGUNDOS = 60.0
FECHA_SEM_SESSAO = 4401
FECHA_SEM_PERMISSAO = 4403
FECHA_LIMITE = 4429  # conexões demais da mesma pessoa: a nova é recusada, as abertas continuam
MAX_CONEXOES_POR_USUARIO = 5


@router.get("/canais", dependencies=[Depends(require_permissions(_USAR))])
def listar_canais(user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository),
                 operacao: str = Depends(operacao_ativa)):
    return repository.chat_listar_canais(user, operacao)


@router.get("/canais/{id_canal}/mensagens", dependencies=[Depends(require_permissions(_USAR))])
def listar_mensagens(
    id_canal: int,
    antes_de: int | None = None,
    limite: int | None = None,
    em_volta_de: int | None = None,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
    operacao: str = Depends(operacao_ativa),
):
    if em_volta_de:  # abrir a conversa no ponto da mensagem (busca): 25 antes e 25 depois
        return repository.chat_mensagens_em_volta(user, id_canal, em_volta_de, operacao)
    return repository.chat_mensagens(user, id_canal, antes_de=antes_de, limite=limite, operacao=operacao)


@router.get("/busca", dependencies=[Depends(require_permissions(_USAR))])
def buscar(q: str = "", canal: int | None = None, antes_de: int | None = None, desde: str | None = None,
           dias: int | None = None, por_pagina: int | None = None,
           user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository),
           operacao: str = Depends(operacao_ativa)):
    """Busca no texto e no nome do anexo, só no que a pessoa vê; mínimo 2 letras, sem maiúscula/acento. Padrão: últimos
    30 dias; `dias` = 30, 90, 365 ou 0 (tudo). `por_pagina`: 1 a 50 (padrão 20)."""
    return repository.chat_buscar(user, q, canal=canal, antes_de=antes_de, desde=desde, operacao=operacao,
                                  dias=dias, por_pagina=por_pagina)


@router.get("/canais/{id_canal}/marcaveis", dependencies=[Depends(require_permissions(_USAR))])
async def pessoas_marcaveis(
    id_canal: int,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
    operacao: str = Depends(operacao_ativa),
):
    """Quem pode ser marcado com @ neste canal: as pessoas que o veem (V096)."""
    return await run_in_threadpool(repository.chat_pessoas_marcaveis, user, id_canal, operacao)


@router.post("/canais/{id_canal}/mensagens", dependencies=[Depends(require_permissions(_USAR))])
async def enviar_mensagem(
    id_canal: int,
    payload: ChatEnviarRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
    operacao: str = Depends(operacao_ativa),
):
    limites.conferir_envio(user.username)
    mensagem = await run_in_threadpool(repository.chat_enviar, user, id_canal, payload.texto, payload.responde_a, None, operacao, payload.mencoes)
    await hub.publicar(mensagem["id_canal"], {"tipo": "mensagem", "id_canal": mensagem["id_canal"], "mensagem": mensagem})
    return mensagem


# ------------------------------------------------------------------ anexos (Etapa 3)
async def _analisar_e_avisar(id_anexo: int) -> None:
    """Depois da resposta: antivírus (via task_queue; sem Redis roda aqui mesmo, fora do pedido) e aviso em tempo real."""
    try:
        resultado = await run_in_threadpool(enfileirar, analisar_anexo, id_anexo)
    except Exception:  # noqa: BLE001 - o anexo continua "em análise"; nada quebra para quem enviou
        logger.exception("Chat: falha na análise do anexo %s.", id_anexo)
        return
    if isinstance(resultado, dict):  # com RQ quem termina é o worker (outro processo): a tela vê na próxima leitura
        await hub.publicar(resultado["id_canal"], {"tipo": "atualizada", "id_canal": resultado["id_canal"], "mensagem": resultado})


@router.post("/canais/{id_canal}/mensagens/anexo", dependencies=[Depends(require_permissions(_USAR))])
async def enviar_com_anexo(
    id_canal: int,
    background: BackgroundTasks,
    arquivo: UploadFile = File(...),
    texto: str = Form(""),
    responde_a: int | None = Form(None),
    mencoes: str = Form(""),  # ids separados por vírgula (V096)
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
    operacao: str = Depends(operacao_ativa),
):
    """1 anexo por mensagem (texto opcional). Tipo conferido pelo conteúdo; o anexo nasce "em análise"."""
    limites.conferir_envio(user.username, anexo=True)
    conteudo = await arquivo.read(anexos.LIMITE_DOCUMENTO + 1)
    if len(conteudo) > anexos.LIMITE_DOCUMENTO:
        raise HTTPException(status_code=422, detail=f"Arquivo maior que {anexos.LIMITE_DOCUMENTO // anexos.MB} MB.")
    mensagem = await run_in_threadpool(repository.chat_enviar, user, id_canal, texto, responde_a, (arquivo.filename or "", conteudo), operacao,
                                        [int(x) for x in mencoes.split(",") if x.strip().isdigit()])
    await hub.publicar(mensagem["id_canal"], {"tipo": "mensagem", "id_canal": mensagem["id_canal"], "mensagem": mensagem})
    if mensagem.get("anexo"):
        background.add_task(_analisar_e_avisar, mensagem["anexo"]["id"])
    return mensagem


@router.get("/anexos/{id_anexo}", dependencies=[Depends(require_permissions(_USAR))])
def baixar_anexo(id_anexo: int, request: Request, miniatura: bool = False, user: AuthenticatedUser = Depends(get_current_user),
                 repository: DatabaseRepository = Depends(get_repository), operacao: str = Depends(operacao_ativa)):
    """Só quem vê o canal (senão 404) e só depois do antivírus. PDF e imagem abrem no navegador; DOC/DOCX sempre baixam.

    `?miniatura=1` (30/11/2026): a imagem mostrada no balão/visor do chat é auditada como "anexo_visualizado"; o botão
    Baixar continua "anexo_baixado". Vale só para imagem: outro tipo pedido como miniatura conta como baixado.
    """
    dados = repository.chat_anexo_para_baixar(user, id_anexo, operacao)
    visualizado = miniatura and str(dados.get("mime") or "").startswith("image/")
    audit_action(repository, user, modulo="Chat", acao="anexo_visualizado" if visualizado else "anexo_baixado",
                 entidade="chat_anexo", entidade_id=str(id_anexo),
                 valor_novo={"nome": dados["nome"], "id_canal": dados["id_canal"], "tamanho": dados["tamanho"]}, request=request)
    disposicao = "inline" if dados["inline"] else "attachment"
    return StreamingResponse(
        dados["arquivo"],
        media_type=dados["mime"],
        headers={
            "Content-Disposition": f"{disposicao}; filename*=UTF-8''{quote(dados['nome'])}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/canais/{id_canal}/lido", dependencies=[Depends(require_permissions(_USAR))])
def marcar_lido(
    id_canal: int,
    payload: ChatLidoRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
    operacao: str = Depends(operacao_ativa),
):
    return repository.chat_marcar_lido(user, id_canal, payload.ate_id, operacao)


@router.put("/mensagens/{id_mensagem}", dependencies=[Depends(require_permissions(_USAR))])
async def editar_mensagem(
    id_mensagem: int,
    payload: ChatEditarRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
    operacao: str = Depends(operacao_ativa),
):
    """Só o autor, até 15 minutos depois de enviar. A versão anterior vai para chat_mensagens_historico."""
    mensagem = await run_in_threadpool(repository.chat_editar, user, id_mensagem, payload.texto, operacao)
    await hub.publicar(mensagem["id_canal"], {"tipo": "editada", "id_canal": mensagem["id_canal"], "mensagem": mensagem})
    return mensagem


# ------------------------------------------------------------------ curtir = li e relatório de leitura (Etapa 5)
async def _curtir(id_mensagem: int, curtir: bool, user, repository, operacao: str = "") -> dict:
    resultado = await run_in_threadpool(repository.chat_curtir, user, id_mensagem, curtir, operacao)
    # Tempo real: só a contagem, para quem vê o canal/DM (cada tela sabe se ela mesma curtiu).
    await hub.publicar(resultado["id_canal"], {"tipo": "curtida", "id_canal": resultado["id_canal"],
                                               "id_mensagem": resultado["id_mensagem"], "curtidas": resultado["curtidas"]})
    return resultado


@router.post("/mensagens/{id_mensagem}/curtir", dependencies=[Depends(require_permissions(_USAR))])
async def curtir(id_mensagem: int, user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository),
                operacao: str = Depends(operacao_ativa)):
    """Curtir = "li a mensagem" (confirmação de leitura; em Comunicados tira o pendente)."""
    return await _curtir(id_mensagem, True, user, repository, operacao)


@router.delete("/mensagens/{id_mensagem}/curtir", dependencies=[Depends(require_permissions(_USAR))])
async def descurtir(id_mensagem: int, user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository),
                    operacao: str = Depends(operacao_ativa)):
    """Descurtir: a curtida sai do número; a primeira confirmação de leitura continua no relatório."""
    return await _curtir(id_mensagem, False, user, repository, operacao)


@router.get("/mensagens/{id_mensagem}/leitura", dependencies=[Depends(require_permissions(_USAR))])
def relatorio_leitura(id_mensagem: int, user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository),
                     operacao: str = Depends(operacao_ativa)):
    """Quem leu e quem ainda não leu. Só o autor da mensagem e quem tem chat.administrar; conversa direta não tem."""
    return repository.chat_relatorio_leitura(user, id_mensagem, operacao)


@router.get("/mensagens/{id_mensagem}/leitura/exportar", dependencies=[Depends(require_permissions(_USAR))])
def exportar_leitura(id_mensagem: int, request: Request, user: AuthenticatedUser = Depends(get_current_user),
                     repository: DatabaseRepository = Depends(get_repository), operacao: str = Depends(operacao_ativa)):
    rel = repository.chat_relatorio_leitura(user, id_mensagem, operacao)
    colunas = ["Nome", "Cargo", "Situação", "Leu em (UTC)", "Curtida ativa"]
    linhas = [[p["nome"], p["cargo"], "Leu", p["leu_em"], p["curtida_ativa"]] for p in rel["leram"]]
    linhas += [[p["nome"], p["cargo"], "Não leu", "", ""] for p in rel["nao_leram"]]
    audit_action(repository, user, modulo="Chat", acao="leitura_exportada", entidade="chat_mensagem", entidade_id=str(id_mensagem),
                 valor_novo={"canal": rel["canal"]["id"], "leram": len(rel["leram"]), "nao_leram": len(rel["nao_leram"])}, request=request)
    nome = exportacao.nome_arquivo(f"chat-leitura-mensagem-{id_mensagem}", "csv")
    return Response(content=exportacao.gerar_csv(colunas, linhas), media_type=exportacao.MIME["csv"],
                    headers={"Content-Disposition": f'attachment; filename="{nome}"', "Access-Control-Expose-Headers": "Content-Disposition"})


# ------------------------------------------------------------------ conversa direta (Etapa 4)
@router.get("/diretas/pessoas", dependencies=[Depends(require_permissions(_USAR))])
def dm_pessoas(user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository),
               operacao: str = Depends(operacao_ativa)):
    """Com quem a pessoa pode abrir conversa direta (regra da Unidade: especificas, livre ou desligada)."""
    return repository.chat_dm_pessoas(user, operacao)


@router.post("/diretas", dependencies=[Depends(require_permissions(_USAR))])
async def dm_abrir(payload: ChatDmAbrirRequest, user: AuthenticatedUser = Depends(get_current_user),
                   repository: DatabaseRepository = Depends(get_repository), operacao: str = Depends(operacao_ativa)):
    """Abre (ou devolve) a DM. Só as 2 pessoas são avisadas para reler a lista e assinar a DM no tempo real."""
    dm = await run_in_threadpool(repository.chat_dm_abrir, user, payload.id_usuario, payload.unidade, operacao)
    logins = dm.pop("logins", [])
    await hub.publicar_usuarios(logins, {"tipo": "canais"})
    return dm


@router.put("/admin/unidades/{unidade}/dm", dependencies=[Depends(require_permissions(_ADMIN))])
async def admin_regra_dm(unidade: str, payload: ChatRegraDmRequest, request: Request,
                         user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    resultado = await run_in_threadpool(repository.chat_admin_definir_regra_dm, user, unidade, payload.regra,
                                          payload.pessoas, payload.perfis)
    audit_action(repository, user, modulo="Chat", acao="regra_dm_alterada", entidade="chat_unidade", entidade_id=resultado["unidade"],
                 valor_anterior={"regra_dm": resultado["regra_anterior"], "pessoas": resultado["pessoas_anteriores"], "perfis": resultado["perfis_anteriores"]},
                 valor_novo={"regra_dm": resultado["regra_dm"], "pessoas": resultado["pessoas"], "perfis": resultado["perfis"]}, request=request)
    await _avisar_canais_mudaram()
    return resultado


@router.put("/admin/unidades/{unidade}/icone", dependencies=[Depends(require_permissions(_ADMIN))])
async def admin_icone(unidade: str, payload: ChatIconeRequest, request: Request,
                      user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    resultado = await run_in_threadpool(repository.chat_admin_definir_icone, user, unidade, payload.icone)
    audit_action(repository, user, modulo="Chat", acao="icone_alterado", entidade="chat_unidade", entidade_id=resultado["unidade"],
                 valor_anterior={"icone": resultado["icone_anterior"]}, valor_novo={"icone": resultado["icone"]}, request=request)
    await _avisar_canais_mudaram()
    return resultado


# ------------------------------------------------------------------ prazo de guarda (Etapa 7; só o Administrador)
@router.get("/admin/retencao", dependencies=[Depends(require_permissions(_ADMIN))])
def admin_retencao(user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    return repository.chat_retencao_config(user)


@router.get("/admin/retencao/previa", dependencies=[Depends(require_permissions(_ADMIN))])
def admin_retencao_previa(meses: int, user: AuthenticatedUser = Depends(get_current_user),
                          repository: DatabaseRepository = Depends(get_repository)):
    return repository.chat_retencao_previa(user, meses)


@router.put("/admin/retencao", dependencies=[Depends(require_permissions(_ADMIN))])
async def admin_definir_retencao(payload: ChatRetencaoRequest, request: Request, user: AuthenticatedUser = Depends(get_current_user),
                                 repository: DatabaseRepository = Depends(get_repository)):
    resultado = await run_in_threadpool(repository.chat_retencao_definir, user, payload.retencao_meses, payload.confirmar)
    audit_action(repository, user, modulo="Chat", acao="prazo_guarda_alterado", entidade="chat_config", entidade_id="1",
                 valor_anterior={"retencao_meses": resultado["anterior"]},
                 valor_novo={"retencao_meses": resultado["retencao_meses"], "a_apagar": resultado["a_apagar"]}, request=request)
    return resultado


# ------------------------------------------------------------------ administrar canais (Etapa 2; a tela vem depois)
@router.get("/admin/unidades", dependencies=[Depends(require_permissions(_ADMIN, _CRIAR, _PROPRIOS))])
def admin_unidades(user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    return repository.chat_admin_unidades(user)


@router.get("/admin/canais", dependencies=[Depends(require_permissions(_ADMIN, _CRIAR, _PROPRIOS))])
def admin_listar_canais(unidade: str, user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    return repository.chat_admin_canais(user, unidade)


async def _avisar_canais_mudaram() -> None:
    await hub.publicar_todos({"tipo": "canais"})


@router.post("/admin/canais", dependencies=[Depends(require_permissions(_ADMIN, _CRIAR))])
async def admin_criar_canal(
    payload: ChatCanalNovoRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    canal = await run_in_threadpool(repository.chat_admin_criar, user, payload.unidade, payload.model_dump())
    audit_action(repository, user, modulo="Chat", acao="canal_criado", entidade="chat_canal", entidade_id=str(canal["id"]),
                 valor_novo=canal, request=request)
    await _avisar_canais_mudaram()
    return canal


@router.put("/admin/canais/{id_canal}", dependencies=[Depends(require_permissions(_ADMIN, _PROPRIOS))])
async def admin_editar_canal(
    id_canal: int,
    payload: ChatCanalRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    antes, depois = await run_in_threadpool(repository.chat_admin_editar, user, id_canal, payload.model_dump())
    audit_action(repository, user, modulo="Chat", acao="canal_editado", entidade="chat_canal", entidade_id=str(id_canal),
                 valor_anterior=antes, valor_novo=depois, request=request)
    await _avisar_canais_mudaram()
    return depois


@router.get("/admin/canais/{id_canal}/pessoas", dependencies=[Depends(require_permissions(_ADMIN, _PROPRIOS))])
def admin_pessoas_do_canal(id_canal: int, user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    """Quem vê o canal agora e como entrou (cargo, equipe ou escolhida pelo nome)."""
    return repository.chat_admin_pessoas_do_canal(user, id_canal)


@router.delete("/admin/canais/{id_canal}/pessoas/{id_usuario}", dependencies=[Depends(require_permissions(_ADMIN, _PROPRIOS))])
async def admin_tirar_pessoa(id_canal: int, id_usuario: int, request: Request, user: AuthenticatedUser = Depends(get_current_user),
                             repository: DatabaseRepository = Depends(get_repository)):
    """Tira uma pessoa escolhida pelo nome: o canal some para ela (a tela dela relê os canais pelo tempo real)."""
    antes, depois = await run_in_threadpool(repository.chat_admin_tirar_pessoa, user, id_canal, id_usuario)
    audit_action(repository, user, modulo="Chat", acao="pessoa_tirada_do_canal", entidade="chat_canal", entidade_id=str(id_canal),
                 valor_anterior=antes, valor_novo=depois, request=request)
    await _avisar_canais_mudaram()
    return depois


async def _arquivar(id_canal: int, arquivar: bool, request: Request, user, repository) -> dict:
    canal = await run_in_threadpool(repository.chat_admin_arquivar, user, id_canal, arquivar)
    audit_action(repository, user, modulo="Chat", acao="canal_arquivado" if arquivar else "canal_desarquivado",
                 entidade="chat_canal", entidade_id=str(id_canal), valor_novo=canal, request=request)
    await _avisar_canais_mudaram()
    return canal


@router.post("/admin/canais/{id_canal}/arquivar", dependencies=[Depends(require_permissions(_ADMIN, _PROPRIOS))])
async def admin_arquivar_canal(id_canal: int, request: Request, user: AuthenticatedUser = Depends(get_current_user),
                               repository: DatabaseRepository = Depends(get_repository)):
    return await _arquivar(id_canal, True, request, user, repository)


@router.post("/admin/canais/{id_canal}/desarquivar", dependencies=[Depends(require_permissions(_ADMIN))])
async def admin_desarquivar_canal(id_canal: int, request: Request, user: AuthenticatedUser = Depends(get_current_user),
                                  repository: DatabaseRepository = Depends(get_repository)):
    return await _arquivar(id_canal, False, request, user, repository)


# ------------------------------------------------------------------ moderação (V094): aba Conversas em Tecnologia > Chat
_EXPORTAR = r.PERMISSAO_EXPORTAR
_MODERAR = r.PERMISSAO_MODERAR


def _filtro(operacao: str = "", id_canal: int | None = None, de: str = "", ate: str = "", q: str = "", pagina: int = 1) -> dict:
    return {"operacao": operacao, "id_canal": id_canal, "de": de, "ate": ate, "q": q, "pagina": pagina}


@router.get("/moderacao/conversas", dependencies=[Depends(require_permissions(_EXPORTAR, _MODERAR))])
def moderacao_conversas(operacao: str = "", id_canal: int | None = None, de: str = "", ate: str = "", q: str = "", pagina: int = 1,
                        user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    return repository.chat_conversas(user, _filtro(operacao, id_canal, de, ate, q, pagina))


@router.get("/moderacao/conversas/exportar", dependencies=[Depends(require_permissions(_EXPORTAR))])
def moderacao_exportar(request: Request, formato: str = "csv", operacao: str = "", id_canal: int | None = None, de: str = "", ate: str = "",
                       q: str = "", user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    """Baixa as conversas do filtro em CSV ou TXT. Fica na Auditoria (quem, quando, filtro e quantidade; nunca o conteúdo)."""
    if formato not in ("csv", "txt"):
        raise HTTPException(status_code=422, detail="Formato inválido. Use csv ou txt.")
    filtro = _filtro(operacao, id_canal, de, ate, q)
    registros = repository.chat_conversas_exportar(user, filtro)
    audit_action(repository, user, modulo="Chat", acao="conversas_exportadas", entidade="chat_conversas", entidade_id="filtro",
                 valor_novo={"formato": formato, "mensagens": len(registros), "operacao": operacao or "todas", "id_canal": id_canal,
                             "de": de or None, "ate": ate or None, "busca": bool(q.strip())}, request=request)
    conteudo = moderacao.gerar_csv(registros) if formato == "csv" else moderacao.gerar_txt(registros)
    nome = exportacao.nome_arquivo("chat-conversas", formato)
    return Response(content=conteudo, media_type="text/csv; charset=utf-8" if formato == "csv" else "text/plain; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{nome}"', "Access-Control-Expose-Headers": "Content-Disposition"})


@router.put("/moderacao/mensagens/{id_mensagem}", dependencies=[Depends(require_permissions(_MODERAR))])
async def moderacao_editar(id_mensagem: int, payload: ChatEditarRequest, request: Request, user: AuthenticatedUser = Depends(get_current_user),
                           repository: DatabaseRepository = Depends(get_repository)):
    anterior, mensagem = await run_in_threadpool(repository.chat_moderar_editar, user, id_mensagem, payload.texto)
    audit_action(repository, user, modulo="Chat", acao="mensagem_editada_moderacao", entidade="chat_mensagem", entidade_id=str(id_mensagem),
                 valor_anterior={"texto": anterior}, valor_novo={"texto": mensagem["texto"]}, request=request)
    await hub.publicar(mensagem["id_canal"], {"tipo": "editada", "id_canal": mensagem["id_canal"], "mensagem": mensagem})
    return mensagem


@router.delete("/moderacao/mensagens/{id_mensagem}", dependencies=[Depends(require_permissions(_MODERAR))])
async def moderacao_excluir(id_mensagem: int, request: Request, user: AuthenticatedUser = Depends(get_current_user),
                            repository: DatabaseRepository = Depends(get_repository)):
    mensagem = await run_in_threadpool(repository.chat_moderar_excluir, user, id_mensagem)
    audit_action(repository, user, modulo="Chat", acao="mensagem_excluida_moderacao", entidade="chat_mensagem", entidade_id=str(id_mensagem),
                 valor_novo={"id_canal": mensagem["id_canal"]}, request=request)
    await hub.publicar(mensagem["id_canal"], {"tipo": "atualizada", "id_canal": mensagem["id_canal"], "mensagem": mensagem})
    return mensagem


async def _fechar(id_canal: int, fechar: bool, request: Request, user, repository) -> dict:
    canal = await run_in_threadpool(repository.chat_moderar_fechar, user, id_canal, fechar)
    audit_action(repository, user, modulo="Chat", acao="canal_fechado" if fechar else "canal_reaberto", entidade="chat_canal",
                 entidade_id=str(id_canal), valor_novo={"nome": canal["nome"], "unidade": canal["unidade"]}, request=request)
    await _avisar_canais_mudaram()
    return canal


@router.post("/moderacao/canais/{id_canal}/fechar", dependencies=[Depends(require_permissions(_MODERAR))])
async def moderacao_fechar(id_canal: int, request: Request, user: AuthenticatedUser = Depends(get_current_user),
                           repository: DatabaseRepository = Depends(get_repository)):
    return await _fechar(id_canal, True, request, user, repository)


@router.post("/moderacao/canais/{id_canal}/reabrir", dependencies=[Depends(require_permissions(_MODERAR))])
async def moderacao_reabrir(id_canal: int, request: Request, user: AuthenticatedUser = Depends(get_current_user),
                            repository: DatabaseRepository = Depends(get_repository)):
    return await _fechar(id_canal, False, request, user, repository)


# ------------------------------------------------------------------ tempo real
def _origem_permitida(websocket: WebSocket) -> bool:
    """Origin ausente = cliente que não é navegador (ok). Presente: precisa estar em cors_allow_origins ("*" libera) ou ser
    a própria origem do Conecta (mesmo host do pedido), para o chat servido no mesmo endereço continuar funcionando."""
    origem = (websocket.headers.get("origin") or "").strip().rstrip("/")
    if not origem:
        return True
    permitidas = {o.strip().rstrip("/").lower() for o in get_settings().cors_allow_origins}
    if "*" in permitidas or origem.lower() in permitidas:
        return True
    host = (websocket.headers.get("host") or "").strip().lower()
    return bool(host) and urlsplit(origem).netloc.lower() == host


def _autorizar(token: str) -> tuple[AuthenticatedUser | None, int]:
    """(usuário, 0) quando pode conectar; (None, código de fechamento) quando não."""
    try:
        user = usuario_do_token(token)
    except HTTPException:
        return None, FECHA_SEM_SESSAO
    if user.deve_trocar_senha:
        return None, FECHA_SEM_SESSAO
    if not user.has_permission(_USAR):
        return None, FECHA_SEM_PERMISSAO
    return user, 0


@router.websocket("/ws")
async def tempo_real(websocket: WebSocket):
    if not _origem_permitida(websocket):  # só recusa quando o cabeçalho Origin vem e não é do Conecta; sem Origin segue
        await _fechar(websocket, FECHA_SEM_PERMISSAO, "Origem não permitida.")
        return
    await websocket.accept()
    try:
        primeira = await asyncio.wait_for(websocket.receive_json(), timeout=PRAZO_AUTENTICAR_SEGUNDOS)
    except (asyncio.TimeoutError, WebSocketDisconnect, ValueError, KeyError):
        await _fechar(websocket, FECHA_SEM_SESSAO, "Sessão obrigatória.")
        return
    token = str(primeira.get("token") or "") if isinstance(primeira, dict) and primeira.get("tipo") == "auth" else ""
    user, codigo = (await run_in_threadpool(_autorizar, token)) if token else (None, FECHA_SEM_SESSAO)
    if user is None:
        await _fechar(websocket, codigo, "Sessão obrigatória." if codigo == FECHA_SEM_SESSAO else "Sem acesso ao Chat.")
        return

    repository = get_repository()
    operacao = str(primeira.get("operacao") or "").strip()  # operação ativa do seletor (o WebSocket não leva cabeçalho)
    canais = await _canais_da_operacao(repository, user, operacao)
    if not canais:  # Chat desligado em todas as Unidades da pessoa: nada a receber
        await _fechar(websocket, FECHA_SEM_PERMISSAO, "Chat desligado nas suas Unidades.")
        return
    conexao = Conexao(socket=websocket, usuario=user.username, canais=canais)
    if not await hub.entrar_limitado(conexao, MAX_CONEXOES_POR_USUARIO):
        await _fechar(websocket, FECHA_LIMITE, "Conexões demais abertas. Feche outras abas do Conecta.")
        return
    validado_em = time.monotonic()
    try:
        await websocket.send_json({"tipo": "pronto", "canais": sorted(canais)})
        while True:
            try:
                evento = await asyncio.wait_for(websocket.receive_json(), timeout=REVALIDAR_A_CADA_SEGUNDOS)
            except asyncio.TimeoutError:
                evento = None
            except ValueError:
                evento = None  # texto que não é JSON: ignora
            sincronizar = isinstance(evento, dict) and evento.get("tipo") == "sync"
            if sincronizar or time.monotonic() - validado_em >= REVALIDAR_A_CADA_SEGUNDOS:
                user, codigo = await run_in_threadpool(_autorizar, token)
                if user is None:
                    await _fechar(websocket, codigo, "Sessão encerrada.")
                    return
                if sincronizar and "operacao" in evento:  # trocou de operação no seletor: reassina só os canais da nova
                    operacao = str(evento.get("operacao") or "").strip()
                canais = await _canais_da_operacao(repository, user, operacao)
                if not canais:
                    await _fechar(websocket, FECHA_SEM_PERMISSAO, "Chat desligado nas suas Unidades.")
                    return
                await hub.atualizar_canais(conexao, canais)
                validado_em = time.monotonic()
            if isinstance(evento, dict) and evento.get("tipo") == "ping":
                await websocket.send_json({"tipo": "pong"})
    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001 - falha de uma conexão nunca derruba as outras
        logger.exception("Chat: conexão em tempo real de %s caiu com erro.", user.username if user else "?")
    finally:
        await hub.sair(conexao)


async def _canais_da_operacao(repository, user, operacao: str) -> frozenset[int]:
    """Canais da operação ativa (e só dela). Operação fora do escopo = nenhum canal (a conexão fecha)."""
    try:
        return frozenset(await run_in_threadpool(repository.chat_ids_canais, user, operacao))
    except HTTPException:
        return frozenset()


async def _fechar(websocket: WebSocket, codigo: int, motivo: str) -> None:
    try:
        await websocket.close(code=codigo, reason=motivo)
    except Exception:  # noqa: BLE001 - já fechada pelo outro lado
        pass
