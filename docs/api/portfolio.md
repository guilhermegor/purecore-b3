# **Tipos**

O que entra no cálculo e o que sai dele. Importe direto de `purecore_b3`. Todos são imutáveis, e um
campo de outro tipo levanta `TypeError`. `Future` e `Scenarios` guardam uma cópia do que recebem: mudar
o dicionário ou a matriz depois não altera o objeto.

> **Veja também:** [`core0`](core0.md) · [Exemplos](../examples.md)

---

## `Future`

Um contrato futuro. Todos os campos são obrigatórios e nomeados. A coluna da direita diz onde a B3
publica o dado.

| Campo | Descrição | Arquivo da B3 |
|-------|-----------|---------------|
| `symbol` | código de negociação, como `DOLG27` | |
| `formula_id` | fórmula de risco: `1` a `12`, `15` a `17` ou `20` a `24` | `MP`, `ID_DA_FORMULA_DE_RISCO` |
| `risk_factors` | nome do cenário de cada termo da fórmula, pelo qualificador da B3 | `MP`, `ID_DO_QUALIFICADOR` |
| `multiplier` | multiplicador do contrato (`M`) | cadastro de instrumentos |
| `trading_unit` | unidade de apregoação ou valor nocional (`N`); nas fórmulas 10, 12 e 15, que não têm `N`, outro valor que não `1` levanta `ValueError` | cadastro de instrumentos |
| `daily_liquidity_limit` | máximo de contratos encerrados por dia | `LD`, `LIMITE_DE_LIQUIDEZ` |
| `minimum_closeout_day` | primeiro dia em que o contrato pode ser encerrado | `PG`, `PRAZO_MINIMO_PARA_ENCERRAMENTO` |
| `days_to_maturity` | dias úteis até o vencimento | |
| `near_maturity_days` | a partir de quantos dias o contrato conta como perto do vencimento | `PG`, `PRAZO_PARA_SUBCARTEIRA` |
| `optimized_closeout` | se a B3 encerra o contrato com a estratégia otimizada | tabela de parâmetros do modelo de risco |

Qualificadores: `0` ativo-objeto, `1` taxa de juros, `2` custo de carregamento, `3` taxa de
câmbio auxiliar, `5` spread, `6` índice de inflação pró-rata, `7` curva forward, `8` valor à vista
da moeda contra o dólar, `9` índice à vista e `10` índice de spread. O `-1`, o fator de um dia, é do pacote: a B3 não dá
número a ele.

| Fórmula | Qualificadores |
|---------|----------------|
| 1, 8 | `0`, `1` e `2` |
| 2, 3 | `0`, `1`, `2`, `3` e `5` |
| 4 ¹ | `0` e `1` |
| 5 | `0`, `2` e `3` |
| 6 | `1` e `9` |
| 7 | `0`, `3` e `9` |
| 9 | `0`, `6` e `9` |
| 10 | `7` |
| 11 | `3` e `7` |
| 12 ¹ | `5` e `7` |
| 15 | `3`, `5` e `7` |
| 16 | `1`, `5`, `9` e `10` |
| 17 | `0`, `3`, `5`, `9` e `10` |
| 20 | `3`, `7` e `8` |
| 21 ¹, 22 | `0`, `1`, `2` e `7` |
| 23, 24 | `1`, `3`, `8` e `-1` |

¹ Qualificadores **inferidos**: nenhum grupo do arquivo `MP` usa essas fórmulas. Veja
[Decisões](../decisions.md#os-qualificadores-de-cada-formula-vem-do-arquivo-mp). A fórmula 4 segue só a
versão 1.19 do documento.

## `Position`

| Campo | Descrição |
|-------|-----------|
| `future` | o contrato |
| `quantity` | contratos: positivo para quem ganha quando o preço de ajuste sobe |

!!! warning "DI1"
    O preço de ajuste do DI1 é o PU. Quem ganha quando a **taxa** sobe, que o mercado chama de
    comprado em taxa, tem quantidade **negativa** aqui.

## `Scenarios`

`levels` tem uma matriz por fator de risco, todas do mesmo tamanho, com um cenário por linha. A
coluna 0 é o nível de hoje, e a coluna `t` é o nível em D+t. A mesma linha é o mesmo cenário em
todas as matrizes.

Os valores são **níveis**, não choques. Juro e custo de carregamento são fatores para o prazo que
falta até o vencimento, como `1.0133`, e não taxas anuais. `horizon` devolve o último dia.

Preencha todas as colunas, mesmo as que ficam depois do vencimento de um contrato: um fator de juro ou de
carregamento zero ou negativo levanta `ValueError`. Se ele já venceu, repita o último valor, que não entra na conta.

## `RiskResult`

Valores em reais, positivos ou zero, truncados em centavos.

| Campo | Descrição |
|-------|-----------|
| `risk` | margem exigida antes das garantias |
| `permanent_loss` | parte do risco que continua perdida no fim do encerramento |
| `transitory_loss` | parte do risco que é só falta temporária de caixa |
| `worst_scenario` | linha do cenário que dá esse risco, contada a partir de 0 |
| `left_out` | contratos perto do vencimento que ficaram fora da pior carteira |
