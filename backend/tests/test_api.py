import base64
import io
import json

import pandas as pd
import pytest
import requests
from docx import Document

from app import PENDENTES, create_app
from banco import conectar
from config import Config
from monitor import PLANILHA, REPROVADOS, processar
from sharepoint import SharePoint

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


class SharePointFalso:
    def __init__(self):
        self.arquivos, self.fora_do_ar = {}, False

    def enviar(self, pasta, nome, conteudo):
        if self.fora_do_ar:
            raise requests.ConnectionError("fora do ar")
        self.arquivos[pasta, nome] = conteudo

    def baixar(self, pasta, nome):
        return self.arquivos.get((pasta, nome))

    def apagar(self, pasta, nome):
        self.arquivos.pop((pasta, nome), None)


@pytest.fixture()
def ambiente(tmp_path):
    config, sp = Config(banco=tmp_path / "t.db", pasta=tmp_path / "docs"), SharePointFalso()
    client = create_app(config, sp).test_client()
    assert client.post("/criar_pasta", json={"nome": "Tecnologia", "sigla": "tec"}).status_code == 201
    return client, sp, config


def form(**extra):
    return {"titulo": "Backup", "tema": "bkp", "pasta_id": "1", "objetivo": "Guardar dados", **extra}


def texto(conteudo):
    return "\n".join(p.text for p in Document(io.BytesIO(conteudo)).paragraphs)


def test_gera_docx_e_envia_para_aprovacao(ambiente):
    client, sp, _ = ambiente
    revisoes = json.dumps([{"data": "10/03/2026", "responsavel": "Ana", "alteracao": "Criação"}])
    r = client.post("/gerar_documento", data=form(revisoes=revisoes, anexos=(io.BytesIO(PNG), "a.png")))
    assert r.status_code == 200 and "PROC-TEC-BKP-01.docx" in r.headers["Content-Disposition"]
    assert "Guardar dados" in texto(r.data)
    assert len(Document(io.BytesIO(r.data)).inline_shapes) == 1
    assert (PENDENTES, "PROC-TEC-BKP-01.docx") in sp.arquivos
    assert client.get("/documentos/1/arquivo").data == r.data


def test_edicao_mantem_anexos_e_volta_para_pendente(ambiente):
    client, _, _ = ambiente
    client.post("/gerar_documento", data=form(anexos=(io.BytesIO(PNG), "a.png")))
    r = client.put("/atualizar_documento/1", data=form(objetivo="Texto novo"))
    assert "Texto novo" in texto(r.data) and len(Document(io.BytesIO(r.data)).inline_shapes) == 1
    assert client.get("/documentos_por_pasta/1").json[0]["situacao"] == "pendente"
    assert client.put("/atualizar_documento/1", data=form(tema="abc")).status_code == 400


def test_falha_no_sharepoint_nao_deixa_registro(ambiente):
    client, sp, _ = ambiente
    sp.fora_do_ar = True
    com_anexo = form(anexos=(io.BytesIO(PNG), "a.png"))
    assert client.post("/gerar_documento", data=com_anexo).status_code == 502
    assert client.get("/documentos_por_pasta/1").json == []
    sp.fora_do_ar = False  # o próximo documento não herda o anexo do que falhou
    r = client.post("/gerar_documento", data=form())
    assert len(Document(io.BytesIO(r.data)).inline_shapes) == 0


@pytest.mark.parametrize("nome", ["../fora", "a/b", "..", "", PENDENTES])
def test_nome_de_pasta_nao_vira_caminho(ambiente, nome):
    assert ambiente[0].post("/criar_pasta", json={"nome": nome, "sigla": "abc"}).status_code == 400


def test_validacoes(ambiente):
    client, _, _ = ambiente
    assert client.post("/criar_pasta", json={"nome": "TECNOLOGIA", "sigla": "xyz"}).status_code == 409
    assert client.post("/gerar_documento", data=form(pasta_id="99")).status_code == 404
    assert client.post("/gerar_documento", data=form(tema="../")).status_code == 400
    assert client.post("/gerar_documento", data=form(revisoes="{")).status_code == 400
    assert client.post("/gerar_documento", data=form(anexos=(io.BytesIO(b"MZ"), "a.png"))).status_code == 400
    assert client.get("/documentos/99/arquivo").status_code == 404


def test_cors_so_para_o_frontend(ambiente):
    r = ambiente[0].get("/pastas", headers={"Origin": "https://malicioso.exemplo"})
    assert "Access-Control-Allow-Origin" not in r.headers


def test_monitor_aplica_decisoes(ambiente):
    client, sp, config = ambiente
    for _ in range(2):
        client.post("/gerar_documento", data=form())
    planilha = io.BytesIO()
    pd.DataFrame({
        "Nome": ["PROC-TEC-BKP-01", "PROC-TEC-BKP-02", "NAO-EXISTE"],
        "Status": ["Aprovado", "Reprovado", "Aprovado"],
    }).to_excel(planilha, index=False)
    sp.arquivos["", PLANILHA] = planilha.getvalue()
    conn = conectar(config.banco)
    assert processar(sp, conn, config.prefixo) == 2
    assert ("Tecnologia", "PROC-TEC-BKP-01.docx") in sp.arquivos
    assert (REPROVADOS, "PROC-TEC-BKP-02.docx") in sp.arquivos
    assert not any(pasta == PENDENTES for pasta, _ in sp.arquivos)
    assert [d["situacao"] for d in client.get("/documentos_por_pasta/1").json] == ["aprovado", "reprovado"]
    assert list(pd.read_excel(io.BytesIO(sp.arquivos["", PLANILHA]))["Nome"]) == ["NAO-EXISTE"]


def test_cliente_graph_reaproveita_token_e_escapa_caminho():
    pedidos = []

    class Sessao:
        def request(self, metodo, url, **_):
            pedidos.append(f"{metodo} {url}")
            r = requests.Response()
            r.status_code = 404 if url.endswith("/content") and metodo == "GET" else 200
            r._content = json.dumps({"access_token": "t", "expires_in": 3600, "id": "ID"}).encode()
            return r

    config = Config(tenant_id="t", client_id="c", client_secret="SEGREDO",
                    site_url="https://x.exemplo/sites/ti", pasta_base="Base")
    assert "SEGREDO" not in repr(config)
    sp = SharePoint(config, Sessao())
    sp.enviar("Minha Pasta", "a.docx", b"x")
    assert sp.baixar("Minha Pasta", "b.docx") is None
    assert sum("oauth2" in p for p in pedidos) == 1
    assert any(p.endswith("/root:/Base/Minha%20Pasta/a.docx:/content") for p in pedidos)
