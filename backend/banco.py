import sqlite3
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS pastas (
    id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL UNIQUE COLLATE NOCASE,
    sigla TEXT NOT NULL UNIQUE COLLATE NOCASE
);
CREATE TABLE IF NOT EXISTS documentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT, pasta_id INTEGER NOT NULL REFERENCES pastas (id),
    tema TEXT NOT NULL, dados TEXT NOT NULL, revisoes TEXT NOT NULL DEFAULT '[]',
    criado_em TEXT NOT NULL DEFAULT CURRENT_DATE,
    situacao TEXT NOT NULL DEFAULT 'pendente' CHECK (situacao IN ('pendente', 'aprovado', 'reprovado'))
);
"""


def conectar(caminho: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(caminho)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def criar_tabelas(caminho: Path) -> None:
    conn = conectar(caminho)
    conn.executescript(ESQUEMA)
    conn.close()
