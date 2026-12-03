import boto3
import cenarios
import ingenua
import pytest
from conftest import BALDE, SEGREDO

from ingestao import app, destino, salesforce

CERTA, INGENUA = {}, {"apagado", "transacao_longa", "so_sistema", "queda_na_leitura", "campo_apagado", "queda_antes_da_marca"}


def montar(copiar, f, monkeypatch, marca_primeiro):
    def rodar(defeito=None):
        s3 = boto3.client("s3")
        sf = salesforce.conectar(boto3.client("secretsmanager"), SEGREDO)
        if defeito == "queda":
            # cai entre as duas gravações, na ordem de cada carga
            alvo = "gravar_dados" if marca_primeiro else "gravar_marca"
            with monkeypatch.context() as m:
                m.setattr(destino, alvo, lambda *a: (_ for _ in ()).throw(cenarios.Interrompeu()))
                return copiar(sf, s3, BALDE, "Opportunity", f.agora)
        if defeito == "dupla":
            original = destino.gravar_dados
            with monkeypatch.context() as m:
                def no_meio(*a):
                    m.setattr(destino, "gravar_dados", original)
                    copiar(sf, s3, BALDE, "Opportunity", f.agora)
                    return original(*a)
                m.setattr(destino, "gravar_dados", no_meio)
                return copiar(sf, s3, BALDE, "Opportunity", f.agora)
        return copiar(sf, s3, BALDE, "Opportunity", f.agora)
    return rodar


def resultado(lago):
    return {k: (x["StageName"], x["OwnerId"], x["IsDeleted"]) for k, x in lago.atual().items()}


@pytest.mark.parametrize("c", cenarios.TODOS, ids=lambda c: c.__name__)
def test_o_lago_fica_igual_ao_salesforce(c, lago, sf, monkeypatch):
    c(sf, montar(app.copiar, sf, monkeypatch, False))
    assert resultado(lago) == cenarios.esperado(sf)


@pytest.mark.parametrize("c", cenarios.TODOS, ids=lambda c: c.__name__)
def test_onde_a_carga_ingenua_erra(c, lago, sf, monkeypatch):
    c(sf, montar(ingenua.copiar, sf, monkeypatch, True))
    assert (resultado(lago) != cenarios.esperado(sf)) == (c.__name__ in INGENUA)
