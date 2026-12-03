"""Os 10 cenários de docs/decisoes.md. Cada um devolve o que a última versão no lago deveria ser."""
from datetime import timedelta

D, M = timedelta(days=1), timedelta(minutes=1)


class Interrompeu(Exception):
    pass


def tenta(rodar, *a):
    try:
        rodar(*a)
    except Exception:
        return False
    return True


def base(f, n=3):
    for i in range(n):
        f.por("Opportunity", f"{i:03d}", f.agora - 10 * D, StageName="Proposta")


def primeira_carga(f, rodar):
    base(f, 450)
    tenta(rodar)


def nada_mudou(f, rodar):
    base(f)
    tenta(rodar)
    f.agora += D
    tenta(rodar)


def alterado(f, rodar):
    nada_mudou(f, rodar)
    f.por("Opportunity", "001", f.agora + 2 * M, StageName="Fechada")
    f.agora += D
    tenta(rodar)


def apagado(f, rodar):
    nada_mudou(f, rodar)
    f.apagar("Opportunity", "001", f.agora + 2 * M)
    f.agora += D
    tenta(rodar)


def transacao_longa(f, rodar):
    base(f)
    # gravado 8 minutos antes da execução, visível 2 minutos depois
    f.por("Opportunity", "001", f.agora - 8 * M, visivel=f.agora + 2 * M, StageName="Fechada")
    tenta(rodar)
    f.agora += D
    tenta(rodar)


def so_sistema(f, rodar):
    nada_mudou(f, rodar)
    f.por("Opportunity", "001", f.agora + 2 * M, so_sistema=True, OwnerId="005novo")
    f.agora += D
    tenta(rodar)


def queda_na_leitura(f, rodar):
    base(f, 450)
    f.cair_na_pagina = 1
    tenta(rodar)
    f.cair_na_pagina = None
    f.agora += D
    tenta(rodar)


def queda_antes_da_marca(f, rodar):
    base(f)
    tenta(rodar, "queda")
    f.agora += D
    tenta(rodar)


def duas_ao_mesmo_tempo(f, rodar):
    base(f)
    tenta(rodar)
    f.agora += D
    f.por("Opportunity", "001", f.agora - D + 2 * M, StageName="Fechada")
    tenta(rodar, "dupla")
    f.agora += D
    tenta(rodar)


def campo_apagado(f, rodar):
    base(f)
    tenta(rodar)
    f.por("Opportunity", "001", f.agora + 2 * M, StageName="Fechada")
    f.sem_campo = "Motivo_da_Perda__c"
    f.agora += D
    tenta(rodar)
    f.sem_campo = None
    f.agora += D
    tenta(rodar)


TODOS = [primeira_carga, nada_mudou, alterado, apagado, transacao_longa, so_sistema, queda_na_leitura, queda_antes_da_marca, duas_ao_mesmo_tempo, campo_apagado]


def esperado(f):
    return {x["Id"]: (x["StageName"], x["OwnerId"], x["IsDeleted"]) for x in f._atuais("Opportunity")}
