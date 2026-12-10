# Runbook

O que fazer quando a ingestão sai do esperado. A pilha se chama `novatech-ingestao`, em us-east-2. Os comandos usam a AWS CLI já autenticada; nenhum deles mostra o conteúdo do segredo.

## O alarme tocou

Dois alarmes podem tocar, e cada um tem uma causa diferente:

| Alarme | Quer dizer | Primeiro passo |
| --- | --- | --- |
| erro da função | houve pelo menos 1 erro na última hora. Depois de 3 tentativas (a primeira e mais 2), o evento vai para a fila SQS, que guarda por 14 dias | ler o log da última execução |
| silêncio | a função não foi **chamada** em 24 horas (sem dado conta como alarme) | ver se a agenda está ligada. Ele não pega execução que roda e falha: isso é o outro alarme |

```bash
aws logs tail /aws/lambda/<nome-da-funcao> --since 2d --region us-east-2
aws sqs get-queue-attributes --queue-url <fila> --attribute-names ApproximateNumberOfMessages --region us-east-2
```

O log tem uma linha JSON por objeto: `{"objeto": ..., "linhas": ..., "ate": ...}` quando deu certo e `{"objeto": ..., "erro": "<tipo>"}` quando não; erro da AWS leva também `"codigo"`. A **mensagem** do erro nunca vai para o log, porque pode repetir dado.

| Tipo do erro | Causa provável | O que fazer |
| --- | --- | --- |
| `ResourceNotFoundException`, `KeyError` no login | segredo vazio ou sem `consumer_key`, `consumer_secret`, `domain` | preencher o segredo no console (foi o que aconteceu na primeira execução agendada) |
| `SalesforceAuthenticationFailed` | aplicativo do Salesforce desligado, usuário de execução mudou | conferir o aplicativo conectado e o usuário em "Run As" |
| `SalesforceMalformedRequest` | campo da lista não existe mais, ou o usuário perdeu acesso a ele | ver qual campo; tirar da lista em `ingestao/objetos.py` ou devolver o acesso. É o cenário 10 |
| `ClientError` com `codigo` `PreconditionFailed` | duas execuções ao mesmo tempo; a segunda perdeu a marca | nada a desfazer: a outra gravou. Ver por que rodaram juntas |
| `ClientError` com `codigo` `AccessDenied` | a política da função mudou | comparar com `infra/template.yaml`; o teste de permissão mínima diz o que ela precisa |
| `ClientError` com `codigo` `NoSuchBucket` | o balde foi apagado ou a variável `BALDE` mudou | o balde tem `DeletionPolicy: Retain`; ver a pilha |
| `Task timed out` | volume acima do que cabe em 10 minutos | ver o tamanho da janela; dividir a carga (abaixo) |

## Reprocessar

A marca de cada objeto fica em `estado/<objeto>.json`, com o campo `ate`. Para reler um período:

1. Baixe a marca e guarde a cópia.
2. Grave uma marca com `ate` antes do período que quer reler.
3. Chame a função à mão: `aws lambda invoke --function-name <nome> --region us-east-2 saida.json`.

A bronze vai ter linhas repetidas: é esperado, quem lê fica com a última versão por `Id`. **Nunca apague arquivos da bronze** para "limpar" repetição: um arquivo apagado pode ser a única cópia de uma versão.

## Carga grande demais para uma execução

A Lambda tem no máximo 15 minutos (configurada com 10), 512 MB de memória e 512 MB de disco temporário, onde o Parquet é montado antes de subir. Para uma primeira carga muito grande, ou depois de dias parada, avance a marca em degraus: grave `ate` uma semana adiante por vez e chame a função a cada degrau. Se isso virar rotina, é hora de outra ferramenta (`docs/decisoes.md`, ferramenta de extração).

## Campo novo no Salesforce

Não entra sozinho. Acrescente o campo com o tipo em `ingestao/objetos.py`, rode os testes e implante. Os registros antigos só ganham o campo quando mudarem; para trazer todos, reprocesse desde o começo (marca vazia).

## Conferir o lago contra a org

```bash
python -m ferramentas.na_org <alias>     # mesma consulta da Lambda, num S3 simulado; só contagens
```

Compare as contagens com a última versão por `Id` no S3 real. Diferença em registro apagado costuma ser item que saiu da lixeira antes da leitura (limite conhecido).

## Custo

O template cria um orçamento de US$ 5 por mês, que avisa por e-mail ao passar de 50%. O que custa de verdade é o segredo (cerca de US$ 0,40 por mês); Lambda, S3, SQS e agenda ficam no nível gratuito com este volume.

## Desligar

```bash
aws scheduler update-schedule ... --state DISABLED    # para a agenda, mantém tudo
aws cloudformation delete-stack --stack-name novatech-ingestao --region us-east-2
```

O balde **fica** quando a pilha é apagada (`DeletionPolicy: Retain`), para o dado não sumir junto; apague-o à parte se for de propósito. O template recria o resto.
