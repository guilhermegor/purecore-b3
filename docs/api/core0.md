# **`core0`**

Módulo `purecore_b3.core0`: margem de posições alocadas, com garantia depositada pelo comitente.

> **Veja também:** [Tipos](portfolio.md) · [Método](../method.md) · [Erros](errors.md)

---

## `calculate_risk(positions, *, scenarios, liquidity=None, asset_positions=())`

Calcula a margem de uma carteira antes de qualquer garantia e devolve um `RiskResult`. Os futuros vão em
`positions`, que pode ser vazio, e as posições em ativos em `asset_positions`.

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `positions` | sequência de `Position` | a carteira, com cada contrato no máximo uma vez |
| `scenarios` | `Scenarios` | o caminho de cada fator de risco que os contratos usam |
| `liquidity` | `LiquidityResource` ou `None` | o recurso de liquidez, se alguma posição é elegível |

As posições já devem estar marcadas ao preço de ajuste de hoje: o ajuste de hoje não entra no
resultado.

Levanta `ValueError` para carteira vazia, contrato repetido ou fator de risco ausente, e
`UncoveredPositionError` para uma posição que precisa de uma regra que esta versão não tem.

## `calculate_balance(positions, *, scenarios, collateral, liquidity=None, asset_positions=(), collateral_assets=())`

Calcula o saldo de garantias e a chamada de margem, com o dinheiro depositado, e devolve um
`CollateralBalance`. `collateral` é um `Decimal` em reais, zero ou mais. Os outros parâmetros são os de
`calculate_risk`.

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
| `worst_scenario` | `int` | linha dos cenários de onde vem o saldo |
| `left_out` | `tuple[str, ...]` | contratos perto do vencimento fora da pior carteira |

## Posições em ativos

`asset_positions` recebe `SpotTrade`, `Forward` e `Loan`. Deixe de fora as operações à vista que o
participante colateraliza. O preço do ativo vem de `scenarios`, na coluna de hoje a D+T.

```python
from decimal import Decimal

import numpy as np

from purecore_b3 import Scenarios
from purecore_b3.core0 import Asset, LiquidityResource, SpotTrade, calculate_risk

stock = Asset(
    symbol="BOVA11",
    risk_factor="bova11",
    settlement_days=2,
    daily_liquidity_limit=Decimal(1000000),
)
purchase = SpotTrade(
    asset=stock, quantity=1, settled=False, settlement_day=2, price=Decimal("164.69")
)
result = calculate_risk(
    [],
    scenarios=Scenarios({"bova11": np.array([[164.69] + [135.0458] * 10])}),
    asset_positions=[purchase],
    liquidity=LiquidityResource(limit=Decimal(1000), eligible=frozenset({"BOVA11"})),
)
print(result.risk)
```

| Tipo | Campos |
|------|--------|
| `Asset` | `symbol`, `risk_factor`, `settlement_days` (2 para ações, 1 para cotas de ETF de renda fixa), `daily_liquidity_limit` |
| `SpotTrade` | `asset`, `quantity` (positiva na compra), `settled`, `settlement_day` e `price` (obrigatórios se não liquidada), `covered` |
| `Forward` | `asset`, `quantity`, `price`, `maturity`, `covered`, `interest_factor` (venda sem cobertura depois de D+T) |
| `Loan` | `asset`, `quantity` (positiva no doador), `maturity`, `grace` (dias até o fim da carência, ou `None` se o doador não pode antecipar), `covered`, `to_collateral` |

Os prazos são dias úteis contados de hoje: D+1 é `1`. Nenhum número foi comparado com o simulador da B3.

| Não coberto | O que acontece |
|-------------|----------------|
| renda fixa privada e pública, operações compromissadas | não há como informar; não descreva um título como `Asset` |
| eventos corporativos do ativo tomado emprestado | não há como informar, e a margem sai **menor** que a da B3 |
| posição de recompra do devedor | não há como informar |
| entrega de um ativo que também está em garantia | levanta `UncoveredPositionError` |
| empréstimo doado que volta direto para uma carteira de garantias | levanta `UncoveredPositionError` |
| ativo doado que só serve a um empréstimo tomado que vence depois de D+T | levanta `UncoveredPositionError` |
| ativo que não fecha até D+T pelo limite diário ou pelo horizonte | levanta `UncoveredPositionError` |
| venda e devolução de empréstimo no mesmo dia, entregues só em parte | levanta `UncoveredPositionError` |
| termo vendido sem cobertura, depois de D+T, acima do limite diário | levanta `UncoveredPositionError` |

## `CollateralAsset(*, asset, quantity, liquid)` e `LiquidityLimit(*, limit)`

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `asset` | `Asset` | a ação ou cota depositada; o preço vem dos cenários |
| `quantity` | `int` | a quantidade aceita pela B3 |
| `liquid` | `bool` | se a B3 a lista como garantia líquida; sem valor padrão |

Garantia ilíquida só vale até o `VRL`, informado em `liquidity`: um `LiquidityResource`, ou um
`LiquidityLimit` quando nenhuma posição é elegível. Sem ele, não dá benefício.

Informe só a quantidade que a B3 aceitou. A lista de instrumentos elegíveis ao recurso de liquidez não está nos
documentos públicos lidos, e não há como informar mais de um grupo: veja [Decisões](../decisions.md).
