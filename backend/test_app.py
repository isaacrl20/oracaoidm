import base64
import json
import re
import sqlite3
from datetime import date, datetime, timedelta, timezone

import pytest

import app as modulo_app
from app import MENSAGEM_ESQUECI, create_app
from banco import BancoSQLite, Linha, erros_de_integridade, traduzir_sql

CHAVE = "chave-de-teste"
# PNG de 1x1 pixel
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)


class ClienteLogado:
    """Envolve o test_client e manda o token em toda chamada."""

    def __init__(self, cliente, token):
        self.c = cliente
        self.h = {"Authorization": f"Bearer {token}"}

    def get(self, url, **kw):
        return self.c.get(url, headers=self.h, **kw)

    def post(self, url, **kw):
        return self.c.post(url, headers=self.h, **kw)

    def put(self, url, **kw):
        return self.c.put(url, headers=self.h, **kw)

    def delete(self, url, **kw):
        return self.c.delete(url, headers=self.h, **kw)


def cadastrar(cliente, email="ana@exemplo.com", senha="segredo123"):
    r = cliente.post("/api/cadastro", json={"email": email, "senha": senha})
    assert r.status_code == 201, r.get_json()
    return ClienteLogado(cliente, r.get_json()["token"])


@pytest.fixture
def pasta_avisos(tmp_path):
    return tmp_path / "avisos"


@pytest.fixture
def anonimo(tmp_path, pasta_avisos):
    app = create_app(str(tmp_path / "teste.db"), secret_key=CHAVE, avisos_dir=str(pasta_avisos))
    app.config["TESTING"] = True
    return app.test_client()


@pytest.fixture
def client(anonimo):
    return cadastrar(anonimo)


def iso(dias_atras=0, horas=0):
    return (datetime.now(timezone.utc) - timedelta(days=dias_atras, hours=horas)).isoformat()


def test_health(anonimo):
    assert anonimo.get("/api/health").get_json() == {"ok": True}


def test_criar_e_listar(client):
    r = client.post("/api/sessoes", json={"duracao_segundos": 600, "modo": "livre", "intencao": "Família"})
    assert r.status_code == 201
    assert r.get_json()["intencao"] == "Família"
    lista = client.get("/api/sessoes").get_json()
    assert len(lista) == 1 and lista[0]["duracao_segundos"] == 600


def test_modo_meta_exige_meta(client):
    r = client.post("/api/sessoes", json={"duracao_segundos": 300, "modo": "meta"})
    assert r.status_code == 400
    r = client.post("/api/sessoes", json={"duracao_segundos": 300, "modo": "meta", "meta_segundos": 300})
    assert r.status_code == 201


@pytest.mark.parametrize(
    "corpo",
    [
        {},
        {"duracao_segundos": 0},
        {"duracao_segundos": -5},
        {"duracao_segundos": "10"},
        {"duracao_segundos": True},
        {"duracao_segundos": 100000},
        {"duracao_segundos": 10, "modo": "outro"},
        {"duracao_segundos": 10, "intencao": "x" * 201},
        {"duracao_segundos": 10, "inicio": "ontem"},
        {"duracao_segundos": 10, "intencao": 5},
    ],
)
def test_validacao(client, corpo):
    assert client.post("/api/sessoes", json=corpo).status_code == 400


def test_excluir(client):
    sid = client.post("/api/sessoes", json={"duracao_segundos": 60}).get_json()["id"]
    assert client.delete(f"/api/sessoes/{sid}").status_code == 200
    assert client.delete(f"/api/sessoes/{sid}").status_code == 404
    assert client.get("/api/sessoes").get_json() == []


def test_resumo_e_sequencia(client):
    # hoje, ontem e anteontem -> sequência de 3; uma de 10 dias atrás fora da semana
    for dias, seg in [(0, 300), (1, 600), (2, 900), (10, 1200)]:
        client.post("/api/sessoes", json={"duracao_segundos": seg, "inicio": iso(dias)})
    r = client.get("/api/resumo?tz=0").get_json()
    assert r["hoje_segundos"] == 300
    assert r["semana_segundos"] == 1800
    assert r["total_segundos"] == 3000
    assert r["total_sessoes"] == 4
    assert r["sequencia_dias"] == 3


def test_sequencia_conta_ate_ontem(client):
    client.post("/api/sessoes", json={"duracao_segundos": 60, "inicio": iso(1)})
    client.post("/api/sessoes", json={"duracao_segundos": 60, "inicio": iso(2)})
    assert client.get("/api/resumo?tz=0").get_json()["sequencia_dias"] == 2


def test_resumo_vazio(client):
    r = client.get("/api/resumo").get_json()
    assert r == {"hoje_segundos": 0, "semana_segundos": 0, "total_segundos": 0, "total_sessoes": 0, "sequencia_dias": 0}


# ---------- contas e login ----------


def test_cadastro_login_e_eu(anonimo):
    r = anonimo.post("/api/cadastro", json={"email": "  Joao@Exemplo.com ", "senha": "abc12345"})
    assert r.status_code == 201
    assert r.get_json()["usuario"]["email"] == "joao@exemplo.com"

    r = anonimo.post("/api/login", json={"email": "JOAO@exemplo.com", "senha": "abc12345"})
    assert r.status_code == 200
    token = r.get_json()["token"]
    eu = anonimo.get("/api/eu", headers={"Authorization": f"Bearer {token}"}).get_json()
    assert eu["email"] == "joao@exemplo.com"


def test_email_repetido(anonimo):
    cadastrar(anonimo, "a@b.com")
    r = anonimo.post("/api/cadastro", json={"email": "A@B.com", "senha": "outra-senha"})
    assert r.status_code == 409


@pytest.mark.parametrize(
    "corpo",
    [
        {},
        {"email": "a@b.com"},
        {"email": "sem-arroba", "senha": "123456"},
        {"email": "a@b.com", "senha": "123"},
        {"email": 5, "senha": "123456"},
    ],
)
def test_cadastro_invalido(anonimo, corpo):
    assert anonimo.post("/api/cadastro", json=corpo).status_code == 400


def test_login_errado(anonimo):
    cadastrar(anonimo, "a@b.com", "certa123")
    assert anonimo.post("/api/login", json={"email": "a@b.com", "senha": "errada123"}).status_code == 401
    assert anonimo.post("/api/login", json={"email": "x@b.com", "senha": "certa123"}).status_code == 401


