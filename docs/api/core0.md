# **`core0`**

Módulo `purecore_b3.core0`: margem de posições alocadas, com garantia depositada pelo comitente.

> **Veja também:** [Tipos](portfolio.md) · [Método](../method.md) · [Erros](errors.md)

---

## Qual função devolve o quê

| Função e campo | Campo da B3 | Recurso de liquidez | Garantia | Sinal |
|----------------|-------------|---------------------|----------|-------|
| `calculate_risk(...).risk` | `riskWithoutCollateral` | antes | antes | zero ou positivo |
| `calculate_balance(...).balance` | `totalDeficitSurplus` | depois | depois | negativo é déficit, positivo é sobra |
| `calculate_balance(...).margin_call` | o déficit de `totalDeficitSurplus` | depois | depois | zero ou positivo |

## `calculate_risk(positions, *, scenarios)`

Calcula a margem de uma carteira de futuros antes de qualquer garantia e devolve um `RiskResult`.

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `positions` | sequência de `Position` | a carteira, com cada contrato no máximo uma vez |
| `scenarios` | `Scenarios` | o caminho de cada fator de risco que os contratos usam |

`RiskResult.worst_scenario` é a linha dos fluxos somados da carteira que dá o risco, depois de tirar o
que `left_out` lista. Sem fatores nem conjuntos independentes, é a linha de `Scenarios.levels` que produz a
margem. Com eles, essa linha sozinha não refaz a margem:

- o fator independente entra em todas as linhas com o nível do envelope, que depende da exposição da
  carteira;
- o conjunto independente entra com os fluxos do seu próprio pior cenário, que o resultado não informa.

Uma carteira só de conjuntos e fatores independentes perde o mesmo em todas as linhas, e então a linha é 0.

As posições já devem estar marcadas ao preço de ajuste de hoje: o ajuste de hoje não entra no
resultado.

Levanta `ValueError` para carteira vazia, contrato repetido ou fator de risco ausente, e
`UncoveredPositionError` para uma posição que precisa de uma regra que esta versão não tem.

Um contrato com `optimized_closeout=True` só é calculado se sai no primeiro dia possível, e se
todos os do mesmo `closeout_group` têm o mesmo primeiro dia. Veja
[Método, 1.4](../method.md#14-o-encerramento-otimizado-so-importa-quando-a-posicao-nao-sai-em-um-dia).

## `calculate_balance(positions, *, scenarios, collateral, liquidity=None)`

Calcula o saldo de garantias e a chamada de margem, com o dinheiro depositado, e devolve um
`CollateralBalance`. `collateral` é um `Decimal` em reais, zero ou mais. `positions` e `scenarios` são os
de `calculate_risk`. `liquidity` é um `LiquidityResource`, se alguma posição é elegível, e não é coberto
junto com um conjunto independente. Só esta função recebe garantia e recurso. O saldo negativo é
o déficit, e `margin_call` é o mesmo valor, positivo: se faltam 70 reais, `balance` é −70 e `margin_call` é 70.

```python
from decimal import Decimal

import numpy as np

from purecore_b3 import Future, Position, Scenarios
from purecore_b3.core0 import calculate_balance

corn = Future(
    symbol="CCMH27",
    formula_id=10,
    risk_factors={7: "corn"},
    multiplier=Decimal(450),
    trading_unit=Decimal(1),
    daily_liquidity_limit=Decimal(2000),
    minimum_closeout_day=2,
    days_to_maturity=54,
    near_maturity_days=3,
    optimized_closeout=False,
    liquidity_transition_day=None,
    independent_factors=frozenset(),
    independent_set=None,
)
result = calculate_balance(
    [Position(corn, 1)],
    scenarios=Scenarios({"corn": np.array([[70.0, 69.0, 68.0, 68.0]])}),
    collateral=Decimal("500"),
)
print(result.balance, result.margin_call)
```

## `LiquidityResource(*, limit, eligible)`

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `limit` | `Decimal` | o `VRL` do comitente no CORE0, em reais |
| `eligible` | `frozenset[str]` | símbolos das posições do grupo elegível |

A B3 define os instrumentos elegíveis. O pacote não confere: veja [Decisões](../decisions.md).

## `CollateralBalance`

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `balance` | `Decimal` | excesso de garantia se positivo, déficit se negativo |
| `margin_call` | `Decimal` | o déficit, zero se não houver |
| `permanent_loss` | `Decimal` | parte da chamada que continua perdida no fim do encerramento |
| `transitory_loss` | `Decimal` | parte da chamada que é falta temporária de caixa |
| `worst_scenario` | `int` | linha dos fluxos somados de onde vem o saldo; com fatores ou conjuntos independentes, não refaz o saldo sozinha, como em `RiskResult.worst_scenario` |
| `left_out` | `tuple[str, ...]` | contratos perto do vencimento fora da pior carteira |
