"""Salesforce falso: login, SOQL com janela, páginas, lixeira e transação que só aparece depois."""
import json
import re
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

import pyarrow as pa
import responses

from ingestao.objetos import HORA, OBJETOS

RAIZ = "https://novatech.my.salesforce.com"
texto = lambda t: t.strftime("%Y-%m-%dT%H:%M:%S.000+0000")


class Falso:
    PAGINA = 200

    def __init__(self):
        self.agora = datetime(2026, 11, 30, 6, tzinfo=UTC)
        self.registros, self.apagados = [], set()
        self.cair_na_pagina = None
        self.sem_campo = None
        self.consultas = []

    def por(self, objeto, id_, quando, visivel=None, so_sistema=False, **campos):
        """Cada chamada é uma versão. `quando` é a hora gravada; `visivel`, a do commit."""
        antes = next((r for r in reversed(self.registros) if r["o"] == objeto and r["c"]["Id"] == id_), None)
        vazio = {c: (False if t == pa.bool_() else texto(quando) if t == HORA else None) for c, t in OBJETOS[objeto].items()}
        c = vazio | (antes["c"] if antes else {}) | {"Id": id_, "SystemModstamp": texto(quando)} | campos
        if not so_sistema:
            c["LastModifiedDate"] = texto(quando)
        self.registros.append({"o": objeto, "t": quando, "v": visivel or quando, "c": c})

    def apagar(self, objeto, id_, quando):
        self.por(objeto, id_, quando, IsDeleted=True)

    def _atuais(self, objeto):
        ultimo = {}
        for r in self.registros:
            if r["o"] == objeto and r["v"] <= self.agora:
                ultimo[r["c"]["Id"]] = r["c"]
        return list(ultimo.values())

    def consultar(self, soql, apagados):
        campos, objeto = re.match(r"SELECT (.+) FROM (\w+)", soql).groups()
        campos = campos.split(", ")
        linhas = self._atuais(objeto)
        if not apagados:
            linhas = [x for x in linhas if not x["IsDeleted"]]
        for campo, op, valor in re.findall(r"(SystemModstamp|LastModifiedDate) (>|<=) (\S+)", soql):
            v = valor.replace("Z", ".000+0000")
            linhas = [x for x in linhas if (x[campo] > v if op == ">" else x[campo] <= v)]
        linhas.sort(key=lambda x: (x["SystemModstamp"], x["Id"]))
        return [{"attributes": {"type": objeto}} | {c: x[c] for c in campos} for x in linhas]

    def ligar(self, r):
        r.add(responses.POST, f"{RAIZ}/services/oauth2/token", json={"access_token": "t", "instance_url": RAIZ})
        r.add_callback(responses.GET, re.compile(rf"{RAIZ}/services/data/v[\d.]+/query(All)?/.*"), self._responder)

    def _responder(self, req):
        u = urlparse(req.url)
        if "q" in parse_qs(u.query):
            q = parse_qs(u.query)["q"][0]
            if self.sem_campo and self.sem_campo in q:
                return 400, {}, json.dumps([{"errorCode": "INVALID_FIELD", "message": f"No such column '{self.sem_campo}'"}])
            self.consultas.append(q)
            self.linhas, inicio = self.consultar(q, "queryAll" in u.path), 0
        else:
            inicio = int(u.path.rsplit("-", 1)[1])
        if self.cair_na_pagina is not None and inicio // self.PAGINA == self.cair_na_pagina:
            return 500, {}, "erro"
        fim = inicio + self.PAGINA
        mais = fim < len(self.linhas)
        corpo = {"totalSize": len(self.linhas), "done": not mais, "records": self.linhas[inicio:fim]}
        if mais:
            corpo["nextRecordsUrl"] = f"/services/data/v65.0/query{'All' if 'queryAll' in u.path else ''}/01g-{fim}"
        return 200, {}, json.dumps(corpo)
