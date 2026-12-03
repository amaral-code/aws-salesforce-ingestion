"""A carga que a maioria escreve primeiro, para comparar nos mesmos cenários."""
from datetime import datetime

from ingestao import destino
from ingestao.objetos import OBJETOS


def copiar(sf, s3, balde, objeto, agora: datetime):
    marca, _ = destino.ler_marca(s3, balde, objeto)
    s3.put_object(Bucket=balde, Key=f"estado/{objeto.lower()}.json", Body=f'{{"ate": "{agora.isoformat()}"}}')
    onde = f" WHERE LastModifiedDate > {marca:%Y-%m-%dT%H:%M:%SZ}" if marca else ""
    registros = sf.query_all_iter(f"SELECT {', '.join(OBJETOS[objeto])} FROM {objeto}{onde}")
    return {"linhas": destino.gravar_dados(s3, balde, objeto, registros, marca, agora, agora)}


