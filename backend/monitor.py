"""Aplica no SharePoint as decisões registradas na planilha de status.

O fluxo do Power Automate grava em Status.xlsx uma linha por decisão, com as
colunas Nome (sem extensão) e Status (Aprovado ou Reprovado).
"""
import io
import logging
import time

import pandas as pd
import requests

from app import PENDENTES
from banco import conectar, criar_tabelas
from config import Config
from sharepoint import SharePoint

PLANILHA = "Status.xlsx"
REPROVADOS = "Reprovados"
log = logging.getLogger("monitor")


def aplicar_decisao(sp, conn, prefixo: str, nome: str, status: str) -> bool:
    """Devolve True quando a linha foi tratada e pode sair da planilha."""
    if status not in ("Aprovado", "Reprovado"):
        return False
    pendente = conn.execute(
        "SELECT d.id, p.nome AS pasta FROM documentos d JOIN pastas p ON p.id = d.pasta_id "
        "WHERE ? || '-' || p.sigla || '-' || d.tema || '-' || printf('%02d', d.id) = ?",
        (prefixo, nome)).fetchone()
    conteudo = sp.baixar(PENDENTES, f"{nome}.docx") if pendente else None
    if conteudo is None:
        log.warning("Documento pendente não encontrado: %s", nome)
        return False
    destino = pendente["pasta"] if status == "Aprovado" else REPROVADOS
    sp.enviar(destino, f"{nome}.docx", conteudo)
    with conn:
        conn.execute("UPDATE documentos SET situacao = ? WHERE id = ?", (status.lower(), pendente["id"]))
    sp.apagar(PENDENTES, f"{nome}.docx")  # por último: se algo falhar antes, a próxima rodada repete
    return True


def processar(sp, conn, prefixo: str) -> int:
    conteudo = sp.baixar("", PLANILHA)
    if conteudo is None:
        return 0
    linhas = pd.read_excel(io.BytesIO(conteudo), dtype=str)
    tratadas = [i for i, r in linhas.iterrows() if aplicar_decisao(sp, conn, prefixo, r["Nome"], r["Status"])]
    if tratadas:
        saida = io.BytesIO()
        linhas.drop(tratadas).to_excel(saida, index=False)
        sp.enviar("", PLANILHA, saida.getvalue())
    return len(tratadas)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config = Config.do_ambiente()
    if not config.usa_sharepoint:
        raise SystemExit("Preencha as variáveis SHAREPOINT_* no .env.")
    criar_tabelas(config.banco)
    sp, conn = SharePoint(config), conectar(config.banco)
    while True:
        try:
            if total := processar(sp, conn, config.prefixo):
                log.info("%d decisão(ões) aplicada(s).", total)
        except requests.RequestException:
            log.exception("SharePoint indisponível; nova tentativa em 1 minuto")
        time.sleep(60)


if __name__ == "__main__":
    main()
