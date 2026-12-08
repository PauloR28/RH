"""Prova do operador, resultados e 2ª prova (V093). Prazo e correção são do servidor.

  * O participante só alcança o que é dele, sempre por id de usuário. Questões saem SEM a alternativa correta; ela só
    aparece no resultado quando não há mais tentativa (atingiu a mínima ou já fez a 2ª).
  * Uma tentativa por liberação (chave única no banco). Sair ou recarregar encerra a tentativa com o que estava marcado.
  * Resultados respeitam o escopo de operação; nota = pontos obtidos / total x 10 e vale a maior.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta

from fastapi import HTTPException, status

from . import treinamento_acesso as acesso
from .operacao_escopo import ids_operacoes_do_usuario, usuario_restrito

TOLERANCIA_SEGUNDOS = 30


def _erro(codigo: int, texto: str) -> None:
    raise HTTPException(status_code=codigo, detail=texto)


def _questoes(linha: dict) -> list[dict]:
    return json.loads(linha.get("questoes_json") or "[]")


def _respostas(valor, quantidade: int) -> list[int | None]:
    lista = json.loads(valor) if isinstance(valor, str) else list(valor or [])
    return [lista[i] if i < len(lista) and isinstance(lista[i], int) else None for i in range(quantidade)]


def corrigir(questoes: list[dict], respostas: list[int | None]) -> tuple[float, float, float]:
    total = sum(float(q["pontos"]) for q in questoes)
    pontos = sum(float(q["pontos"]) for q, r in zip(questoes, respostas) if r == q["correta"])
    return round(pontos, 2), round(total, 2), round(pontos / total * 10, 2) if total else 0.0


def _iso(valor) -> str | None:
    if valor is None:
        return None
    return valor.isoformat() if hasattr(valor, "isoformat") else str(valor)


def _fechar(repository, linha: dict, tentativa: dict, respostas, motivo: str) -> None:
    questoes = _questoes(linha)
    marcadas = _respostas(respostas, len(questoes))
    pontos, total, nota = corrigir(questoes, marcadas)
    texto = json.dumps(marcadas)
    if repository.finalizar_tentativa(tentativa["id_tentativa"], texto, pontos, total, nota, motivo):
        tentativa.update(respostas_json=texto, pontos=pontos, total=total, nota=nota, motivo=motivo, enviada_em=repository.agora_banco())


def _carregar(repository, *, todas_abertas: bool = False, **filtro) -> tuple[list[dict], datetime]:
    """Linhas já com as tentativas vencidas encerradas. `todas_abertas`: o próprio participante voltou à lista, ou seja,
    saiu da prova."""
    linhas = repository.linhas_provas(**filtro)
    agora = repository.agora_banco()
    for linha in linhas:
        for tentativa in linha["tentativas"].values():
            if tentativa.get("enviada_em"):
                continue
            vencida = agora > tentativa["prazo_em"] + timedelta(seconds=TOLERANCIA_SEGUNDOS)
            if vencida or todas_abertas:
                _fechar(repository, linha, tentativa, tentativa.get("respostas_json"), "tempo" if vencida else "saida")
    return linhas, agora


def _feitas(linha: dict) -> list[dict]:
    return [t for _n, t in sorted(linha["tentativas"].items()) if t.get("enviada_em")]


def _melhor(linha: dict) -> dict | None:
    return max(_feitas(linha), key=lambda t: float(t["nota"]), default=None)


def _sem_mais_tentativa(linha: dict) -> bool:
    melhor = _melhor(linha)
    if not melhor:
        return False
    segunda = linha["tentativas"].get(2)
    return float(melhor["nota"]) >= float(linha["nota_minima"]) or bool(segunda and segunda.get("enviada_em"))


def _pode_segunda(linha: dict) -> bool:
    primeira = linha["tentativas"].get(1)
    return bool(
        linha.get("atribuido", 1) and primeira and primeira.get("enviada_em") and 2 not in linha["tentativas"]
        and float(primeira["nota"]) < float(linha["nota_minima"])
    )


def _base(linha: dict) -> dict:
    return {
        "id_item": int(linha["trilha_item_id"]),
        "id_onboarding": int(linha["onboarding_id"]),
        "id_trilha": int(linha["trilha_id"]),
        "treinamento": linha.get("treinamento") or "Treinamento removido",
        "modulo": linha.get("modulo_titulo") or "Módulo",
        "data": str(linha.get("data_modulo") or "")[:10],
        "minima": float(linha["nota_minima"]) if linha.get("nota_minima") is not None else None,
    }


def _nota(linha: dict) -> float | None:
    melhor = _melhor(linha)
    return float(melhor["nota"]) if melhor else None


def _detalhe(linha: dict, tentativa: dict, com_correta: bool) -> dict:
    questoes = _questoes(linha)
    marcadas = _respostas(tentativa.get("respostas_json"), len(questoes))
    return {
        "numero": int(tentativa["numero"]),
        "nota": float(tentativa["nota"]),
        "enviada_em": _iso(tentativa.get("enviada_em")),
        "questoes": [
            {
                "enunciado": q["enunciado"],
                "pontos": float(q["pontos"]),
                "alternativas": q["alternativas"],
                "resposta": r,
                "acertou": r == q["correta"],
                **({"correta": q["correta"]} if com_correta else {}),
            }
            for q, r in zip(questoes, marcadas)
        ],
    }


# ---------------------------------------------------------------- participante (só o próprio, por id de usuário)
def _minha_linha(repository, user, id_item: int, id_onboarding: int) -> tuple[dict, datetime]:
    if user.id_usuario:
        linhas, agora = _carregar(repository, id_usuario=int(user.id_usuario), id_item=int(id_item))
        for linha in linhas:
            if int(linha["onboarding_id"]) == int(id_onboarding):
                return linha, agora
    _erro(status.HTTP_404_NOT_FOUND, "Prova não encontrada.")


def meus(repository, user) -> dict:
    if not user.id_usuario:
        return {"abertas": [], "realizados": []}
    linhas, agora = _carregar(repository, id_usuario=int(user.id_usuario), todas_abertas=True)
    abertas, realizados = [], []
    for linha in linhas:
        if linha.get("atribuido", 1) and linha.get("prova_id") and 1 not in linha["tentativas"]:
            abertas.append({**_base(linha), "tentativa": 1, "tempo": int(linha["tempo_minutos"]), "agendada": None})
        elif linha["segunda"] and _pode_segunda(linha):
            quando = linha["segunda"]["disponivel_em"]
            abertas.append({**_base(linha), "tentativa": 2, "tempo": int(linha["tempo_minutos"]),
                            "agendada": _iso(quando) if quando > agora else None})
        # Módulo com prova ainda não feita fica só em "Provas abertas".
        if _melhor(linha) or (linha.get("presente") and not linha.get("prova_id")):
            realizados.append({**_base(linha), "nota": _nota(linha)})
    return {"abertas": abertas, "realizados": realizados}


def iniciar(repository, user, id_item: int, id_onboarding: int) -> dict:
    linha, agora = _minha_linha(repository, user, id_item, id_onboarding)
    if not linha.get("prova_id") or not linha.get("atribuido", 1):
        _erro(status.HTTP_409_CONFLICT, "Esta prova não está liberada para você.")
    numero = 1
    if 1 in linha["tentativas"]:
        segunda = linha["segunda"]
        if not segunda or not _pode_segunda(linha) or segunda["disponivel_em"] > agora:
            _erro(status.HTTP_409_CONFLICT, "Não há tentativa disponível para esta prova.")
        numero = 2
    minutos = int(linha["tempo_minutos"])
    id_tentativa = repository.criar_tentativa(id_item, id_onboarding, numero, int(user.id_usuario), linha["prova_id"], minutos)
    if id_tentativa is None:
        _erro(status.HTTP_409_CONFLICT, "Esta tentativa já foi iniciada.")
    return {
        **_base(linha),
        "id_tentativa": id_tentativa,
        "tentativa": numero,
        "segundos": minutos * 60,
        "questoes": [{"enunciado": q["enunciado"], "pontos": float(q["pontos"]), "alternativas": q["alternativas"]} for q in _questoes(linha)],
    }


def salvar_rascunho(repository, user, id_tentativa: int, respostas: list) -> dict:
    texto = json.dumps(_respostas(respostas, len(respostas)))
    if not user.id_usuario or not repository.salvar_rascunho(id_tentativa, int(user.id_usuario), texto, TOLERANCIA_SEGUNDOS):
        _erro(status.HTTP_409_CONFLICT, "Esta prova já foi encerrada.")
    return {"success": True}


def enviar(repository, user, id_tentativa: int, respostas: list, motivo: str) -> dict:
    """Idempotente: o que já foi encerrado não muda. Fora do prazo vale só o que o servidor guardou a tempo."""
    linhas = repository.linhas_provas(id_usuario=int(user.id_usuario)) if user.id_usuario else []
    for linha in linhas:
        for tentativa in linha["tentativas"].values():
            if int(tentativa["id_tentativa"]) != int(id_tentativa):
                continue
            if not tentativa.get("enviada_em"):
                if repository.agora_banco() > tentativa["prazo_em"] + timedelta(seconds=TOLERANCIA_SEGUNDOS):
                    _fechar(repository, linha, tentativa, tentativa.get("respostas_json"), "tempo")
                elif not linha.get("atribuido", 1):
                    _fechar(repository, linha, tentativa, tentativa.get("respostas_json"), "saida")
                else:
                    _fechar(repository, linha, tentativa, respostas, motivo)
            return {"success": True, "id_item": int(linha["trilha_item_id"]), "id_onboarding": int(linha["onboarding_id"])}
    _erro(status.HTTP_404_NOT_FOUND, "Prova não encontrada.")


def meu_resultado(repository, user, id_item: int, id_onboarding: int) -> dict:
    linha, _agora = _minha_linha(repository, user, id_item, id_onboarding)
    melhor = _melhor(linha)
    if not melhor:
        _erro(status.HTTP_404_NOT_FOUND, "Prova ainda não realizada.")
    liberado = _sem_mais_tentativa(linha)
    return {**_base(linha), "gabarito_liberado": liberado, **_detalhe(linha, melhor, liberado)}


# ---------------------------------------------------------------- gestão (escopo de operação)
def _visiveis(repository, user, linhas: list[dict], *, conferir_pessoa: bool = True) -> list[dict]:
    if not user.has_permission("onboarding.editar"):
        linhas = [linha for linha in linhas if linha.get("id_registro") is None]
    if not usuario_restrito(user):
        return linhas
    minhas = ids_operacoes_do_usuario(repository, user)
    fora = (
        acesso.usuarios_fora_do_escopo(repository, user, [linha.get("id_usuario") for linha in linhas])
        if conferir_pessoa else set()
    )
    return [
        linha for linha in linhas
        if (not linha.get("id_operacao") or int(linha["id_operacao"]) in minhas)
        and int(linha.get("id_usuario") or 0) not in fora
    ]


def resultados(repository, user) -> list[dict]:
    acesso.exigir_nao_operador(user)
    linhas, agora = _carregar(repository)
    saida = []
    for linha in _visiveis(repository, user, linhas):
        melhor, segunda = _melhor(linha), linha["segunda"]
        feita = linha["tentativas"].get(2)
        situacao_segunda = None
        if feita:
            situacao_segunda = "feita" if feita.get("enviada_em") else "em_andamento"
        elif segunda:
            situacao_segunda = "agendada" if segunda["disponivel_em"] > agora else "liberada"
        saida.append({
            **_base(linha),
            "operador": linha.get("nome") or f"Registro {linha.get('id_registro') or linha.get('id_usuario')}",
            "pessoa": f"u{linha['id_usuario']}" if linha.get("id_usuario") else f"r{linha.get('id_registro')}",
            "tem_prova": bool(linha.get("prova_id")),
            "nota": _nota(linha),
            "pontos": float(melhor["pontos"]) if melhor else None,
            "total": sum(float(q["pontos"]) for q in _questoes(linha)) if linha.get("prova_id") else None,
            "segunda": situacao_segunda,
            "segunda_em": _iso(segunda["disponivel_em"]) if segunda else None,
            "pode_segunda": _pode_segunda(linha),
        })
    return saida


def _linhas_da_gestao(repository, user, id_item: int) -> dict[int, dict]:
    acesso.exigir_nao_operador(user)
    linhas, _agora = _carregar(repository, id_item=int(id_item))
    return {int(linha["onboarding_id"]): linha for linha in _visiveis(repository, user, linhas)}


def resultado_individual(repository, user, id_item: int, id_onboarding: int) -> dict:
    linha = _linhas_da_gestao(repository, user, id_item).get(int(id_onboarding))
    if not linha or not _melhor(linha):
        _erro(status.HTTP_404_NOT_FOUND, "Resultado não encontrado.")
    # Gabarito: regra de `ve_gabarito`; nunca o próprio participante enquanto ainda puder ter outra tentativa.
    proprio = int(linha.get("id_usuario") or 0) == int(user.id_usuario or 0)
    com_correta = _sem_mais_tentativa(linha) if proprio else acesso.ve_gabarito(
        repository, user, repository.get_onboarding_trilha(int(linha["trilha_id"]))
    )
    return {
        **_base(linha),
        "operador": linha.get("nome") or "",
        "nota": _nota(linha),
        "tentativas": [_detalhe(linha, t, com_correta) for t in _feitas(linha)],
    }


def liberar_segunda(repository, user, itens: list[tuple[int, int]], disponivel_em: datetime | None) -> dict:
    """Confere TODOS antes de gravar qualquer um."""
    pares = sorted({(int(i), int(o)) for i, o in itens})
    if disponivel_em is not None:
        disponivel_em = disponivel_em.replace(tzinfo=None, microsecond=0)
        if disponivel_em <= repository.agora_banco():
            _erro(status.HTTP_400_BAD_REQUEST, "Escolha uma data e hora futuras.")
    por_item: dict[int, dict] = {}
    for id_item, id_onboarding in pares:
        if id_item not in por_item:
            por_item[id_item] = _linhas_da_gestao(repository, user, id_item)
        linha = por_item[id_item].get(id_onboarding)
        if not linha:
            _erro(status.HTTP_403_FORBIDDEN, "Há participantes fora do seu escopo de acesso.")
        if int(linha.get("id_usuario") or 0) == int(user.id_usuario or 0):
            _erro(status.HTTP_403_FORBIDDEN, "Você não pode liberar a sua própria 2ª prova.")
        if not _pode_segunda(linha):
            _erro(status.HTTP_409_CONFLICT, "A 2ª prova só vale para quem ficou abaixo da mínima e ainda não a fez.")
    repository.liberar_segundas(pares, disponivel_em, actor=user.username)
    return {"success": True, "liberadas": len(pares)}


def notas_do_operador(repository, user, id_operador: int) -> list[dict] | None:
    """Para o resumo de Equipes (o operador já foi conferido lá). None = quem consulta não vê treinamentos."""
    if acesso.so_o_proprio(user) or not user.has_permission("treinamentos.visualizar"):
        return None
    linhas, _agora = _carregar(repository, id_usuario=int(id_operador))
    return [
        {**_base(linha), "nota": _nota(linha)}
        for linha in _visiveis(repository, user, linhas, conferir_pessoa=False)
        if _melhor(linha)
    ]
