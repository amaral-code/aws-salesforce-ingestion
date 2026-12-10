import json
from datetime import UTC, datetime, timedelta

import boto3
import cenarios
import pyarrow as pa
import pytest
from botocore.exceptions import ClientError
from conftest import BALDE, SEGREDO

from ingestao import app, destino
from ingestao.janela import janela, soql
from ingestao.objetos import HORA, OBJETOS, converter

T = datetime(2026, 11, 30, 6, tzinfo=UTC)


def test_janela():
    assert janela(None, T) == (None, T - timedelta(minutes=5))
    assert janela(T - timedelta(days=1), T)[0] == T - timedelta(days=1, minutes=30)
    with pytest.raises(ValueError):
        janela(T, T)


def test_soql():
    assert soql("Lead", ["Id"], None, T) == "SELECT Id FROM Lead WHERE SystemModstamp <= 2026-11-30T06:00:00Z ORDER BY SystemModstamp, Id"
    assert "SystemModstamp > 2026-11-30T06:00:00Z AND" in soql("Lead", ["Id"], T, T)


def test_converter():
    assert converter("2026-11-30T06:00:00.000+0000", HORA) == T
    assert converter("2026-11-30", pa.date32()).day == 30
    assert converter(None, pa.string()) is None and converter(3, pa.float64()) == 3.0
    for valor, tipo in (("true", pa.bool_()), (1, pa.string())):
        with pytest.raises(TypeError):
            converter(valor, tipo)


def test_lead_sem_dado_pessoal():
    assert not set(OBJETOS["Lead"]) & {"Name", "FirstName", "LastName", "Email", "Phone", "MobilePhone", "Company", "Street", "Description", "Website"}


def test_pasta_usa_o_dia_de_brasilia():
    assert "data=2026-11-29/" in destino.chave("Lead", None, datetime(2026, 11, 30, 2, tzinfo=UTC))


def test_duas_paginas_um_arquivo_e_tipos(lago, sf):
    cenarios.base(sf, 450)
    sf.por("Lead", "L1", sf.agora - timedelta(days=1), Score_do_Lead__c=80, Pediu_Demonstracao__c=True)
    feitos = app.executar(sf.agora, BALDE, SEGREDO)
    assert [x["linhas"] for x in feitos] == [450, 1] and len(lago.chaves()) == 2
    x = lago.linhas("Lead")[0]
    assert x["Score_do_Lead__c"] == 80.0 and x["Pediu_Demonstracao__c"] is True and x["SystemModstamp"] == sf.agora - timedelta(days=1)


def test_sem_mudanca_nao_grava_arquivo_mas_anda_a_marca(lago, sf):
    cenarios.nada_mudou(sf, lambda: app.executar(sf.agora, BALDE, SEGREDO))
    assert len(lago.chaves()) == 1
    marca, _ = destino.ler_marca(lago.s3, BALDE, "Lead")
    assert marca == sf.agora - timedelta(minutes=5)


def test_queda_na_leitura_nao_deixa_arquivo_pela_metade(lago, sf):
    cenarios.base(sf, 450)
    sf.cair_na_pagina = 1
    with pytest.raises(RuntimeError, match="Opportunity"):
        app.executar(sf.agora, BALDE, SEGREDO)
    assert not lago.chaves("bronze/salesforce/opportunity") and destino.ler_marca(lago.s3, BALDE, "Opportunity") == (None, None)


def test_um_objeto_quebrado_nao_para_o_outro_e_o_log_nao_leva_dado(lago, sf, capsys):
    sf.por("Opportunity", "SEGREDO1", sf.agora - timedelta(days=1), StageName=123)
    sf.por("Lead", "L1", sf.agora - timedelta(days=1))
    with pytest.raises(RuntimeError, match="^Opportunity: TypeError$"):
        app.executar(sf.agora, BALDE, SEGREDO)
    log = capsys.readouterr().out
    assert len(lago.linhas("Lead")) == 1
    assert not any(x in log for x in ("SEGREDO1", "segredo-falso", "chave-falsa"))
    assert all(json.loads(x) for x in log.splitlines())


def test_marca_nao_volta_quando_outra_execucao_ja_gravou(lago):
    destino.gravar_marca(lago.s3, BALDE, "Lead", T, None)
    _, etag = destino.ler_marca(lago.s3, BALDE, "Lead")
    destino.gravar_marca(lago.s3, BALDE, "Lead", T + timedelta(days=1), etag)
    for velho in (etag, None):
        with pytest.raises(ClientError):
            destino.gravar_marca(lago.s3, BALDE, "Lead", T, velho)
    assert destino.ler_marca(lago.s3, BALDE, "Lead")[0] == T + timedelta(days=1)


def test_handler_le_o_ambiente(lago, sf, monkeypatch):
    monkeypatch.setenv("BALDE", BALDE)
    monkeypatch.setenv("SEGREDO", SEGREDO)
    assert [x["linhas"] for x in app.handler({}, None)] == [0, 0]
    assert boto3.client("s3").list_objects_v2(Bucket=BALDE)["KeyCount"] == 2


@pytest.mark.xfail(strict=True, reason="achado em 10/12/2026: o log só tem o tipo do erro")
@pytest.mark.parametrize("codigo", ["PreconditionFailed", "AccessDenied", "NoSuchBucket"])
def test_log_diz_qual_erro_da_aws_sem_levar_a_mensagem(lago, sf, capsys, monkeypatch, codigo):
    # só o tipo ia para o log: conflito de marca, permissão e balde sumido viravam todos "ClientError".
    # O código da AWS não leva dado; a mensagem pode levar (nome do balde, chave), e continua fora
    def falha(s3, balde, objeto, ate, etag):
        raise ClientError({"Error": {"Code": codigo, "Message": "s3://novatech-lago/estado/x.json"}}, "PutObject")
    monkeypatch.setattr(destino, "gravar_marca", falha)
    with pytest.raises(RuntimeError, match=f"Opportunity: ClientError {codigo}"):
        app.executar(sf.agora, BALDE, SEGREDO)
    log = [json.loads(x) for x in capsys.readouterr().out.splitlines()]
    assert {"objeto": "Lead", "erro": "ClientError", "codigo": codigo} in log
    assert not any("novatech-lago" in json.dumps(x) for x in log)
