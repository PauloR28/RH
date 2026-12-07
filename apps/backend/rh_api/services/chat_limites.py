"""Chat interno: limites de uso por pessoa (07/12/2026), em memória.

O Conecta roda em 1 processo (uvicorn sem --workers; ver chat_hub.py), então um dicionário com trava basta. Com mais de um
processo cada um contaria separado (o limite efetivo seria maior, nunca menor). Janela deslizante de 60 s:
  * 30 mensagens por minuto por pessoa (texto ou anexo);
  * 5 anexos por minuto por pessoa (além de contar como mensagem).
Excedeu = 429 com mensagem curta. Entradas velhas são descartadas a cada consulta e o dicionário é varrido de tempos em tempos.
"""

from __future__ import annotations

import threading
import time
from collections import deque

from fastapi import HTTPException

JANELA_SEGUNDOS = 60.0
MAX_MENSAGENS_POR_JANELA = 30
MAX_ANEXOS_POR_JANELA = 5
MENSAGEM_LIMITE = "Muitas mensagens em pouco tempo. Aguarde alguns segundos."
_VARREDURA_A_CADA = 120.0

_lock = threading.Lock()
_registros: dict[tuple[str, str], deque] = {}
_ultima_varredura = 0.0


def _descartar_velhos(fila: deque, agora: float) -> None:
    while fila and agora - fila[0] >= JANELA_SEGUNDOS:
        fila.popleft()


def _varrer(agora: float) -> None:
    global _ultima_varredura
    if agora - _ultima_varredura < _VARREDURA_A_CADA:
        return
    _ultima_varredura = agora
    for chave in list(_registros):
        fila = _registros[chave]
        _descartar_velhos(fila, agora)
        if not fila:
            del _registros[chave]


def conferir_envio(usuario: str, *, anexo: bool = False, agora: float | None = None) -> None:
    """Registra um envio da pessoa ou levanta 429. Anexo conta nos dois limites; nada é registrado se algum estourar."""
    agora = time.monotonic() if agora is None else agora
    usuario = str(usuario or "").lower()
    limites = [("mensagem", MAX_MENSAGENS_POR_JANELA)] + ([("anexo", MAX_ANEXOS_POR_JANELA)] if anexo else [])
    with _lock:
        _varrer(agora)
        filas = []
        for tipo, maximo in limites:
            fila = _registros.setdefault((usuario, tipo), deque())
            _descartar_velhos(fila, agora)
            if len(fila) >= maximo:
                espera = max(1, int(JANELA_SEGUNDOS - (agora - fila[0])) + 1)
                raise HTTPException(status_code=429, detail=MENSAGEM_LIMITE, headers={"Retry-After": str(espera)})
            filas.append(fila)
        for fila in filas:
            fila.append(agora)


def reiniciar() -> None:
    """Só para testes."""
    global _ultima_varredura
    with _lock:
        _registros.clear()
        _ultima_varredura = 0.0