def test_senha_guardada_com_hash(anonimo, tmp_path):
    cadastrar(anonimo, "a@b.com", "minhasenha")
    senha = sqlite3.connect(tmp_path / "teste.db").execute("SELECT senha_hash FROM usuarios").fetchone()[0]
    assert "minhasenha" not in senha


@pytest.mark.parametrize("cabecalho", [None, "Bearer ", "Bearer token-falso", "Token abc"])
def test_rotas_exigem_login(anonimo, cabecalho):
    h = {"Authorization": cabecalho} if cabecalho else {}
    assert anonimo.get("/api/sessoes", headers=h).status_code == 401
    assert anonimo.get("/api/resumo", headers=h).status_code == 401
    assert anonimo.post("/api/sessoes", json={"duracao_segundos": 60}, headers=h).status_code == 401
    assert anonimo.delete("/api/sessoes/1", headers=h).status_code == 401


def test_token_de_outra_chave_nao_vale(tmp_path):
    app1 = create_app(str(tmp_path / "um.db"), secret_key="chave-1").test_client()
    app2 = create_app(str(tmp_path / "um.db"), secret_key="chave-2").test_client()
    token = app1.post("/api/cadastro", json={"email": "a@b.com", "senha": "123456"}).get_json()["token"]
    assert app2.get("/api/eu", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_cada_pessoa_ve_so_o_seu(anonimo):
    ana = cadastrar(anonimo, "ana@b.com")
    bia = cadastrar(anonimo, "bia@b.com")
    sid = ana.post("/api/sessoes", json={"duracao_segundos": 600}).get_json()["id"]
    bia.post("/api/sessoes", json={"duracao_segundos": 60})

    assert [s["duracao_segundos"] for s in ana.get("/api/sessoes").get_json()] == [600]
    assert [s["duracao_segundos"] for s in bia.get("/api/sessoes").get_json()] == [60]
    assert ana.get("/api/resumo?tz=0").get_json()["total_segundos"] == 600
    assert bia.get("/api/resumo?tz=0").get_json()["total_segundos"] == 60

    # Bia não consegue apagar a sessão da Ana
    assert bia.delete(f"/api/sessoes/{sid}").status_code == 404
    assert len(ana.get("/api/sessoes").get_json()) == 1


def test_banco_antigo_vai_para_a_primeira_conta(tmp_path):
    # simula o banco da versão sem login, com uma sessão já salva
    caminho = tmp_path / "antigo.db"
    db = sqlite3.connect(caminho)
    db.execute(
        """CREATE TABLE sessoes (id INTEGER PRIMARY KEY AUTOINCREMENT, inicio TEXT NOT NULL,
           duracao_segundos INTEGER NOT NULL, modo TEXT NOT NULL, meta_segundos INTEGER,
           intencao TEXT NOT NULL DEFAULT '', criado_em TEXT NOT NULL)"""
    )
    db.execute(
        "INSERT INTO sessoes (inicio, duracao_segundos, modo, criado_em) VALUES (?, 300, 'livre', ?)",
        (iso(), iso()),
    )
    db.commit()
    db.close()

    cliente = create_app(str(caminho), secret_key=CHAVE).test_client()
    primeira = cadastrar(cliente, "dono@b.com")
    segunda = cadastrar(cliente, "outra@b.com")
    assert len(primeira.get("/api/sessoes").get_json()) == 1
    assert segunda.get("/api/sessoes").get_json() == []


# ---------- administradores ----------


def test_primeira_conta_e_admin(anonimo):
    r1 = anonimo.post("/api/cadastro", json={"email": "dono@b.com", "senha": "123456"}).get_json()
    r2 = anonimo.post("/api/cadastro", json={"email": "outro@b.com", "senha": "123456"}).get_json()
    assert r1["usuario"]["admin"] is True
    assert r2["usuario"]["admin"] is False
    eu = anonimo.get("/api/eu", headers={"Authorization": f"Bearer {r2['token']}"}).get_json()
    assert eu["admin"] is False
    login = anonimo.post("/api/login", json={"email": "dono@b.com", "senha": "123456"}).get_json()
    assert login["usuario"]["admin"] is True


def test_banco_com_contas_ganha_admin(tmp_path):
    # banco da versão com login, mas sem a coluna admin
    caminho = tmp_path / "v2.db"
    db = sqlite3.connect(caminho)
    db.execute(
        """CREATE TABLE usuarios (id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL UNIQUE,
           senha_hash TEXT NOT NULL, criado_em TEXT NOT NULL)"""
    )
    db.execute("INSERT INTO usuarios (email, senha_hash, criado_em) VALUES ('a@b.com', 'x', 'y')")
    db.execute("INSERT INTO usuarios (email, senha_hash, criado_em) VALUES ('c@d.com', 'x', 'y')")
    db.commit()
    db.close()
    create_app(str(caminho), secret_key=CHAVE)
    admins = sqlite3.connect(caminho).execute("SELECT email FROM usuarios WHERE admin = 1").fetchall()
    assert admins == [("a@b.com",)]


# ---------- avisos (lidos de avisos/avisos.json) ----------


def escrever_avisos(pasta, conteudo):
    pasta.mkdir(exist_ok=True)
    (pasta / "imagens").mkdir(exist_ok=True)
    texto = conteudo if isinstance(conteudo, str) else json.dumps(conteudo, ensure_ascii=False)
    (pasta / "avisos.json").write_text(texto, encoding="utf-8")


def test_avisos_lidos_do_json(client, pasta_avisos):
    escrever_avisos(
        pasta_avisos,
        [{"id": "culto", "titulo": " Culto de domingo ", "texto": "Às 19h", "data": "2026-12-14", "fixado": True}],
    )
    assert client.get("/api/avisos").get_json() == [
        {
            "id": "culto",
            "titulo": "Culto de domingo",
            "texto": "Às 19h",
            "data": "2026-12-14",
            "fixado": True,
            "imagem_url": None,
        }
    ]
    # o arquivo é lido a cada requisição: aviso novo aparece sem reiniciar
    escrever_avisos(pasta_avisos, [{"id": "a", "titulo": "A"}, {"id": "b", "titulo": "B"}])
    lista = client.get("/api/avisos").get_json()
    assert [a["id"] for a in lista] == ["a", "b"]
    assert lista[0]["texto"] == "" and lista[0]["data"] is None and lista[0]["fixado"] is False


def test_avisos_ordem_fixado_depois_data(client, pasta_avisos):
    escrever_avisos(
        pasta_avisos,
        [
            {"id": "velho", "titulo": "Velho", "data": "2026-01-10"},
            {"id": "sem-data", "titulo": "Sem data"},
            {"id": "fixo-velho", "titulo": "Fixo velho", "data": "2025-05-01", "fixado": True},
            {"id": "novo", "titulo": "Novo", "data": "2026-12-01"},
            {"id": "fixo-novo", "titulo": "Fixo novo", "data": "2026-11-01", "fixado": True},
        ],
    )
    ids = [a["id"] for a in client.get("/api/avisos").get_json()]
    assert ids == ["fixo-novo", "fixo-velho", "novo", "velho", "sem-data"]


def test_aviso_invalido_e_ignorado(client, pasta_avisos):
    escrever_avisos(
        pasta_avisos,
        [
            {"id": "ok", "titulo": "Válido"},
            {"titulo": "Sem id"},
            {"id": "sem-titulo"},
            {"id": "com espaço", "titulo": "Id com espaço"},
            {"id": "vazio", "titulo": "   "},
            {"id": 5, "titulo": "Id numérico"},
            "não é objeto",
            {"id": "ok", "titulo": "Id repetido"},
            {"id": "data-ruim", "titulo": "Data ruim", "data": "14/12/2026", "fixado": "sim"},
        ],
    )
    lista = client.get("/api/avisos").get_json()
    assert [a["id"] for a in lista] == ["ok", "data-ruim"]
    assert lista[0]["titulo"] == "Válido"
    assert lista[1]["data"] is None and lista[1]["fixado"] is False


@pytest.mark.parametrize("conteudo", ["[{ quebrado", '{"id": "x", "titulo": "não é lista"}', ""])
def test_json_quebrado_devolve_lista_vazia(client, pasta_avisos, conteudo):
    escrever_avisos(pasta_avisos, conteudo)
    r = client.get("/api/avisos")
    assert r.status_code == 200 and r.get_json() == []


def test_sem_arquivo_devolve_lista_vazia(client):
    r = client.get("/api/avisos")
    assert r.status_code == 200 and r.get_json() == []


def test_imagem_do_aviso(client, anonimo, pasta_avisos):
    escrever_avisos(
        pasta_avisos,
        [
            {"id": "com", "titulo": "Com imagem", "imagem": "culto.png"},
            {"id": "sem", "titulo": "Imagem sumiu", "imagem": "nao-existe.jpg"},
        ],
    )
    (pasta_avisos / "imagens" / "culto.png").write_bytes(PNG)
    com, sem = client.get("/api/avisos").get_json()
    assert com["imagem_url"] == "/api/avisos/imagens/culto.png"
    assert sem["imagem_url"] is None

    r = anonimo.get(com["imagem_url"])  # sem login: o <Image> não manda token
    assert r.status_code == 200 and r.data == PNG and r.mimetype == "image/png"
    assert anonimo.get("/api/avisos/imagens/nao-existe.jpg").status_code == 404


def test_imagem_nao_sai_da_pasta(anonimo, pasta_avisos):
    escrever_avisos(pasta_avisos, [])
    (pasta_avisos / "segredo.png").write_bytes(PNG)  # fora de imagens/
    (pasta_avisos / "imagens" / "notas.txt").write_text("x")
    for url in [
        "/api/avisos/imagens/../app.py",
        "/api/avisos/imagens/..%2Fapp.py",
        "/api/avisos/imagens/../segredo.png",
        "/api/avisos/imagens/..%2Fsegredo.png",
        "/api/avisos/imagens/notas.txt",
    ]:
        assert anonimo.get(url).status_code == 404, url


def test_aviso_com_imagem_de_extensao_proibida(client, pasta_avisos):
    escrever_avisos(pasta_avisos, [{"id": "x", "titulo": "X", "imagem": "notas.txt"}])
    (pasta_avisos / "imagens" / "notas.txt").write_text("x")
    assert client.get("/api/avisos").get_json()[0]["imagem_url"] is None


def test_avisos_nao_sao_mais_criados_pelo_app(client):
    assert client.post("/api/avisos", json={"titulo": "Spam"}).status_code == 405
    assert client.put("/api/avisos/1", json={"titulo": "x"}).status_code in (404, 405)
    assert client.delete("/api/avisos/1").status_code in (404, 405)


def test_avisos_exigem_login(anonimo, pasta_avisos):
    escrever_avisos(pasta_avisos, [{"id": "a", "titulo": "A"}])
    assert anonimo.get("/api/avisos").status_code == 401


# ---------- metas ----------


def test_meta_de_tempo_usa_sessoes(client):
    client.post("/api/sessoes", json={"duracao_segundos": 300, "inicio": iso()})
    client.post("/api/sessoes", json={"duracao_segundos": 600, "inicio": iso(40)})  # fora do mês/semana
    r = client.post("/api/metas?tz=0", json={"titulo": "Orar todo dia", "minutos": 10, "periodo": "dia"})
    assert r.status_code == 201
    meta = r.get_json()
    assert meta["feito_segundos"] == 300 and meta["progresso"] == 0.5 and meta["concluida"] is False

    client.post("/api/sessoes", json={"duracao_segundos": 300, "inicio": iso()})
    meta = client.get("/api/metas?tz=0").get_json()[0]
    assert meta["progresso"] == 1.0 and meta["concluida"] is True


def test_meta_semanal_e_mensal(client):
    client.post("/api/sessoes", json={"duracao_segundos": 1200, "inicio": iso()})
    client.post("/api/metas", json={"titulo": "Semana", "minutos": 60, "periodo": "semana"})
    client.post("/api/metas", json={"titulo": "Mês", "minutos": 600, "periodo": "mes"})
    semana, mes = client.get("/api/metas?tz=0").get_json()
    assert semana["feito_segundos"] == 1200 and abs(semana["progresso"] - 1 / 3) < 0.001
    assert mes["feito_segundos"] == 1200


def test_alvo_de_oracao_sem_tempo(client):
    meta = client.post("/api/metas", json={"titulo": "Pela saúde da vó Maria"}).get_json()
    assert meta["minutos"] is None and meta["progresso"] is None and meta["concluida"] is False
    r = client.put(f"/api/metas/{meta['id']}", json={"concluida": True})
    assert r.get_json()["concluida"] is True and r.get_json()["titulo"] == "Pela saúde da vó Maria"
    assert client.delete(f"/api/metas/{meta['id']}").status_code == 200
    assert client.get("/api/metas").get_json() == []


def test_metas_sao_de_cada_pessoa(anonimo):
    ana = cadastrar(anonimo, "ana@b.com")
    bia = cadastrar(anonimo, "bia@b.com")
    mid = ana.post("/api/metas", json={"titulo": "Minha"}).get_json()["id"]
    assert bia.get("/api/metas").get_json() == []
    assert bia.put(f"/api/metas/{mid}", json={"concluida": True}).status_code == 404
    assert bia.delete(f"/api/metas/{mid}").status_code == 404
    assert ana.get("/api/metas").get_json()[0]["concluida"] is False


@pytest.mark.parametrize(
    "corpo",
    [
        {},
        {"titulo": ""},
        {"titulo": "x", "minutos": 10},
        {"titulo": "x", "minutos": 10, "periodo": "ano"},
        {"titulo": "x", "minutos": 0, "periodo": "dia"},
        {"titulo": "x", "minutos": 2000, "periodo": "dia"},
        {"titulo": "x", "minutos": "10", "periodo": "dia"},
        {"titulo": "x", "concluida": "sim"},
    ],
)
def test_meta_invalida(client, corpo):
    assert client.post("/api/metas", json=corpo).status_code == 400


# ---------- pedidos de oração ----------


def test_pedidos_mural_de_todos(anonimo):
    ana = cadastrar(anonimo, "ana.silva@b.com")
    bia = cadastrar(anonimo, "bia@b.com")

    r = ana.post("/api/pedidos", json={"texto": "  Pela cirurgia da minha mãe  "})
    assert r.status_code == 201
    p = r.get_json()
    assert p["texto"] == "Pela cirurgia da minha mãe"
    assert p["autor"] == "ana.silva" and p["anonimo"] is False
    assert p["meu"] is True and p["pode_apagar"] is True
    assert p["orando"] == 0 and p["eu_orando"] is False

    bia.post("/api/pedidos", json={"texto": "Emprego", "anonimo": True})

    lista = ana.get("/api/pedidos").get_json()
    assert [x["texto"] for x in lista] == ["Emprego", "Pela cirurgia da minha mãe"]  # mais novo primeiro
    assert lista[0]["meu"] is False and lista[1]["meu"] is True


def test_pedido_anonimo_nao_revela_email(anonimo):
    ana = cadastrar(anonimo, "ana@b.com")
    bia = cadastrar(anonimo, "segredo@b.com")
    bia.post("/api/pedidos", json={"texto": "Pedido discreto", "anonimo": True})
    ana.post("/api/pedidos", json={"texto": "Pedido aberto"})

    for quem in (ana, bia):
        resposta = quem.get("/api/pedidos").get_data(as_text=True)
        assert "segredo" not in resposta  # nem o nome da Bia aparece
        assert "@" not in resposta  # email inteiro nunca é enviado
    anonimo_pedido = ana.get("/api/pedidos").get_json()[1]
    assert anonimo_pedido["autor"] == "Anônimo" and anonimo_pedido["anonimo"] is True
    # a própria autora ainda sabe que é dela
    assert bia.get("/api/pedidos").get_json()[1]["meu"] is True


def test_estou_orando_liga_e_desliga(anonimo):
    ana = cadastrar(anonimo, "ana@b.com")
    bia = cadastrar(anonimo, "bia@b.com")
    pid = ana.post("/api/pedidos", json={"texto": "Família"}).get_json()["id"]

    r = bia.post(f"/api/pedidos/{pid}/orar")
    assert r.status_code == 200
    assert r.get_json()["orando"] == 1 and r.get_json()["eu_orando"] is True

    r = ana.post(f"/api/pedidos/{pid}/orar").get_json()
    assert r["orando"] == 2 and r["eu_orando"] is True

    r = bia.post(f"/api/pedidos/{pid}/orar").get_json()  # desliga
    assert r["orando"] == 1 and r["eu_orando"] is False
    visto_pela_bia = bia.get("/api/pedidos").get_json()[0]
    assert visto_pela_bia["orando"] == 1 and visto_pela_bia["eu_orando"] is False

    assert bia.post("/api/pedidos/999/orar").status_code == 404


def test_quem_pode_apagar_pedido(anonimo):
    admin = cadastrar(anonimo, "pastor@b.com")
    ana = cadastrar(anonimo, "ana@b.com")
    bia = cadastrar(anonimo, "bia@b.com")
    p1 = ana.post("/api/pedidos", json={"texto": "Um"}).get_json()["id"]
    p2 = ana.post("/api/pedidos", json={"texto": "Dois"}).get_json()["id"]
    bia.post(f"/api/pedidos/{p1}/orar")

    visto_pela_bia = {x["id"]: x for x in bia.get("/api/pedidos").get_json()}
    assert visto_pela_bia[p1]["pode_apagar"] is False
    assert all(x["pode_apagar"] for x in admin.get("/api/pedidos").get_json())

    assert bia.delete(f"/api/pedidos/{p1}").status_code == 403
    assert ana.delete(f"/api/pedidos/{p1}").status_code == 200
    assert admin.delete(f"/api/pedidos/{p2}").status_code == 200
    assert admin.delete(f"/api/pedidos/{p2}").status_code == 404
    assert ana.get("/api/pedidos").get_json() == []


def test_apagar_pedido_limpa_quem_orava(anonimo, tmp_path):
    ana = cadastrar(anonimo, "ana@b.com")
    pid = ana.post("/api/pedidos", json={"texto": "Paz"}).get_json()["id"]
    ana.post(f"/api/pedidos/{pid}/orar")
    ana.delete(f"/api/pedidos/{pid}")
    restantes = sqlite3.connect(tmp_path / "teste.db").execute("SELECT COUNT(*) FROM pedidos_orando").fetchone()
    assert restantes == (0,)


def test_pedidos_exigem_login(anonimo):
    assert anonimo.get("/api/pedidos").status_code == 401
    assert anonimo.post("/api/pedidos", json={"texto": "x"}).status_code == 401
    assert anonimo.post("/api/pedidos/1/orar").status_code == 401
    assert anonimo.delete("/api/pedidos/1").status_code == 401


@pytest.mark.parametrize(
    "corpo",
    [{}, {"texto": ""}, {"texto": "   "}, {"texto": 5}, {"texto": "x" * 501}, {"texto": "ok", "anonimo": "sim"},
     {"texto": "ok", "anonimo": 1}],
)
def test_pedido_invalido(client, corpo):
    assert client.post("/api/pedidos", json=corpo).status_code == 400


# ---------- recuperação de senha ----------


@pytest.fixture
def codigos(monkeypatch):
    """Não envia email: guarda (email, código) numa lista."""
    enviados = []
    monkeypatch.setattr(modulo_app, "enviar_codigo_senha", lambda email, codigo: enviados.append((email, codigo)))
    return enviados


def pedir_codigo(cliente, email):
    r = cliente.post("/api/senha/esqueci", json={"email": email})
    assert r.status_code == 200
    return r.get_json()


def redefinir(cliente, email, codigo, nova="senha-nova-1"):
    return cliente.post("/api/senha/redefinir", json={"email": email, "codigo": codigo, "nova_senha": nova})


def codigo_errado(certo):
    return "000000" if certo != "000000" else "111111"


def test_recuperar_senha_fluxo_completo(anonimo, codigos):
    cadastrar(anonimo, "ana@b.com", "senha-antiga")
    assert pedir_codigo(anonimo, "  ANA@b.com ") == {"ok": True, "mensagem": MENSAGEM_ESQUECI}
    assert len(codigos) == 1
    email, codigo = codigos[0]
    assert email == "ana@b.com" and len(codigo) == 6 and codigo.isdigit()

    r = redefinir(anonimo, "ana@b.com", codigo, "senha-nova-1")
    assert r.status_code == 200
    dados = r.get_json()
    assert dados["usuario"]["email"] == "ana@b.com" and dados["usuario"]["admin"] is True
    # já entra logada com o token devolvido
    assert anonimo.get("/api/eu", headers={"Authorization": f"Bearer {dados['token']}"}).status_code == 200

    assert anonimo.post("/api/login", json={"email": "ana@b.com", "senha": "senha-nova-1"}).status_code == 200
    assert anonimo.post("/api/login", json={"email": "ana@b.com", "senha": "senha-antiga"}).status_code == 401


def test_codigo_guardado_com_hash(anonimo, codigos, tmp_path):
    cadastrar(anonimo, "ana@b.com")
    pedir_codigo(anonimo, "ana@b.com")
    guardado = sqlite3.connect(tmp_path / "teste.db").execute("SELECT codigo_hash FROM codigos_senha").fetchone()[0]
    assert codigos[0][1] not in guardado


def test_token_antigo_vira_401_depois_da_troca(anonimo, codigos):
    ana = cadastrar(anonimo, "ana@b.com")
    assert ana.get("/api/eu").status_code == 200
    pedir_codigo(anonimo, "ana@b.com")
    assert redefinir(anonimo, "ana@b.com", codigos[0][1]).status_code == 200
    r = ana.get("/api/eu")
    assert r.status_code == 401 and r.get_json()["erro"] == "sua senha foi trocada, entre de novo"


def test_token_sem_versao_vale_como_zero(anonimo):
    cadastrar(anonimo, "ana@b.com")
    from itsdangerous import URLSafeTimedSerializer

    token_antigo = URLSafeTimedSerializer(CHAVE, salt="login").dumps({"uid": 1})  # formato de antes
    assert anonimo.get("/api/eu", headers={"Authorization": f"Bearer {token_antigo}"}).status_code == 200


def test_email_inexistente_recebe_a_mesma_resposta(anonimo, codigos):
    cadastrar(anonimo, "ana@b.com")
    com_conta = anonimo.post("/api/senha/esqueci", json={"email": "ana@b.com"})
    sem_conta = anonimo.post("/api/senha/esqueci", json={"email": "ninguem@b.com"})
    assert com_conta.status_code == sem_conta.status_code == 200
    assert com_conta.get_json() == sem_conta.get_json()
    assert [e for e, _ in codigos] == ["ana@b.com"]
    r = redefinir(anonimo, "ninguem@b.com", "123456")
    assert r.status_code == 400 and r.get_json()["erro"] == "código inválido ou expirado"


def test_codigo_errado_da_400(anonimo, codigos):
    cadastrar(anonimo, "ana@b.com", "senha-antiga")
    pedir_codigo(anonimo, "ana@b.com")
    certo = codigos[0][1]
    for ruim in [codigo_errado(certo), "abc", "", "1234567"]:
        r = redefinir(anonimo, "ana@b.com", ruim)
        assert r.status_code == 400 and r.get_json()["erro"] == "código inválido ou expirado"
    # o certo ainda funciona depois de 1 erro
    assert redefinir(anonimo, "ana@b.com", certo).status_code == 200


def test_cinco_erros_invalidam_o_codigo(anonimo, codigos):
    cadastrar(anonimo, "ana@b.com", "senha-antiga")
    pedir_codigo(anonimo, "ana@b.com")
    certo = codigos[0][1]
    for _ in range(5):
        assert redefinir(anonimo, "ana@b.com", codigo_errado(certo)).status_code == 400
    assert redefinir(anonimo, "ana@b.com", certo).status_code == 400
    assert anonimo.post("/api/login", json={"email": "ana@b.com", "senha": "senha-antiga"}).status_code == 200


def test_codigo_expirado_nao_vale(anonimo, codigos, tmp_path):
    cadastrar(anonimo, "ana@b.com")
    pedir_codigo(anonimo, "ana@b.com")
    db = sqlite3.connect(tmp_path / "teste.db")
    db.execute("UPDATE codigos_senha SET expira_em = ?", (iso(horas=1),))
    db.commit()
    db.close()
    assert redefinir(anonimo, "ana@b.com", codigos[0][1]).status_code == 400


def test_codigo_usado_nao_vale_duas_vezes(anonimo, codigos):
    cadastrar(anonimo, "ana@b.com")
    pedir_codigo(anonimo, "ana@b.com")
    codigo = codigos[0][1]
    assert redefinir(anonimo, "ana@b.com", codigo, "primeira-nova").status_code == 200
    assert redefinir(anonimo, "ana@b.com", codigo, "segunda-nova").status_code == 400
    assert anonimo.post("/api/login", json={"email": "ana@b.com", "senha": "primeira-nova"}).status_code == 200


@pytest.mark.parametrize("nova", ["123", "", None, 123456])
def test_senha_nova_invalida_da_400(anonimo, codigos, nova):
    cadastrar(anonimo, "ana@b.com", "senha-antiga")
    pedir_codigo(anonimo, "ana@b.com")
    r = anonimo.post(
        "/api/senha/redefinir", json={"email": "ana@b.com", "codigo": codigos[0][1], "nova_senha": nova}
    )
    assert r.status_code == 400
    assert anonimo.post("/api/login", json={"email": "ana@b.com", "senha": "senha-antiga"}).status_code == 200


def test_segundo_pedido_em_menos_de_um_minuto(anonimo, codigos):
    cadastrar(anonimo, "ana@b.com")
    primeira = pedir_codigo(anonimo, "ana@b.com")
    segunda = pedir_codigo(anonimo, "ana@b.com")
    assert primeira == segunda
    assert len(codigos) == 1  # não gerou outro
    assert redefinir(anonimo, "ana@b.com", codigos[0][1]).status_code == 200


def test_novo_codigo_invalida_o_antigo(anonimo, codigos, tmp_path):
    cadastrar(anonimo, "ana@b.com")
    pedir_codigo(anonimo, "ana@b.com")
    # finge que o primeiro pedido foi há 2 minutos, para liberar outro
    db = sqlite3.connect(tmp_path / "teste.db")
    dois_minutos_atras = (datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat()
    db.execute("UPDATE codigos_senha SET criado_em = ?", (dois_minutos_atras,))
    db.commit()
    db.close()
    pedir_codigo(anonimo, "ana@b.com")
    assert len(codigos) == 2
    antigo, novo = codigos[0][1], codigos[1][1]
    if antigo != novo:
        assert redefinir(anonimo, "ana@b.com", antigo).status_code == 400
    assert redefinir(anonimo, "ana@b.com", novo).status_code == 200


def test_envio_que_falha_nao_quebra_a_rota(anonimo, monkeypatch):
    cadastrar(anonimo, "ana@b.com")

    def quebra(email, codigo):
        raise OSError("servidor de email fora do ar")

    monkeypatch.setattr(modulo_app, "enviar_codigo_senha", quebra)
    assert pedir_codigo(anonimo, "ana@b.com")["ok"] is True


def test_enviar_email_sem_smtp_so_imprime(monkeypatch, capsys):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.setattr(modulo_app.smtplib, "SMTP", lambda *a, **k: pytest.fail("não devia conectar"))
    modulo_app.enviar_codigo_senha("ana@b.com", "123456")
    assert "=== CÓDIGO DE RECUPERAÇÃO para ana@b.com: 123456 (vale 15 min) ===" in capsys.readouterr().out


def test_enviar_email_com_smtp(monkeypatch):
    enviados = []

    class SMTPFalso:
        def __init__(self, host, porta, timeout):
            enviados.append(("conectou", host, porta))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self):
            enviados.append("starttls")

        def login(self, usuario, senha):
            enviados.append(("login", usuario, senha))

        def send_message(self, msg):
            enviados.append(("enviou", msg["To"], msg["From"], msg.get_content()))

    monkeypatch.setenv("SMTP_HOST", "smtp.exemplo.com")
    monkeypatch.delenv("SMTP_PORT", raising=False)
    monkeypatch.setenv("SMTP_USUARIO", "igreja@exemplo.com")
    monkeypatch.setenv("SMTP_SENHA", "senha-app")
    monkeypatch.setenv("EMAIL_REMETENTE", "Tempo de Oração <igreja@exemplo.com>")
    monkeypatch.setattr(modulo_app.smtplib, "SMTP", SMTPFalso)
    modulo_app.enviar_codigo_senha("ana@b.com", "654321")
    assert enviados[0] == ("conectou", "smtp.exemplo.com", 587)
    assert enviados[1] == "starttls" and enviados[2] == ("login", "igreja@exemplo.com", "senha-app")
    _, para, remetente, texto = enviados[3]
    assert para == "ana@b.com" and "igreja@exemplo.com" in remetente
    assert "Seu código para criar uma nova senha no Tempo de Oração é 654321. Ele vale por 15 minutos." in texto


def test_smtp_que_falha_devolve_false(monkeypatch):
    def recusa(*a, **k):
        raise OSError("conexão recusada")

    monkeypatch.setenv("SMTP_HOST", "smtp.exemplo.com")
    monkeypatch.setattr(modulo_app.smtplib, "SMTP", recusa)
    assert modulo_app.enviar_email("ana@b.com", "assunto", "texto") is False


# ---------- camada de banco (SQLite / Postgres) ----------


@pytest.mark.parametrize(
    "entrada, saida",
    [
        ("SELECT * FROM t WHERE a = ? AND b = ?", "SELECT * FROM t WHERE a = %s AND b = %s"),
        ("SELECT * FROM t WHERE a = :eu AND b = :id_2", "SELECT * FROM t WHERE a = %(eu)s AND b = %(id_2)s"),
        # "?" e ":" dentro de textos, nomes entre aspas e comentários ficam como estão
        ("SELECT 'quem? :nome' FROM t WHERE a = ?", "SELECT 'quem? :nome' FROM t WHERE a = %s"),
        ("SELECT 'it''s ?', \"col?\" FROM t WHERE a = ?", "SELECT 'it''s ?', \"col?\" FROM t WHERE a = %s"),
        ("SELECT 1 -- e agora? :x\nFROM t WHERE a = ?", "SELECT 1 -- e agora? :x\nFROM t WHERE a = %s"),
        ("SELECT '12:30' FROM t", "SELECT '12:30' FROM t"),
        # conversão de tipo do Postgres e "%" literal
        ("SELECT a::text FROM t WHERE b = :b", "SELECT a::text FROM t WHERE b = %(b)s"),
        ("SELECT 10 % 3, '50%' FROM t WHERE a = ?", "SELECT 10 %% 3, '50%%' FROM t WHERE a = %s"),
    ],
)
def test_traduzir_sql(entrada, saida):
    assert traduzir_sql(entrada) == saida


def test_linha_por_nome_e_por_indice():
    linha = Linha(["id", "email"], (7, "a@b.com"))
    assert linha["email"] == "a@b.com" and linha[0] == 7 and linha[1] == "a@b.com"
    assert list(linha.keys()) == ["id", "email"] and "email" in linha.keys()


def test_sqlite_inserir_devolve_id(tmp_path):
    db = BancoSQLite(str(tmp_path / "x.db"))
    db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT)")
    assert db.inserir("INSERT INTO t (nome) VALUES (?)", ("a",)) == 1
    assert db.inserir("INSERT INTO t (nome) VALUES (:nome)", {"nome": "b"}) == 2
    assert db.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 2
    db.close()


