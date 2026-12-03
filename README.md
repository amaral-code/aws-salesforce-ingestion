# Ingestão Salesforce → S3 com Lambda · NovaTech

[![CI](https://github.com/amaral-code/aws-salesforce-ingestion/actions/workflows/ci.yml/badge.svg)](https://github.com/amaral-code/aws-salesforce-ingestion/actions/workflows/ci.yml) [![Release](https://github.com/amaral-code/aws-salesforce-ingestion/actions/workflows/release.yml/badge.svg)](https://github.com/amaral-code/aws-salesforce-ingestion/actions/workflows/release.yml)

[English below](#english)

Uma função Lambda que copia, todo dia, as oportunidades e os leads que mudaram no Salesforce para Parquet no S3. Dados sintéticos; a NovaTech é fictícia. É o projeto 05 da série.

> **Funcionando na AWS desde 03/12/2026**, lendo uma org de desenvolvimento do Salesforce. A AWS dos testes é simulada (moto).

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

## Limites

- **Duas execuções seguidas, num dia só.** A carga diária com mudança de verdade e o custo real ainda não foram medidos.
- **O aplicativo do Salesforce roda com um usuário administrador.** Um usuário de integração, só de leitura, seria o certo.
- **O moto não confere tudo:** no Secrets Manager ele olha a ação, não o recurso. `s3:ListBucket` não tem teste; na AWS, a primeira execução, ainda sem marca, funcionou.
- **Transação com mais de 35 minutos** ainda seria perdida, e registro que sai da lixeira antes da leitura também.
- **A bronze repete linhas** de propósito. Quem consome precisa ficar com a última versão por `Id` (projeto 06).
- **Campo novo não entra sozinho:** precisa ir para a lista.

## CI/CD

| Workflow | Quando | O que faz |
| --- | --- | --- |
| CI | push e pull request | ruff, cfn-lint, 42 testes, pacote abaixo de 250 MB e carregado na imagem oficial da Lambda |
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

A Lambda function that copies changed Salesforce opportunities and leads to partitioned Parquet on S3 every day, for NovaTech, a fictional B2B SaaS. Project 05 of a series. **Live on AWS since 2026-12-03** (free plan, expected to last until June 2027), reading a Salesforce developer org; tests use a simulated AWS (moto).

**Problem.** "Ask for what changed since the last run" silently loses records.

**Solution.** `SystemModstamp` windows with a 5-minute lag and 30-minute overlap, `queryAll` for deletions, data written before the watermark, optimistic locking on the watermark, typed column list without personal data, least-privilege IAM, failure queue, error and silence alarms, and a US$ 5 budget alarm.

**Result.** In 10 scenarios the lake matches Salesforce in **10 of 10**, versus 4 of 10 for the naive load (I picked the scenarios to expose the difference; they say nothing about frequency). On real AWS every row matched the org: 1,902 opportunities and 6,376 leads, including 37 deleted ones, in 4.3 s and 207 MB; the second run read zero rows. The first scheduled run failed because the secret was not filled in yet, so this load was started by hand. The IAM policy is enforced in tests: the function stops if any of its four data permissions is removed. Seven deliberate code mutations were all caught. Not measured: cost and a daily load with real changes; transactions longer than 35 minutes would still be lost.

## Licença · License

MIT.
