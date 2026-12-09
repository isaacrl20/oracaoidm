"""API do Cronômetro de Oração.

Cada pessoa cria a sua conta com email e senha. As sessões de oração ficam
num banco separadas por conta, e a API calcula um resumo
(tempo de hoje, dos últimos 7 dias, total e sequência de dias).

Banco: SQLite (backend/oracao.db) no PC. Com a variável DATABASE_URL (ou
POSTGRES_URL), usa Postgres -- é o caso da Vercel com Neon. Veja banco.py.

Painel lateral:
- Avisos da igreja: lidos do arquivo avisos/avisos.json (na raiz do projeto),
  com imagens em avisos/imagens. Só o administrador edita esses arquivos;
  no app, todos apenas leem.
- Metas de oração: cada pessoa tem as suas. Uma meta pode ter minutos por
  dia, semana ou mês (o progresso vem das sessões salvas) ou ser só um
  alvo/pedido de oração que a pessoa marca como concluído.

Pedidos de oração: um mural que todos veem. Quem publica pode ficar anônimo;
os outros marcam "Estou orando". Só quem publicou ou um admin apaga.

Recuperação de senha: a pessoa pede um código de 6 dígitos por email
(/api/senha/esqueci) e troca a senha com ele (/api/senha/redefinir).
O email é configurado em backend/.env (veja .env.exemplo); sem SMTP_HOST,
o código só aparece no terminal (modo de desenvolvimento).

Rodar:  python app.py   ->  http://localhost:5000
"""

import json
import logging
import os
import re
import secrets
import smtplib
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from functools import wraps

from flask import Flask, g, jsonify, request, send_from_directory
from flask_cors import CORS
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from urllib.parse import quote

from werkzeug.security import check_password_hash, generate_password_hash, safe_join

from banco import POSTGRES, BancoPostgres, BancoSQLite, erros_de_integridade

MODOS = {"livre", "meta"}
MAX_DURACAO = 24 * 60 * 60  # 24 horas, em segundos
MAX_INTENCAO = 200
MIN_SENHA = 6
MAX_SENHA = 128
MAX_EMAIL = 254
VALIDADE_TOKEN = 30 * 24 * 60 * 60  # login vale 30 dias
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_TITULO = 120
EXTENSOES_IMAGEM = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
ID_AVISO_RE = re.compile(r"^\S{1,100}$")
PERIODOS = {"dia", "semana", "mes"}
MAX_MINUTOS_META = {"dia": 24 * 60, "semana": 7 * 24 * 60, "mes": 31 * 24 * 60}
MAX_PEDIDO = 500
VALIDADE_CODIGO = 15 * 60  # código de recuperação de senha vale 15 minutos
INTERVALO_CODIGO = 60  # no máximo 1 código por minuto por conta
MAX_TENTATIVAS_CODIGO = 5
MENSAGEM_ESQUECI = "Se esse email tiver conta, enviamos um código."
MAX_DESLOCAMENTO = 52  # dashboard: até 52 períodos para trás

# nomes em português, sem depender do idioma (locale) do servidor
DIAS_SEMANA = ["Dom", "Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"]  # começa no domingo
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]
MESES_CURTOS = ["jan.", "fev.", "mar.", "abr.", "mai.", "jun.", "jul.",
                "ago.", "set.", "out.", "nov.", "dez."]


