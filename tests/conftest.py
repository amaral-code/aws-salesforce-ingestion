import json
from io import BytesIO

import boto3
import pyarrow.parquet as pq
import pytest
import responses
from falso import Falso
from leitura import versao_atual
from moto import mock_aws

from ingestao import salesforce

BALDE, SEGREDO = "novatech-lago", "salesforce"


class Lago:
    def __init__(self, s3):
        self.s3 = s3

    def chaves(self, prefixo="bronze/"):
        return [x["Key"] for x in self.s3.list_objects_v2(Bucket=BALDE, Prefix=prefixo).get("Contents", [])]

    def linhas(self, objeto="Opportunity"):
        saida = []
        for k in self.chaves(f"bronze/salesforce/{objeto.lower()}/"):
            saida += pq.read_table(BytesIO(self.s3.get_object(Bucket=BALDE, Key=k)["Body"].read())).to_pylist()
        return saida

    def atual(self, objeto="Opportunity"):
        return versao_atual(self.linhas(objeto))


@pytest.fixture(autouse=True)
def ambiente(monkeypatch):
    for v in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        monkeypatch.setenv(v, "teste")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "sa-east-1")
    monkeypatch.setattr(salesforce.Retry, "sleep", lambda *a, **k: None)


@pytest.fixture
def lago():
    with mock_aws():
        s3 = boto3.client("s3")
        s3.create_bucket(Bucket=BALDE, CreateBucketConfiguration={"LocationConstraint": "sa-east-1"})
        boto3.client("secretsmanager").create_secret(Name=SEGREDO, SecretString=json.dumps(
            {"consumer_key": "chave-falsa", "consumer_secret": "segredo-falso", "domain": "novatech.my"}))
        yield Lago(s3)


@pytest.fixture
def sf(lago):
    f = Falso()
    with responses.RequestsMock(assert_all_requests_are_fired=False) as r:
        r.add_passthru("https://s3")
        f.ligar(r)
        yield f
