"""Função Lambda: copia o que mudou no Salesforce para a camada bronze do S3."""
import json
import os
from datetime import UTC, datetime

import boto3
from botocore.exceptions import ClientError

from . import destino, salesforce
from .janela import janela, soql
from .objetos import OBJETOS


def copiar(sf, s3, balde: str, objeto: str, agora: datetime) -> dict:
    marca, etag = destino.ler_marca(s3, balde, objeto)
    de, ate = janela(marca, agora)
    n = destino.gravar_dados(s3, balde, objeto, salesforce.ler(sf, soql(objeto, list(OBJETOS[objeto]), de, ate)), de, ate, agora)
    # dado primeiro, marca depois: uma queda aqui repete linhas, não perde
    destino.gravar_marca(s3, balde, objeto, ate, etag)
    return {"objeto": objeto, "linhas": n, "ate": ate.isoformat()}


def executar(agora: datetime, balde: str, segredo: str) -> list[dict]:
    s3, sf = boto3.client("s3"), salesforce.conectar(boto3.client("secretsmanager"), segredo)
    feitos, falhas = [], []
    for objeto in OBJETOS:
        try:
            feitos.append(copiar(sf, s3, balde, objeto, agora))
            print(json.dumps(feitos[-1]))
        except Exception as e:  # um objeto quebrado não para o outro
            # o texto do erro pode repetir dado: vai o tipo e, se for da AWS, o código (PreconditionFailed,
            # AccessDenied...), que diz a causa sem levar nome de balde nem chave
            linha = {"objeto": objeto, "erro": type(e).__name__}
            if isinstance(e, ClientError):
                linha["codigo"] = e.response.get("Error", {}).get("Code", "?")
            falhas.append(f"{objeto}: {linha['erro']}" + (f" {linha['codigo']}" if "codigo" in linha else ""))
            print(json.dumps(linha))
    if falhas:
        raise RuntimeError("; ".join(falhas))
    return feitos


def handler(evento, contexto):
    return executar(datetime.now(UTC), os.environ["BALDE"], os.environ["SEGREDO"])
