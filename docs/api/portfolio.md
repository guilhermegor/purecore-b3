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
| `formula_id` | fórmula de risco: `1` a `12`, `13`, `15` a `18` ou `20` a `24` | `MP`, `ID_DA_FORMULA_DE_RISCO` |
| `risk_factors` | nome do cenário de cada termo da fórmula, pelo qualificador da B3; veja a tabela abaixo | `MP`, `ID_DO_QUALIFICADOR` |
| `multiplier` | multiplicador do contrato (`M`) | cadastro de instrumentos |
| `trading_unit` | unidade de apregoação ou valor nocional (`N`); nas fórmulas 10, 12 e 15, que não têm `N`, outro valor que não `1` levanta `ValueError` | cadastro de instrumentos |
| `daily_liquidity_limit` | máximo de contratos encerrados por dia | `LD`, `LIMITE_DE_LIQUIDEZ` |
| `minimum_closeout_day` | primeiro dia em que o contrato pode ser encerrado | `PG`, `PRAZO_MINIMO_PARA_ENCERRAMENTO` |
| `days_to_maturity` | dias úteis até o vencimento | |
| `near_maturity_days` | a partir de quantos dias o contrato conta como perto do vencimento | `PG`, `PRAZO_PARA_SUBCARTEIRA` |
| `optimized_closeout` | se a B3 encerra o contrato com a estratégia otimizada | tabela de parâmetros do modelo de risco |
| `start` | só nas fórmulas 13 e 18: se o swap já começou a valorizar (opcional) | |

O significado do qualificador **muda com a fórmula**. Leia a linha da fórmula do contrato.

!!! warning "Nas fórmulas 7, 9 e 17, o `0` é um fator, e não um preço"
    O arquivo `MP` chama o `0` de "Ativo-objeto" também nessas três, mas nelas ele é o fator do cupom, que
    **divide** o preço. Passar ali um preço dá uma margem errada **sem aviso**: o pacote só recusa zero e
    negativo, e não tem como separar um fator de um preço sem adivinhar. O mesmo vale para o `5` e o `7` da
    fórmula 15.

"Fator" é a taxa para o prazo do contrato, como `1,0133`. Uma taxa (`0,0133`) no lugar do fator também
não é percebida.

| Fórmula | O que passar em cada qualificador |
|---------|-----------------------------------|
| 1 | `0` preço à vista; `1` fator de juro; `2` fator de custo de carregamento |
| 2, 3 | `0` preço à vista da moeda; `1` fator de juro; `2` fator de carregamento; `3` câmbio auxiliar; `5` fator de spread |
| 4 ¹ | `0` preço à vista do ouro; `1` fator de juro |
| 5 | `0` preço à vista do título; `2` fator de carregamento; `3` câmbio auxiliar |
| 6 | `1` fator de juro; `9` índice DI |
| 7 | `0` **fator** do cupom cambial; `3` câmbio auxiliar; `9` índice DI |
| 8 | `0` preço à vista; `1` fator de juro; `2` fator de carregamento |
| 9 | `0` **fator** do cupom de inflação; `6` índice de inflação pró-rata; `9` índice DI |
| 10 | `7` preço da curva forward |
| 11 | `3` câmbio auxiliar; `7` preço da curva forward |
| 12 ¹ | `5` fator de spread; `7` preço da curva forward |
| 15 | `3` câmbio auxiliar; `5` **nível do índice** à vista; `7` **fator** da curva forward |
| 16 | `1` fator de juro; `5` fator de spread; `9` índice DI; `10` índice do spread |
| 17 | `0` **fator** do cupom cambial; `3` câmbio auxiliar; `5` fator de spread; `9` índice DI; `10` índice do spread |
| 20 | `3` reais por dólar; `7` preço da curva forward; `8` moeda do contrato por dólar |
| 21 ¹, 22 | `0` preço à vista; `1` fator de juro; `2` fator de carregamento; `7` valor da curva forward |
| 23 | `1` fator de juro da moeda do contrato; `3` e `8` câmbios que se **multiplicam**; `-1` fator de um dia |
| 24 | `1` fator de juro da moeda do contrato; `3` reais por dólar; `8` moeda do contrato por dólar; `-1` fator de um dia |
| 13 | `0` **fator** do cupom cambial; `3` câmbio auxiliar; `9` índice DI ¹ |
| 18, já valorizando | `0` **fator** do cupom cambial; `3` câmbio auxiliar; `5` fator de spread; `9` índice DI; `10` índice do spread |
| 18, antes | `0` e `5` os mesmos fatores; `3` câmbio auxiliar; `-2` e `-3` fatores do cupom e do spread para o prazo até o início |

O `-1`, o fator de um dia (`1 + i_ov`), é um número do pacote: a B3 não dá qualificador a ele.

¹ Qualificadores **inferidos**: nenhum grupo do arquivo `MP` usa essas fórmulas. Veja
[Decisões](../decisions.md#os-qualificadores-de-cada-formula-vem-do-arquivo-mp). A fórmula 4 segue só a
versão 1.19 do documento.

## `AccrualStarted` e `AccrualPending`

Dizem em que ramo está um swap das fórmulas 13 ou 18. `AccrualStarted()` não tem campos: o swap já
valoriza (`T0 < 0`). `AccrualPending` é o swap que ainda não começou (`T0 >= 0`), só na 18:

| Campo | Descrição |
|-------|-----------|
| `auction_factor` | o `c_start`: cupom negociado no leilão, em **fator** para o prazo do início ao vencimento, como `1.05` |
| `sessions_to_start` | **pregões** da B3 até o início da valorização; não é o `T0`, que conta dias úteis |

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
