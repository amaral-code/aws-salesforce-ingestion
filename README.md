# Ingestão Salesforce → S3 com Lambda · NovaTech

[![CI](https://github.com/amaral-code/aws-salesforce-ingestion/actions/workflows/ci.yml/badge.svg)](https://github.com/amaral-code/aws-salesforce-ingestion/actions/workflows/ci.yml) [![Release](https://github.com/amaral-code/aws-salesforce-ingestion/actions/workflows/release.yml/badge.svg)](https://github.com/amaral-code/aws-salesforce-ingestion/actions/workflows/release.yml)

[English below](#english)

Uma função Lambda que copia, todo dia, as oportunidades e os leads que mudaram no Salesforce para Parquet no S3. Dados sintéticos; a NovaTech é fictícia. É o projeto 05 da série.

> **Nunca rodou na AWS de verdade.** A AWS dos testes é simulada (moto). O Salesforce foi lido de verdade uma vez, numa org de desenvolvimento.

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

**2. Leitura da org de verdade** (Salesforce real, S3 simulado), em 03/12/2026:

| Objeto | Linhas no Parquet | Na org | Apagados | Tamanho |
| --- | ---: | ---: | ---: | ---: |
| Opportunity | 1.902 | 1.902 | 8 | 35 KB |
| Lead | 6.376 | 6.376 | 29 | 69 KB |

A segunda volta leu zero linhas. Quem usa a consulta comum não veria os 37 apagados.

**3. Permissão mínima testada.** A política do template é aplicada na AWS simulada: a função roda com ela e para quando se tira qualquer um dos quatro acessos a dados. Apagar, ler a bronze, gravar fora da pasta e gravar em outro balde são recusados.

**4. Os testes pegam defeito.** Sete alterações propositais no código (tirar a sobreposição, a lixeira, o `If-Match`...) foram feitas uma a uma, e os testes falharam em todas.

## Limites

- **AWS simulada.** Custo, tempo na Lambda e a implantação do template não foram medidos. O `cfn-lint` aprova o template, mas isso não é implantar.
- **O `simple-salesforce` só falou com um Salesforce falso.** Na leitura da org, quem consultou foi a CLI, para este código nunca ver o token.
- **O moto não confere tudo:** no Secrets Manager ele olha a ação, não o recurso. E `s3:ListBucket`, que na AWS evita um 403 na primeira execução, não tem teste.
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

A Lambda function that copies changed Salesforce opportunities and leads to partitioned Parquet on S3 every day, for NovaTech, a fictional B2B SaaS. Project 05 of a series. **It has never run on real AWS:** tests use a simulated AWS (moto); Salesforce was read for real once, from a developer org.

**Problem.** "Ask for what changed since the last run" silently loses records.

**Solution.** `SystemModstamp` windows with a 5-minute lag and 30-minute overlap, `queryAll` for deletions, data written before the watermark, optimistic locking on the watermark, typed column list without personal data, least-privilege IAM, failure queue, error and silence alarms, and a US$ 5 budget alarm.

**Result.** In 10 scenarios the lake matches Salesforce in **10 of 10**, versus 4 of 10 for the naive load (I picked the scenarios to expose the difference; they say nothing about frequency). Reading the real org matched exactly: 1,902 opportunities and 6,376 leads, including 37 deleted ones, and zero rows on the second run. The IAM policy is enforced in tests: the function stops if any of its four data permissions is removed. Seven deliberate code mutations were all caught. Not measured: cost, Lambda duration and actual deployment; transactions longer than 35 minutes would still be lost.

## Licença · License

MIT.