def test_email_repetido_conhece_os_erros_do_postgres():
    psycopg = pytest.importorskip("psycopg")
    assert issubclass(psycopg.errors.UniqueViolation, erros_de_integridade())


def de_volta_para_sqlite(sql_pg):
    """Desfaz a tradução (%s -> ?, %(n)s -> :n, %% -> %) para conferir que só os parâmetros mudaram."""
    sql = re.sub(r"%\((\w+)\)s", r":\1", sql_pg)
    return sql.replace("%s", "?").replace("%%", "%")


def test_todo_sql_do_app_funciona_no_estilo_postgres(anonimo, codigos, monkeypatch):
    """Roda um fluxo inteiro e confere cada SQL como seria enviado ao Postgres."""
    executar = BancoSQLite.execute
    vistos = []

    def conferir(self, sql, parametros=()):
        pg = traduzir_sql(sql)
        sem_textos = re.sub(r"'(?:[^']|'')*'", "''", pg)
        assert "?" not in sem_textos, sql  # nenhum "?" sobrou
        assert de_volta_para_sqlite(pg) == sql
        if isinstance(parametros, dict):
            assert set(re.findall(r"%\((\w+)\)s", pg)) <= set(parametros), sql
        else:
            assert pg.count("%s") == len(parametros), sql
        vistos.append(sql)
        return executar(self, sql, parametros)

    monkeypatch.setattr(BancoSQLite, "execute", conferir)
    monkeypatch.setattr(BancoSQLite, "inserir", lambda self, sql, p=(): conferir(self, sql, p).lastrowid)

    ana = cadastrar(anonimo, "ana@b.com")
    bia = cadastrar(anonimo, "bia@b.com")
    assert anonimo.post("/api/cadastro", json={"email": "ana@b.com", "senha": "123456"}).status_code == 409
    sid = ana.post("/api/sessoes", json={"duracao_segundos": 60}).get_json()["id"]
    ana.get("/api/sessoes")
    ana.get("/api/resumo?tz=-180")
    ana.get("/api/dashboard?periodo=semana&tz=-180")
    ana.get("/api/dashboard?periodo=mes&deslocamento=2&tz=-180")
    mid =ana.post("/api/metas?tz=0", json={"titulo": "M", "minutos": 5, "periodo": "dia"}).get_json()["id"]
    ana.put(f"/api/metas/{mid}?tz=0", json={"titulo": "N"})
    ana.get("/api/metas?tz=0")
    ana.delete(f"/api/metas/{mid}")
    pid = bia.post("/api/pedidos", json={"texto": "Paz", "anonimo": True}).get_json()["id"]
    ana.post(f"/api/pedidos/{pid}/orar")
    ana.get("/api/pedidos")
    ana.delete(f"/api/pedidos/{pid}")
    ana.delete(f"/api/sessoes/{sid}")
    pedir_codigo(anonimo, "bia@b.com")
    redefinir(anonimo, "bia@b.com", codigo_errado(codigos[0][1]))
    assert redefinir(anonimo, "bia@b.com", codigos[0][1]).status_code == 200
    assert len(vistos) > 30


