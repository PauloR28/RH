"""Chat interno, Etapa 7 (14/nov/2026): prazo de guarda das mensagens (LGPD). Regras puras, sem banco.

Decisões do Paulo (14/nov/2026):
  * um prazo só, para o chat todo; padrão 4 meses; opções 2, 4, 6 ou 12 meses; só o Administrador muda;
  * quando vence, a rotina diária apaga de vez a mensagem, o histórico de edições, as curtidas (quem leu) e os anexos;
  * ANTES de apagar, as conversas (texto e dados, SEM mídias e arquivos) vão para um ZIP na pasta `chat-arquivo`, que
    fica dentro da pasta de dados e por isso entra no backup de produção. Os anexos do chat ficam fora do backup.

Arquivos de `chat-arquivo` ficam no servidor por `ARQUIVO_MANTER_MESES` (12) e depois a própria rotina os remove: a
cópia longa é a do backup externo (retenção mensal de 12 meses em backup-producao.ps1).

Configuração por variável de ambiente (opcional):
  RH_CHAT_ARQUIVO_DIR   pasta dos ZIPs (padrão: <pasta de dados>/chat-arquivo, ao lado de log-archive)
  RH_CHAT_RETENCAO_ENABLED  liga/desliga a rotina (padrão: ligada)
"""

from __future__ import annotations

import calendar
import json
import os
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

OPCOES_MESES = (2, 4, 6, 12)
PADRAO_MESES = 4
ARQUIVO_MANTER_MESES = 12
LOTE = 2000
PREFIXO_ARQUIVO = "chat_mensagens_"


class PrazoInvalido(ValueError):
    pass


def meses_validos(valor: Any) -> int:
    try:
        meses = int(valor)
    except (TypeError, ValueError):
        raise PrazoInvalido("Escolha um prazo de 2, 4, 6 ou 12 meses.") from None
    if meses not in OPCOES_MESES:
        raise PrazoInvalido("Escolha um prazo de 2, 4, 6 ou 12 meses.")
    return meses


def subtrair_meses(data: datetime, meses: int) -> datetime:
    """Mesmo dia, `meses` antes; se o dia não existe no mês de destino (31 -> fevereiro), usa o último dia."""
    total = data.year * 12 + (data.month - 1) - meses
    ano, mes = divmod(total, 12)
    mes += 1
    dia = min(data.day, calendar.monthrange(ano, mes)[1])
    return data.replace(year=ano, month=mes, day=dia)


def corte(agora: datetime, meses: int) -> datetime:
    """Mensagens criadas ANTES deste instante (UTC) estão vencidas."""
    return subtrair_meses(agora.replace(microsecond=0), meses)


def habilitada() -> bool:
    return os.getenv("RH_CHAT_RETENCAO_ENABLED", "true").strip().lower() not in {"0", "false", "no", "off", "nao", "não"}


def pasta_arquivo(settings: Any) -> Path:
    pasta = os.getenv("RH_CHAT_ARQUIVO_DIR", "").strip()
    if pasta:
        return Path(pasta)
    return Path(str(getattr(settings, "training_upload_dir", "data/private/training-uploads"))).parent / "chat-arquivo"


def _iso(valor: Any) -> Any:
    if isinstance(valor, datetime):
        return valor.replace(tzinfo=None).isoformat(timespec="seconds") + "Z"
    return valor


def montar_registros(mensagens: list[dict], historico: list[dict], curtidas: list[dict], anexos: list[dict]) -> list[dict]:
    """Uma entrada por mensagem, com tudo o que é dela. Anexo vai só como dado (nome, tipo, tamanho, hash), sem o arquivo."""
    por_id: dict[int, dict] = {}
    for m in mensagens:
        item = {k: _iso(v) for k, v in m.items()}
        item.update(historico_edicoes=[], curtidas=[], anexos=[])
        por_id[int(m["id_mensagem"])] = item
    for h in historico:
        alvo = por_id.get(int(h["id_mensagem"]))
        if alvo is not None:
            alvo["historico_edicoes"].append({k: _iso(v) for k, v in h.items() if k != "id_mensagem"})
    for c in curtidas:
        alvo = por_id.get(int(c["id_mensagem"]))
        if alvo is not None:
            alvo["curtidas"].append({k: _iso(v) for k, v in c.items() if k != "id_mensagem"})
    for a in anexos:
        alvo = por_id.get(int(a["id_mensagem"]))
        if alvo is not None:
            alvo["anexos"].append({k: _iso(v) for k, v in a.items() if k not in ("id_mensagem", "chave")})
    return list(por_id.values())


def gravar_arquivo(pasta: Path, registros: list[dict], *, agora: datetime, corte_em: datetime, meses: int, sequencia: int = 0) -> Path:
    """ZIP com 1 JSON. Grava em `.parcial`, confere e só então renomeia: se falhar, nada é apagado do banco."""
    pasta.mkdir(parents=True, exist_ok=True)
    base = f"{PREFIXO_ARQUIVO}{agora:%Y%m%d_%H%M%S}_{sequencia:03d}"
    destino = pasta / f"{base}.zip"
    temporario = pasta / f"{base}.zip.parcial"
    conteudo = {
        "gerado_em": _iso(agora),
        "motivo": f"Prazo de guarda do Chat ({meses} meses): mensagens criadas antes de {_iso(corte_em)}.",
        "observacao": "Somente texto e dados. Midias e arquivos anexados nao sao guardados.",
        "total": len(registros),
        "mensagens": registros,
    }
    dados = json.dumps(conteudo, ensure_ascii=False, indent=1, default=str).encode("utf-8")
    with zipfile.ZipFile(temporario, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as arquivo:
        arquivo.writestr(f"{base}.json", dados)
    with zipfile.ZipFile(temporario) as conferencia:
        if conferencia.testzip() is not None:
            raise OSError("ZIP do chat corrompido; nada foi apagado do banco.")
        if json.loads(conferencia.read(f"{base}.json"))["total"] != len(registros):
            raise OSError("ZIP do chat incompleto; nada foi apagado do banco.")
    temporario.replace(destino)
    return destino


def limpar_arquivos_antigos(pasta: Path, agora: datetime) -> list[str]:
    """Remove do servidor os ZIPs com mais de `ARQUIVO_MANTER_MESES` (a cópia longa fica no backup externo)."""
    if not pasta.exists():
        return []
    limite = subtrair_meses(agora, ARQUIVO_MANTER_MESES)
    removidos = []
    for arquivo in pasta.glob(f"{PREFIXO_ARQUIVO}*.zip"):
        try:
            data = datetime.strptime(arquivo.name[len(PREFIXO_ARQUIVO):len(PREFIXO_ARQUIVO) + 8], "%Y%m%d")
        except ValueError:
            continue
        if data < limite:
            arquivo.unlink()
            removidos.append(arquivo.name)
    return removidos
