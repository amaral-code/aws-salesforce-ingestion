"""Qual pedaço do tempo esta execução lê."""
from datetime import datetime, timedelta

FOLGA = timedelta(minutes=5)
SOBREPOSICAO = timedelta(minutes=30)


def janela(marca: datetime | None, agora: datetime) -> tuple[datetime | None, datetime]:
    fim = (agora - FOLGA).replace(microsecond=0)
    if marca is not None and fim <= marca:
        raise ValueError(f"a marca ({marca:%Y-%m-%dT%H:%M:%SZ}) já passou desta janela")
    return (marca - SOBREPOSICAO if marca else None), fim


def soql(objeto: str, campos: list[str], de: datetime | None, ate: datetime) -> str:
    h = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")
    inicio = f"SystemModstamp > {h(de)} AND " if de else ""
    return f"SELECT {', '.join(campos)} FROM {objeto} WHERE {inicio}SystemModstamp <= {h(ate)} ORDER BY SystemModstamp, Id"