def test_na_vercel_exige_secret_key(monkeypatch, tmp_path):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        modulo_app.chave_secreta(str(tmp_path))
    assert not (tmp_path / ".secret_key").exists()


def test_na_vercel_exige_postgres(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        create_app(secret_key=CHAVE)


def test_sem_database_url_usa_sqlite(monkeypatch, tmp_path):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_URL", raising=False)
    monkeypatch.setenv("ORACAO_DB", str(tmp_path / "local.db"))
    app = create_app(secret_key=CHAVE)
    assert app.config["DATABASE_URL"] is None
    assert (tmp_path / "local.db").exists()


def test_database_url_escolhe_postgres(monkeypatch):
    monkeypatch.setenv("POSTGRES_URL", "postgresql://u:s@exemplo/db")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert modulo_app.url_do_postgres() == "postgresql://u:s@exemplo/db"
    monkeypatch.setenv("DATABASE_URL", "postgresql://outro/db")
    assert modulo_app.url_do_postgres() == "postgresql://outro/db"


# ---------- dashboard semanal e mensal ----------


def domingo_da_semana(dia):
    return dia - timedelta(days=(dia.weekday() + 1) % 7)


def as_utc(dia, hora=12, minuto=0, tz_min=0):
    """ISO em UTC para 'dia às hora:minuto' no fuso tz_min (minutos em relação a UTC)."""
    local = datetime(dia.year, dia.month, dia.day, hora, minuto, tzinfo=timezone(timedelta(minutes=tz_min)))
    return local.astimezone(timezone.utc).isoformat()


def painel(cliente, periodo="semana", deslocamento=0, tz=0):
    r = cliente.get(f"/api/dashboard?periodo={periodo}&deslocamento={deslocamento}&tz={tz}")
    assert r.status_code == 200, r.get_json()
    return r.get_json()


@pytest.mark.parametrize(
    "periodo, hoje, deslocamento, inicio, fim, titulo",
    [
        ("semana", date(2026, 12, 9), 0, date(2026, 12, 6), date(2026, 12, 12), "6 a 12 de dez. de 2026"),
        ("semana", date(2026, 12, 6), 0, date(2026, 12, 6), date(2026, 12, 12), "6 a 12 de dez. de 2026"),
        ("semana", date(2026, 12, 12), 1, date(2026, 11, 29), date(2026, 12, 5), "29 de nov. a 5 de dez. de 2026"),
        ("semana", date(2027, 1, 2), 0, date(2026, 12, 27), date(2027, 1, 2), "27 de dez. de 2026 a 2 de jan. de 2027"),
        ("mes", date(2026, 12, 9), 0, date(2026, 12, 1), date(2026, 12, 31), "dezembro de 2026"),
        ("mes", date(2026, 3, 31), 1, date(2026, 2, 1), date(2026, 2, 28), "fevereiro de 2026"),
        ("mes", date(2026, 1, 15), 1, date(2025, 12, 1), date(2025, 12, 31), "dezembro de 2025"),
        ("mes", date(2026, 12, 9), 12, date(2025, 12, 1), date(2025, 12, 31), "dezembro de 2025"),
        ("mes", date(2028, 3, 1), 1, date(2028, 2, 1), date(2028, 2, 29), "fevereiro de 2028"),
    ],
)
def test_limites_e_titulo_do_periodo(periodo, hoje, deslocamento, inicio, fim, titulo):
    assert modulo_app.limites_do_periodo(periodo, hoje, deslocamento) == (inicio, fim)
    assert modulo_app.titulo_do_periodo(periodo, inicio, fim) == titulo


def test_dashboard_semana_com_dias_sem_oracao(client):
    hoje = datetime.now(timezone.utc).date()
    client.post("/api/sessoes", json={"duracao_segundos": 600, "inicio": as_utc(hoje, 0, 5)})
    client.post("/api/sessoes", json={"duracao_segundos": 300, "inicio": as_utc(hoje, 0, 10)})
    d = painel(client)
    domingo = domingo_da_semana(hoje)
    assert d["periodo"] == "semana"
    assert d["inicio"] == domingo.isoformat() and d["fim"] == (domingo + timedelta(days=6)).isoformat()
    assert [x["rotulo"] for x in d["dias"]] == ["Dom", "Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"]
    assert [x["data"] for x in d["dias"]] == [(domingo + timedelta(days=i)).isoformat() for i in range(7)]
    por_data = {x["data"]: x for x in d["dias"]}
    assert por_data[hoje.isoformat()] == {"data": hoje.isoformat(), "rotulo": por_data[hoje.isoformat()]["rotulo"],
                                          "segundos": 900, "sessoes": 2}
    assert all(x["segundos"] == 0 and x["sessoes"] == 0 for x in d["dias"] if x["data"] != hoje.isoformat())
    assert d["total_segundos"] == 900 and d["total_sessoes"] == 2 and d["dias_com_oracao"] == 1
    dias_passados = (hoje - domingo).days + 1
    assert d["media_por_dia_segundos"] == round(900 / dias_passados)
    assert d["melhor_dia"] == {"data": hoje.isoformat(), "segundos": 900}
    assert d["periodo_anterior_segundos"] == 0


def test_dashboard_vazio(client):
    d = painel(client)
    assert d["total_segundos"] == 0 and d["dias_com_oracao"] == 0
    assert d["melhor_dia"] is None and d["media_por_dia_segundos"] == 0


def test_dashboard_mes(client):
    hoje = datetime.now(timezone.utc).date()
    client.post("/api/sessoes", json={"duracao_segundos": 1200, "inicio": as_utc(hoje, 0, 5)})
    d = painel(client, "mes")
    primeiro = hoje.replace(day=1)
    ultimo = (primeiro + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    assert d["inicio"] == primeiro.isoformat() and d["fim"] == ultimo.isoformat()
    assert len(d["dias"]) == ultimo.day
    assert [x["rotulo"] for x in d["dias"]] == [str(i) for i in range(1, ultimo.day + 1)]
    assert d["dias"][hoje.day - 1]["segundos"] == 1200
    meses = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
             "agosto", "setembro", "outubro", "novembro", "dezembro"]
    assert d["titulo"] == f"{meses[hoje.month - 1]} de {hoje.year}"
    assert d["media_por_dia_segundos"] == round(1200 / hoje.day)
    # mês passado: todos os dias já passaram, então a média usa o mês inteiro
    anterior = painel(client, "mes", 1)
    assert anterior["total_segundos"] == 0 and anterior["fim"] < d["inicio"]


def test_dashboard_periodo_anterior_e_comparacao(client):
    hoje = datetime.now(timezone.utc).date()
    semana_passada = hoje - timedelta(days=7)
    client.post("/api/sessoes", json={"duracao_segundos": 1200, "inicio": as_utc(semana_passada, 0, 5)})
    client.post("/api/sessoes", json={"duracao_segundos": 600, "inicio": as_utc(hoje, 0, 5)})
    client.post("/api/sessoes", json={"duracao_segundos": 999, "inicio": as_utc(hoje - timedelta(days=14), 0, 5)})

    atual = painel(client, deslocamento=0)
    assert atual["total_segundos"] == 600 and atual["periodo_anterior_segundos"] == 1200

    passada = painel(client, deslocamento=1)
    assert passada["inicio"] == (domingo_da_semana(hoje) - timedelta(days=7)).isoformat()
    assert passada["total_segundos"] == 1200 and passada["periodo_anterior_segundos"] == 999
    assert passada["melhor_dia"] == {"data": semana_passada.isoformat(), "segundos": 1200}
    # semana inteira já passou: média por 7 dias
    assert passada["media_por_dia_segundos"] == round(1200 / 7)


def test_dashboard_usa_o_fuso(client):
    # quarta-feira da semana passada, às 23h30 em Teresina (UTC-3) = quinta às 02h30 em UTC
    teresina = timezone(timedelta(hours=-3))
    quarta = domingo_da_semana(datetime.now(teresina).date()) - timedelta(days=4)
    inicio = as_utc(quarta, 23, 30, tz_min=-180)
    assert inicio.startswith((quarta + timedelta(days=1)).isoformat() + "T02:30")
    client.post("/api/sessoes", json={"duracao_segundos": 300, "inicio": inicio})

    d = painel(client, deslocamento=1, tz=-180)
    por_data = {x["data"]: x for x in d["dias"]}
    assert por_data[quarta.isoformat()]["segundos"] == 300 and por_data[quarta.isoformat()]["rotulo"] == "Qua"

    # em UTC, a mesma sessão cai na quinta
    quinta = quarta + timedelta(days=1)
    deslocamento = (domingo_da_semana(datetime.now(timezone.utc).date()) - domingo_da_semana(quinta)).days // 7
    em_utc = {x["data"]: x for x in painel(client, deslocamento=deslocamento, tz=0)["dias"]}
    assert em_utc[quinta.isoformat()]["segundos"] == 300 and em_utc[quinta.isoformat()]["rotulo"] == "Qui"


def test_dashboard_so_mostra_as_proprias_sessoes(anonimo):
    admin = cadastrar(anonimo, "pastor@b.com")
    ana = cadastrar(anonimo, "ana@b.com")
    ana.post("/api/sessoes", json={"duracao_segundos": 600})
    admin.post("/api/sessoes", json={"duracao_segundos": 60})
    assert painel(ana)["total_segundos"] == 600
    assert painel(admin)["total_segundos"] == 60  # nem o administrador vê o tempo dos outros
    assert painel(cadastrar(anonimo, "bia@b.com"), "mes")["total_segundos"] == 0


@pytest.mark.parametrize(
    "consulta",
    ["periodo=ano", "deslocamento=-1", "deslocamento=53", "deslocamento=abc", "tz=xyz"],
)
def test_dashboard_parametros_invalidos(client, consulta):
    assert client.get(f"/api/dashboard?{consulta}").status_code == 400


def test_dashboard_exige_login(anonimo):
    assert anonimo.get("/api/dashboard").status_code == 401
