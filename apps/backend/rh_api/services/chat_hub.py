"""Hub em memória do Chat interno (Etapa 1): quem está conectado em `/chat/ws` e em quais canais.

O Conecta roda em 1 processo (run.py / tarefa agendada), então um dicionário em memória basta. Com mais de um processo
(vários workers), cada um só avisaria os próprios conectados; a tela continua certa porque consulta a cada 15 s quando
fica sem aviso, mas o "na hora" exigiria um barramento (ex.: Redis) — fora desta etapa.

O hub nunca decide acesso: a lista de canais de cada conexão vem do repositório (mesmas regras das rotas HTTP) e é
recalculada periodicamente pelo próprio /chat/ws.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(eq=False)
class Conexao:
    socket: Any
    usuario: str
    canais: frozenset[int] = field(default_factory=frozenset)


class ChatHub:
    def __init__(self) -> None:
        self._conexoes: set[Conexao] = set()
        self._lock = threading.Lock()  # trechos curtos, sem await dentro: vale entre loops (TestClient) e threads

    async def entrar(self, conexao: Conexao) -> None:
        with self._lock:
            self._conexoes.add(conexao)

    async def entrar_limitado(self, conexao: Conexao, maximo: int) -> bool:
        """Entra só se a pessoa tem menos de `maximo` conexões (a nova é recusada; as antigas continuam). Atômico."""
        with self._lock:
            if sum(1 for c in self._conexoes if c.usuario == conexao.usuario) >= maximo:
                return False
            self._conexoes.add(conexao)
            return True

    async def sair(self, conexao: Conexao) -> None:
        with self._lock:
            self._conexoes.discard(conexao)

    async def atualizar_canais(self, conexao: Conexao, canais: frozenset[int]) -> None:
        with self._lock:
            conexao.canais = frozenset(canais)

    def total(self) -> int:
        return len(self._conexoes)

    async def publicar_todos(self, evento: dict) -> int:
        """Aviso para todas as conexões (ex.: a configuração de um canal mudou: cada tela relê os seus canais)."""
        with self._lock:
            alvos = list(self._conexoes)
        enviados = 0
        for conexao in alvos:
            try:
                await conexao.socket.send_json(evento)
                enviados += 1
            except Exception:  # noqa: BLE001
                await self.sair(conexao)
        return enviados

    async def publicar_usuarios(self, logins, evento: dict) -> int:
        """Aviso só para as conexões destas pessoas (ex.: DM nova: as 2 relêem a lista)."""
        alvo_logins = {str(x) for x in logins}
        with self._lock:
            alvos = [c for c in self._conexoes if c.usuario in alvo_logins]
        enviados = 0
        for conexao in alvos:
            try:
                await conexao.socket.send_json(evento)
                enviados += 1
            except Exception:  # noqa: BLE001
                await self.sair(conexao)
        return enviados

    async def publicar(self, id_canal: int, evento: dict) -> int:
        """Manda o evento a todas as conexões que podem ver o canal. Devolve quantas receberam."""
        with self._lock:
            alvos = [c for c in self._conexoes if int(id_canal) in c.canais]
        enviados = 0
        for conexao in alvos:
            try:
                await conexao.socket.send_json(evento)
                enviados += 1
            except Exception:  # noqa: BLE001 - conexão caída: o laço do /chat/ws a remove ao perceber
                logger.debug("Chat: falha ao avisar uma conexão de %s; será descartada.", conexao.usuario)
                await self.sair(conexao)
        return enviados


hub = ChatHub()
