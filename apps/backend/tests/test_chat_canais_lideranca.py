"""Canais do Chat pela liderança (V089, 07/dez/2026): "Criar canal" e "Editar e arquivar os canais que criou", sempre
dentro das Unidades da pessoa, com a função Chat ligada nelas e sem alcançar canal de outra pessoa."""

from __future__ import annotations

import os

os.environ.setdefault("RH_SESSION_SECRET_KEY", "teste")

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from test_chat_interno import MIGRATIONS, _canal, _Repo, _user, db  # noqa: F401 - `db` é a fixture do banco falso

from rh_api import acesso_catalogo, modulos_catalogo
from rh_api.rbac import PERMISSION_DEFINITIONS, ROLE_PERMISSIONS
from rh_api.repositories import chat_canais_proprios_schema as esquema
from rh_api.services import acesso, acesso_cache

CRIAR, PROPRIOS = "chat.canais.criar", "chat.canais.proprios"
LIDERANCA = ("chat.usar", CRIAR, PROPRIOS)


@pytest.fixture(autouse=True)
def regra_de_acesso(db):  # noqa: F811
    """Regra única sem banco: Chat ligado nas Unidades que o banco falso não marcou como desligadas."""

    def estado():
        ligadas = {u: frozenset({"chat"}) for u, _n in db["unidades"] if u not in db["desligadas"]}
        return acesso.EstadoModulos(ligadas_operacao=ligadas)

    acesso.definir_carregador(estado)
    acesso_cache.definir_carregador(lambda: acesso_cache.FotoAcessos())
    yield
    acesso.definir_carregador(None)
    acesso_cache.definir_carregador(None)


def _sup(perms=LIDERANCA, uid=10, login="ana"):
    return _user("supervisor", uid=uid, login=login, perms=perms)


def _recusa(codigo, funcao, *args):
    with pytest.raises(HTTPException) as exc:
        funcao(*args)
    assert exc.value.status_code == codigo, exc.value.detail


def test_catalogo_padroes_e_migration():
    assert PERMISSION_DEFINITIONS[CRIAR].description == "Criar canal."
    assert PERMISSION_DEFINITIONS[PROPRIOS].description == "Editar e arquivar os canais que criou."
    for chave in (CRIAR, PROPRIOS):
        assert {p for p, chaves in ROLE_PERMISSIONS.items() if chave in chaves} == {"administrador", "supervisor", "gestor", "control_desk"}
        assert acesso_catalogo.funcao_de(chave).id == "chat"
        assert modulos_catalogo.modulo_dono_padrao(chave, "Chat") == modulos_catalogo.MODULO_CORE
    assert (MIGRATIONS / "V089__chat_canais_proprios.sql").read_text(encoding="utf-8") == esquema.render_migration_sql()
    assert (MIGRATIONS / "V089__chat_canais_proprios.rollback.sql").read_text(encoding="utf-8") == esquema.render_rollback_sql()
    sql = esquema.render_migration_sql()
    assert all(ord(c) < 128 for c in sql) and "DROP " not in sql.upper() and "DELETE " not in sql.upper()
    assert all(s.lstrip().startswith("IF ") for s in esquema.schema_statements())


def test_supervisor_cria_na_propria_unidade_e_vira_dono(db):  # noqa: F811
    repo = _Repo(db)
    novo = repo.chat_admin_criar(_sup(), "CRF", {"nome": "Escala"})
    assert next(c for c in db["canais"] if c["id_canal"] == novo["id"])["criado_por_id"] == 10
    canais = {c["id"]: c for c in repo.chat_listar_canais(_sup())["canais"]}
    assert canais[novo["id"]]["pode_editar"] is True
    assert canais[1]["pode_editar"] is False and canais[3]["pode_editar"] is False


def test_criar_em_outra_unidade_404_e_sem_a_chave_403(db):  # noqa: F811
    repo = _Repo(db)
    _recusa(404, repo.chat_admin_criar, _sup(), "BRAVA", {"nome": "Escala"})
    _recusa(403, repo.chat_admin_criar, _sup(("chat.usar", PROPRIOS)), "CRF", {"nome": "Escala"})
    _recusa(403, repo.chat_admin_criar, _sup((CRIAR,)), "CRF", {"nome": "Escala"})  # sem usar o Chat
    _recusa(403, repo.chat_admin_unidades, _sup(("chat.usar",)))
    assert len(db["canais"]) == 4


def test_criador_precisa_continuar_vendo_o_canal(db):  # noqa: F811
    repo = _Repo(db)
    _recusa(422, repo.chat_admin_criar, _sup(), "CRF", {"nome": "Só operação", "quem_ve": ["operador"]})
    novo = repo.chat_admin_criar(_sup(), "CRF", {"nome": "Equipe", "quem_ve": ["operador", "supervisor"]})
    _recusa(422, repo.chat_admin_editar, _sup(), novo["id"], {"nome": "Equipe", "quem_ve": ["operador"]})


def test_criador_edita_e_arquiva_o_proprio_mas_nao_desarquiva(db):  # noqa: F811
    repo = _Repo(db)
    novo = repo.chat_admin_criar(_sup(), "CRF", {"nome": "Escala"})
    antes, depois = repo.chat_admin_editar(_sup(), novo["id"], {"nome": "Escala do mês", "unidade": "BRAVA"})
    assert (antes["nome"], depois["nome"], depois["unidade"]) == ("Escala", "Escala do mês", "CRF")  # a Unidade não muda
    assert repo.chat_admin_arquivar(_sup(), novo["id"], True)["arquivado"] is True
    _recusa(403, repo.chat_admin_arquivar, _sup(), novo["id"], False)