def limites_do_periodo(periodo, hoje, deslocamento):
    """(primeiro dia, último dia) da semana (domingo a sábado) ou do mês, voltando N períodos."""
    if periodo == "semana":
        domingo = hoje - timedelta(days=(hoje.weekday() + 1) % 7 + 7 * deslocamento)
        return domingo, domingo + timedelta(days=6)
    indice = hoje.year * 12 + (hoje.month - 1) - deslocamento
    inicio = date(indice // 12, indice % 12 + 1, 1)
    proximo = date((indice + 1) // 12, (indice + 1) % 12 + 1, 1)
    return inicio, proximo - timedelta(days=1)


def titulo_do_periodo(periodo, inicio, fim):
    """Ex.: "6 a 12 de dez. de 2026", "29 de nov. a 5 de dez. de 2026" ou "dezembro de 2026"."""
    if periodo == "mes":
        return f"{MESES[inicio.month - 1]} de {inicio.year}"
    fim_txt = f"{fim.day} de {MESES_CURTOS[fim.month - 1]} de {fim.year}"
    if inicio.year != fim.year:
        return f"{inicio.day} de {MESES_CURTOS[inicio.month - 1]} de {inicio.year} a {fim_txt}"
    if inicio.month != fim.month:
        return f"{inicio.day} de {MESES_CURTOS[inicio.month - 1]} a {fim_txt}"
    return f"{inicio.day} a {fim_txt}"

log = logging.getLogger("tempo_de_oracao")

# backend/.env (opcional) com as configurações de email; não sobrescreve variáveis já definidas
try:
    from dotenv import load_dotenv

    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
except ImportError:  # python-dotenv não instalado: usa só as variáveis de ambiente
    pass


def enviar_email(para, assunto, texto):
    """Envia um email pelo SMTP configurado nas variáveis de ambiente.

    Sem SMTP_HOST (desenvolvimento), não envia nada: só mostra o texto no terminal.
    Devolve True se enviou (ou mostrou no terminal) e False se o envio falhou.
    """
    host = os.environ.get("SMTP_HOST")
    if not host:
        print(f"\n=== EMAIL (modo de desenvolvimento) para {para}: {assunto} ===\n{texto}\n", flush=True)
        return True
    mensagem = EmailMessage()
    mensagem["From"] = os.environ.get("EMAIL_REMETENTE") or os.environ.get("SMTP_USUARIO", "")
    mensagem["To"] = para
    mensagem["Subject"] = assunto
    mensagem.set_content(texto)
    try:
        with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", 587)), timeout=20) as smtp:
            smtp.starttls()
            if os.environ.get("SMTP_USUARIO"):
                smtp.login(os.environ["SMTP_USUARIO"], os.environ.get("SMTP_SENHA", ""))
            smtp.send_message(mensagem)
        return True
    except (OSError, smtplib.SMTPException, ValueError) as e:
        log.error("não consegui enviar email para %s: %s", para, e)
        return False


def enviar_codigo_senha(email, codigo):
    if not os.environ.get("SMTP_HOST"):
        # modo de desenvolvimento: o código aparece bem visível no terminal do backend
        print(f"\n=== CÓDIGO DE RECUPERAÇÃO para {email}: {codigo} (vale 15 min) ===\n", flush=True)
        return
    enviar_email(
        email,
        "Seu código para nova senha - Tempo de Oração",
        f"Seu código para criar uma nova senha no Tempo de Oração é {codigo}. "
        "Ele vale por 15 minutos. Se não foi você, ignore este email.",
    )


# Tabelas no Postgres (o SQLite cria as suas em create_app, com as migrações dos bancos antigos)
DATA = 'TEXT COLLATE "C"'  # data/hora ISO 8601 em UTC
SQL_TABELAS_POSTGRES = [
    f"""
    CREATE TABLE IF NOT EXISTS usuarios (
        id SERIAL PRIMARY KEY,
        email TEXT NOT NULL UNIQUE,
        senha_hash TEXT NOT NULL,
        criado_em {DATA} NOT NULL,
        admin INTEGER NOT NULL DEFAULT 0,
        versao_senha INTEGER NOT NULL DEFAULT 0
    )
    """,
    f"""
    CREATE TABLE IF NOT EXISTS sessoes (
        id SERIAL PRIMARY KEY,
        inicio {DATA} NOT NULL,
        duracao_segundos INTEGER NOT NULL,
        modo TEXT NOT NULL,
        meta_segundos INTEGER,
        intencao TEXT NOT NULL DEFAULT '',
        criado_em {DATA} NOT NULL,
        usuario_id INTEGER REFERENCES usuarios(id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_sessoes_usuario ON sessoes (usuario_id, inicio)",
    f"""
    CREATE TABLE IF NOT EXISTS metas (
        id SERIAL PRIMARY KEY,
        usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
        titulo TEXT NOT NULL,
        minutos INTEGER,
        periodo TEXT,
        concluida INTEGER NOT NULL DEFAULT 0,
        criado_em {DATA} NOT NULL
    )
    """,
    f"""
    CREATE TABLE IF NOT EXISTS codigos_senha (
        id SERIAL PRIMARY KEY,
        usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
        codigo_hash TEXT NOT NULL,
        expira_em {DATA} NOT NULL,
        tentativas INTEGER NOT NULL DEFAULT 0,
        usado INTEGER NOT NULL DEFAULT 0,
        criado_em {DATA} NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_codigos_usuario ON codigos_senha (usuario_id, criado_em)",
    f"""
    CREATE TABLE IF NOT EXISTS pedidos (
        id SERIAL PRIMARY KEY,
        usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
        texto TEXT NOT NULL,
        anonimo INTEGER NOT NULL DEFAULT 0,
        criado_em {DATA} NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS pedidos_orando (
        pedido_id INTEGER NOT NULL REFERENCES pedidos(id),
        usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
        PRIMARY KEY (pedido_id, usuario_id)
    )
    """,
]


def chave_secreta(pasta):
    """Chave que assina os tokens de login.

    Em produção, defina a variável de ambiente SECRET_KEY.
    Sem ela, cria uma chave aleatória e guarda em backend/.secret_key,
    para que os logins continuem valendo quando o servidor reiniciar.
    """
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    if os.environ.get("VERCEL"):
        # na Vercel não dá para gravar arquivo, e cada função teria uma chave diferente
        raise RuntimeError(
            "Configure a variável de ambiente SECRET_KEY na Vercel "
            "(Settings > Environment Variables) com um texto longo e aleatório, por exemplo "
            'o resultado de: python -c "import secrets; print(secrets.token_hex(32))"'
        )
    arquivo = os.path.join(pasta, ".secret_key")
    if os.path.exists(arquivo):
        with open(arquivo, encoding="utf-8") as f:
            return f.read().strip()
    chave = secrets.token_hex(32)
    with open(arquivo, "w", encoding="utf-8") as f:
        f.write(chave)
    return chave


def url_do_postgres():
    """Endereço do Postgres (o Neon da Vercel cria DATABASE_URL e POSTGRES_URL)."""
    return os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")


def create_app(db_path=None, secret_key=None, avisos_dir=None):
    app = Flask(__name__)
    CORS(app)  # libera o app (web/celular) para chamar a API
    # db_path explícito (testes) => SQLite; senão, Postgres se houver DATABASE_URL; senão, SQLite
    app.config["DATABASE_URL"] = None if db_path else url_do_postgres()
    app.config["DB_PATH"] = db_path or os.environ.get(
        "ORACAO_DB", os.path.join(os.path.dirname(__file__), "oracao.db")
    )
    if os.environ.get("VERCEL") and not app.config["DATABASE_URL"]:
        raise RuntimeError(
            "Na Vercel o SQLite não guarda dados: crie o banco Postgres (Neon) na aba Storage "
            "do projeto, para a Vercel definir DATABASE_URL."
        )
    # pasta com avisos.json e imagens/ (o administrador edita os arquivos direto)
    app.config["AVISOS_DIR"] = avisos_dir or os.environ.get(
        "AVISOS_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "avisos")
    )
    app.config["SECRET_KEY"] = secret_key or chave_secreta(os.path.dirname(os.path.abspath(__file__)))
    assinador = URLSafeTimedSerializer(app.config["SECRET_KEY"], salt="login")

    # ---------- banco de dados ----------

    def get_db():
        if "db" not in g:
            if app.config["DATABASE_URL"]:
                g.db = BancoPostgres(app.config["DATABASE_URL"])
            else:
                g.db = BancoSQLite(app.config["DB_PATH"])
        return g.db

    @app.teardown_appcontext
    def fechar_db(_erro):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def criar_tabelas_sqlite(db):
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,       -- sempre em minúsculas
                senha_hash TEXT NOT NULL,         -- nunca guardamos a senha pura
                criado_em TEXT NOT NULL
            )
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS sessoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                inicio TEXT NOT NULL,             -- ISO 8601 em UTC
                duracao_segundos INTEGER NOT NULL,
                modo TEXT NOT NULL,               -- 'livre' ou 'meta'
                meta_segundos INTEGER,            -- só no modo meta
                intencao TEXT NOT NULL DEFAULT '',
                criado_em TEXT NOT NULL,
                usuario_id INTEGER REFERENCES usuarios(id)
            )
            """
        )
        # bancos criados antes do login não têm a coluna usuario_id: adiciona
        colunas = {c["name"] for c in db.execute("PRAGMA table_info(sessoes)")}
        if "usuario_id" not in colunas:
            db.execute("ALTER TABLE sessoes ADD COLUMN usuario_id INTEGER REFERENCES usuarios(id)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_sessoes_usuario ON sessoes (usuario_id, inicio)")

        # administradores (podem apagar qualquer pedido de oração). Bancos antigos ganham a coluna,
        # e a primeira conta criada vira administradora.
        colunas = {c["name"] for c in db.execute("PRAGMA table_info(usuarios)")}
        if "admin" not in colunas:
            db.execute("ALTER TABLE usuarios ADD COLUMN admin INTEGER NOT NULL DEFAULT 0")
        # versao_senha: muda a cada troca de senha e invalida os logins antigos
        if "versao_senha" not in colunas:
            db.execute("ALTER TABLE usuarios ADD COLUMN versao_senha INTEGER NOT NULL DEFAULT 0")

        # tabela da versão em que os avisos eram criados pelo app: fica no banco, mas não é mais usada
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS avisos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL,
                texto TEXT NOT NULL DEFAULT '',
                fixado INTEGER NOT NULL DEFAULT 0,  -- fixados aparecem primeiro
                autor_id INTEGER REFERENCES usuarios(id),
                criado_em TEXT NOT NULL,
                atualizado_em TEXT NOT NULL
            )
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS metas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
                titulo TEXT NOT NULL,
                minutos INTEGER,                  -- vazio = alvo de oração sem tempo
                periodo TEXT,                     -- 'dia', 'semana' ou 'mes' (só com minutos)
                concluida INTEGER NOT NULL DEFAULT 0,
                criado_em TEXT NOT NULL
            )
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS codigos_senha (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
                codigo_hash TEXT NOT NULL,        -- nunca guardamos o código puro
                expira_em TEXT NOT NULL,          -- ISO 8601 em UTC
                tentativas INTEGER NOT NULL DEFAULT 0,
                usado INTEGER NOT NULL DEFAULT 0,
                criado_em TEXT NOT NULL
            )
            """
        )
        db.execute("CREATE INDEX IF NOT EXISTS idx_codigos_usuario ON codigos_senha (usuario_id, criado_em)")
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS pedidos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
                texto TEXT NOT NULL,
                anonimo INTEGER NOT NULL DEFAULT 0,  -- 1 = não mostra quem pediu
                criado_em TEXT NOT NULL
            )
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS pedidos_orando (
                pedido_id INTEGER NOT NULL REFERENCES pedidos(id),
                usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
                PRIMARY KEY (pedido_id, usuario_id)
            )
            """
        )

    def criar_tabelas_postgres(db):
        # Postgres é sempre novo: já cria todas as colunas finais (sem as migrações com PRAGMA).
        # As datas são texto ISO 8601 (como no SQLite); COLLATE "C" garante que comparar e
        # ordenar esses textos siga a ordem das datas, seja qual for o idioma do banco.
        for sql in SQL_TABELAS_POSTGRES:
            db.execute(sql)

    with app.app_context():
        db = get_db()
        if db.tipo == POSTGRES:
            criar_tabelas_postgres(db)
        else:
            criar_tabelas_sqlite(db)
        # a primeira conta criada é administradora (vale também para bancos antigos)
        if db.execute("SELECT COUNT(*) FROM usuarios WHERE admin = 1").fetchone()[0] == 0:
            db.execute("UPDATE usuarios SET admin = 1 WHERE id = (SELECT MIN(id) FROM usuarios)")
        db.commit()

    def linha_para_dict(linha):
        return {
            "id": linha["id"],
            "inicio": linha["inicio"],
            "duracao_segundos": linha["duracao_segundos"],
            "modo": linha["modo"],
            "meta_segundos": linha["meta_segundos"],
            "intencao": linha["intencao"],
        }

    ERROS_DE_INTEGRIDADE = erros_de_integridade()

    def erro(mensagem, status=400):
        return jsonify({"erro": mensagem}), status

    # ---------- login ----------

    def gerar_token(usuario_id, versao_senha=0):
        # "v" = versão da senha: depois de trocar a senha, os tokens antigos deixam de valer
        return assinador.dumps({"uid": usuario_id, "v": versao_senha})

    def usuario_para_dict(usuario):
        return {"id": usuario["id"], "email": usuario["email"], "admin": bool(usuario["admin"])}

    def usuario_versao(usuario):
        return usuario["versao_senha"] if "versao_senha" in usuario.keys() else 0

    def resposta_login(usuario, status=200):
        return (
            jsonify(
                {
                    "token": gerar_token(usuario["id"], usuario_versao(usuario)),
                    "usuario": usuario_para_dict(usuario),
                }
            ),
            status,
        )

    def login_obrigatorio(rota):
        """Exige o cabeçalho  Authorization: Bearer <token>  e põe o usuário em g.usuario."""

        @wraps(rota)
        def protegida(*args, **kwargs):
            cabecalho = request.headers.get("Authorization", "")
            if not cabecalho.startswith("Bearer "):
                return erro("faça login para continuar", 401)
            try:
                dados = assinador.loads(cabecalho[7:].strip(), max_age=VALIDADE_TOKEN)
            except SignatureExpired:
                return erro("seu login expirou, entre de novo", 401)
            except BadSignature:
                return erro("login inválido, entre de novo", 401)
            usuario = get_db().execute(
                "SELECT id, email, admin, versao_senha FROM usuarios WHERE id = ?", (dados.get("uid"),)
            ).fetchone()
            if usuario is None:
                return erro("conta não encontrada, entre de novo", 401)
            if dados.get("v", 0) != usuario["versao_senha"]:  # tokens sem "v" valem como versão 0
                return erro("sua senha foi trocada, entre de novo", 401)
            g.usuario = usuario
            return rota(*args, **kwargs)

        return protegida

    def admin_obrigatorio(rota):
        """Como login_obrigatorio, mas só deixa passar administradores."""

        @login_obrigatorio
        @wraps(rota)
        def protegida(*args, **kwargs):
            if not g.usuario["admin"]:
                return erro("só administradores podem fazer isso", 403)
            return rota(*args, **kwargs)

        return protegida

    def ler_json():
        dados = request.get_json(silent=True)
        return dados if isinstance(dados, dict) else None

    def texto_limpo(valor, maximo, nome, obrigatorio=False):
        """Devolve (texto, problema)."""
        if valor is None:
            valor = ""
        if not isinstance(valor, str):
            return None, f"{nome} deve ser um texto"
        valor = valor.strip()
        if obrigatorio and not valor:
            return None, f"{nome} é obrigatório"
        if len(valor) > maximo:
            return None, f"{nome} deve ter até {maximo} caracteres"
        return valor, None

    def ler_fuso():
        # tz = diferença do fuso do usuário para UTC, em minutos (ex.: Teresina = -180)
        try:
            tz_min = int(request.args.get("tz", 0))
        except ValueError:
            return None
        return timezone(timedelta(minutes=max(-720, min(tz_min, 840))))

    def segundos_por_dia(usuario_id, fuso):
        linhas = get_db().execute(
            "SELECT inicio, duracao_segundos FROM sessoes WHERE usuario_id = ?", (usuario_id,)
        ).fetchall()
        por_dia = {}
        for l in linhas:
            dia = datetime.fromisoformat(l["inicio"]).astimezone(fuso).date()
            por_dia[dia] = por_dia.get(dia, 0) + l["duracao_segundos"]
        return por_dia, len(linhas)

    def ler_credenciais():
        dados = request.get_json(silent=True)
        if not isinstance(dados, dict):
            return None, None, "envie um JSON"
        email = dados.get("email")
        senha = dados.get("senha")
        if not isinstance(email, str) or not isinstance(senha, str):
            return None, None, "informe email e senha"
        email = email.strip().lower()
        if len(email) > MAX_EMAIL or not EMAIL_RE.match(email):
            return None, None, "email inválido"
        return email, senha, None

    # ---------- rotas ----------

    @app.get("/api/health")
    def health():
        return jsonify({"ok": True})

    @app.post("/api/cadastro")
    def cadastro():
        email, senha, problema = ler_credenciais()
        if problema:
            return erro(problema)
        if not MIN_SENHA <= len(senha) <= MAX_SENHA:
            return erro(f"a senha precisa ter pelo menos {MIN_SENHA} caracteres")

        db = get_db()
        agora = datetime.now(timezone.utc).isoformat()
        primeira_conta = db.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 0
        try:
            novo_id = db.inserir(
                "INSERT INTO usuarios (email, senha_hash, criado_em, admin) VALUES (?, ?, ?, ?)",
                (email, generate_password_hash(senha), agora, 1 if primeira_conta else 0),
            )
        except ERROS_DE_INTEGRIDADE:
            db.rollback()  # no Postgres, a transação com erro precisa ser desfeita
            return erro("já existe uma conta com esse email", 409)
        if primeira_conta:
            # sessões salvas antes de existir login ficam com a primeira conta criada
            db.execute("UPDATE sessoes SET usuario_id = ? WHERE usuario_id IS NULL", (novo_id,))
        db.commit()
        return resposta_login({"id": novo_id, "email": email, "admin": primeira_conta}, 201)

    @app.post("/api/login")
    def login():
        email, senha, problema = ler_credenciais()
        if problema:
            return erro(problema)
        usuario = get_db().execute(
            "SELECT id, email, admin, versao_senha, senha_hash FROM usuarios WHERE email = ?", (email,)
        ).fetchone()
        if usuario is None or not check_password_hash(usuario["senha_hash"], senha):
            return erro("email ou senha incorretos", 401)
        return resposta_login(usuario)

    @app.get("/api/eu")
    @login_obrigatorio
    def eu():
        return jsonify(usuario_para_dict(g.usuario))

    # ---------- recuperação de senha ----------

    def ler_email(dados):
        email = dados.get("email") if isinstance(dados, dict) else None
        if not isinstance(email, str):
            return None
        email = email.strip().lower()
        return email if len(email) <= MAX_EMAIL and EMAIL_RE.match(email) else None

    @app.post("/api/senha/esqueci")
    def esqueci_senha():
        email = ler_email(ler_json())
        if email is None:
            return erro("email inválido")
        resposta = jsonify({"ok": True, "mensagem": MENSAGEM_ESQUECI})
        # a resposta é sempre a mesma, exista a conta ou não
        db = get_db()
        usuario = db.execute("SELECT id, email FROM usuarios WHERE email = ?", (email,)).fetchone()
        if usuario is None:
            return resposta
        agora = datetime.now(timezone.utc)
        recente = db.execute(
            "SELECT 1 FROM codigos_senha WHERE usuario_id = ? AND criado_em > ?",
            (usuario["id"], (agora - timedelta(seconds=INTERVALO_CODIGO)).isoformat()),
        ).fetchone()
        if recente:  # pediu há menos de 1 minuto: não gera outro
            return resposta
        codigo = f"{secrets.randbelow(10**6):06d}"
        db.execute("UPDATE codigos_senha SET usado = 1 WHERE usuario_id = ? AND usado = 0", (usuario["id"],))
        db.execute(
            """INSERT INTO codigos_senha (usuario_id, codigo_hash, expira_em, criado_em)
               VALUES (?, ?, ?, ?)""",
            (
                usuario["id"],
                generate_password_hash(codigo),
                (agora + timedelta(seconds=VALIDADE_CODIGO)).isoformat(),
                agora.isoformat(),
            ),
        )
        db.commit()
        try:
            enviar_codigo_senha(usuario["email"], codigo)
        except Exception:  # o envio nunca derruba a rota
            log.exception("falha ao enviar o código de recuperação")
        return resposta

    @app.post("/api/senha/redefinir")
    def redefinir_senha():
        dados = ler_json()
        if dados is None:
            return erro("envie um JSON")
        nova = dados.get("nova_senha")
        if not isinstance(nova, str) or not MIN_SENHA <= len(nova) <= MAX_SENHA:
            return erro(f"a senha precisa ter pelo menos {MIN_SENHA} caracteres")
        invalido = erro("código inválido ou expirado")
        email = ler_email(dados)
        codigo = dados.get("codigo")
        codigo = codigo.strip() if isinstance(codigo, str) else ""
        if email is None or not re.fullmatch(r"\d{6}", codigo):
            return invalido

        db = get_db()
        usuario = db.execute(
            "SELECT id, email, admin, versao_senha FROM usuarios WHERE email = ?", (email,)
        ).fetchone()
        if usuario is None:
            return invalido
        agora = datetime.now(timezone.utc).isoformat()
        registro = db.execute(
            """SELECT id, codigo_hash FROM codigos_senha
               WHERE usuario_id = ? AND usado = 0 AND expira_em > ? AND tentativas < ?
               ORDER BY criado_em DESC, id DESC LIMIT 1""",
            (usuario["id"], agora, MAX_TENTATIVAS_CODIGO),
        ).fetchone()
        if registro is None:
            return invalido
        if not check_password_hash(registro["codigo_hash"], codigo):
            db.execute("UPDATE codigos_senha SET tentativas = tentativas + 1 WHERE id = ?", (registro["id"],))
            db.commit()
            return invalido

        db.execute("UPDATE codigos_senha SET usado = 1 WHERE usuario_id = ?", (usuario["id"],))
        db.execute(
            "UPDATE usuarios SET senha_hash = ?, versao_senha = versao_senha + 1 WHERE id = ?",
            (generate_password_hash(nova), usuario["id"]),
        )
        db.commit()
        atualizado = db.execute(
            "SELECT id, email, admin, versao_senha FROM usuarios WHERE id = ?", (usuario["id"],)
        ).fetchone()
        return resposta_login(atualizado)

    @app.get("/api/sessoes")
    @login_obrigatorio
    def listar_sessoes():
        try:
            limite = int(request.args.get("limite", 50))
        except ValueError:
            return erro("limite deve ser um número")
        limite = max(1, min(limite, 500))
        linhas = get_db().execute(
            "SELECT * FROM sessoes WHERE usuario_id = ? ORDER BY inicio DESC, id DESC LIMIT ?",
            (g.usuario["id"], limite),
        ).fetchall()
        return jsonify([linha_para_dict(l) for l in linhas])

    @app.post("/api/sessoes")
    @login_obrigatorio
    def criar_sessao():
        dados = request.get_json(silent=True)
        if not isinstance(dados, dict):
            return erro("envie um JSON")

        duracao = dados.get("duracao_segundos")
        if not isinstance(duracao, int) or isinstance(duracao, bool):
            return erro("duracao_segundos deve ser um número inteiro")
        if duracao <= 0 or duracao > MAX_DURACAO:
            return erro("duracao_segundos deve estar entre 1 e 86400")

        modo = dados.get("modo", "livre")
        if modo not in MODOS:
            return erro("modo deve ser 'livre' ou 'meta'")

        meta = dados.get("meta_segundos")
        if modo == "meta":
            if not isinstance(meta, int) or isinstance(meta, bool) or not 0 < meta <= MAX_DURACAO:
                return erro("meta_segundos é obrigatório no modo meta")
        else:
            meta = None

        intencao = dados.get("intencao") or ""
        if not isinstance(intencao, str) or len(intencao.strip()) > MAX_INTENCAO:
            return erro(f"intencao deve ter até {MAX_INTENCAO} caracteres")
        intencao = intencao.strip()

        agora = datetime.now(timezone.utc)
        inicio_txt = dados.get("inicio")
        if inicio_txt:
            try:
                inicio = datetime.fromisoformat(str(inicio_txt).replace("Z", "+00:00"))
            except ValueError:
                return erro("inicio deve estar no formato ISO 8601")
            if inicio.tzinfo is None:
                inicio = inicio.replace(tzinfo=timezone.utc)
            inicio = inicio.astimezone(timezone.utc)
        else:
            inicio = agora - timedelta(seconds=duracao)

        db = get_db()
        novo_id = db.inserir(
            """INSERT INTO sessoes
               (inicio, duracao_segundos, modo, meta_segundos, intencao, criado_em, usuario_id)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (inicio.isoformat(), duracao, modo, meta, intencao, agora.isoformat(), g.usuario["id"]),
        )
        db.commit()
        linha = db.execute("SELECT * FROM sessoes WHERE id = ?", (novo_id,)).fetchone()
        return jsonify(linha_para_dict(linha)), 201

    @app.delete("/api/sessoes/<int:sessao_id>")
    @login_obrigatorio
    def excluir_sessao(sessao_id):
        db = get_db()
        # só apaga se a sessão for da pessoa logada
        cur = db.execute(
            "DELETE FROM sessoes WHERE id = ? AND usuario_id = ?", (sessao_id, g.usuario["id"])
        )
        db.commit()
        if cur.rowcount == 0:
            return erro("sessão não encontrada", 404)
        return jsonify({"ok": True})

    @app.get("/api/resumo")
    @login_obrigatorio
    def resumo():
        fuso = ler_fuso()
        if fuso is None:
            return erro("tz deve ser um número de minutos")
        por_dia, total_sessoes = segundos_por_dia(g.usuario["id"], fuso)

        hoje = datetime.now(fuso).date()
        semana = sum(seg for dia, seg in por_dia.items() if 0 <= (hoje - dia).days < 7)

        # sequência: dias seguidos com oração, contando até hoje (ou até ontem,
        # para não "quebrar" a sequência antes de a pessoa orar hoje)
        sequencia = 0
        dia = hoje if hoje in por_dia else hoje - timedelta(days=1)
        while dia in por_dia:
            sequencia += 1
            dia -= timedelta(days=1)

        return jsonify(
            {
                "hoje_segundos": por_dia.get(hoje, 0),
                "semana_segundos": semana,
                "total_segundos": sum(por_dia.values()),
                "total_sessoes": total_sessoes,
                "sequencia_dias": sequencia,
            }
        )

    # ---------- dashboard semanal e mensal (só da pessoa logada) ----------

    @app.get("/api/dashboard")
    @login_obrigatorio
    def dashboard():
        periodo = request.args.get("periodo", "semana")
        if periodo not in ("semana", "mes"):
            return erro("periodo deve ser 'semana' ou 'mes'")
        try:
            deslocamento = int(request.args.get("deslocamento", 0))
        except ValueError:
            deslocamento = -1
        if not 0 <= deslocamento <= MAX_DESLOCAMENTO:
            return erro(f"deslocamento deve ser um número de 0 a {MAX_DESLOCAMENTO}")
        fuso = ler_fuso()
        if fuso is None:
            return erro("tz deve ser um número de minutos")

        hoje = datetime.now(fuso).date()
        inicio, fim = limites_do_periodo(periodo, hoje, deslocamento)
        inicio_anterior, fim_anterior = limites_do_periodo(periodo, hoje, deslocamento + 1)

        # busca só as sessões da pessoa perto dos dois períodos (1 dia de folga por causa do fuso);
        # o dia de cada sessão é calculado aqui, no fuso da pessoa
        desde = datetime.combine(inicio_anterior - timedelta(days=1), datetime.min.time(), timezone.utc)
        ate = datetime.combine(fim + timedelta(days=2), datetime.min.time(), timezone.utc)
        linhas = get_db().execute(
            "SELECT inicio, duracao_segundos FROM sessoes WHERE usuario_id = ? AND inicio >= ? AND inicio < ?",
            (g.usuario["id"], desde.isoformat(), ate.isoformat()),
        ).fetchall()
        segundos, sessoes = {}, {}
        for l in linhas:
            dia = datetime.fromisoformat(l["inicio"]).astimezone(fuso).date()
            segundos[dia] = segundos.get(dia, 0) + l["duracao_segundos"]
            sessoes[dia] = sessoes.get(dia, 0) + 1

        dias = []
        dia = inicio
        while dia <= fim:
            dias.append(
                {
                    "data": dia.isoformat(),
                    "rotulo": DIAS_SEMANA[(dia.weekday() + 1) % 7] if periodo == "semana" else str(dia.day),
                    "segundos": segundos.get(dia, 0),
                    "sessoes": sessoes.get(dia, 0),
                }
            )
            dia += timedelta(days=1)

        total = sum(d["segundos"] for d in dias)
        # média só pelos dias que já passaram (no período atual, até hoje)
        dias_passados = sum(1 for d in dias if d["data"] <= hoje.isoformat())
        melhor = max(dias, key=lambda d: d["segundos"])  # empate: o primeiro dia
        anterior = sum(seg for dia, seg in segundos.items() if inicio_anterior <= dia <= fim_anterior)

        return jsonify(
            {
                "periodo": periodo,
                "deslocamento": deslocamento,
                "inicio": inicio.isoformat(),
                "fim": fim.isoformat(),
                "hoje": hoje.isoformat(),
                "titulo": titulo_do_periodo(periodo, inicio, fim),
                "dias": dias,
                "total_segundos": total,
                "total_sessoes": sum(d["sessoes"] for d in dias),
                "dias_com_oracao": sum(1 for d in dias if d["segundos"] > 0),
                "media_por_dia_segundos": round(total / dias_passados) if dias_passados else 0,
                "melhor_dia": (
                    {"data": melhor["data"], "segundos": melhor["segundos"]} if melhor["segundos"] > 0 else None
                ),
                "periodo_anterior_segundos": anterior,
            }
        )

    # ---------- avisos da igreja (arquivos na pasta avisos/) ----------
    # O administrador edita avisos/avisos.json e põe as imagens em avisos/imagens.
    # O arquivo é lido a cada requisição: um aviso novo aparece sem reiniciar o servidor.

    def pasta_imagens():
        return os.path.join(app.config["AVISOS_DIR"], "imagens")

    def imagem_permitida(nome):
        return os.path.splitext(nome)[1].lower() in EXTENSOES_IMAGEM

    def ler_data(valor):
        """'AAAA-MM-DD' -> o mesmo texto, se for uma data válida; senão None."""
        if not isinstance(valor, str):
            return None
        try:
            return date.fromisoformat(valor.strip()).isoformat()
        except ValueError:
            return None

    def ler_arquivo_avisos():
        arquivo = os.path.join(app.config["AVISOS_DIR"], "avisos.json")
        try:
            with open(arquivo, encoding="utf-8-sig") as f:
                dados = json.load(f)
        except FileNotFoundError:
            app.logger.warning("arquivo de avisos não encontrado: %s", arquivo)
            return []
        except (OSError, ValueError) as e:
            app.logger.error("não consegui ler %s: %s", arquivo, e)
            return []
        if not isinstance(dados, list):
            app.logger.error("%s deve conter uma lista de avisos", arquivo)
            return []

        avisos, vistos = [], set()
        for i, item in enumerate(dados):
            if not isinstance(item, dict):
                app.logger.warning("aviso #%d ignorado: não é um objeto", i + 1)
                continue
            aviso_id, titulo = item.get("id"), item.get("titulo")
            if (
                not isinstance(aviso_id, str)
                or not ID_AVISO_RE.match(aviso_id)
                or not isinstance(titulo, str)
                or not titulo.strip()
            ):
                app.logger.warning("aviso #%d ignorado: precisa de id (sem espaços) e titulo", i + 1)
                continue
            if aviso_id in vistos:
                app.logger.warning("aviso #%d ignorado: id repetido '%s'", i + 1, aviso_id)
                continue
            vistos.add(aviso_id)

            imagem_url = None
            imagem = item.get("imagem")
            if isinstance(imagem, str) and imagem.strip() and imagem_permitida(imagem.strip()):
                caminho = safe_join(pasta_imagens(), imagem.strip())
                if caminho and os.path.isfile(caminho):
                    imagem_url = "/api/avisos/imagens/" + quote(imagem.strip())
                else:
                    app.logger.warning("imagem do aviso '%s' não encontrada: %s", aviso_id, imagem)

            texto = item.get("texto")
            avisos.append(
                {
                    "id": aviso_id,
                    "titulo": titulo.strip(),
                    "texto": texto.strip() if isinstance(texto, str) else "",
                    "data": ler_data(item.get("data")),
                    "fixado": item.get("fixado") is True,
                    "imagem_url": imagem_url,
                }
            )

        # fixados primeiro; depois a data mais nova (avisos sem data por último)
        avisos.sort(key=lambda a: a["data"] or "", reverse=True)
        avisos.sort(key=lambda a: not a["fixado"])
        return avisos

    @app.get("/api/avisos")
    @login_obrigatorio
    def listar_avisos():
        return jsonify(ler_arquivo_avisos())

    @app.get("/api/avisos/imagens/<path:nome>")
    def imagem_aviso(nome):
        # sem login: o componente Image do React Native não manda o token.
        # send_from_directory recusa caminhos que saem da pasta (ex.: "../app.py").
        if not imagem_permitida(nome):
            return erro("imagem não encontrada", 404)
        return send_from_directory(pasta_imagens(), nome, max_age=300)

    # ---------- metas de oração ----------

    def inicio_do_periodo(periodo, hoje):
        if periodo == "dia":
            return hoje
        if periodo == "semana":  # semana começando no domingo
            return hoje - timedelta(days=(hoje.weekday() + 1) % 7)
        return hoje.replace(day=1)  # mês

    def meta_para_dict(linha, por_dia, hoje):
        meta = {
            "id": linha["id"],
            "titulo": linha["titulo"],
            "minutos": linha["minutos"],
            "periodo": linha["periodo"],
            "concluida": bool(linha["concluida"]),
            "feito_segundos": None,
            "progresso": None,
        }
        if linha["minutos"]:
            desde = inicio_do_periodo(linha["periodo"], hoje)
            feito = sum(seg for dia, seg in por_dia.items() if desde <= dia <= hoje)
            meta["feito_segundos"] = feito
            meta["progresso"] = round(min(1.0, feito / (linha["minutos"] * 60)), 4)
            meta["concluida"] = feito >= linha["minutos"] * 60
        return meta

    def ler_meta(dados, parcial=False):
        """Valida o corpo de uma meta. Devolve (campos, problema)."""
        campos = {}
        if not parcial or "titulo" in dados:
            titulo, problema = texto_limpo(dados.get("titulo"), MAX_TITULO, "titulo", obrigatorio=True)
            if problema:
                return None, problema
            campos["titulo"] = titulo
        if not parcial or "minutos" in dados or "periodo" in dados:
            minutos = dados.get("minutos")
            periodo = dados.get("periodo")
            if minutos is None:
                campos["minutos"], campos["periodo"] = None, None
            else:
                if not isinstance(minutos, int) or isinstance(minutos, bool):
                    return None, "minutos deve ser um número inteiro"
                if periodo not in PERIODOS:
                    return None, "periodo deve ser 'dia', 'semana' ou 'mes'"
                if not 1 <= minutos <= MAX_MINUTOS_META[periodo]:
                    return None, "minutos fora do limite para esse período"
                campos["minutos"], campos["periodo"] = minutos, periodo
        if "concluida" in dados:
            if not isinstance(dados["concluida"], bool):
                return None, "concluida deve ser true ou false"
            campos["concluida"] = int(dados["concluida"])
        return campos, None

    def resposta_metas(linhas, status=200, uma=False):
        fuso = ler_fuso() or timezone.utc
        por_dia, _ = segundos_por_dia(g.usuario["id"], fuso)
        hoje = datetime.now(fuso).date()
        lista = [meta_para_dict(l, por_dia, hoje) for l in linhas]
        return jsonify(lista[0] if uma else lista), status

    @app.get("/api/metas")
    @login_obrigatorio
    def listar_metas():
        linhas = get_db().execute(
            "SELECT * FROM metas WHERE usuario_id = ? ORDER BY id", (g.usuario["id"],)
        ).fetchall()
        return resposta_metas(linhas)

    @app.post("/api/metas")
    @login_obrigatorio
    def criar_meta():
        dados = ler_json()
        if dados is None:
            return erro("envie um JSON")
        campos, problema = ler_meta(dados)
        if problema:
            return erro(problema)
        db = get_db()
        if db.execute("SELECT COUNT(*) FROM metas WHERE usuario_id = ?", (g.usuario["id"],)).fetchone()[0] >= 50:
            return erro("limite de 50 metas")
        novo_id = db.inserir(
            """INSERT INTO metas (usuario_id, titulo, minutos, periodo, concluida, criado_em)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                g.usuario["id"],
                campos["titulo"],
                campos["minutos"],
                campos["periodo"],
                campos.get("concluida", 0),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        db.commit()
        linha = db.execute("SELECT * FROM metas WHERE id = ?", (novo_id,)).fetchone()
        return resposta_metas([linha], 201, uma=True)

    @app.put("/api/metas/<int:meta_id>")
    @login_obrigatorio
    def editar_meta(meta_id):
        dados = ler_json()
        if dados is None:
            return erro("envie um JSON")
        campos, problema = ler_meta(dados, parcial=True)
        if problema:
            return erro(problema)
        db = get_db()
        onde = "WHERE id = ? AND usuario_id = ?"
        if db.execute(f"SELECT 1 FROM metas {onde}", (meta_id, g.usuario["id"])).fetchone() is None:
            return erro("meta não encontrada", 404)
        if campos:
            sql = ", ".join(f"{coluna} = ?" for coluna in campos)
            db.execute(f"UPDATE metas SET {sql} {onde}", (*campos.values(), meta_id, g.usuario["id"]))
            db.commit()
        linha = db.execute("SELECT * FROM metas WHERE id = ?", (meta_id,)).fetchone()
        return resposta_metas([linha], uma=True)

    @app.delete("/api/metas/<int:meta_id>")
    @login_obrigatorio
    def excluir_meta(meta_id):
        db = get_db()
        cur = db.execute("DELETE FROM metas WHERE id = ? AND usuario_id = ?", (meta_id, g.usuario["id"]))
        db.commit()
        if cur.rowcount == 0:
            return erro("meta não encontrada", 404)
        return jsonify({"ok": True})

    # ---------- pedidos de oração (mural de todos) ----------

    SQL_PEDIDOS = """
        SELECT p.id, p.usuario_id, p.texto, p.anonimo, p.criado_em, u.email,
               (SELECT COUNT(*) FROM pedidos_orando o WHERE o.pedido_id = p.id) AS orando,
               EXISTS (SELECT 1 FROM pedidos_orando o
                       WHERE o.pedido_id = p.id AND o.usuario_id = :eu) AS eu_orando
        FROM pedidos p LEFT JOIN usuarios u ON u.id = p.usuario_id
    """

    def pedido_para_dict(linha):
        meu = linha["usuario_id"] == g.usuario["id"]
        if linha["anonimo"]:
            autor = "Anônimo"
        else:
            # só o nome antes do @: o email inteiro nunca sai da API
            autor = (linha["email"] or "alguém").split("@")[0]
        return {
            "id": linha["id"],
            "texto": linha["texto"],
            "anonimo": bool(linha["anonimo"]),
            "autor": autor,
            "meu": meu,
            "pode_apagar": meu or bool(g.usuario["admin"]),
            "orando": linha["orando"],
            "eu_orando": bool(linha["eu_orando"]),
            "criado_em": linha["criado_em"],
        }

    def buscar_pedido(pedido_id):
        return get_db().execute(
            SQL_PEDIDOS + " WHERE p.id = :id", {"eu": g.usuario["id"], "id": pedido_id}
        ).fetchone()

    @app.get("/api/pedidos")
    @login_obrigatorio
    def listar_pedidos():
        linhas = get_db().execute(
            SQL_PEDIDOS + " ORDER BY p.criado_em DESC, p.id DESC LIMIT 200", {"eu": g.usuario["id"]}
        ).fetchall()
        return jsonify([pedido_para_dict(l) for l in linhas])

    @app.post("/api/pedidos")
    @login_obrigatorio
    def criar_pedido():
        dados = ler_json()
        if dados is None:
            return erro("envie um JSON")
        texto, problema = texto_limpo(dados.get("texto"), MAX_PEDIDO, "texto", obrigatorio=True)
        if problema:
            return erro(problema)
        anonimo = dados.get("anonimo", False)
        if not isinstance(anonimo, bool):
            return erro("anonimo deve ser true ou false")
        db = get_db()
        novo_id = db.inserir(
            "INSERT INTO pedidos (usuario_id, texto, anonimo, criado_em) VALUES (?, ?, ?, ?)",
            (g.usuario["id"], texto, int(anonimo), datetime.now(timezone.utc).isoformat()),
        )
        db.commit()
        return jsonify(pedido_para_dict(buscar_pedido(novo_id))), 201

    @app.post("/api/pedidos/<int:pedido_id>/orar")
    @login_obrigatorio
    def orar_pelo_pedido(pedido_id):
        """Liga/desliga o "Estou orando" da pessoa logada."""
        db = get_db()
        if db.execute("SELECT 1 FROM pedidos WHERE id = ?", (pedido_id,)).fetchone() is None:
            return erro("pedido não encontrado", 404)
        chave = (pedido_id, g.usuario["id"])
        cur = db.execute("DELETE FROM pedidos_orando WHERE pedido_id = ? AND usuario_id = ?", chave)
        if cur.rowcount == 0:
            db.execute("INSERT INTO pedidos_orando (pedido_id, usuario_id) VALUES (?, ?)", chave)
        db.commit()
        return jsonify(pedido_para_dict(buscar_pedido(pedido_id)))

    @app.delete("/api/pedidos/<int:pedido_id>")
    @login_obrigatorio
    def excluir_pedido(pedido_id):
        db = get_db()
        pedido = db.execute("SELECT usuario_id FROM pedidos WHERE id = ?", (pedido_id,)).fetchone()
        if pedido is None:
            return erro("pedido não encontrado", 404)
        if pedido["usuario_id"] != g.usuario["id"] and not g.usuario["admin"]:
            return erro("só quem publicou ou um administrador pode apagar", 403)
        db.execute("DELETE FROM pedidos_orando WHERE pedido_id = ?", (pedido_id,))
        db.execute("DELETE FROM pedidos WHERE id = ?", (pedido_id,))
        db.commit()
        return jsonify({"ok": True})

    return app


app = create_app()

if __name__ == "__main__":
    # host 0.0.0.0 deixa o celular na mesma rede Wi-Fi acessar a API
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
