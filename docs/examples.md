# **Exemplos**

Receitas por tarefa. As quatro primeiras usam o que as anteriores definiram: rode na ordem.

> **Veja também:** [Uso](usage.md) · [Referência da API](api/index.md)

---

## Margem de um futuro

```python
from datetime import date
from decimal import Decimal

import numpy as np

from purecore_b3 import Future, Position, Scenarios
from purecore_b3.calendar import count_closeout_terms
from purecore_b3.core0 import calculate_risk

scenarios = Scenarios(
    {
        "milho": np.array(
            [
                [72.83, 70.10, 67.35, 66.00],  # um cenário por linha: hoje, D+1, D+2, D+3
                [72.83, 75.20, 77.49, 78.00],
            ]
        )
    }
)

terms = count_closeout_terms(
    date(2026, 12, 23),  # data do cálculo
    maturity=date(2027, 3, 15),
    last_day=scenarios.horizon,
)
corn = Future(
    symbol="CCMH27",
    formula_id=10,  # futuro baseado em curva forward
    risk_factors={7: "milho"},  # 7 é o qualificador da B3 para a curva forward
    multiplier=Decimal(450),
    trading_unit=Decimal(1),
    daily_liquidity_limit=Decimal(2000),
    minimum_closeout_day=2,
    days_to_maturity=terms.trading_sessions[0],  # em sessões de negociação
    near_maturity_days=3,
    optimized_closeout=False,
)
result = calculate_risk([Position(corn, 10)], scenarios=scenarios)
print(result.risk)  # 24660.00
print(result.worst_scenario)  # 0
```

## O prazo de cada dia

