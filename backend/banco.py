"""Camada pequena para o mesmo código SQL rodar no SQLite (no PC) e no Postgres (na Vercel/Neon).

O resto do app escreve o SQL do jeito do SQLite: parâmetros com "?" ou ":nome".
- No SQLite, tudo passa direto para o sqlite3.
- No Postgres (psycopg 3), traduzir_sql() troca "?" por "%s" e ":nome" por "%(nome)s",
  sem mexer no que está dentro de 'textos', "nomes" ou comentários -- e escapa "%" como "%%".

Os dois objetos de banco têm: execute(), inserir() (devolve o id novo), commit(),
rollback() e close(). As linhas são acessíveis por nome (linha["email"]) e por índice (linha[0]).
"""

import re
import sqlite3

POSTGRES = "postgres"
SQLITE = "sqlite"

_NOME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def traduzir_sql(sql):
    """SQL no estilo do SQLite ("?" e ":nome") -> estilo do psycopg ("%s" e "%(nome)s")."""
    saida = []
    i, n = 0, len(sql)
    while i < n:
        c = sql[i]
        if c in ("'", '"'):
            # 'texto' ou "nome": copia até a aspa que fecha ('' e "" dentro contam como aspa escapada)
            fim = i + 1
            while fim < n:
                if sql[fim] == c:
                    if fim + 1 < n and sql[fim + 1] == c:
                        fim += 2
                        continue
                    break
                fim += 1
            saida.append(sql[i : fim + 1].replace("%", "%%"))
            i = fim + 1
        elif sql.startswith("--", i):
            fim = sql.find("\n", i)
            fim = n if fim == -1 else fim
            saida.append(sql[i:fim].replace("%", "%%"))
            i = fim
        elif c == "?":
            saida.append("%s")
            i += 1
        elif c == ":" and sql.startswith("::", i):
            saida.append("::")  # conversão de tipo do Postgres (ex.: valor::text)
            i += 2
        elif c == ":" and (m := _NOME.match(sql, i + 1)):
            saida.append(f"%({m.group()})s")
            i = m.end()
        elif c == "%":
            saida.append("%%")
            i += 1
        else:
            saida.append(c)
            i += 1
    return "".join(saida)


class Linha(dict):
    """Linha do Postgres: linha["coluna"] como dict e também linha[0] como tupla."""

    def __init__(self, nomes, valores):
        super().__init__(zip(nomes, valores))
        self._valores = tuple(valores)

    def __getitem__(self, chave):
        if isinstance(chave, int):
            return self._valores[chave]
        return super().__getitem__(chave)


def fabrica_de_linhas(cursor):
    """row_factory do psycopg que cria objetos Linha."""
    nomes = [coluna.name for coluna in cursor.description or []]
    return lambda valores: Linha(nomes, valores)


class BancoSQLite:
    tipo = SQLITE

    def __init__(self, caminho):
        self.conexao = sqlite3.connect(caminho)
        self.conexao.row_factory = sqlite3.Row  # aceita linha["nome"] e linha[0]

    def execute(self, sql, parametros=()):
        return self.conexao.execute(sql, parametros)

    def inserir(self, sql, parametros=()):
        """INSERT numa tabela com coluna id; devolve o id criado."""
        return self.conexao.execute(sql, parametros).lastrowid

    def commit(self):
        self.conexao.commit()

    def rollback(self):
        self.conexao.rollback()

    def close(self):
        self.conexao.close()


class BancoPostgres:
    tipo = POSTGRES

    def __init__(self, url):
        import psycopg  # só é preciso quando há DATABASE_URL

        self.conexao = psycopg.connect(url, row_factory=fabrica_de_linhas)

    def execute(self, sql, parametros=None):
        if parametros is None:
            return self.conexao.execute(sql)  # sem parâmetros, o psycopg não interpreta o "%"
        return self.conexao.execute(traduzir_sql(sql), parametros)

    def inserir(self, sql, parametros=()):
        """INSERT numa tabela com coluna id; devolve o id criado (Postgres não tem lastrowid)."""
        return self.execute(sql.rstrip().rstrip(";") + " RETURNING id", parametros).fetchone()[0]

    def commit(self):
        self.conexao.commit()

    def rollback(self):
        self.conexao.rollback()

    def close(self):
        self.conexao.close()


def erros_de_integridade():
    """Exceções de chave repetida (ex.: email que já tem conta) nos dois bancos."""
    erros = [sqlite3.IntegrityError]
    try:
        import psycopg

        erros.append(psycopg.IntegrityError)  # inclui psycopg.errors.UniqueViolation
    except ImportError:
        pass
    return tuple(erros)
