"""Anexos do Chat interno (Etapa 3, 13/nov/2026): validação, limpeza de metadados, antivírus e armazenamento.

Reaproveita o armazenamento dos Chamados (`services/chamados_storage.py`): validação pelo CONTEÚDO (nunca só pela extensão),
SHA-256 e nome interno UUID; o arquivo fica fora do banco, na subpasta `chat` da mesma árvore de uploads do Conecta (a que a
rotina de backup copia). Download só pela API, que confere se a pessoa vê o canal.

  * Tipos: JPG, PNG, WEBP, PDF, DOC e DOCX. `.docm` e DOCX com macro (vbaProject.bin) são recusados.
  * Limites: imagem 5 MB, documento 10 MB.
  * Imagens: os blocos de metadados (EXIF, XMP, localização do celular) são removidos do arquivo sem biblioteca nova. Reduzir
    para 1600 px exigiria o Pillow, que não é dependência do projeto: fica para quando ele for aprovado.
  * Antivírus (RH_CHAT_ANTIVIRUS = defender | desligado; padrão defender): Windows Defender `MpCmdRun.exe -Scan -ScanType 3
    -File <arquivo> -DisableRemediation`. Achou ameaça = anexo bloqueado e arquivo movido para a quarentena (pasta separada,
    fora do download). Sem o Defender no servidor, registra aviso no log e libera depois da validação de conteúdo.
"""

from __future__ import annotations

import io
import logging
import os
import shutil
import struct
import subprocess
import zipfile
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException, status

from . import chamados_storage as base

logger = logging.getLogger(__name__)

SUBPASTA = "chat"
SUBPASTA_QUARENTENA = "chat-quarentena"
MB = 1024 * 1024
LIMITE_IMAGEM = 5 * MB
LIMITE_DOCUMENTO = 10 * MB
EXTENSOES_IMAGEM = (".jpg", ".jpeg", ".png", ".webp")
EXTENSOES_DOCUMENTO = (".pdf", ".doc", ".docx")
EXTENSOES = EXTENSOES_IMAGEM + EXTENSOES_DOCUMENTO
TIPOS_LEGIVEIS = "JPG, PNG, WEBP, PDF, DOC ou DOCX"
# PDF e imagem podem abrir no navegador; DOC/DOCX sempre baixam.
MIMES_INLINE = frozenset({"image/png", "image/jpeg", "image/webp", "application/pdf"})

SITUACAO_ANALISE = "analise"
SITUACAO_LIBERADO = "liberado"
SITUACAO_BLOQUEADO = "bloqueado"

TEMPO_ANALISE_SEGUNDOS = 120


def _erro(detalhe: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detalhe)


def limite_de(extensao: str) -> int:
    return LIMITE_IMAGEM if extensao in EXTENSOES_IMAGEM else LIMITE_DOCUMENTO