A coluna `t` dos cenários é a `t`-ésima sessão de negociação depois da data do cálculo, e há dias
úteis sem sessão, como 24/12 e 31/12. Por isso o prazo de uma taxa em D+t **não** é o prazo de hoje
menos `t`. Contar as colunas em sessões é uma
[leitura](decisions.md#o-prazo-de-cada-dia-vem-de-datas), que nenhum documento da B3 escreve.
`count_closeout_terms` conta os três prazos, com a posição 0 para hoje:

```python
terms = count_closeout_terms(date(2026, 12, 23), maturity=date(2027, 2, 1), last_day=3)

print([day.day for day in terms.dates])  # [23, 28, 29, 30]
print(terms.trading_sessions)  # (24, 23, 22, 21)
print(terms.rate_business_days)  # (26, 24, 23, 22)
print(terms.calendar_days)  # (40, 35, 34, 33)

rate = 0.14  # taxa anual, na base de 252 dias úteis
factors = (1 + rate) ** (np.array(terms.rate_business_days) / 252)  # uma linha de cenário
```

| Campo | Onde usar |
|-------|-----------|
| `trading_sessions` | `days_to_maturity` de [`Future`](api/portfolio.md) |
| `rate_business_days` | fator de uma curva na base de 252 dias úteis |
| `calendar_days` | fator de um cupom na base de 360 dias corridos |

## Posições que se compensam

Ganhos e perdas do mesmo cenário se somam. A quantidade negativa é de quem ganha quando o preço de
ajuste cai. Continuando o exemplo anterior:

```python
from dataclasses import replace

may = replace(corn, symbol="CCMK27", risk_factors={7: "milho de maio"})
scenarios = Scenarios(
    {
        "milho": np.array([[72.83, 70.10, 67.35, 66.00]]),
        "milho de maio": np.array([[71.30, 69.00, 66.80, 65.50]]),
    }
)

result = calculate_risk([Position(corn, 10), Position(may, -10)], scenarios=scenarios)
print(result.risk)  # 4410.00
```

## Saber o que ficou de fora

Uma posição que esta versão não cobre levanta erro com o código do contrato:

```python
from purecore_b3 import UncoveredPositionError

gold = replace(corn, symbol="OZ1G27", formula_id=4)
try:
    calculate_risk([Position(gold, 1)], scenarios=scenarios)
except UncoveredPositionError as err:
    print(err)  # OZ1G27: risk formula 4 is not covered
```

## Do vértice à margem

Os cenários da B3 vêm por vértice, e cada curva tem os seus. Aqui são dois cenários, quatro dias (hoje a D+3).
O índice futuro vence em 17/02/2027, a 36 dias úteis de 23/12/2026, e `count_closeout_terms` dá o prazo de cada
sessão do encerramento: 36, 34, 33 e 32.

```python
from datetime import date
from decimal import Decimal

import numpy as np

from purecore_b3 import Future, Position, Scenarios
from purecore_b3.calendar import count_closeout_terms
from purecore_b3.core0 import calculate_risk
from purecore_b3.curves import convert_rates, interpolate_curve

pre_days = [26, 44]
carry_days = [1, 36]
pre_today, pre_up = [0.1366, 0.1366], [0.1427, 0.1441]
carry_today, carry_up = [0.1365, 0.0018], [0.1465, 0.0118]

rate = convert_rates(
    np.array([[pre_today] * 4, [pre_today, pre_up, pre_up, pre_up]]),
    days=pre_days,
    year_base=252,
    compounding="compound",
)
carry = convert_rates(
    np.array([[carry_today] * 4, [carry_today, carry_up, carry_up, carry_up]]),
    days=carry_days,
    year_base=252,
    compounding="compound",
)
terms = count_closeout_terms(date(2026, 12, 23), maturity=date(2027, 2, 17), last_day=3)
remaining = terms.rate_business_days  # (36, 34, 33, 32)
scenarios = Scenarios(
    {
        "ibovespa": np.array([[166987.0] * 4, [166987.0, 136929.34, 136929.34, 136929.34]]),
        "juro": interpolate_curve(rate, vertex_days=pre_days, target_days=remaining),
        "custo": interpolate_curve(carry, vertex_days=carry_days, target_days=remaining),
    }
)
index = Future(
    symbol="INDG27",
    formula_id=8,
    risk_factors={0: "ibovespa", 1: "juro", 2: "custo"},
    multiplier=Decimal(1),
    trading_unit=Decimal(1),
    daily_liquidity_limit=Decimal(10000),
    minimum_closeout_day=2,
    days_to_maturity=terms.trading_sessions[0],
    near_maturity_days=1,
    optimized_closeout=False,
)

result = calculate_risk([Position(index, 1)], scenarios=scenarios)
print(result.risk)  # 30891.85
```

## Dias do vértice em cada data

`convert_rates` usa uma lista de dias por chamada. Quando os dias corridos de um vértice mudam de um dia para
o outro, chame uma vez por dia e junte as colunas. Aqui os vértices guardam 6 e 26 dias de saque, contados de
hoje (23/12/2026) e das três sessões seguintes, 28, 29 e 30. A B3 não diz se é assim: veja
[Decisões](decisions.md#os-dias-de-um-vertice-em-d1-d2-e-seguintes-em-aberto).

```python
from datetime import date

import numpy as np

from purecore_b3.calendar import count_closeout_terms
from purecore_b3.curves import convert_rates, interpolate_curve

terms = count_closeout_terms(date(2026, 12, 23), maturity=date(2027, 1, 29), last_day=3)
calendar_days = [[12, 40], [9, 37], [9, 37], [9, 37]]  # hoje, D+1, D+2, D+3
rates = np.array([[[0.0655, 0.0562]] * 4])  # (cenários, dias, vértices)

factors = np.stack(
    [
        convert_rates(rates[:, day], days=days, year_base=360, compounding="simple")
        for day, days in enumerate(calendar_days)
    ],
    axis=1,
)
coupon = interpolate_curve(factors, vertex_days=[6, 26], target_days=terms.rate_business_days)
print(coupon.round(6))  # [[1.006041 1.005154 1.004947 1.00474 ]]
```

Se a base de interpolação da curva também muda de um dia para o outro, como numa curva interpolada em dias
corridos, a interpolação também é uma chamada por dia:

```python
targets = terms.calendar_days  # (37, 32, 31, 30)
joined = np.column_stack(
    [
        interpolate_curve(factors[:, [day]], vertex_days=days, target_days=[targets[day]])
        for day, days in enumerate(calendar_days)
    ]
)
print(joined.shape)  # (1, 4)
```
