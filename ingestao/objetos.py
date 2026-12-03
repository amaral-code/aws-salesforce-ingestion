"""Campos copiados, com tipo. Sem dado pessoal e sem campo de fórmula (muda sem mexer no SystemModstamp)."""
from datetime import UTC, date, datetime

import pyarrow as pa

HORA = pa.timestamp("ms", tz="UTC")
COMUNS = {"Id": pa.string(), "IsDeleted": pa.bool_(), "CreatedDate": HORA, "LastModifiedDate": HORA, "SystemModstamp": HORA, "OwnerId": pa.string(),
          "ID_NovaTech__c": pa.string()}
OBJETOS = {
    "Opportunity": COMUNS | {"AccountId": pa.string(), "CampaignId": pa.string(), "StageName": pa.string(), "Amount": pa.float64(), "Probability": pa.float64(),
                             "CloseDate": pa.date32(), "Type": pa.string(), "LeadSource": pa.string(), "IsClosed": pa.bool_(), "IsWon": pa.bool_(),
                             "Motivo_da_Perda__c": pa.string(), "Entrou_na_Etapa_em__c": pa.date32()},
    "Lead": COMUNS | {"Status": pa.string(), "LeadSource": pa.string(), "Industry": pa.string(), "IsConverted": pa.bool_(), "ConvertedDate": pa.date32(),
                      "ConvertedAccountId": pa.string(), "ConvertedOpportunityId": pa.string(), "Porte_da_Empresa__c": pa.string(),
                      "Score_do_Lead__c": pa.float64(), "Visitas_ao_Site__c": pa.float64(), "Emails_Abertos__c": pa.float64(),
                      "Participou_de_Webinar__c": pa.bool_(), "Pediu_Demonstracao__c": pa.bool_()},
}


def esquema(objeto: str) -> pa.Schema:
    return pa.schema([*OBJETOS[objeto].items(), ("_extraido_em", HORA)])


def converter(valor, tipo):
    if valor is None:
        return None
    if tipo == HORA:
        return datetime.strptime(valor, "%Y-%m-%dT%H:%M:%S.%f%z").astimezone(UTC)
    if tipo == pa.date32():
        return date.fromisoformat(valor)
    if tipo == pa.float64():
        return float(valor)
    # um texto onde se espera sim/não é erro de contrato: melhor falhar que adivinhar
    if not isinstance(valor, bool if tipo == pa.bool_() else str):
        raise TypeError(f"{valor.__class__.__name__} no lugar de {tipo}")
    return valor
