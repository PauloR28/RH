"""Moderação do Chat (V094): filtros e arquivos da aba "Conversas" em Tecnologia > Chat. Funções puras (sem banco).

Datas do filtro são dias no horário de Brasília; o banco guarda UTC. Brasília não tem horário de verão desde 2019: UTC-3 fixo.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Sequence

from .wfm_historico import _proteger

FUSO = timezone(timedelta(hours=-3))
LIMITE_EXPORTACAO = 50000
TAMANHO_LISTA = 50
COLUNAS_EXPORTACAO = ("Nome", "Mensagem", "Data de envio", "Quem curtiu", "Canal", "Operação")


class FiltroInvalido(ValueError):
    pass


def dia(valor: Any) -> date | None:
    texto = str(valor or "").strip()
    if not texto:
        return None
    try:
        return date.fromisoformat(texto)
    except ValueError as exc:
        raise FiltroInvalido("Data inválida. Use o formato AAAA-MM-DD.") from exc


def intervalo_utc(de: Any, ate: Any) -> tuple[datetime | None, datetime | None]:
    """[início, fim) em UTC sem fuso (como o banco guarda): `de` 00:00 e `ate` 24:00 de Brasília."""
    d, a = dia(de), dia(ate)
    if d and a and a < d:
        raise FiltroInvalido("A data final é anterior à inicial.")
    ini = datetime.combine(d, datetime.min.time(), FUSO).astimezone(timezone.utc).replace(tzinfo=None) if d else None
    fim = datetime.combine(a + timedelta(days=1), datetime.min.time(), FUSO).astimezone(timezone.utc).replace(tzinfo=None) if a else None
    return ini, fim


def like(texto: Any) -> str | None:
    """Termo para LIKE ... ESCAPE '\\' (curingas digitados pela pessoa viram texto comum)."""
    t = str(texto or "").strip()[:100]
    if not t:
        return None
    return "%" + re.sub(r"([\\%_\[])", r"\\\1", t) + "%"


def hora_local(valor: Any) -> str:
    if not isinstance(valor, datetime):
        return ""
    return valor.replace(tzinfo=timezone.utc).astimezone(FUSO).strftime("%d/%m/%Y %H:%M")


def linhas_exportacao(registros: Sequence[dict]) -> list[list[str]]:
    return [[x["autor"], x["texto"], hora_local(x["criado_em"]), "; ".join(x["curtiram"]), x["canal"], x["operacao"]] for x in registros]


def gerar_csv(registros: Sequence[dict]) -> bytes:
    """CSV para Excel em português (separador ;, UTF-8 com BOM). Células que começariam com = + - @ ganham aspa (injeção de fórmula)."""
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";", lineterminator="\r\n")
    escritor.writerow(COLUNAS_EXPORTACAO)
    for linha in linhas_exportacao(registros):
        escritor.writerow([_proteger(c) for c in linha])
    return b"\xef\xbb\xbf" + saida.getvalue().encode("utf-8")


def gerar_txt(registros: Sequence[dict]) -> bytes:
    blocos = []
    for nome, texto, data, curtiram, canal, operacao in linhas_exportacao(registros):
        blocos.append(
            f"[{data}] {nome}\nOperação: {operacao} · Canal: {canal}\n{texto}\nQuem curtiu: {curtiram or 'ninguém'}\n"
        )
    return ("\r\n".join(b.replace("\n", "\r\n") for b in blocos)).encode("utf-8-sig")