def test_canal_de_outro_antigo_geral_ou_sem_a_chave_e_negado(db):  # noqa: F811
    db["canais"] += [
        _canal(5, "CRF", "Do colega", dono=20),
        _canal(6, "CRF", "Escondido", quem_ve='["gestor"]', dono=20),
        _canal(7, "BRAVA", "Meu antigo setor", dono=10),
        _canal(8, "CRF", "Meu", dono=10),
    ]
    repo = _Repo(db)
    # 3 = antigo sem dono; 5 = do colega; 6 = do colega e escondido; 1 = Geral; 7 = Unidade fora do escopo; 99 = não existe
    for id_canal, codigo in ((3, 403), (5, 403), (6, 404), (1, 403), (7, 404), (99, 404)):
        _recusa(codigo, repo.chat_admin_editar, _sup(), id_canal, {"nome": "Tomado"})
        _recusa(codigo, repo.chat_admin_arquivar, _sup(), id_canal, True)
    sem_chave = _sup(("chat.usar", CRIAR))
    _recusa(403, repo.chat_admin_editar, sem_chave, 8, {"nome": "Meu 2"})
    _recusa(403, repo.chat_admin_arquivar, sem_chave, 8, True)
    assert next(c for c in repo.chat_listar_canais(sem_chave)["canais"] if c["id"] == 8)["pode_editar"] is False
    assert all(c["nome"] != "Tomado" and c["ativo"] for c in db["canais"])


def test_funcao_desligada_na_unidade_vence_as_chaves_novas(db):  # noqa: F811
    db["canais"].append(_canal(5, "CRF", "Meu", dono=10))
    db["desligadas"].add("CRF")
    repo = _Repo(db)
    _recusa(403, repo.chat_admin_criar, _sup(), "CRF", {"nome": "Escala"})
    _recusa(403, repo.chat_admin_editar, _sup(), 5, {"nome": "Outro"})
    _recusa(403, repo.chat_admin_arquivar, _sup(), 5, True)
    _recusa(403, repo.chat_admin_canais, _sup(), "CRF")
    assert repo.chat_admin_unidades(_sup())["unidades"] == []


def test_excecao_que_retira_a_chave_na_unidade_vale(db):  # noqa: F811
    excecao = acesso_cache.Excecao(alvo_tipo="perfil", id_perfil="supervisor", id_usuario=None, unidade="CRF", chave=CRIAR, efeito="retirar")
    acesso_cache.definir_carregador(lambda: acesso_cache.FotoAcessos(excecoes=(excecao,)))
    _recusa(403, _Repo(db).chat_admin_criar, _sup(), "CRF", {"nome": "Escala"})


def test_listagem_para_quem_nao_administra_traz_o_minimo(db):  # noqa: F811
    db["canais"] += [_canal(5, "CRF", "Meu", dono=10), _canal(6, "CRF", "Do colega", dono=20)]
    repo = _Repo(db)
    assert repo.chat_admin_unidades(_sup())["unidades"] == [{"chave": "CRF", "nome": "CRF / Flamengo", "chat_ligado": True}]
    listagem = repo.chat_admin_canais(_sup(), "CRF")
    assert [c["nome"] for c in listagem["canais"]] == ["Meu"]
    _recusa(404, repo.chat_admin_canais, _sup(), "BRAVA")


def test_criador_tirado_de_quem_ve_nao_recupera_o_canal(db):  # noqa: F811
    db["canais"].append(_canal(5, "CRF", "Era meu", quem_ve='["gestor"]', dono=10))
    repo = _Repo(db)
    _recusa(404, repo.chat_admin_editar, _sup(), 5, {"nome": "Era meu"})
    _recusa(404, repo.chat_admin_arquivar, _sup(), 5, True)
    assert repo.chat_admin_canais(_sup(), "CRF")["canais"] == []
    canal = db["canais"][-1]
    assert canal["quem_ve"] == '["gestor"]' and canal["ativo"]


def test_rotas_aceitam_qualquer_uma_das_chaves():
    from rh_api.dependencies import get_current_user, get_repository
    from rh_api.main import app

    class Repo:
        chat_admin_unidades = staticmethod(lambda *_a: {"unidades": []})

        def record_audit_log(self, **_k):
            pass

    app.dependency_overrides[get_repository] = lambda: Repo()
    try:
        cliente = TestClient(app)
        for perms, codigo in ((("chat.usar",), 403), (("chat.usar", CRIAR), 200), (("chat.usar", PROPRIOS), 200)):
            app.dependency_overrides[get_current_user] = lambda perms=perms: _sup(perms)
            assert cliente.get("/chat/admin/unidades").status_code == codigo, perms
        app.dependency_overrides[get_current_user] = lambda: _sup(("chat.usar", CRIAR, PROPRIOS))
        assert cliente.post("/chat/admin/canais/5/desarquivar").status_code == 403
        app.dependency_overrides[get_current_user] = lambda: _sup(("chat.usar", PROPRIOS))
        assert cliente.post("/chat/admin/canais", json={"unidade": "CRF", "nome": "X"}).status_code == 403
    finally:
        app.dependency_overrides.clear()
