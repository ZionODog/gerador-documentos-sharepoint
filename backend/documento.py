"""Monta o .docx padronizado a partir dos dados do formulário."""
import io
from datetime import date

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor

SECOES = [
    ("OBJETIVO", "objetivo"), ("RESPONSABILIDADES", "responsabilidades"),
    ("CONCEITOS E SIGLAS", "conceitosSiglas"), ("DIRETRIZES E PROCEDIMENTOS", "diretrizes"),
    ("ANEXOS", None), ("DOCUMENTOS COMPLEMENTARES", "documentosComplementares"),
    ("REFERÊNCIAS", "referencias"),
]


def gerar(codigo: str, dados: dict, revisoes: list[dict], anexos: list[bytes]) -> bytes:
    doc = Document()
    estilo = doc.styles["Heading 2"]
    estilo.font.color.rgb, estilo.font.size = RGBColor(0, 0, 0), Pt(14)

    cabecalho = doc.sections[0].header.paragraphs[0]
    cabecalho.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cabecalho.add_run(f"{dados['titulo']}\n").bold = True
    cabecalho.add_run(f"{codigo} | Emissão: {date.today():%d/%m/%Y}").font.size = Pt(9)

    for numero, (titulo, campo) in enumerate(SECOES, 1):
        doc.add_heading(f"{numero}. {titulo}", level=2)
        if campo:
            doc.add_paragraph(dados.get(campo, "").strip() or "Não informado.")
        elif anexos:
            for anexo in anexos:
                doc.add_picture(io.BytesIO(anexo), width=Inches(5))
        else:
            doc.add_paragraph("Nenhum anexo.")

    doc.add_heading(f"{len(SECOES) + 1}. CONTROLE DE REVISÃO", level=2)
    if revisoes:
        tabela = doc.add_table(rows=1, cols=4, style="Table Grid")
        for celula, texto in zip(tabela.rows[0].cells, ["Revisão", "Data", "Responsável", "Alteração"]):
            celula.text = texto
        for i, revisao in enumerate(revisoes, 1):
            valores = [f"{i:02d}", *(str(revisao.get(c, "")) for c in ("data", "responsavel", "alteracao"))]
            for celula, texto in zip(tabela.add_row().cells, valores):
                celula.text = texto
    else:
        doc.add_paragraph("Nenhuma revisão registrada.")

    saida = io.BytesIO()
    doc.save(saida)
    return saida.getvalue()
