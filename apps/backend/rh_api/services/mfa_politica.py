"""Regras do MFA que não dependem do banco: quem é obrigado, estado exibido, códigos de recuperação e QR code.

A lista de perfis dispensados por padrão fica na configuração de segurança (``seguranca.mfa_perfis_dispensados``);
a decisão por pessoa (TI) fica em ``usuarios.mfa_exigencia``. Nada aqui registra segredo, código ou URI em log.
"""

from __future__ import annotations

import hashlib
import hmac
import io
import logging
import secrets

from fastapi import HTTPException, status

from ..rbac import normalize_role_id, papel
from . import seguranca_config

logger = logging.getLogger(__name__)

EXIGIDO = "exigido"
DISPENSADO = "dispensado"
PADRAO = "padrao"

QTD_CODIGOS_RECUPERACAO = 8
_ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sem 0/O e 1/I
_TAMANHO_CODIGO = 10
ERROS_PARA_BLOQUEIO = 5
BLOQUEIO_MINUTOS = 15

MSG_CODIGO_NECESSARIO = "MFA_CODIGO_NECESSARIO: Digite o código do aplicativo autenticador."
MSG_CODIGO_INVALIDO = "Código MFA inválido."
MSG_CODIGO_REPETIDO = "Código já usado. Aguarde o próximo no aplicativo."
MSG_INDISPONIVEL = "MFA indisponível por configuração do servidor."
MSG_CONFIGURACAO_OBRIGATORIA = "MFA_CONFIGURACAO_OBRIGATORIA: configure a verificação em duas etapas para continuar."


class MfaErro(HTTPException):
    """Recusa do MFA. Nunca pode cair no login alternativo (credenciais de ambiente)."""


def erro_codigo_necessario() -> MfaErro:
    return MfaErro(status_code=status.HTTP_401_UNAUTHORIZED, detail=MSG_CODIGO_NECESSARIO)


def erro_indisponivel() -> MfaErro:
    return MfaErro(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=MSG_INDISPONIVEL)


def erro_bloqueado(minutos: int) -> MfaErro:
    return MfaErro(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=f"MFA_BLOQUEADO: Muitas tentativas. Aguarde {max(1, minutos)} minuto(s) e tente de novo.",
    )


def chave_configurada(settings) -> bool:
    """Chave presente e utilizável. Sem ela ninguém novo é obrigado; quem já tem MFA ativo continua negado."""
    chave = str(getattr(settings, "mfa_encryption_key", "") or "")
    if not chave:
        return False
    try:
        from cryptography.fernet import Fernet

        Fernet(chave.encode("ascii"))
    except Exception:  # noqa: BLE001 - chave malformada ou biblioteca ausente
        return False
    return True


def avisar_chave(settings) -> None:
    if not chave_configurada(settings):
        logger.warning(
            "MFA: RH_MFA_ENCRYPTION_KEY ausente ou inválida. A obrigatoriedade do MFA está INATIVA; "
            "contas que já têm MFA ficam sem acesso até a chave ser configurada."
        )


def perfil_exige(perfil: str | None) -> bool:
    dispensados = set(seguranca_config.ler()["mfa_perfis_dispensados"])
    return normalize_role_id(perfil) not in dispensados and papel(perfil) not in dispensados


def exigido(perfil: str | None, exigencia: str | None) -> bool:
    valor = str(exigencia or "").strip().lower()
    if valor == EXIGIDO:
        return True
    if valor == DISPENSADO:
        return False
    return perfil_exige(perfil)


def obrigatorio(settings, perfil: str | None, exigencia: str | None) -> bool:
    return chave_configurada(settings) and exigido(perfil, exigencia)


def situacao(ativo: bool, perfil: str | None, exigencia: str | None) -> str:
    """ativo | pendente | dispensado | nao_exigido (o que a tela do TI mostra)."""
    if ativo:
        return "ativo"
    if str(exigencia or "").strip().lower() == DISPENSADO:
        return "dispensado"
    return "pendente" if exigido(perfil, exigencia) else "nao_exigido"


def gerar_codigos_recuperacao() -> list[str]:
    codigos = []
    for _ in range(QTD_CODIGOS_RECUPERACAO):
        bruto = "".join(secrets.choice(_ALFABETO) for _ in range(_TAMANHO_CODIGO))
        codigos.append(f"{bruto[:5]}-{bruto[5:]}")
    return codigos


def normalizar_codigo_recuperacao(codigo: str) -> str:
    return "".join(c for c in str(codigo or "").upper() if c.isalnum())


def eh_codigo_recuperacao(codigo: str) -> bool:
    return len(normalizar_codigo_recuperacao(codigo)) == _TAMANHO_CODIGO


def hash_recuperacao(chave: str, id_usuario: int, codigo: str) -> str:
    mensagem = f"mfa-recuperacao:{int(id_usuario)}:{normalizar_codigo_recuperacao(codigo)}"
    return hmac.new(chave.encode("utf-8"), mensagem.encode("utf-8"), hashlib.sha256).hexdigest()


def qr_svg(uri: str) -> str:
    """SVG do QR code. Sem a biblioteca `segno`, devolve vazio e a tela mostra só a chave manual."""
    try:
        import segno

        saida = io.BytesIO()
        segno.make(uri, micro=False).save(saida, kind="svg", border=2, dark="#000000", light="#ffffff",
                                         omitsize=True)  # com viewBox, o <img> redimensiona
        return saida.getvalue().decode("utf-8")
    except ImportError:
        return ""
    except Exception as exc:  # noqa: BLE001 - nunca logar a URI
        logger.warning("MFA: não foi possível gerar o QR code (%s).", type(exc).__name__)
        return ""
