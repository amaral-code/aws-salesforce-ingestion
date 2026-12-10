# Ingestão Salesforce → S3 com Lambda · NovaTech

[![CI](https://github.com/amaral-code/aws-salesforce-ingestion/actions/workflows/ci.yml/badge.svg)](https://github.com/amaral-code/aws-salesforce-ingestion/actions/workflows/ci.yml) [![Release](https://github.com/amaral-code/aws-salesforce-ingestion/actions/workflows/release.yml/badge.svg)](https://github.com/amaral-code/aws-salesforce-ingestion/actions/workflows/release.yml)

[English below](#english)

**A cópia diária do Salesforce para o lago de dados na AWS, que não perde registro sem avisar.** Uma Lambda lê as oportunidades e os leads que mudaram, inclusive os apagados, e grava Parquet no S3 particionado por dia, com permissão mínima, alarme de erro, alarme de silêncio e orçamento. Dados sintéticos; a NovaTech é fictícia.

> **Funcionando na AWS desde 03/12/2026**, em us-east-2, lendo a org de desenvolvimento do Salesforce dos projetos 02 a 04. A AWS dos testes é simulada (moto).

## Como explicar em 1 minuto

1. **Problema:** "copiar o que mudou desde a última vez" perde registro sem dar erro: o apagado some, a mudança feita pelo sistema não aparece, a transação longa chega depois da hora.
2. **Decisão:** uma Lambda em Python, e não AppFlow, Fivetran ou Glue, porque o volume é pequeno e cada regra da janela precisa ser testável. Janela por `SystemModstamp` com folga e sobreposição, `queryAll` para os apagados, **dado antes da marca** e marca com `If-Match`.
3. **Engenharia:** CloudFormation com 9 serviços, política mínima testada, 45 testes sem conta na AWS, pacote testado na imagem oficial da Lambda.
4. **Prova:** 10 de 10 cenários contra 4 de 10 da carga ingênua; na AWS, 8.278 linhas iguais à org, 37 apagadas incluídas, em 4,3 s; a capacidade medida chega a 1 milhão de linhas com 227 MB.
5. **O que deu errado:** a primeira execução agendada falhou porque o segredo estava vazio, e o alarme tocou como devia. E o log, feito para não vazar dado, escrevia só `ClientError`: conflito de marca, permissão negada e balde sumido eram a mesma linha para quem estava de plantão.

## Onde ele entra

```mermaid
flowchart LR
    ORG["Salesforce<br/>org dos projetos 02 a 04"] -->|"SOQL queryAll<br/>todo dia às 3h"| L["05 Lambda<br/>esta ingestão"]
    L --> B[("S3 bronze<br/>Parquet por dia")]
    B -. "mesmo formato" .-> D["06 lago de dados<br/>Glue e Athena, silver:<br/>última versão por Id"]
    ORG -->|"CDC, tempo real"| R["22 eventos"]
```

## O que rodou e onde

| Peça | Ferramenta | Onde roda | Por quê |
| --- | --- | --- | --- |
| Extração | Lambda Python 3.13, simple-salesforce, client credentials | AWS us-east-2 | custo perto de zero, partida de 1,5 s |
| Agenda | EventBridge Scheduler, 3h de Brasília | AWS | os painéis são diários |
| Armazenamento | S3, Parquet zstd, `bronze/salesforce/<objeto>/data=AAAA-MM-DD/` | AWS | barato, colunar, particionado para o projeto 06 |
| Estado | `estado/<objeto>.json` no S3, gravado com `If-Match` | AWS | duas execuções não fazem a marca voltar |
| Segredo | Secrets Manager | AWS | a credencial do Salesforce não fica no código nem na variável |
| Falha | 2 novas tentativas, fila SQS, alarme de erro, alarme de silêncio, e-mail (SNS) | AWS | ninguém precisa olhar para saber que parou |
| Custo | AWS Budgets, US$ 5 por mês | AWS | aviso antes de virar conta |
| Infraestrutura | CloudFormation, cfn-lint | git | tudo recriável |
| Testes | pytest, moto, Salesforce falso, política IAM aplicada | CI Linux | 45 testes sem conta nenhuma |

## Problema

Copiar só o que mudou parece simples: guardar a hora da última execução e pedir o que veio depois. Essa versão perde registro sem dar erro, e ninguém percebe até o número do painel não bater.

## Solução

```
EventBridge (3h, Brasília) → Lambda → Salesforce (SOQL, queryAll)
                               ├→ S3 bronze/salesforce/<objeto>/data=AAAA-MM-DD/*.parquet
                               ├→ S3 estado/<objeto>.json  (até onde já leu)
                               └→ falhou: fila SQS, alarme e e-mail
```

| Decisão | Motivo |
| --- | --- |
| `SystemModstamp`, e não `LastModifiedDate` | pega também a mudança feita pelo sistema |
| `queryAll` | registro apagado precisa chegar como apagado |
| fim 5 minutos antes, começo 30 minutos antes da marca | transação longa aparece depois da hora que carrega |
| dado primeiro, marca depois | queda repete linhas, nunca perde |
| marca gravada com `If-Match` | duas execuções não fazem a marca voltar |
| lista fixa de campos com tipo, sem dado pessoal | contrato claro, e o lago não guarda nome, e-mail nem telefone de lead |

As [decisões e os cenários](docs/decisoes.md) foram escritos antes do código.

## No ar

| | |
| --- | --- |
| Serviços da AWS | Lambda, S3, EventBridge Scheduler, Secrets Manager, SQS, SNS, CloudWatch, Budgets e CloudFormation |
| Região | us-east-2 |
| Estado em 03/12/2026 | a agenda diária das 3h está ligada; a carga já conferida foi chamada à mão |
| Até quando | plano gratuito da AWS, que termina em junho de 2027 (antes, se o crédito acabar); depois a conta fecha, e os templates recriam tudo |

## Resultado

**1. Dez cenários, contra a carga ingênua.** Depois de cada um, a última versão no lago precisa ser igual à do Salesforce:

| Cenário | Carga ingênua | Esta |
| --- | --- | --- |
| primeira carga, 3 páginas | certo | certo |
| nada mudou | certo | certo |
| registro alterado | certo | certo |
| registro apagado | **continua no lago** | certo |
| transação longa | **perde a mudança** | certo |
| mudança feita pelo sistema | **perde a mudança** | certo |
| queda no meio da leitura | **perde a carga** | certo |
| queda entre as duas gravações | **perde a carga** | certo |
| duas execuções ao mesmo tempo | certo | certo |
| campo apagado no Salesforce | **perde o dia** | certo, depois do conserto |
| **Total** | **4 de 10** | **10 de 10** |

Fui eu que escolhi os cenários, e para mostrar a diferença: a tabela não diz com que frequência eles acontecem.

**2. Na AWS de verdade**, em us-east-2. Cada linha do S3 foi comparada com a org pelo `Id`, etapa ou status, valor e marca de apagado:

| Objeto | Linhas no S3 | Iguais à org | Apagados | Tamanho |
| --- | ---: | ---: | ---: | ---: |
| Opportunity | 1.902 | 1.902 | 8 | 35 KB |
| Lead | 6.376 | 6.376 | 29 | 69 KB |

Quem usa a consulta comum não veria os 37 apagados.

| O quê | Medido |
| --- | --- |
| Primeira carga, 8.278 linhas | 4,3 s |
| Segunda, sem mudança | 0,8 s e zero linhas |
| Memória | 207 MB de 512 MB |
| Partida a frio, pacote de 194 MB | 1,5 s |
| Sem o segredo, de propósito | 3 tentativas, mensagem na fila em menos de 3 minutos, alarme tocou |

A primeira execução agendada, às 3h, também falhou assim: o segredo só foi preenchido minutos depois. A carga acima foi chamada à mão.

**3. Permissão mínima testada.** A política do template é aplicada na AWS simulada: a função roda com ela e para quando se tira qualquer um dos quatro acessos a dados. Apagar, ler a bronze, gravar fora da pasta e gravar em outro balde são recusados.

**4. Os testes pegam defeito.** Sete alterações propositais no código (tirar a sobreposição, a lixeira, o `If-Match`...) foram feitas uma a uma, e os testes falharam em todas.

**5. Até onde ela vai.** [`experimentos/capacidade.py`](experimentos/capacidade.py) mede a parte que é desta função (converter, escrever o Parquet em lotes de 2.000 e subir), cada tamanho num processo novo ([`resultados/capacidade.csv`](resultados/capacidade.csv)):

| Linhas | Tempo | Pico de memória | Parquet |
| ---: | ---: | ---: | ---: |
| 10 mil | 1,2 s | 107 MB | 0,3 MB |
| 200 mil | 24 s | 159 MB | 5,4 MB |
| 1 milhão | 120 s | **227 MB** de 512 | 27 MB |

A memória quase não cresce, porque o lote segura. Na AWS, a execução inteira fez cerca de 1.900 linhas por segundo, e esta parte faz 8.400: **o Salesforce é quase 80% do tempo**, e é ele que limita uma execução de 10 minutos a cerca de **1,1 milhão de linhas** (estimativa, a partir de uma carga de 8 mil). A NovaTech muda algumas centenas por dia. Passando disso, os degraus do [runbook](docs/runbook.md) ou outra ferramenta ([decisões](docs/decisoes.md)).

**6. O contrato ainda vale.** Em 10/12/2026, a mesma consulta da Lambda contra a org (`python -m ferramentas.na_org`) devolveu 1.902 oportunidades e 6.376 leads, com 8 e 29 apagados, e zero linhas na segunda volta: os projetos 02 a 04 mudaram permissões e campos na org, e nenhum campo da lista sumiu.

## Falhas e achados

| Achado | Como apareceu | O que foi feito |
| --- | --- | --- |
| A carga ingênua erra 6 de 10 cenários | `tests/test_cenarios.py` | as regras da tabela de decisões; 10 de 10 |
| Campo apagado no Salesforce derrubava o dia | cenário 10 | o objeto quebrado falha sozinho; o outro segue e o alarme toca |
| A primeira execução agendada falhou | alarme e fila, 03/12 às 3h | o segredo estava vazio; preenchido, a carga foi chamada à mão |
| **O log não distinguia as falhas da AWS** | teste de 10/12/2026, registrado antes do conserto | o log leva o código (`PreconditionFailed`, `AccessDenied`, `NoSuchBucket`) e continua sem a mensagem |
| Sete alterações propositais no código | mutação manual | os testes falharam em todas |

## Limites

- **As execuções diárias desde 03/12 não foram conferidas aqui:** a sessão da AWS CLI expirou, e entrar na conta é do dono. A carga diária com mudança de verdade e o custo real continuam sem medida.
- **O conserto do log está no git, não na AWS:** a função no ar é a de 03/12.
- **O aplicativo do Salesforce roda com um usuário administrador.** Um usuário de integração, só de leitura, seria o certo.
- **O moto não confere tudo:** no Secrets Manager ele olha a ação, não o recurso. `s3:ListBucket` não tem teste; na AWS, a primeira execução, ainda sem marca, funcionou.
- **Transação com mais de 35 minutos** ainda seria perdida, e registro que sai da lixeira antes da leitura também.
- **A bronze repete linhas** de propósito. Quem consome precisa ficar com a última versão por `Id` (projeto 06).
- **Campo novo não entra sozinho:** precisa ir para a lista.

## CI/CD

| Workflow | Quando | O que faz |
| --- | --- | --- |
| CI | push e pull request | ruff, cfn-lint, 45 testes, pacote abaixo de 250 MB e carregado na imagem oficial da Lambda |
| Release | tag `v*` | testa de novo, monta o `lambda.zip` e publica a release; não implanta |
| Dependabot | todo mês | pull request de dependências, testado pelo CI |

## Como usar

```bash
python -m venv .venv
source .venv/Scripts/activate        # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q                            # não usa conta nenhuma
python -m ferramentas.na_org <alias> # lê a org da CLI, só leitura
```

Para implantar, com a AWS CLI (**gera custo**: o segredo custa cerca de US$ 0,40 por mês):

```bash
bash ferramentas/empacotar.sh
aws cloudformation package --template-file infra/template.yaml --s3-bucket <balde> --output-template-file pronto.yaml
aws cloudformation deploy --template-file pronto.yaml --stack-name novatech-ingestao --capabilities CAPABILITY_IAM --parameter-overrides EmailDoAlarme=<email>
```

Depois, preencha o segredo no console com `consumer_key`, `consumer_secret` e `domain` de um aplicativo do Salesforce (client credentials). O template já cria o alarme de orçamento de US$ 5.

---

## English

**A daily copy of Salesforce into the AWS data lake that does not lose records silently.** A Lambda reads changed opportunities and leads, deleted ones included, and writes day-partitioned Parquet to S3, with least-privilege IAM, error and silence alarms and a budget. Synthetic data; NovaTech is fictional. **Live on AWS since 2026-12-03** (us-east-2); tests use a simulated AWS (moto).

**The one-minute version.**
1. **Problem:** "copy what changed since last time" silently loses records: deletions vanish, system-made changes do not show, long transactions arrive after the cut-off.
2. **Decision:** a Python Lambda rather than AppFlow, Fivetran or Glue, because the volume is small and every window rule must be testable. `SystemModstamp` windows with lag and overlap, `queryAll` for deletions, **data before watermark**, and an `If-Match` watermark.
3. **Engineering:** CloudFormation with 9 services, an enforced least-privilege policy, 45 tests without an AWS account, package tested on the official Lambda image.
4. **Proof:** 10 of 10 scenarios vs 4 of 10 for the naive load; on AWS, 8,278 rows equal to the org, 37 deletions included, in 4.3 s; measured capacity of 1 million rows at 227 MB.
5. **What went wrong:** the first scheduled run failed because the secret was empty, and the alarm fired as designed. And the log, built not to leak data, only wrote `ClientError`: a watermark conflict, a denied permission and a missing bucket looked identical to whoever was on call. It now logs the AWS error code, never the message.

**Capacity** ([`resultados/capacidade.csv`](resultados/capacidade.csv)): peak memory grows from 99 MB to 227 MB at 1 million rows; conversion and Parquet run at about 8,400 rows/s, while the whole run on AWS did about 1,900/s, so Salesforce is roughly 80% of the time and caps a 10-minute run at about 1.1 million rows (an estimate from an 8k-row load).

**Limits:** the daily runs since 2026-12-03 were not checked in this review (the AWS CLI session had expired, and signing in is the owner's call); the log fix is in git, not yet deployed; the Salesforce app runs as an admin, not a read-only integration user; transactions over 35 minutes would still be lost; the bronze layer repeats rows by design; new fields must be added to the list.

Decisions with rejected alternatives: [`docs/decisoes.md`](docs/decisoes.md). Runbook: [`docs/runbook.md`](docs/runbook.md) (both in Portuguese).

## Licença · License

MIT.
