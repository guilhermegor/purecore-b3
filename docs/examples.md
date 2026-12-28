# **Exemplos**

Receitas por tarefa. A segunda continua a primeira, e a terceira continua a segunda: rode na ordem.

> **Veja também:** [Uso](usage.md) · [Referência da API](api/index.md)

---

## Margem de um futuro

```python
from datetime import date
from decimal import Decimal

import numpy as np

from purecore_b3 import Future, Position, Scenarios
from purecore_b3.calendar import closeout_terms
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

terms = closeout_terms(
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
menos `t`. `closeout_terms` conta os três prazos, com a posição 0 para hoje:

```python
terms = closeout_terms(date(2026, 12, 23), maturity=date(2027, 2, 1), last_day=3)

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
