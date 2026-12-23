"""Cliente do SharePoint via Microsoft Graph, usado pela API e pelo monitor."""
import time
from urllib.parse import quote, urlparse

import requests

GRAPH = "https://graph.microsoft.com/v1.0"
TIMEOUT = 30


class SharePoint:
    def __init__(self, config, sessao: requests.Session | None = None):
        self._config, self._sessao = config, sessao or requests.Session()
        self._token, self._expira, self._drive = "", 0.0, ""

    def _cabecalho(self) -> dict:
        if time.monotonic() >= self._expira:  # reaproveita o token enquanto vale
            c = self._config
            resposta = self._sessao.request(
                "POST", f"https://login.microsoftonline.com/{c.tenant_id}/oauth2/v2.0/token", timeout=TIMEOUT,
                data={"grant_type": "client_credentials", "client_id": c.client_id,
                      "client_secret": c.client_secret, "scope": "https://graph.microsoft.com/.default"})
            resposta.raise_for_status()
            dados = resposta.json()
            self._token = dados["access_token"]
            self._expira = time.monotonic() + dados["expires_in"] - 60
        return {"Authorization": f"Bearer {self._token}"}

    def _graph(self, metodo: str, caminho: str, aceitar_404=False, **kwargs):
        resposta = self._sessao.request(
            metodo, f"{GRAPH}{caminho}", headers=self._cabecalho(), timeout=TIMEOUT, **kwargs)
        if aceitar_404 and resposta.status_code == 404:
            return None
        resposta.raise_for_status()
        return resposta

    def _item(self, *partes: str) -> str:
        if not self._drive:
            site = urlparse(self._config.site_url)
            site_id = self._graph("GET", f"/sites/{site.netloc}:{site.path.rstrip('/')}").json()["id"]
            self._drive = self._graph("GET", f"/sites/{site_id}/drive").json()["id"]
        caminho = "/".join(p.strip("/") for p in (self._config.pasta_base, *partes) if p)
        return f"/drives/{self._drive}/root:/{quote(caminho)}"

    def enviar(self, pasta: str, nome: str, conteudo: bytes) -> None:
        """Cria a pasta se for preciso e substitui o arquivo de mesmo nome."""
        self._graph("PUT", f"{self._item(pasta, nome)}:/content", data=conteudo)

    def baixar(self, pasta: str, nome: str) -> bytes | None:
        resposta = self._graph("GET", f"{self._item(pasta, nome)}:/content", aceitar_404=True)
        return resposta.content if resposta is not None else None

    def apagar(self, pasta: str, nome: str) -> None:
        self._graph("DELETE", self._item(pasta, nome), aceitar_404=True)
