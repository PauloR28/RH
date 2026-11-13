"""Chat interno, Etapa 1 (13/nov/2026) — rotas HTTP e tempo real (/chat/ws). Regras em repositories/chat.py e
services/chat_regras.py; hub em services/chat_hub.py.

Tempo real: o navegador abre `/chat/ws` e, na PRIMEIRA mensagem, manda `{"tipo": "auth", "token": "<o mesmo token da sessão>"}`
(navegador não põe cabeçalho Authorization em WebSocket, e token na URL vazaria para logs de proxy). Sem sessão válida em
10 s, ou sem `chat.usar`, ou com o Chat desligado em todas as Unidades da pessoa, o servidor fecha a conexão (4401 / 4403). A cada 60 s a conexão revalida a sessão (token revogado
ou vencido = fecha) e recalcula os canais da pessoa (vínculo de Unidade e função ligada mudam sem precisar reconectar).
Enviar mensagem é sempre pelo HTTP (mesmas checagens das outras rotas); o WebSocket só avisa.
"""

from __future__ import annotations

import asyncio
import logging
import time

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from ..auth import AuthenticatedUser
from ..dependencies import get_current_user, get_repository, require_permissions, usuario_do_token
from ..repositories import DatabaseRepository
from ..schemas.chat import ChatEnviarRequest, ChatLidoRequest
from ..services import chat_regras as r
from ..services.chat_hub import Conexao, hub

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])

_USAR = r.PERMISSAO_USAR
PRAZO_AUTENTICAR_SEGUNDOS = 10.0
REVALIDAR_A_CADA_SEGUNDOS = 60.0
FECHA_SEM_SESSAO = 4401
FECHA_SEM_PERMISSAO = 4403


@router.get("/canais", dependencies=[Depends(require_permissions(_USAR))])
def listar_canais(user: AuthenticatedUser = Depends(get_current_user), repository: DatabaseRepository = Depends(get_repository)):
    return repository.chat_listar_canais(user)


@router.get("/canais/{id_canal}/mensagens", dependencies=[Depends(require_permissions(_USAR))])
def listar_mensagens(
    id_canal: int,
    antes_de: int | None = None,
    limite: int | None = None,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.chat_mensagens(user, id_canal, antes_de=antes_de, limite=limite)


@router.post("/canais/{id_canal}/mensagens", dependencies=[Depends(require_permissions(_USAR))])
async def enviar_mensagem(
    id_canal: int,
    payload: ChatEnviarRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    mensagem = await run_in_threadpool(repository.chat_enviar, user, id_canal, payload.texto, payload.responde_a)
    await hub.publicar(mensagem["id_canal"], {"tipo": "mensagem", "id_canal": mensagem["id_canal"], "mensagem": mensagem})
    return mensagem


@router.post("/canais/{id_canal}/lido", dependencies=[Depends(require_permissions(_USAR))])
def marcar_lido(
    id_canal: int,
    payload: ChatLidoRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repository: DatabaseRepository = Depends(get_repository),
):
    return repository.chat_marcar_lido(user, id_canal, payload.ate_id)


# ------------------------------------------------------------------ tempo real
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
    canais = frozenset(await run_in_threadpool(repository.chat_ids_canais, user))
    if not canais:  # Chat desligado em todas as Unidades da pessoa: nada a receber
        await _fechar(websocket, FECHA_SEM_PERMISSAO, "Chat desligado nas suas Unidades.")
        return
    conexao = Conexao(socket=websocket, usuario=user.username, canais=canais)
    await hub.entrar(conexao)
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
            if time.monotonic() - validado_em >= REVALIDAR_A_CADA_SEGUNDOS:
                user, codigo = await run_in_threadpool(_autorizar, token)
                if user is None:
                    await _fechar(websocket, codigo, "Sessão encerrada.")
                    return
                canais = frozenset(await run_in_threadpool(repository.chat_ids_canais, user))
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


async def _fechar(websocket: WebSocket, codigo: int, motivo: str) -> None:
    try:
        await websocket.close(code=codigo, reason=motivo)
    except Exception:  # noqa: BLE001 - já fechada pelo outro lado
        pass
