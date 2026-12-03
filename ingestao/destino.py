"""Arquivos e marca no S3."""
import json
from datetime import UTC, datetime
from itertools import islice
from tempfile import TemporaryFile
from zoneinfo import ZoneInfo

import pyarrow as pa
import pyarrow.parquet as pq
from botocore.exceptions import ClientError

from .objetos import OBJETOS, converter, esquema

LOTE = 2000


def ler_marca(s3, balde: str, objeto: str) -> tuple[datetime | None, str | None]:
    try:
        r = s3.get_object(Bucket=balde, Key=f"estado/{objeto.lower()}.json")
    except ClientError as e:
        if e.response["Error"]["Code"] == "NoSuchKey":
            return None, None
        raise
    return datetime.fromisoformat(json.load(r["Body"])["ate"]), r["ETag"]


def gravar_marca(s3, balde: str, objeto: str, ate: datetime, etag: str | None) -> None:
    # só grava se ninguém mexeu desde a leitura
    condicao = {"IfMatch": etag} if etag else {"IfNoneMatch": "*"}
    s3.put_object(Bucket=balde, Key=f"estado/{objeto.lower()}.json", Body=json.dumps({"ate": ate.isoformat()}), **condicao)


def chave(objeto: str, de: datetime | None, ate: datetime) -> str:
    dia = ate.astimezone(ZoneInfo("America/Sao_Paulo")).date()
    h = lambda t: t.strftime("%Y%m%dT%H%M%SZ") if t else "inicio"
    return f"bronze/salesforce/{objeto.lower()}/data={dia}/{h(de)}_{h(ate)}.parquet"


def gravar_dados(s3, balde: str, objeto: str, registros, de, ate, agora: datetime) -> int:
    """Escreve em lotes num arquivo temporário e só sobe quando a leitura terminou. Sem linha, sem arquivo."""
    campos, n = OBJETOS[objeto], 0
    with TemporaryFile() as arq:
        with pq.ParquetWriter(arq, esquema(objeto), compression="zstd") as w:
            it = iter(registros)
            while lote := list(islice(it, LOTE)):
                linhas = [{c: converter(r[c], t) for c, t in campos.items()} | {"_extraido_em": agora.astimezone(UTC)} for r in lote]
                w.write_table(pa.Table.from_pylist(linhas, esquema(objeto)))
                n += len(linhas)
        if n:
            arq.seek(0)
            s3.put_object(Bucket=balde, Key=chave(objeto, de, ate), Body=arq)
    return n
