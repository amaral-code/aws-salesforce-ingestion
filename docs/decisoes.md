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