def _docx_com_macro(conteudo: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
            nomes = [n.lower() for n in z.namelist()]
            if any(n.endswith("vbaproject.bin") or n.endswith("vbadata.xml") for n in nomes):
                return True
            tipos = z.read("[Content_Types].xml").lower() if "[content_types].xml" in nomes else b""
            return b"macroenabled" in tipos
    except (zipfile.BadZipFile, KeyError):
        return False


def validar(nome: str, conteudo: bytes) -> base.AnexoValidado:
    """Tipo pela extensão permitida E pelo conteúdo; limites por tipo; macro recusada. Erros em texto claro (422)."""
    nome_limpo = os.path.basename(str(nome or "").replace("\\", "/")).strip() or "arquivo"
    ext = os.path.splitext(nome_limpo)[1].lower()
    if ext == ".docm" or ext not in EXTENSOES:
        raise _erro(f"Tipo de arquivo não aceito. Envie {TIPOS_LEGIVEIS}.")
    limite = limite_de(ext)
    if len(conteudo) > limite:
        raise _erro(f"Arquivo maior que {limite // MB} MB ({'imagem' if ext in EXTENSOES_IMAGEM else 'documento'}).")
    try:
        validado = base.validar_anexo(nome_limpo, conteudo, max_bytes=limite)
    except HTTPException as exc:
        raise _erro("O conteúdo do arquivo não corresponde ao tipo informado." if "conteúdo" in str(exc.detail) else str(exc.detail)) from exc
    if ext == ".docx" and _docx_com_macro(conteudo):
        raise _erro("Documento com macro não é aceito. Salve como DOCX comum ou PDF.")
    return validado


# ------------------------------------------------------------------ metadados de imagem (sem Pillow)
def _jpeg_sem_metadados(c: bytes) -> bytes:
    """Remove APP1 (EXIF/XMP), APP13 (IPTC/Photoshop) e COM. Mantém APP0 (JFIF), APP2 (perfil de cor) e o resto."""
    if not c.startswith(b"\xff\xd8"):
        return c
    saida = bytearray(b"\xff\xd8")
    i = 2
    while i + 4 <= len(c):
        if c[i] != 0xFF:
            return c  # estrutura inesperada: devolve como veio (o validador já conferiu que é JPEG)
        marcador = c[i + 1]
        if marcador == 0xDA:  # início da imagem comprimida: copia o resto como está
            saida += c[i:]
            return bytes(saida)
        if marcador in (0x01,) or 0xD0 <= marcador <= 0xD7:
            saida += c[i:i + 2]
            i += 2
            continue
        tamanho = struct.unpack(">H", c[i + 2:i + 4])[0]
        bloco = c[i:i + 2 + tamanho]
        if marcador not in (0xE1, 0xED, 0xFE):
            saida += bloco
        i += 2 + tamanho
    return c


def _png_sem_metadados(c: bytes) -> bytes:
    """Remove eXIf, tEXt, iTXt, zTXt e tIME."""
    assinatura = b"\x89PNG\r\n\x1a\n"
    if not c.startswith(assinatura):
        return c
    saida = bytearray(assinatura)
    i = len(assinatura)
    while i + 8 <= len(c):
        tamanho = struct.unpack(">I", c[i:i + 4])[0]
        tipo = c[i + 4:i + 8]
        fim = i + 12 + tamanho
        if fim > len(c):
            return c
        if tipo not in (b"eXIf", b"tEXt", b"iTXt", b"zTXt", b"tIME"):
            saida += c[i:fim]
        i = fim
        if tipo == b"IEND":
            break
    return bytes(saida)


def _webp_sem_metadados(c: bytes) -> bytes:
    """Remove os blocos EXIF e XMP do RIFF (e desliga os avisos deles no VP8X)."""
    if not (c[:4] == b"RIFF" and c[8:12] == b"WEBP"):
        return c
    blocos = bytearray()
    i = 12
    while i + 8 <= len(c):
        tipo = c[i:i + 4]
        tamanho = struct.unpack("<I", c[i + 4:i + 8])[0]
        fim = i + 8 + tamanho + (tamanho & 1)
        if fim > len(c):
            return c
        bloco = bytearray(c[i:fim])
        if tipo == b"VP8X" and len(bloco) > 8:
            bloco[8] &= ~0x0C & 0xFF  # bits de EXIF (0x08) e XMP (0x04)
        if tipo not in (b"EXIF", b"XMP "):
            blocos += bloco
        i = fim
    return b"RIFF" + struct.pack("<I", 4 + len(blocos)) + b"WEBP" + bytes(blocos)


def sem_metadados(extensao: str, conteudo: bytes) -> bytes:
    try:
        if extensao in (".jpg", ".jpeg"):
            return _jpeg_sem_metadados(conteudo)
        if extensao == ".png":
            return _png_sem_metadados(conteudo)
        if extensao == ".webp":
            return _webp_sem_metadados(conteudo)
    except (struct.error, IndexError):
        logger.warning("Chat: não foi possível ler os metadados da imagem; o arquivo segue como veio.")
    return conteudo


# ------------------------------------------------------------------ armazenamento
def _raiz(settings, variavel: str, subpasta: str) -> Path:
    return Path(os.getenv(variavel, "").strip() or str(Path(settings.training_upload_dir) / subpasta))


def armazenamento(settings) -> base.LocalStorageProvider:
    """Pasta própria (`RH_CHAT_UPLOAD_DIR`) ou a subpasta `chat` dos uploads do Conecta (coberta pelo backup)."""
    return base.LocalStorageProvider(_raiz(settings, "RH_CHAT_UPLOAD_DIR", SUBPASTA))


def quarentena(settings) -> base.LocalStorageProvider:
    """Arquivos bloqueados: pasta separada, que nenhuma rota de download lê."""
    return base.LocalStorageProvider(_raiz(settings, "RH_CHAT_QUARENTENA_DIR", SUBPASTA_QUARENTENA))


def mover_para_quarentena(settings, chave: str) -> bool:
    origem = armazenamento(settings)
    destino = quarentena(settings)
    if not origem.exists(chave):
        return False  # o próprio antivírus em tempo real pode já ter removido
    caminho_destino = destino._caminho(chave)
    caminho_destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(origem._caminho(chave)), str(caminho_destino))
    return True


