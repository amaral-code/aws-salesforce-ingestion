"""Até quanto a Lambda de 512 MB e 600 s aguenta, antes de precisar de outra ferramenta?

Mede a parte que é desta função: converter os registros que o Salesforce devolve,
escrever o Parquet em lotes de 2.000 e subir para o S3 (simulado pelo moto). Cada
tamanho roda num processo novo, e a memória é o pico do processo inteiro, como a
Lambda cobra e mata.

A rede e o Salesforce ficam de fora: na AWS, 8.278 linhas levaram 4,3 s ao todo, e
a conta que junta as duas partes está no README.

    python experimentos/capacidade.py        # grava resultados/capacidade.csv
"""
import csv
import json
import random
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
TAMANHOS = [0, 10_000, 50_000, 200_000, 500_000, 1_000_000]


def pico_memoria() -> int:
    """Pico de memória do processo, em bytes."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Contadores(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

        c = Contadores()
        c.cb = ctypes.sizeof(c)
        k32 = ctypes.WinDLL("kernel32")
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Contadores), wintypes.DWORD]
        if not k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb):
            raise OSError("GetProcessMemoryInfo falhou")
        return c.PeakWorkingSetSize
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024



def registros(n: int):
    """Oportunidades no formato do JSON do Salesforce, geradas aos poucos, como a paginação entrega."""
    rnd, base = random.Random(42), datetime(2026, 1, 1, tzinfo=UTC)
    etapas = ["Prospecção", "Qualificação", "Proposta", "Negociação", "Fechada Ganha", "Fechada Perdida"]
    t = lambda d: d.strftime("%Y-%m-%dT%H:%M:%S.000+0000")
    for i in range(n):
        quando = base + timedelta(seconds=i * 7)
        etapa = rnd.choice(etapas)
        yield {"attributes": {"type": "Opportunity"}, "Id": f"006{i:015d}", "IsDeleted": rnd.random() < 0.005,
               "CreatedDate": t(quando), "LastModifiedDate": t(quando), "SystemModstamp": t(quando),
               "OwnerId": f"005{rnd.randrange(15):015d}", "ID_NovaTech__c": f"OPP-{i:07d}",
               "AccountId": f"001{rnd.randrange(n // 2 + 1):015d}", "CampaignId": None, "StageName": etapa,
               "Amount": round(rnd.uniform(2_000, 90_000), 2), "Probability": float(rnd.choice([10, 20, 50, 70, 100, 0])),
               "CloseDate": (quando + timedelta(days=30)).date().isoformat(), "Type": "Novo negócio",
               "LeadSource": "Google Ads", "IsClosed": etapa.startswith("Fechada"), "IsWon": etapa == "Fechada Ganha",
               "Motivo_da_Perda__c": "Preço" if etapa == "Fechada Perdida" else None,
               "Entrou_na_Etapa_em__c": quando.date().isoformat()}


def medir(n: int) -> dict:
    import boto3
    from moto import mock_aws

    from ingestao import destino
    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-2")
        s3.create_bucket(Bucket="lago", CreateBucketConfiguration={"LocationConstraint": "us-east-2"})
        agora = datetime(2026, 12, 10, 6, tzinfo=UTC)
        inicio = time.perf_counter()
        linhas = destino.gravar_dados(s3, "lago", "Opportunity", registros(n), None, agora, agora)
        segundos = time.perf_counter() - inicio
        objs = s3.list_objects_v2(Bucket="lago").get("Contents", [])
    return {"linhas": linhas, "segundos": round(segundos, 2), "pico_mb": round(pico_memoria() / 2**20),
            "parquet_mb": round(sum(o["Size"] for o in objs) / 2**20, 2)}


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == "--um":
        print(json.dumps(medir(int(sys.argv[2]))))
        return
    linhas = []
    for n in TAMANHOS:
        saida = subprocess.run([sys.executable, __file__, "--um", str(n)], capture_output=True, text=True, cwd=RAIZ,
                               env={**__import__("os").environ, "PYTHONPATH": str(RAIZ),
                                    "AWS_ACCESS_KEY_ID": "teste", "AWS_SECRET_ACCESS_KEY": "teste"})
        if saida.returncode:
            raise SystemExit(saida.stderr[-2000:])
        r = json.loads(saida.stdout.strip().splitlines()[-1])
        r["linhas_por_segundo"] = round(n / r["segundos"]) if n else 0
        linhas.append(r)
        print(r, file=sys.stderr)
    (RAIZ / "resultados").mkdir(exist_ok=True)
    with open(RAIZ / "resultados/capacidade.csv", "w", newline="\n", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(linhas)


if __name__ == "__main__":
    main()
