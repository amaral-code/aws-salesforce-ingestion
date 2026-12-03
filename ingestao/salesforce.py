"""Conexão com o Salesforce: client credentials, com tempo limite e nova tentativa na leitura."""
import json

import requests
from requests.adapters import HTTPAdapter
from simple_salesforce import Salesforce
from urllib3.util import Retry


class Sessao(requests.Session):
    def __init__(self):
        super().__init__()
        # só GET: repetir o login pode trancar o acesso
        self.mount("https://", HTTPAdapter(max_retries=Retry(3, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504],
                                                             allowed_methods=["GET"], raise_on_status=False)))

    def request(self, *a, **k):
        # sem isto, uma rede que engole pacotes prende a Lambda até o limite
        if k.get("timeout") is None:
            k["timeout"] = 30
        return super().request(*a, **k)


def conectar(secrets, segredo: str) -> Salesforce:
    s = json.loads(secrets.get_secret_value(SecretId=segredo)["SecretString"])
    return Salesforce(consumer_key=s["consumer_key"], consumer_secret=s["consumer_secret"], domain=s["domain"], session=Sessao(), version="65.0")


def ler(sf: Salesforce, soql: str):
    return sf.query_all_iter(soql, include_deleted=True)
