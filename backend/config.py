import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Config:
    banco: Path = Path("documentos.db")
    pasta: Path = Path("documentos")
    prefixo: str = "PROC"
    origem_frontend: str = "http://localhost:5173"
    tenant_id: str = ""
    client_id: str = ""
    client_secret: str = ""
    site_url: str = ""
    pasta_base: str = ""

    def __repr__(self) -> str:
        return f"Config(pasta={str(self.pasta)!r}, sharepoint={self.usa_sharepoint})"

    @property
    def usa_sharepoint(self) -> bool:
        return all([self.tenant_id, self.client_id, self.client_secret, self.site_url])

    @classmethod
    def do_ambiente(cls) -> "Config":
        load_dotenv()
        nomes = {
            "banco": "BANCO", "pasta": "PASTA_DOCUMENTOS", "prefixo": "PREFIXO_DOCUMENTO",
            "origem_frontend": "ORIGEM_FRONTEND", "tenant_id": "SHAREPOINT_TENANT_ID",
            "client_id": "SHAREPOINT_CLIENT_ID", "client_secret": "SHAREPOINT_CLIENT_SECRET",
            "site_url": "SHAREPOINT_SITE_URL", "pasta_base": "SHAREPOINT_PASTA_BASE",
        }
        valores = {campo: os.environ[env] for campo, env in nomes.items() if os.getenv(env)}
        for campo in ("banco", "pasta"):
            if campo in valores:
                valores[campo] = Path(valores[campo])
        return cls(**valores)
