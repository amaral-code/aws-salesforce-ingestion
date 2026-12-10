"""python -m ferramentas.na_org <alias> [--guardar PASTA]: lê a org de verdade pela CLI (só leitura) e grava num S3 simulado.

Mostra só contagens. Com --guardar, copia a bronze para PASTA, no mesmo caminho do S3: é a bronze real que o
projeto 06 usa para conferir o lago contra o que a ingestão grava de verdade."""
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

import boto3
import pyarrow.parquet as pq
from moto import mock_aws

from ingestao import app
from ingestao.objetos import OBJETOS


class CLI:
    """Faz o papel do simple-salesforce: quem guarda a sessão é a CLI, este código não vê o token."""
    def __init__(self, alias):
        self.alias = alias

    def query_all_iter(self, soql, include_deleted):
        with tempfile.TemporaryDirectory() as d:
            q = Path(d) / "q.soql"
            q.write_text(soql, encoding="utf-8")
            r = subprocess.run(f'sf data query -o {self.alias} -f "{q}" --json {"--all-rows" if include_deleted else ""}',
                               shell=True, capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
        d = json.loads(r.stdout)
        if d["status"]:
            raise RuntimeError(d.get("name"))
        return iter(d["result"]["records"])


@mock_aws
def rodar(alias, guardar=None):
    s3 = boto3.client("s3")
    s3.create_bucket(Bucket="lago", CreateBucketConfiguration={"LocationConstraint": "sa-east-1"})
    for volta in (1, 2):
        for objeto in OBJETOS:
            antes = time.perf_counter()
            r = app.copiar(CLI(alias), s3, "lago", objeto, datetime.now(UTC))
            print(f"volta {volta} {r['objeto']}: {r['linhas']} linhas, {time.perf_counter() - antes:.1f} s")
        time.sleep(1)
    for x in s3.list_objects_v2(Bucket="lago", Prefix="bronze/")["Contents"]:
        t = pq.read_table(BytesIO(s3.get_object(Bucket="lago", Key=x["Key"])["Body"].read()))
        print(f"{x['Key'].split('/')[2]}: {x['Size'] / 1024:.0f} KB, {len(set(t['Id'].to_pylist()))} ids, {sum(t['IsDeleted'].to_pylist())} apagados")
        if guardar:
            destino = Path(guardar) / x["Key"]
            destino.parent.mkdir(parents=True, exist_ok=True)
            pq.write_table(t, destino)


if __name__ == "__main__":
    for v in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        os.environ[v] = "teste"
    os.environ["AWS_DEFAULT_REGION"] = "sa-east-1"
    rodar(sys.argv[1], sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == "--guardar" else None)