# ------------------------------------------------------------------ antivírus
@dataclass(frozen=True)
class ResultadoAnalise:
    situacao: str  # liberado | bloqueado
    detalhe: str


def modo_antivirus() -> str:
    return (os.getenv("RH_CHAT_ANTIVIRUS", "defender").strip().lower() or "defender")


def localizar_defender() -> str | None:
    candidatos = [
        os.getenv("RH_CHAT_DEFENDER_EXE", "").strip(),
        str(Path(os.getenv("ProgramFiles", r"C:\Program Files")) / "Windows Defender" / "MpCmdRun.exe"),
    ]
    plataforma = Path(os.getenv("ProgramData", r"C:\ProgramData")) / "Microsoft" / "Windows Defender" / "Platform"
    if plataforma.is_dir():
        candidatos += [str(p / "MpCmdRun.exe") for p in sorted(plataforma.iterdir(), reverse=True)]
    return next((c for c in candidatos if c and Path(c).is_file()), None)


def analisar_arquivo(caminho: Path, *, executar=subprocess.run, localizar=localizar_defender) -> ResultadoAnalise:
    """Roda o antivírus no arquivo. Sem antivírus (desligado ou Defender ausente) libera, com aviso no log."""
    modo = modo_antivirus()
    if modo in ("desligado", "0", "off", "nao", "não"):
        return ResultadoAnalise(SITUACAO_LIBERADO, "Antivírus desligado (RH_CHAT_ANTIVIRUS).")
    exe = localizar()
    if not exe:
        logger.warning("Chat: Windows Defender (MpCmdRun.exe) não encontrado; anexo liberado só com a validação de conteúdo.")
        return ResultadoAnalise(SITUACAO_LIBERADO, "Antivírus indisponível no servidor; liberado pela validação de conteúdo.")
    if not caminho.exists():
        return ResultadoAnalise(SITUACAO_BLOQUEADO, "O arquivo foi removido pelo antivírus do servidor.")
    try:
        r = executar([exe, "-Scan", "-ScanType", "3", "-File", str(caminho), "-DisableRemediation"],
                     capture_output=True, timeout=TEMPO_ANALISE_SEGUNDOS, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.error("Chat: falha ao rodar o antivírus (%s); anexo bloqueado por segurança.", exc)
        return ResultadoAnalise(SITUACAO_BLOQUEADO, "Não foi possível analisar o arquivo.")
    if r.returncode == 0:
        return ResultadoAnalise(SITUACAO_LIBERADO, "Nenhuma ameaça encontrada.")
    if r.returncode == 2:
        return ResultadoAnalise(SITUACAO_BLOQUEADO, "Ameaça encontrada pelo antivírus.")
    logger.error("Chat: antivírus terminou com código %s; anexo bloqueado por segurança.", r.returncode)
    return ResultadoAnalise(SITUACAO_BLOQUEADO, "Não foi possível analisar o arquivo.")
