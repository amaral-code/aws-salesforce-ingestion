# Decisões e cenários

Escritos antes do código.

| Decisão | Motivo |
| --- | --- |
| Filtrar por `SystemModstamp`, e não por `LastModifiedDate` | muda também quando o próprio Salesforce altera o registro |
| `queryAll`, com `IsDeleted` | registro apagado não volta numa consulta comum: o lago ficaria com ele para sempre |
| Janela fechada: termina 5 minutos antes da execução | o registro recente pode ainda estar sendo gravado |
| Começar 30 minutos antes do fim da janela anterior | a hora do registro é a da gravação, e a transação longa só aparece depois |
| Dado primeiro, marca depois | uma queda repete linhas, nunca perde |
| Marca gravada só se ninguém a mudou (`If-Match`) | duas execuções ao mesmo tempo não podem fazer a marca voltar |
| Lista fixa de campos, com tipo | campo novo não muda o arquivo; campo apagado falha alto |
| Lead sem nome, e-mail, telefone e empresa | o lago não precisa de dado pessoal para contar leads |
| Campo de fórmula fica de fora | ele muda sem mexer no `SystemModstamp`: a cópia envelheceria sem aviso |
| Um objeto que falha não para o outro | no fim a função falha, e o alarme toca |

A bronze guarda todas as versões, com repetição. A versão atual é a de maior `SystemModstamp` por `Id`
(no empate, a da extração mais nova). Essa limpeza é da camada silver, do projeto 06.

## Alternativas e custo

As decisões acima são do *como*. Antes delas veio o *com quê*:

### Ferramenta de extração

| Alternativa | A favor | Contra |
| --- | --- | --- |
| Amazon AppFlow | conector pronto Salesforce → S3, incremental, sem código | cobra por execução e por GB transferido; janela, exclusão e campo do incremental ficam na configuração do conector, e os cenários 4 a 8 deixam de ser testáveis aqui |
| Fivetran ou Airbyte | dezenas de conectores, histórico e exclusão tratados | assinatura (Fivetran) ou um servidor para manter (Airbyte) para 2 objetos e 8 mil linhas |
| AWS Glue (job Spark ou Python shell) | escala para milhões e tem catálogo | partida lenta, cobrança mínima por DPU-minuto; é o próximo passo se o volume passar do que a Lambda aguenta (medido em `experimentos/capacidade.py`) |
| **Lambda com Python** (escolhida) | custo perto de zero, cada regra da janela testável, 1,5 s de partida | eu mantenho a lógica do incremental; a função tem 15 minutos e 10 GB no máximo |

### Como saber o que mudou

| Alternativa | A favor | Contra |
| --- | --- | --- |
| Change Data Capture (eventos) | quase em tempo real, sem consultar | precisa de um consumidor sempre ligado (projeto 22 faz isso), a retenção é de 3 dias e uma falha mais longa perde evento |
| Bulk API 2.0 | feita para milhões de linhas | job assíncrono, mais chamadas e mais espera para o volume de hoje |
| **SOQL por janela de `SystemModstamp`, todo dia** (escolhida) | simples de explicar e de refazer: a marca diz até onde se leu | atraso de até um dia; transação de mais de 35 minutos se perde |

### Agenda

EventBridge Scheduler às 3h de Brasília, uma vez por dia: os painéis são diários. De hora em hora custaria o mesmo e anteciparia o dado, mas multiplicaria por 24 as chamadas à API do Salesforce, que tem cota diária.

### Custo de cada escolha

- **Lambda:** o limite de 15 minutos e o disco temporário de 512 MB definem até onde ela vai; a medição está no README.
- **Bronze com repetição:** quem lê precisa ficar com a última versão por `Id`. Mais simples que um `MERGE` aqui, e o projeto 06 faz a limpeza.
- **Lista fixa de campos:** campo novo não entra sozinho, e campo apagado derruba o objeto (de propósito: falha alta, alarme).
- **Usuário administrador no aplicativo do Salesforce:** funciona, mas um usuário de integração só de leitura seria o certo. Ficou como limite.

## Cenários

Cada um roda contra uma AWS simulada (moto) e um Salesforce falso que responde à consulta de verdade. O mesmo
cenário roda numa carga **ingênua** (`LastModifiedDate` maior que a hora da última execução, consulta comum, marca antes do dado).

1. primeira carga, com mais de uma página
2. nada mudou
3. registro alterado
4. registro apagado
5. transação longa: gravada antes da execução, visível depois
6. alteração feita pelo sistema (só o `SystemModstamp` muda)
7. queda no meio da leitura
8. queda depois do arquivo e antes da marca
9. duas execuções ao mesmo tempo
10. campo apagado no Salesforce

Os cenários foram escolhidos por mim para mostrar onde a carga ingênua erra. Eles não dizem com que frequência isso acontece.

## Desvios

| O que aconteceu | Como apareceu | O que foi feito |
| --- | --- | --- |
| Campo apagado no Salesforce derrubava o dia inteiro | cenário 10 | o objeto com campo quebrado falha sozinho e o outro segue; a função termina com erro e o alarme toca |
| A primeira execução agendada, às 3h de 03/12, falhou | alarme de erro e fila | o segredo foi preenchido minutos depois; a carga conferida foi chamada à mão |
| Conflito de marca, permissão negada e balde sumido apareciam iguais no log | teste de 10/12/2026 | o log leva o código da AWS, sem a mensagem |
| A capacidade nunca tinha sido medida | revisão de 10/12/2026 | `experimentos/capacidade.py`: 227 MB com 1 milhão de linhas; o limite é o tempo do Salesforce, perto de 1,1 milhão por execução |
