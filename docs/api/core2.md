# **`core2`**

Módulo `purecore_b3.core2`: risco das posições à vista alocadas, com garantia depositada pelo participante de
negociação pleno ou de liquidação.

> **Veja também:** [Método](../method.md#9-posicoes-colateralizadas-pelo-participante-core2) · [Tipos](portfolio.md) · [Erros](errors.md)

---

## `calculate_risk(customers, *, scenarios, defaulting_customers, liquidity=None)`

Os ativos são ações e cotas de ETF de renda fixa; títulos públicos e privados não são cobertos.

Em cada cenário, soma as perdas dos `N` comitentes que juntos mais perdem, e devolve um `RiskResult` com o
pior cenário. É o risco antes de qualquer garantia: com dinheiro em reais, o saldo é `garantia - risk`.

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `customers` | mapa de comitente para sequência de `SpotTrade` | só o que este participante colateraliza |
| `scenarios` | `Scenarios` | o preço de cada ativo, de hoje a D+T |
| `defaulting_customers` | `int` | o `N` da B3 para o participante, 2 ou mais, sem valor padrão |
| `liquidity` | `LiquidityResource` | `limit` é o `VRL` do participante no CORE2, e `eligible` tem de conter os símbolos a liquidar |

```python
from decimal import Decimal

import numpy as np

from purecore_b3 import Scenarios
from purecore_b3.core2 import Asset, SpotTrade, calculate_risk

stock = Asset(
    symbol="PETR4",
    risk_factor="petr4",
    settlement_days=2,
    daily_liquidity_limit=Decimal(1000000),
    independent=False,
    independent_set=None,
)


def purchase(quantity: int) -> SpotTrade:
    return SpotTrade(
        asset=stock, quantity=quantity, settled=False, settlement_day=2, price=Decimal(10)
    )


result = calculate_risk(
    {"a": [purchase(30)], "b": [purchase(20)], "c": [purchase(10)]},
    scenarios=Scenarios({"petr4": np.array([[10.0] * 11])}),
    defaulting_customers=2,
)
print(result.risk, result.transitory_loss)  # 500.00 500.00
```

`RiskResult.left_out` traz os símbolos com liquidação em D+1 que o pior conjunto deixa de fora.

| Não coberto | O que acontece |
|-------------|----------------|
| futuros, opções (`OptionPosition`), balcão (`OtcPosition`), termo e empréstimo | levanta `UncoveredPositionError`: a garantia é do comitente |
| operação de exercício de opção, posição de falha e recompra | o pacote não as reconhece; deixe-as fora |
| conjunto independente de fatores | levanta `UncoveredPositionError` |
| recurso de liquidez com um símbolo não elegível | levanta `UncoveredPositionError` |
| garantias que não são dinheiro em reais | não são avaliadas |
| definição do `N` | parâmetro da B3, informado por quem chama |
