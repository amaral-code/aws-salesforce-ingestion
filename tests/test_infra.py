"""A política do template é aplicada de verdade (moto com IAM ligado): com ela roda, sem qualquer pedaço dela não."""
import json
from pathlib import Path

import boto3
import cenarios
import pytest
import yaml
from botocore.exceptions import ClientError
from conftest import BALDE, SEGREDO
from moto.core import enable_iam_authentication as com_iam

from ingestao import app

ARQ = Path(__file__).parents[1] / "infra/template.yaml"


class Leitor(yaml.SafeLoader):
    pass


Leitor.add_multi_constructor("!", lambda l, s, n: l.construct_scalar(n))
RECURSOS = yaml.load(ARQ.read_text(encoding="utf-8"), Leitor)["Resources"]
POLITICA = RECURSOS["Papel"]["Properties"]["Policies"][0]["PolicyDocument"]
DA_INGESTAO = [s["Sid"] for s in POLITICA["Statement"] if s["Sid"] not in ("Registrar", "AvisarFalha")]


def politica(sem=None, doc=POLITICA):
    # o moto só confere a ação no Secrets Manager, não o recurso: o recurso é conferido no template, mais abaixo
    t = json.dumps({**doc, "Statement": [s for s in doc["Statement"] if s["Sid"] != sem]})
    for nome, arn in (("${Balde.Arn}", f"arn:aws:s3:::{BALDE}"), ("${Segredo}", "*"), ("${Registro.Arn}", "arn:aws:logs:sa-east-1:123456789012:x"),
                      ("${Falhas.Arn}", "arn:aws:sqs:sa-east-1:123456789012:x")):
        t = t.replace(nome, arn)
    return t


def assumir(monkeypatch, sem=None):
    iam = boto3.client("iam")
    iam.create_role(RoleName="papel", AssumeRolePolicyDocument="{}")
    iam.put_role_policy(RoleName="papel", PolicyName="p", PolicyDocument=politica(sem))
    c = boto3.client("sts").assume_role(RoleArn="arn:aws:iam::123456789012:role/papel", RoleSessionName="teste")["Credentials"]
    for v, k in (("AWS_ACCESS_KEY_ID", "AccessKeyId"), ("AWS_SECRET_ACCESS_KEY", "SecretAccessKey"), ("AWS_SESSION_TOKEN", "SessionToken")):
        monkeypatch.setenv(v, c[k])
    boto3.DEFAULT_SESSION = None


@pytest.fixture(autouse=True)
def sessao_limpa():
    yield
    boto3.DEFAULT_SESSION = None


def test_com_a_politica_roda_duas_vezes(lago, sf, monkeypatch):
    cenarios.base(sf)
    assumir(monkeypatch)
    with com_iam():
        assert app.executar(sf.agora, BALDE, SEGREDO)[0]["linhas"] == 3
        sf.agora += cenarios.D
        assert app.executar(sf.agora, BALDE, SEGREDO)[0]["linhas"] == 0


@pytest.mark.parametrize("sid", [s for s in DA_INGESTAO if s != "SaberSeAMarcaExiste"])
def test_sem_um_pedaco_da_politica_nao_roda(sid, lago, sf, monkeypatch):
    cenarios.base(sf)
    assumir(monkeypatch, sem=sid)
    with com_iam(), pytest.raises((RuntimeError, ClientError), match="ClientError|AccessDenied"):
        app.executar(sf.agora, BALDE, SEGREDO)


@pytest.mark.parametrize("acao", ["apagar", "ler_bronze", "gravar_fora", "outro_balde"])
def test_o_que_a_politica_nao_deixa(acao, lago, monkeypatch):
    lago.s3.put_object(Bucket=BALDE, Key="bronze/salesforce/x", Body=b"x")
    lago.s3.create_bucket(Bucket="outro", CreateBucketConfiguration={"LocationConstraint": "sa-east-1"})
    assumir(monkeypatch)
    s3 = boto3.client("s3")
    tentar = {"apagar": lambda: s3.delete_object(Bucket=BALDE, Key="bronze/salesforce/x"), "ler_bronze": lambda: s3.get_object(Bucket=BALDE, Key="bronze/salesforce/x"),
              "gravar_fora": lambda: s3.put_object(Bucket=BALDE, Key="ouro/x", Body=b"x"), "outro_balde": lambda: s3.put_object(Bucket="outro", Key="estado/x", Body=b"x")}
    with com_iam(), pytest.raises(Exception, match="AccessDenied|not authorized|Forbidden|Access Denied"):
        tentar[acao]()


def test_sem_acao_aberta():
    for papel in ("Papel", "PapelDaAgenda"):
        for p in RECURSOS[papel]["Properties"]["Policies"]:
            for s in p["PolicyDocument"]["Statement"]:
                acoes = [s["Action"]] if isinstance(s["Action"], str) else s["Action"]
                assert not any("*" in a for a in acoes) and s["Resource"] != "*"


def test_balde_fechado_e_credencial_fora_do_template():
    p = RECURSOS["Balde"]["Properties"]["PublicAccessBlockConfiguration"]
    assert len(p) == 4 and all(p.values())
    assert [s["Resource"] for s in POLITICA["Statement"] if s["Sid"] == "LerCredencial"] == ["${Segredo}"]
    assert not {"SecretString", "GenerateSecretString"} & set(RECURSOS["Segredo"]["Properties"])
