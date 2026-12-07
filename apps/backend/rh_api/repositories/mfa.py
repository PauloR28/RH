"""MFA (TOTP) no banco: ativação, conferência, códigos de recuperação e ações do TI.

Quem chama `_mfa_conferir` precisa fazer commit ANTES de levantar o erro devolvido, senão o contador de falhas se perde.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta

from conecta.infrastructure.security.encryption import (
    SecretEncryptionError,
    decrypt_secret,
    encrypt_secret,
)
from conecta.infrastructure.security.totp import generate_secret, matching_step, provisioning_uri
from fastapi import HTTPException, status

from ..services import mfa_politica, notificacao_ti, sessao_unica
from ..services.helpers import normalize_text, rows_to_dicts
from .mfa_schema import ensure_mfa_schema
from .usuarios_desligamento import usuario_sem_acesso

_MOTIVO_MINIMO = 5


class MfaRepositoryMixin:
    _mfa_schema_pronto = False

    def _mfa_schema(self, conn, cursor) -> None:
        """Idempotente, uma vez por processo. Faz commit para o DDL não se perder num rollback."""
        if MfaRepositoryMixin._mfa_schema_pronto:
            return
        ensure_mfa_schema(cursor)
        conn.commit()
        MfaRepositoryMixin._mfa_schema_pronto = True

    def _mfa_estado(self, cursor, id_usuario: int) -> dict:
        """Lê e trava a linha até o commit: duas tentativas ao mesmo tempo não furam o limite de erros."""
        cursor.execute(
            """
            SELECT id_usuario, login, nome, email, perfil_id, mfa_enabled, mfa_secret_encrypted,
                   mfa_secret_pendente_encrypted, mfa_exigencia, mfa_ultimo_passo, mfa_falhas, mfa_bloqueado_ate,
                   mfa_redefinido_em
            FROM dbo.usuarios WITH (UPDLOCK, ROWLOCK)
            WHERE id_usuario = ?
            """,
            (int(id_usuario),),
        )
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuário não encontrado.")
        return rows_to_dicts(cursor, [row])[0]

    def _mfa_auditar(self, cursor, estado: dict, acao: str, *, actor=None, justificativa: str = "",
                     origem: str = "", sucesso: bool = True, modulo: str = "Autenticação") -> None:
        self._insert_audit_log(
            cursor,
            user=actor or {"id_usuario": estado.get("id_usuario"), "nome": estado.get("nome"),
                           "email": estado.get("email") or estado.get("login"), "perfil_id": estado.get("perfil_id")},
            modulo=modulo,
            acao=acao,
            entidade="usuario",
            entidade_id=str(estado.get("id_usuario") or ""),
            justificativa=justificativa,
            origem=origem,
            sucesso=sucesso,
        )

    def _mfa_segredo(self, cifrado: str | None) -> str:
        try:
            return decrypt_secret(cifrado or "", self.settings.mfa_encryption_key)
        except SecretEncryptionError as exc:
            raise mfa_politica.erro_indisponivel() from exc

    def _mfa_registrar_falha(self, cursor, estado: dict, *, origem: str, codigo_status: int) -> HTTPException:
        falhas = int(estado.get("mfa_falhas") or 0) + 1
        self._mfa_auditar(cursor, estado, "mfa_falha", justificativa="Código inválido.", origem=origem, sucesso=False)
        if falhas >= mfa_politica.ERROS_PARA_BLOQUEIO:
            ate = datetime.now() + timedelta(minutes=mfa_politica.BLOQUEIO_MINUTOS)
            cursor.execute("UPDATE dbo.usuarios SET mfa_falhas = 0, mfa_bloqueado_ate = ? WHERE id_usuario = ?",
                           (ate, int(estado["id_usuario"])))
            self._mfa_auditar(cursor, estado, "mfa_bloqueio",
                              justificativa=f"{falhas} códigos errados seguidos. Bloqueado até {ate:%H:%M}.",
                              origem=origem, sucesso=False)
            return mfa_politica.erro_bloqueado(mfa_politica.BLOQUEIO_MINUTOS)
        cursor.execute("UPDATE dbo.usuarios SET mfa_falhas = ? WHERE id_usuario = ?", (falhas, int(estado["id_usuario"])))
        return mfa_politica.MfaErro(status_code=codigo_status, detail=mfa_politica.MSG_CODIGO_INVALIDO)

    def _mfa_conferir(self, cursor, estado: dict, codigo: str, *, origem: str = "", aceitar_recuperacao: bool = True,
                      pendente: bool = False, codigo_status: int = status.HTTP_401_UNAUTHORIZED) -> HTTPException | None:
        """None = código aceito (passo gravado ou código de recuperação consumido). Senão, o erro a levantar."""
        id_usuario = int(estado["id_usuario"])
        ate = estado.get("mfa_bloqueado_ate")
        if ate and ate > datetime.now():
            return mfa_politica.erro_bloqueado(math.ceil((ate - datetime.now()).total_seconds() / 60))
        if not mfa_politica.chave_configurada(self.settings):
            raise mfa_politica.erro_indisponivel()

        if aceitar_recuperacao and mfa_politica.eh_codigo_recuperacao(codigo):
            cursor.execute(
                "UPDATE dbo.usuarios_mfa_recuperacao SET usado_em = GETDATE() "
                "WHERE id_usuario = ? AND codigo_hash = ? AND usado_em IS NULL",
                (id_usuario, mfa_politica.hash_recuperacao(self.settings.mfa_encryption_key, id_usuario, codigo)),
            )
            if cursor.rowcount != 1:
                return self._mfa_registrar_falha(cursor, estado, origem=origem, codigo_status=codigo_status)
            self._mfa_auditar(cursor, estado, "mfa_recuperacao_usada", origem=origem)
        else:
            segredo = self._mfa_segredo(
                estado.get("mfa_secret_pendente_encrypted" if pendente else "mfa_secret_encrypted")
            )
            passo = matching_step(segredo, codigo)
            if passo is None:
                return self._mfa_registrar_falha(cursor, estado, origem=origem, codigo_status=codigo_status)
            if pendente:  # segredo novo: o histórico de passos do antigo não vale para ele
                cursor.execute("UPDATE dbo.usuarios SET mfa_ultimo_passo = ? WHERE id_usuario = ?", (passo, id_usuario))
            else:
                cursor.execute(
                    "UPDATE dbo.usuarios SET mfa_ultimo_passo = ? "
                    "WHERE id_usuario = ? AND (mfa_ultimo_passo IS NULL OR mfa_ultimo_passo < ?)",
                    (passo, id_usuario, passo),
                )
                if cursor.rowcount != 1:
                    self._mfa_auditar(cursor, estado, "mfa_falha", justificativa="Código já usado.",
                                      origem=origem, sucesso=False)
                    return mfa_politica.MfaErro(status_code=codigo_status, detail=mfa_politica.MSG_CODIGO_REPETIDO)
        cursor.execute("UPDATE dbo.usuarios SET mfa_falhas = 0, mfa_bloqueado_ate = NULL WHERE id_usuario = ?",
                       (id_usuario,))
        return None

    def _mfa_gravar_codigos(self, cursor, id_usuario: int) -> list[str]:
        """Troca todos os códigos de recuperação; os antigos deixam de existir."""
        codigos = mfa_politica.gerar_codigos_recuperacao()
        cursor.execute("DELETE FROM dbo.usuarios_mfa_recuperacao WHERE id_usuario = ?", (int(id_usuario),))
        for codigo in codigos:
            cursor.execute(
                "INSERT INTO dbo.usuarios_mfa_recuperacao (id_usuario, codigo_hash) VALUES (?, ?)",
                (int(id_usuario), mfa_politica.hash_recuperacao(self.settings.mfa_encryption_key, id_usuario, codigo)),
            )
        return codigos

    def _mfa_codigos_disponiveis(self, cursor, id_usuario: int) -> int:
        cursor.execute(
            "SELECT COUNT(*) FROM dbo.usuarios_mfa_recuperacao WHERE id_usuario = ? AND usado_em IS NULL",
            (int(id_usuario),),
        )
        row = cursor.fetchone()
        return int(row[0] or 0) if row else 0

    def _mfa_resumo(self, cursor, estado: dict) -> dict:
        ativo = bool(estado.get("mfa_enabled"))
        exigencia = normalize_text(estado.get("mfa_exigencia")).lower()
        perfil = estado.get("perfil_id")
        chave = mfa_politica.chave_configurada(self.settings)
        return {
            "ativo": ativo,
            "exigido": mfa_politica.exigido(perfil, exigencia),
            "obrigatorio": chave and mfa_politica.exigido(perfil, exigencia),
            "estado": mfa_politica.situacao(ativo, perfil, exigencia),
            "exigencia": exigencia or mfa_politica.PADRAO,
            "perfil_exige": mfa_politica.perfil_exige(perfil),
            "chave_configurada": chave,
            "codigos_disponiveis": self._mfa_codigos_disponiveis(cursor, estado["id_usuario"]) if ativo else 0,
            "codigos_total": mfa_politica.QTD_CODIGOS_RECUPERACAO,
            "redefinido_em": estado.get("mfa_redefinido_em"),
        }

    def mfa_situacao_usuario(self, id_usuario: int) -> dict:
        conn = self._connect()
        try:
            cursor = conn.cursor()
            self._mfa_schema(conn, cursor)
            return self._mfa_resumo(cursor, self._mfa_estado(cursor, id_usuario))
        finally:
            conn.close()

    def mfa_situacao_para_ti(self, id_usuario: int, *, actor=None) -> dict:
        conn = self._connect()
        try:
            cursor = conn.cursor()
            self._mfa_schema(conn, cursor)
            return self._mfa_resumo(cursor, self._mfa_alvo_do_ti(cursor, id_usuario, actor))
        finally:
            conn.close()

    def registrar_login_apos_mfa(self, id_usuario: int, *, origem: str = "") -> dict:
        """Entrada concluída pelo primeiro cadastro: os mesmos efeitos do login aceito."""
        conn = self._connect()
        try:
            cursor = conn.cursor()
            linha = self._get_system_user_by_id(cursor, id_usuario)
            if usuario_sem_acesso(cursor, linha):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Seu acesso ao Conecta está desativado.")
            sessao_id = self._sa_abrir_sessao(cursor, linha, self._sa_estado(cursor, int(id_usuario)), origem=origem)
            cursor.execute(
                "UPDATE usuarios SET ultimo_acesso_em = GETDATE(), atualizado_em = GETDATE() WHERE id_usuario = ?",
                (int(id_usuario),),
            )
            resultado = self._serialize_system_user(
                linha,
                self._get_role_permissions_from_db(cursor, linha.get("perfil_id")),
                self._get_user_operacoes(cursor, id_usuario),
            )
            resultado["sessao_web_id"] = sessao_id
            self._insert_audit_log(
                cursor, user=resultado, modulo="Autenticação", acao="login", entidade="usuario",
                entidade_id=str(id_usuario), origem=origem, sucesso=True,
            )
            notificacao_ti.disparar(self, cursor, "login", self._sa_dados_aviso(cursor, linha, ip=origem))
            conn.commit()
        finally:
            conn.close()
        sessao_unica.registrar(id_usuario, sessao_id)
        return resultado

    def verify_mfa_login(self, id_usuario: int, code: str, *, origem: str = "") -> None:
        """2ª etapa do login Microsoft (o login por senha confere dentro de authenticate_system_user)."""
        conn = self._connect()
        try:
            cursor = conn.cursor()
            self._mfa_schema(conn, cursor)
            estado = self._mfa_estado(cursor, id_usuario)
            if not estado.get("mfa_enabled"):
                raise mfa_politica.MfaErro(status_code=401, detail="O fluxo de autenticação expirou. Tente novamente.")
            erro = self._mfa_conferir(cursor, estado, code, origem=origem)
            conn.commit()
            if erro is not None:
                raise erro
        finally:
            conn.close()

    def begin_mfa_enrollment(self, id_usuario: int, *, code: str = "", actor=None, origem: str = "") -> dict:
        """Grava o segredo PENDENTE. Com MFA ativo, só com o código atual (trocar de celular)."""
        if not mfa_politica.chave_configurada(self.settings):
            raise mfa_politica.erro_indisponivel()
        conn = self._connect()
        try:
            cursor = conn.cursor()
            self._mfa_schema(conn, cursor)
            estado = self._mfa_estado(cursor, id_usuario)
            if estado.get("mfa_enabled"):
                if not normalize_text(code):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="O MFA já está ativo. Informe o código atual para reconfigurar.",
                    )
                erro = self._mfa_conferir(cursor, estado, code, origem=origem, aceitar_recuperacao=False,
                                          codigo_status=status.HTTP_400_BAD_REQUEST)
                if erro is not None:
                    conn.commit()
                    raise erro
            segredo = generate_secret()
            try:
                cifrado = encrypt_secret(segredo, self.settings.mfa_encryption_key)
            except SecretEncryptionError as exc:
                raise mfa_politica.erro_indisponivel() from exc
            cursor.execute(
                "UPDATE dbo.usuarios SET mfa_secret_pendente_encrypted = ?, atualizado_em = GETDATE() WHERE id_usuario = ?",
                (cifrado, int(id_usuario)),
            )
            self._mfa_auditar(cursor, estado, "mfa_iniciar_ativacao", actor=actor, origem=origem)
            conn.commit()
        finally:
            conn.close()
        conta = normalize_text(estado.get("email") or estado.get("login"))
        uri = provisioning_uri(segredo, conta, self.settings.mfa_issuer)
        return {"secret": segredo, "provisioning_uri": uri, "qr_svg": mfa_politica.qr_svg(uri)}

    def enable_mfa(self, id_usuario: int, code: str, *, actor=None, origem: str = "",
                   somente_primeiro: bool = False) -> dict:
        """Promove o segredo pendente e devolve os códigos de recuperação (única vez)."""
        conn = self._connect()
        try:
            cursor = conn.cursor()
            self._mfa_schema(conn, cursor)
            estado = self._mfa_estado(cursor, id_usuario)
            if somente_primeiro and estado.get("mfa_enabled"):
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="O MFA já está ativo. Entre novamente.")
            if not estado.get("mfa_secret_pendente_encrypted"):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Inicie a ativação do MFA primeiro.")
            erro = self._mfa_conferir(cursor, estado, code, origem=origem, aceitar_recuperacao=False, pendente=True,
                                      codigo_status=status.HTTP_400_BAD_REQUEST)
            if erro is not None:
                conn.commit()
                raise erro
            cursor.execute(
                "UPDATE dbo.usuarios SET mfa_secret_encrypted = mfa_secret_pendente_encrypted, "
                "mfa_secret_pendente_encrypted = NULL, mfa_enabled = 1, atualizado_em = GETDATE() WHERE id_usuario = ?",
                (int(id_usuario),),
            )
            codigos = self._mfa_gravar_codigos(cursor, id_usuario)
            self._mfa_auditar(cursor, estado, "mfa_ativar", actor=actor, origem=origem)
            conn.commit()
            return {"success": True, "message": "MFA ativado.", "codigos_recuperacao": codigos}
        finally:
            conn.close()

    def regenerate_recovery_codes(self, id_usuario: int, code: str, *, actor=None, origem: str = "") -> list[str]:
        conn = self._connect()
        try:
            cursor = conn.cursor()
            self._mfa_schema(conn, cursor)
            estado = self._mfa_estado(cursor, id_usuario)
            if not estado.get("mfa_enabled"):
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="O MFA não está ativo.")
            erro = self._mfa_conferir(cursor, estado, code, origem=origem, aceitar_recuperacao=False,
                                      codigo_status=status.HTTP_400_BAD_REQUEST)
            if erro is not None:
                conn.commit()
                raise erro
            codigos = self._mfa_gravar_codigos(cursor, id_usuario)
            self._mfa_auditar(cursor, estado, "mfa_recuperacao_gerada", actor=actor, origem=origem)
            conn.commit()
            return codigos
        finally:
            conn.close()

    # ---------------------------------------------------------------- TI
    def _mfa_alvo_do_ti(self, cursor, id_usuario: int, actor) -> dict:
        """Mesma fronteira do reset atual; ninguém age sobre o próprio MFA."""
        from .security import _garantir_fronteira_administrador

        estado = self._mfa_estado(cursor, id_usuario)
        _garantir_fronteira_administrador(actor, estado.get("perfil_id"))
        return estado

    @staticmethod
    def _mfa_recusar_proprio(id_usuario: int, actor) -> None:
        ator = actor.get("id_usuario") if isinstance(actor, dict) else getattr(actor, "id_usuario", None)
        if ator is not None and int(ator) == int(id_usuario):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Você não pode zerar ou dispensar o seu próprio MFA. Peça a outra pessoa do TI.",
            )

    @staticmethod
    def _mfa_exigir_motivo(motivo: str) -> str:
        texto = normalize_text(motivo)
        if len(texto) < _MOTIVO_MINIMO:
            raise HTTPException(status_code=422, detail=f"Informe o motivo (mínimo de {_MOTIVO_MINIMO} caracteres).")
        return texto[:500]

    def _mfa_apagar(self, cursor, id_usuario: int) -> None:
        cursor.execute(
            "UPDATE dbo.usuarios SET mfa_enabled = 0, mfa_secret_encrypted = NULL, mfa_secret_pendente_encrypted = NULL, "
            "mfa_ultimo_passo = NULL, mfa_falhas = 0, mfa_bloqueado_ate = NULL, mfa_redefinido_em = GETDATE(), "
            "atualizado_em = GETDATE() WHERE id_usuario = ?",
            (int(id_usuario),),
        )
        cursor.execute("DELETE FROM dbo.usuarios_mfa_recuperacao WHERE id_usuario = ?", (int(id_usuario),))

    def reset_user_mfa(self, id_usuario: int, *, actor=None, reason: str = "") -> dict:
        """Zerar: a pessoa configura de novo no próximo login."""
        self._mfa_recusar_proprio(id_usuario, actor)
        motivo = self._mfa_exigir_motivo(reason)
        conn = self._connect()
        try:
            cursor = conn.cursor()
            self._mfa_schema(conn, cursor)
            estado = self._mfa_alvo_do_ti(cursor, id_usuario, actor)
            self._mfa_apagar(cursor, id_usuario)
            if normalize_text(estado.get("mfa_exigencia")).lower() == mfa_politica.DISPENSADO:
                cursor.execute("UPDATE dbo.usuarios SET mfa_exigencia = NULL WHERE id_usuario = ?", (int(id_usuario),))
            self._mfa_auditar(cursor, estado, "mfa_reset_administrativo", actor=actor, justificativa=motivo,
                              modulo="Usuários")
            sid_encerrada = self._encerrar_sessao_usuario(cursor, int(id_usuario))
            conn.commit()
            sessao_unica.registrar(id_usuario, sid_encerrada)
            return {"success": True, "message": "MFA zerado."}
        finally:
            conn.close()

    def set_user_mfa_requirement(self, id_usuario: int, exigencia: str, *, actor=None, reason: str = "") -> dict:
        valor = normalize_text(exigencia).lower()
        if valor not in {mfa_politica.PADRAO, mfa_politica.EXIGIDO, mfa_politica.DISPENSADO}:
            raise HTTPException(status_code=422, detail="Opção de MFA inválida.")
        self._mfa_recusar_proprio(id_usuario, actor)
        dispensar = valor == mfa_politica.DISPENSADO
        motivo = self._mfa_exigir_motivo(reason) if dispensar else normalize_text(reason)[:500]
        conn = self._connect()
        try:
            cursor = conn.cursor()
            self._mfa_schema(conn, cursor)
            estado = self._mfa_alvo_do_ti(cursor, id_usuario, actor)
            if dispensar:
                self._mfa_apagar(cursor, id_usuario)
            cursor.execute(
                "UPDATE dbo.usuarios SET mfa_exigencia = ?, atualizado_em = GETDATE() WHERE id_usuario = ?",
                (None if valor == mfa_politica.PADRAO else valor, int(id_usuario)),
            )
            acao = {"dispensado": "mfa_dispensado", "exigido": "mfa_exigido"}.get(valor, "mfa_exigencia_padrao")
            self._mfa_auditar(cursor, estado, acao, actor=actor, justificativa=motivo, modulo="Usuários")
            # Exigir (direto ou voltando ao padrão de um perfil que exige) vale já: a pessoa entra de novo.
            perfil = estado.get("perfil_id")
            passou_a_exigir = mfa_politica.exigido(perfil, valor) and (
                valor == mfa_politica.EXIGIDO or not mfa_politica.exigido(perfil, estado.get("mfa_exigencia"))
            )
            sid_encerrada = self._encerrar_sessao_usuario(cursor, int(id_usuario)) if passou_a_exigir else ""
            conn.commit()
            if sid_encerrada:
                sessao_unica.registrar(id_usuario, sid_encerrada)
            return {"success": True, "message": "Dispensado do MFA." if dispensar else "Exigência de MFA atualizada."}
        finally:
            conn.close()
