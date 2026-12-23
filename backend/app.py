import io
import json
import re
import sqlite3
from pathlib import Path

import requests
from flask import Flask, g, jsonify, request, send_file
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

from banco import conectar, criar_tabelas
from config import Config
from documento import SECOES, gerar
from sharepoint import SharePoint

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PENDENTES = "Pendentes"
IMAGENS = {b"\x89PNG\r\n\x1a\n": ".png", b"\xff\xd8\xff": ".jpg"}


class ErroApi(Exception):
    def __init__(self, mensagem: str, status: int = 400):
        super().__init__(mensagem)
        self.mensagem, self.status = mensagem, status


def nome_arquivo(prefixo: str, linha) -> str:
    return f"{prefixo}-{linha['sigla']}-{linha['tema']}-{linha['id']:02d}.docx"


def create_app(config: Config | None = None, sharepoint=None) -> Flask:
    config = config or Config.do_ambiente()
    if sharepoint is None and config.usa_sharepoint:
        sharepoint = SharePoint(config)
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024
    CORS(app, origins=[config.origem_frontend], expose_headers=["Content-Disposition"])
    config.pasta.mkdir(parents=True, exist_ok=True)
    criar_tabelas(config.banco)

    def db() -> sqlite3.Connection:
        if "db" not in g:
            g.db = conectar(config.banco)
        return g.db

    @app.teardown_appcontext
    def _fechar(_):
        if (conn := g.pop("db", None)) is not None:
            conn.close()

    @app.errorhandler(ErroApi)
    def _erro_api(erro):
        return jsonify(error=erro.mensagem), erro.status

    @app.errorhandler(HTTPException)
    def _erro_http(erro):
        return jsonify(error=erro.name), erro.code

    @app.errorhandler(requests.RequestException)
    def _erro_sharepoint(_):
        app.logger.exception("Falha no SharePoint")
        return jsonify(error="O SharePoint não respondeu. Nada foi salvo."), 502

    @app.errorhandler(Exception)
    def _erro_inesperado(_):
        app.logger.exception("Erro não tratado")
        return jsonify(error="Erro interno."), 500

    # Arquivos são achados pelo id. Nenhum caminho vem do usuário.
    def caminho_docx(doc_id: int) -> Path:
        return config.pasta / f"{doc_id}.docx"

    def pasta_anexos(doc_id: int) -> Path:
        return config.pasta / f"{doc_id}_anexos"

    def buscar(doc_id: int) -> sqlite3.Row:
        linha = db().execute(
            "SELECT d.*, p.nome AS pasta, p.sigla FROM documentos d "
            "JOIN pastas p ON p.id = d.pasta_id WHERE d.id = ?", (doc_id,)).fetchone()
        if linha is None:
            raise ErroApi("Documento não encontrado.", 404)
        return linha

    @app.get("/pastas")
    def listar_pastas():
        return jsonify([dict(p) for p in db().execute("SELECT * FROM pastas ORDER BY nome")])

    @app.post("/criar_pasta")
    def criar_pasta():
        dados = request.get_json(silent=True) or {}
        nome, sigla = str(dados.get("nome", "")).strip(), str(dados.get("sigla", "")).strip().upper()
        # A pasta vira caminho no SharePoint, então só aceita nomes simples.
        if not re.fullmatch(r"[\w][\w \-]{0,59}", nome) or nome == PENDENTES or not re.fullmatch(r"[A-Z]{2,3}", sigla):
            raise ErroApi("Use um nome sem símbolos e uma sigla de 2 ou 3 letras.")
        try:
            with db() as conn:
                novo = conn.execute("INSERT INTO pastas (nome, sigla) VALUES (?, ?)", (nome, sigla)).lastrowid
        except sqlite3.IntegrityError:
            raise ErroApi("Já existe uma pasta com este nome ou sigla.", 409)
        return jsonify(message=f"Pasta '{nome}' criada com sucesso!", id=novo), 201

    def ler_formulario() -> tuple[dict, str, list]:
        campos = ["titulo", *(c for _, c in SECOES if c)]
        dados = {c: request.form.get(c, "").strip() for c in campos}
        tema = request.form.get("tema", "").strip().upper()
        if not dados["titulo"] or not re.fullmatch(r"[A-Z]{2,3}", tema):
            raise ErroApi("Informe o título e um tema de 2 ou 3 letras.")
        try:
            revisoes = json.loads(request.form.get("revisoes") or "[]")
        except ValueError:
            revisoes = None
        if not isinstance(revisoes, list) or not all(isinstance(r, dict) for r in revisoes):
            raise ErroApi("Revisões inválidas.")
        return dados, tema, revisoes

    def anexos_salvos(doc_id: int) -> list[Path]:
        pasta = pasta_anexos(doc_id)
        return sorted(pasta.iterdir()) if pasta.is_dir() else []

    def anexos_enviados() -> list[tuple[str, bytes]]:
        novos = []
        for arquivo in request.files.getlist("anexos"):
            conteudo = arquivo.read()
            extensao = next((e for m, e in IMAGENS.items() if conteudo.startswith(m)), None)
            if extensao is None:
                raise ErroApi("Os anexos precisam ser imagens PNG ou JPG.")
            novos.append((extensao, conteudo))
        return novos

    def publicar(doc_id: int, dados: dict, revisoes: list):
        """Gera o arquivo, envia para aprovação e devolve o download."""
        nome = nome_arquivo(config.prefixo, buscar(doc_id))
        salvos, novos = anexos_salvos(doc_id), anexos_enviados()
        imagens = [a.read_bytes() for a in salvos] + [conteudo for _, conteudo in novos]
        documento = gerar(nome.removesuffix(".docx"), dados, revisoes, imagens)
        if sharepoint:
            sharepoint.enviar(PENDENTES, nome, documento)
        # Só grava no disco depois do envio, para uma falha não deixar sobras.
        if novos:
            pasta_anexos(doc_id).mkdir(exist_ok=True)
        for numero, (extensao, conteudo) in enumerate(novos, len(salvos) + 1):
            (pasta_anexos(doc_id) / f"{numero:03d}{extensao}").write_bytes(conteudo)
        caminho_docx(doc_id).write_bytes(documento)
        return send_file(io.BytesIO(documento), mimetype=DOCX, as_attachment=True, download_name=nome)

    @app.post("/gerar_documento")
    def gerar_documento():
        dados, tema, revisoes = ler_formulario()
        pasta_id = request.form.get("pasta_id", type=int)
        if db().execute("SELECT 1 FROM pastas WHERE id = ?", (pasta_id,)).fetchone() is None:
            raise ErroApi("Pasta não encontrada.", 404)
        with db() as conn:  # se o envio falhar, o registro é desfeito
            doc_id = conn.execute(
                "INSERT INTO documentos (pasta_id, tema, dados, revisoes) VALUES (?, ?, ?, ?)",
                (pasta_id, tema, json.dumps(dados), json.dumps(revisoes))).lastrowid
            return publicar(doc_id, dados, revisoes)

    @app.put("/atualizar_documento/<int:doc_id>")
    def atualizar_documento(doc_id):
        original = buscar(doc_id)
        dados, tema, revisoes = ler_formulario()
        if tema != original["tema"]:
            raise ErroApi("O tema faz parte do código do documento e não pode mudar.")
        with db() as conn:
            conn.execute("UPDATE documentos SET dados = ?, revisoes = ?, situacao = 'pendente' WHERE id = ?",
                         (json.dumps(dados), json.dumps(revisoes), doc_id))
            return publicar(doc_id, dados, revisoes)

    @app.get("/documentos_por_pasta/<int:pasta_id>")
    def documentos_por_pasta(pasta_id):
        linhas = db().execute(
            "SELECT d.*, p.nome AS pasta, p.sigla FROM documentos d JOIN pastas p ON p.id = d.pasta_id "
            "WHERE pasta_id = ? ORDER BY d.id", (pasta_id,))
        return jsonify([{
            **json.loads(d["dados"]), "id": d["id"], "tema": d["tema"], "situacao": d["situacao"],
            "revisoes": json.loads(d["revisoes"]), "criado_em": d["criado_em"],
            "arquivo": nome_arquivo(config.prefixo, d),
            "folder": {"id": d["pasta_id"], "nome": d["pasta"], "sigla": d["sigla"]},
        } for d in linhas])

    @app.get("/documentos/<int:doc_id>/arquivo")
    def baixar(doc_id):
        linha = buscar(doc_id)
        if not caminho_docx(doc_id).is_file():
            raise ErroApi("Arquivo não encontrado.", 404)
        return send_file(caminho_docx(doc_id).resolve(), mimetype=DOCX, as_attachment=True,
                         download_name=nome_arquivo(config.prefixo, linha))

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000)
