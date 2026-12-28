# **Tipos**

O que entra no cálculo e o que sai dele. Importe direto de `purecore_b3`. Todos são imutáveis, e um
campo de outro tipo levanta `TypeError`. `Future` e `Scenarios` guardam uma cópia do que recebem: mudar
o dicionário ou a matriz depois não altera o objeto.

> **Veja também:** [`core0`](core0.md) · [Exemplos](../examples.md)

---

## `Future`

Um contrato futuro. Todos os campos são nomeados, e só `closeout_group` é opcional. A coluna da direita diz onde a B3
publica o dado.

| Campo | Descrição | Arquivo da B3 |
|-------|-----------|---------------|
| `symbol` | código de negociação, como `DOLG27` | |
| `formula_id` | fórmula de risco: `1`, `6`, `8` ou `10` | `MP`, `ID_DA_FORMULA_DE_RISCO` |
| `risk_factors` | nome do cenário de cada termo da fórmula, pelo qualificador da B3 | `MP`, `ID_DO_QUALIFICADOR` |
| `multiplier` | multiplicador do contrato (`M`) | cadastro de instrumentos |
| `trading_unit` | unidade de apregoação ou valor nocional (`N`); `1` se a fórmula não tem | cadastro de instrumentos |
| `daily_liquidity_limit` | máximo de contratos encerrados por dia | `LD`, `LIMITE_DE_LIQUIDEZ` |
| `minimum_closeout_day` | primeiro dia em que o contrato pode ser encerrado | `PG`, `PRAZO_MINIMO_PARA_ENCERRAMENTO` |
| `days_to_maturity` | sessões de negociação até o vencimento, não dias úteis da taxa ([leitura](../decisions.md)) | arquivo de instrumentos, `WRKG_DAYS` |
| `near_maturity_days` | a partir de quantos dias o contrato conta como perto do vencimento; o calendário [não é conhecido](../decisions.md) | `PG`, `PRAZO_PARA_SUBCARTEIRA` |
| `optimized_closeout` | se a B3 encerra o contrato com a estratégia otimizada | tabela de parâmetros do modelo de risco |
| `closeout_group` | principal fator de risco (PFR) da estratégia otimizada, como `"USD"`; `None` se desconhecido | tabela de parâmetros do modelo de risco |

`closeout_group` é um rótulo livre: use o mesmo para contratos do mesmo PFR. Sem ele, o contrato é
tratado como se pudesse ser de qualquer grupo. Informá-lo num contrato sem `optimized_closeout`, ou em
branco, levanta `ValueError`.

Qualificadores: `0` ativo-objeto, `1` taxa de juros, `2` custo de carregamento, `7` curva forward e
`9` índice à vista.

| Fórmula | Qualificadores |
|---------|----------------|
| 1 e 8 | `0`, `1` e `2` |
| 6 | `1` e `9` |
| 10 | `7` |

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

O fator é achado pelo nome, e juro, custo de carregamento e preço forward dependem do prazo: **contratos com
vencimentos diferentes precisam de nomes diferentes**, ou um usa o fator do outro e a margem sai errada sem
aviso. Por exemplo, `"juro DOLG27"` e `"juro DOLH27"`; o preço à vista `"dólar"` é um só para os dois.

!!! warning "O prazo de cada dia é o do calendário"
    A coluna `t` é a `t`-ésima sessão de negociação da B3, e o prazo de uma taxa nessa coluna é contado
    em dias úteis a partir da data dessa sessão, não `prazo de hoje - t`. Depois de 23/12/2026, de D+1
    a D+10, já passaram 2, 3, 4, 6, 7, 8, 9, 10, 11 e 12 dias úteis, porque 24/12 e 31/12 não têm
    sessão. É uma leitura, que nenhum documento da B3 escreve, e o pacote não conhece o
    calendário. Ver [Decisões](../decisions.md).

Preencha todas as colunas, mesmo as que ficam depois do vencimento de um contrato: um fator de juro ou de
carregamento zero ou negativo levanta `ValueError`. No dia do vencimento o fator é `1`, porque não resta prazo, e essa coluna entra na conta. Depois do
vencimento, repita o último valor, que é lido mas não soma ao risco.

## `RiskResult`

Valores em reais, positivos ou zero, truncados em centavos.

| Campo | Descrição |
|-------|-----------|
| `risk` | margem exigida antes das garantias |
| `permanent_loss` | parte do risco que continua perdida no fim do encerramento |
| `transitory_loss` | parte do risco que é só falta temporária de caixa |
| `worst_scenario` | linha do cenário que dá esse risco, contada a partir de 0 |
| `left_out` | contratos perto do vencimento que ficaram fora da pior carteira |
