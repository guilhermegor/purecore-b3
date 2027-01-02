# **Tipos**

O que entra no cálculo e o que sai dele. Importe direto de `purecore_b3`. Todos são imutáveis, e um
campo de outro tipo levanta `TypeError`. `Future` e `Scenarios` guardam uma cópia do que recebem: mudar
o dicionário ou a matriz depois não altera o objeto.

> **Veja também:** [`core0`](core0.md) · [Exemplos](../examples.md)

---

## `Future`

Um contrato futuro. Todos os campos são nomeados, e só `closeout_group`, `daily_liquidity_limit_after_transition` e `start` são opcionais. A coluna da direita diz onde a B3
publica o dado.

| Campo | Descrição | Arquivo da B3 |
|-------|-----------|---------------|
| `symbol` | código de negociação, como `DOLG27` | |
| `formula_id` | fórmula de risco: `1` a `3`, `5` a `12`, `13`, `15` a `18` ou `20` a `24` | `MP`, `ID_DA_FORMULA_DE_RISCO` |
| `risk_factors` | nome do cenário de cada termo da fórmula, pelo qualificador da B3; veja a tabela abaixo | `MP`, `ID_DO_QUALIFICADOR` |
| `multiplier` | multiplicador do contrato (`M`) | cadastro de instrumentos |
| `trading_unit` | unidade de apregoação ou valor nocional (`N`); nas fórmulas 10, 12 e 15, que não têm `N`, outro valor que não `1` levanta `ValueError` | cadastro de instrumentos |
| `daily_liquidity_limit` | máximo de contratos encerrados por dia | `LD`, `LIMITE_DE_LIQUIDEZ` |
| `minimum_closeout_day` | primeiro dia em que o contrato pode ser encerrado | `PG`, `PRAZO_MINIMO_PARA_ENCERRAMENTO` |
| `days_to_maturity` | sessões de negociação até o vencimento, não dias úteis da taxa ([leitura](../decisions.md)); [`count_closeout_terms`](calendar.md) conta | arquivo de instrumentos, `WRKG_DAYS` |
| `near_maturity_days` | a partir de quantos dias o contrato conta como perto do vencimento. O pacote compara com as sessões; o calendário da B3 [não é conhecido](../decisions.md) | `PG`, `PRAZO_PARA_SUBCARTEIRA` |
| `optimized_closeout` | se a B3 encerra o contrato com a estratégia otimizada | tabela de parâmetros do modelo de risco |
| `start` | só nas fórmulas 13 e 18: se o swap já começou a valorizar; pode faltar no `Future`, mas sem ele o cálculo das duas levanta `UncoveredPositionError` | |
| `closeout_group` | principal fator de risco (PFR) da estratégia otimizada, como `"USD"`; `None` se desconhecido | tabela de parâmetros do modelo de risco |
| `liquidity_transition_day` | dia do encerramento, D+t, a partir do qual `daily_liquidity_limit` deixa de valer; obrigatório, e `None` afirma que vale em todos os dias | parâmetros do modelo de risco, item 18 |
| `daily_liquidity_limit_after_transition` | limite a partir desse dia; `None` se desconhecido | |
| `independent_factors` | qualificadores de `risk_factors` cujo fator é independente; obrigatório, e `frozenset()` afirma que não há nenhum | `MP`, `INDICADOR_FPR_INDEPENDENTE_MODELO_GENERICO` |
| `independent_set` | rótulo do conjunto independente do contrato; obrigatório, e `None` afirma que não há | `MP`, [onde ler](../usage.md#fatores-e-conjuntos-independentes) |

`liquidity_transition_day` é o número de dias até o 1º vencimento menos a transição da B3. No dia da
transição, ou depois dele, a conta dá zero ou negativo, que `Future` recusa: se o limite ainda não foi
atualizado, informe `1`. **Nunca use `None` para escapar do erro:** `None` afirma que o limite dado vale em
todos os dias. Contar os dias em sessões, com [`count_closeout_terms`](calendar.md), é a mesma
[leitura](../decisions.md) de `days_to_maturity`:

```python
from datetime import date

from purecore_b3.calendar import count_closeout_terms

# 1º vencimento do DOL, visto de 23/12/2026; a transição dele é de 1 dia
first = count_closeout_terms(date(2026, 12, 23), maturity=date(2027, 1, 4), last_day=1)
transition_day = max(first.trading_sessions[0] - 1, 1)
print(transition_day)  # 3
```

`closeout_group` é um rótulo livre: use o mesmo para contratos do mesmo PFR. Sem ele, o contrato é
tratado como se pudesse ser de qualquer grupo. Informá-lo num contrato sem `optimized_closeout`, ou em
branco, levanta `ValueError`.

O significado do qualificador **muda com a fórmula**. Leia a linha da fórmula do contrato.

Um fator independente só é calculado no preço à vista e no juro das fórmulas 1 e 8 e na curva forward
da fórmula 10. Em qualquer outro termo, ou fórmula, levanta `UncoveredPositionError`.

Os rótulos `closeout_group` e `independent_set` diferenciam maiúsculas e não podem ter espaços nas
pontas.

No primeiro vencimento, a transição é de 1 sessão antes do vencimento no DOL e no WDO, e de 2 no DDI e no
SCS (no SCS é leitura nossa, medida em 28/12/2026: a tabela da B3 não o lista).

Nos contratos de DOL, WDO, DDI e SCS perto do primeiro vencimento, informe o dia: com `None`, o limite dado vale
em todos os dias. O dia é o prazo do primeiro vencimento menos o da tabela de parâmetros, também no
contrato do vencimento seguinte. Veja [Método, 1.5](../method.md#15-a-transicao-de-liquidez-muda-o-limite-perto-do-vencimento).

!!! warning "Nas fórmulas 7, 9 e 17, o `0` é um fator, e não um preço"
    O arquivo `MP` chama o `0` de "Ativo-objeto" também nessas três, mas nelas ele é o fator do cupom, que
    **divide** o preço. Passar ali um preço dá uma margem errada **sem aviso**: o pacote só recusa zero e
    negativo, e não tem como separar um fator de um preço sem adivinhar.

!!! warning "Na fórmula 15, `5` é um nível de índice, e `7` é um fator"
    Os dois **multiplicam** o preço. O `5` é o nível do índice à vista (como `7378,44`), e não um fator
    de spread; o `7` é o fator da curva forward (como `1,0096`), e não um preço. Trocar um pelo outro, ou
    passar uma taxa, dá uma margem errada sem aviso.

"Fator" é a taxa para o prazo do contrato, como `1,0133`. Uma taxa (`0,0133`) no lugar do fator também
não é percebida.

| Fórmula | O que passar em cada qualificador |
|---------|-----------------------------------|
| 1 | `0` preço à vista; `1` fator de juro; `2` fator de custo de carregamento |
| 2, 3 | `0` preço à vista da moeda; `1` fator de juro; `2` fator de carregamento; `3` câmbio auxiliar; `5` fator de spread |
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

!!! warning "Fórmulas 23 e 24: o `-1` cobre os dias corridos desde a sessão anterior"
    Passe `1 + r × dias / 360`, e não o fator de um dia só: depois de um fim de semana ou feriado a margem
    sai menor que a da B3, sem aviso. As taxas `ESTR`, `SFR` e `FTIE` dos fatores de prazo também conferem
    como juro **simples** em base 360.

¹ Qualificadores **inferidos**: nenhum grupo do arquivo `MP` usa essas fórmulas. Veja
[Decisões](../decisions.md#os-qualificadores-de-cada-formula-vem-do-arquivo-mp).

## `AccrualStarted` e `AccrualPending`

Dizem em que ramo está um swap das fórmulas 13 ou 18. `AccrualStarted()` não tem campos: o swap já
valoriza (`T0 < 0`). `AccrualPending` é o swap que ainda não começou (`T0 >= 0`), só na 18:

| Campo | Descrição |
|-------|-----------|
| `auction_factor` | o `c_start`: cupom negociado no leilão, em **fator** para o prazo do início ao vencimento, como `1.05`. Até `0.5` é recusado, por parecer uma taxa (leitura do pacote) |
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
falta até o vencimento, como `1.0133`, e não taxas anuais. O prazo de cada coluna vem de
[`count_closeout_terms`](calendar.md), e não de `prazo de hoje - t`. `horizon` devolve o último dia.

O fator é achado pelo nome, e juro, custo de carregamento e preço forward dependem do prazo: **contratos com
vencimentos diferentes precisam de nomes diferentes**, ou um usa o fator do outro e a margem sai errada sem
aviso. Por exemplo, `"juro DOLG27"` e `"juro DOLH27"`; o preço à vista `"dólar"` é um só para os dois.

Preencha todas as colunas, mesmo as que ficam depois do vencimento de um contrato: um fator de juro ou de
carregamento zero ou negativo levanta `ValueError`. No dia do vencimento o fator de juro e o de custo de carregamento são `1`, porque não resta prazo, e essa coluna entra na conta. Um preço forward não tem valor definido nesse dia, e quem chama o informa ([Curvas](curves.md#prazo-fora-da-curva)). Depois do
vencimento, repita o último valor, que é lido mas não soma ao risco.

## `Option`

Uma opção listada com o prêmio pago na operação. Os campos de liquidez, prazo e independência são os de
`Future`. Os próprios:

| Campo | Descrição |
|-------|-----------|
| `formula_id` | `60` a `65`, `69` ou `71`; da `63` e da `69`, no `core0`, só a opção comprada; da `71`, só a comprada, com `risk_factors` só no qualificador `1` |
| `strike` | preço de exercício, na escala do nível do ativo-objeto vezes `trading_unit` |
| `is_call` | o tipo: `True` é opção de compra (*call*), `False` é opção de venda (*put*) |
| `risk_factors` | `0` preço do ativo-objeto (ou do futuro-objeto, em `62`, `65` e `69`), `1` fator de juro, `2` fator de carregamento (só `60` e `64`), `3` reais por unidade da moeda estrangeira (só `69`) e `4` a volatilidade anual da opção, como fração: 20% ao ano é `0.20`, e não `20`, que dá uma margem errada sem aviso |
| `multiplier` e `trading_unit` | o `M` e o `N` da fórmula; `N` é `1` fora da `60` e da `63`, em que é o valor nocional do futuro de DI |
| `rate_business_days` | dias de saque que restam hoje e em cada dia de D+1 a D+T, zero no dia do vencimento; vem de [`count_closeout_terms`](calendar.md) |
| `underlying_traded_spot` | opcional: `True` se o ativo-objeto é ação, unit ou cota de ETF, negociado no mercado à vista; `False` se não. Obrigatório na opção das fórmulas `60`, `61` e `64` (à vista, índice e moeda) que vence até o `minimum_closeout_day`. Nas fórmulas `62`, `63`, `65` e `69`, que são sobre futuro, não precisa: o pacote assume `False` e recusa `True`. |

Um fator ou conjunto independente levanta `UncoveredPositionError`, também quando é outra posição que declara
um dos fatores da opção independente ou em um conjunto.

O prêmio ainda a pagar de uma opção comprada vai em [`OptionPosition.unpaid_premium`](#optionposition).

As versões 0.2.3 e 0.2.4 liquidam um dia antes o exercício das opções sobre ação que vencem até o prazo mínimo.

### Opção sobre futuro de DI (fórmula `63`)

`risk_factors` tem só `1`, o fator de juro para o prazo da opção, e `4`. `strike` é a **taxa** de exercício como
fração abaixo de 1: 12,5% é `0.125`, e `12.5` levanta `ValueError`. `trading_unit` é o valor nocional `N` e
`multiplier` é `1`.

**Exceção à regra de nunca aproximar em silêncio:** no exercício dentro do encerramento, o pacote paga o
valor intrínseco, o único fluxo que o Manual de Administração de Risco mostra. O exercício abre uma posição no
futuro (MPO de 10/11/2026, seção 7.2, p. 148-149; no DI1, OC 034/2025-VPC, cláusula 4), e não se sabe se o CORE
a projeta: se projeta, **a margem pode ficar abaixo da da B3, sem erro**. Vale também para as outras opções sobre
futuro que entregam o futuro (`62` e `65`); as de dólar e de Ibovespa liquidam em dinheiro. A decisão é esperar o
simulador ([#66](https://github.com/guilhermegor/purecore-b3/issues/66)) e, sem resposta dele, levantar erro
([Decisões](../decisions.md#exercicio-de-opcao-sobre-futuro-de-di-formula-63-dentro-do-encerramento),
[#76](https://github.com/guilhermegor/purecore-b3/issues/76)).

`is_call=True` é uma compra de **taxa**. Com `strike=0.125`, a comprada recebe se a taxa no vencimento for 14%
(o PU do futuro cai abaixo do PU do exercício) e não recebe nada se for 11%. `is_call=False` é o contrário.

`di_terms` é um `DiTerms`, com hoje e cada dia de D+1 a D+T em cada sequência:

| Campo | Descrição |
|-------|-----------|
| `underlying_rate_factor` | nome, em `Scenarios.levels`, do fator de juro para o prazo do futuro-objeto |
| `underlying_rate_business_days` | dias de saque que restam para o vencimento do futuro |
| `calendar_days` | dias corridos que restam para o vencimento da opção |
| `underlying_calendar_days` | dias corridos que restam para o vencimento do futuro |

## `OptionPosition`

`option` e `quantity`. O `quantity` é o lado da posição: positivo na comprada (titular), negativo na
lançada. O tipo, de compra ou de venda, é o `is_call` da opção.

`unpaid_premium` é opcional: o total em reais que ainda falta pagar de prêmio, e não o preço de um contrato. Só
na posição comprada. É uma [leitura nossa](../decisions.md#premio-ainda-a-pagar-de-uma-opcao-comprada-unpaid_premium) do Manual.

```python
OptionPosition(option, 10, unpaid_premium=Decimal("3000.00"))  # 10 compradas hoje, prêmio de 300 cada
```

Uma opção comprada por R$ 300,00, que vale R$ 300,00 em todos os cenários, tem margem de R$ 300,00: o prêmio é
pago em D+1 e a venda do encerramento entra depois. Com o prêmio já pago, a margem é 0.

## `MinimumMargin`

| Campo | Descrição |
|-------|-----------|
| `underlying` | nome, em `Scenarios.levels`, do preço do ativo-objeto (o qualificador `0` das opções) |
| `envelope_down` e `envelope_up` | menor e maior retorno dos cenários do envelope |
| `neutral_price` | preço no cenário neutro do CORE, na escala dos exercícios |
| `minimum_delta` | o delta mínimo da B3, de 0 a 1 |

A regra aplicada é a das [Fórmulas 1.22, seção 6.1, p. 85 a 91](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=85).
O [Manual de 30/11/2026, seção 7.6.9, p. 373 a 377](https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=373),
discorda delas e a aplica a mais carteiras. **A margem do pacote pode ficar abaixo da da B3:** com calls no
dinheiro lançadas e o futuro comprado, a diferença medida foi de 15,9% com `minimum_delta` 0, e
de 23,2% a 52,4% com deltas supostos de 0,05 e 0,25. Esses percentuais comparam a margem do
pacote com um cálculo nosso da regra do Manual, com volatilidade, taxa e preços supostos: nada foi
comparado com a B3. Veja
[Decisões](../decisions.md#a-margem-minima-e-a-da-versao-122-nao-a-do-manual).

## `OtcPosition`

`contract` e `quantity`. O `quantity` positivo tem o contrato como descrito; o negativo, o outro lado:

| Contrato | `quantity` positivo |
|----------|---------------------|
| termo `151` e `152` | ganha com a alta do ativo-objeto |
| termo `153` e `154` | recebe o nocional na moeda auxiliar e paga a moeda estrangeira: ganha quando ela perde valor |
| opção de compra (`is_call=True`) | é o titular, e ganha com a alta do ativo-objeto |
| opção de venda (`is_call=False`) | é o titular, e ganha com a queda do ativo-objeto |
| swap | recebe a ponta `active` e paga a `passive` |

**Atenção ao sinal nos termos `153` e `154`.** Um termo de dólar contra euro, com `N` = 1.000.000 dólares:
`quantity=1` **recebe dólares e paga euros**. Na `153`, com `S` em dólares por euro, ganha se o euro cai; na
`154`, com `S` em moeda estrangeira por dólar, ganha se `S` sobe. Quem comprou o euro informa `quantity=-1`.
Com os fatores iguais a 1, câmbio auxiliar 5, preço combinado 1,08 e o euro em 1,188 (10% acima), a `153` com
`quantity=1` perde R$ 500.000. Nada disso foi comparado com a B3.

## `OtcForward`, `FlexibleOption` e `Swap`

Os contratos de balcão com liquidação financeira. Os campos terminados em `_factor` são nomes em
`Scenarios.levels`, com o valor que a fórmula da B3 usa, sem conversão.

| Campo dos três | Descrição |
|----------------|-----------|
| `symbol` | rótulo do contrato, de quem chama |
| `days_to_maturity` | pregões de hoje até o vencimento |
| `rate_business_days` | dias de saque que restam hoje e em cada dia de D+1 a D+T; vem de [`count_closeout_terms`](calendar.md) |
| `full_guarantee` | registrado com garantia dos dois lados; `False` levanta `UncoveredPositionError` |
| `minimum_closeout_day` | primeiro dia do encerramento em que o contrato pode ser transferido |
| `settlement_days` | dias entre a transferência e o pagamento (`PRAZO_DE_LIQUIDACAO` do arquivo `PG`) |

| Contrato | Campos próprios |
|----------|-----------------|
| `OtcForward` | `formula_id` (`151` metais, `152` câmbio, `153` e `154` câmbio composto, direta e inversa), `spot_factor`, `rate_factor` (fator ao período, só `151` e `152`), `helper_factor` (`151`, `153` e `154`), `carry_factor` (`152` a `154`), `spread_factor` (`153` e `154`), `notional`, `start_price` |
| `FlexibleOption` | `formula_id` (`181` a `185`), `strike`, `is_call`, `notional`, `spot_factor`, `rate_factor` e `carry_factor` (taxas ao ano, capitalização contínua; carrego só em `181` e `185`), `volatility_factor` (anual, como fração), `exchange_factor` (`184` e `185`), `spread_factor` (`185`), `limit_barrier`, `knock_in`, `knock_out`, `rebate` |
| `Swap` | `active` e `passive`, cada uma uma ponta, e `calendar_days`: dias corridos que restam em cada coluna, para pontas na base 360, ou `None` |

Duas opções sobre o mesmo ativo-objeto, listadas ou flexíveis, têm de usar o mesmo nome de
fator (o `spot_factor` da flexível e o fator `0` da listada). Com nomes diferentes o pacote não
vê que elas compartilham o ativo-objeto e calcula um caso que deveria recusar, com uma margem
que pode ficar abaixo da B3.

Os campos sem valor (`None`) precisam ser informados: não há padrão. A exceção são `rate_factor` e
`spread_factor` de `OtcForward`, que valem `None` quando não informados; a fórmula que os usa levanta
`ValueError` sem eles.

## `FixedLeg`, `FloatingLeg`, `IndexLeg` e `ExchangeLeg`

| Ponta | Fórmula | Campos |
|-------|---------|--------|
| `FixedLeg` | `121`, prefixada | `value`, `contract_rate`, `rate_factor`, `days_to_base` |
| `FloatingLeg` | `122`, taxa de juros | os de cima, mais `percentage`, `index_factor` e `base_rate_factor` |
| `IndexLeg` | `123`, e `124` com `accrual_factor` | `value`, `contract_rate`, `start_level`, `index_factor`, `carry_factor`, `base_carry_factor`, `base_rate_factor`, `accrual_factor`, `day_base`, `is_linear`, `days_to_base`, `calendar_days_since_base` |
| `ExchangeLeg` | `125`, e `126` com `is_inverse` | `value`, `contract_rate`, `start_level`, `spot_factor`, `helper_factor`, os três fatores de carrego e juro, `spread_factor`, `base_spread_factor`, `days_to_base`, `calendar_days_since_base` |

## `KnockBarrier`

`level`, `is_down` (atingida por preço igual ou abaixo) e `was_breached` (atingida antes de hoje).

## `RiskResult`

Valores em reais, positivos ou zero, truncados em centavos.

| Campo | Descrição |
|-------|-----------|
| `risk` | margem exigida antes das garantias |
| `permanent_loss` | parte do risco que continua perdida no fim do encerramento |
| `transitory_loss` | parte do risco que é só falta temporária de caixa |
| `worst_scenario` | linha do cenário que dá esse risco, contada a partir de 0 |
| `left_out` | os contratos perto do vencimento que ficaram fora da pior carteira |
