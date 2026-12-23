# Gerador de Documentos

Cria procedimentos internos em Word, já no padrão da empresa, e os envia para aprovação no SharePoint. React, Flask e Microsoft Graph.

> Versão pública, revista e sem marca, de um projeto que desenvolvi. Nomes, unidades e dados são fictícios.

## Fluxo

```mermaid
flowchart LR
    Formulario[Formulário React] --> API[API Flask]
    API --> Docx[Documento .docx]
    API --> Pendentes[(SharePoint: Pendentes)]
    Pendentes --> PA[Power Automate: aprovação no Teams]
    PA --> Status[Status.xlsx]
    Status --> Monitor[monitor.py]
    Monitor --> Final[(Pasta final ou Reprovados)]
```

## Decisões técnicas

- **Funciona sem SharePoint.** Sem as credenciais, tudo roda no computador local.
- **Nenhum caminho vem do usuário.** Os arquivos são achados pelo id do documento, o que elimina leitura fora da pasta.
- **Tudo ou nada.** Se o envio ao SharePoint falhar, o registro é desfeito.
- **O monitor pode repetir.** Ele apaga o pendente só no fim. Se cair no meio, a rodada seguinte refaz sem perder arquivo.

## Como rodar

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate        # Linux e macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
copy .env.example .env        # Linux e macOS: cp
python app.py
```

Em outro terminal:

```bash
cd frontend
npm install
npm run dev
```

Abra http://localhost:5173. Com o SharePoint configurado, rode também `python monitor.py`.

Testes: `pytest`, dentro de `backend`.

## Limitações

- **Não há login.** Por isso a API só aceita conexões do próprio computador. Para uso em rede, coloque autenticação antes de expor.
- O fluxo do Power Automate não acompanha o projeto.
