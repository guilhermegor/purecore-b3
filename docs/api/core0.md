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

## `calculate_risk(positions, *, scenarios, asset_positions=())`

Calcula a margem de uma carteira de futuros antes de qualquer garantia e devolve um `RiskResult`.

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `positions` | sequência de `Position` | os futuros, com cada contrato no máximo uma vez; pode ser vazia |
| `asset_positions` | sequência de `SpotTrade`, `Forward` e `Loan` | as [posições em ativos](#posicoes-em-ativos) |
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

## `calculate_balance(positions, *, scenarios, collateral, liquidity=None, asset_positions=(), collateral_assets=())`

Calcula o saldo de garantias e a chamada de margem, com o dinheiro depositado, e devolve um
`CollateralBalance`. `collateral` é um `Decimal` em reais, zero ou mais. `positions` e `scenarios` são os
de `calculate_risk`. `liquidity` é um `LiquidityResource`, se alguma posição é elegível, e não é coberto
junto com um conjunto independente. Só esta função recebe garantia e recurso: com `collateral` zero, o
saldo é o que falta depositar depois do recurso.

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

## Posições em ativos

`asset_positions` recebe `SpotTrade`, `Forward` e `Loan`. Deixe de fora as operações à vista que o
participante colateraliza. O preço do ativo vem de `scenarios`, na coluna de hoje a D+T.

```python
from decimal import Decimal

import numpy as np

from purecore_b3 import Scenarios
from purecore_b3.core0 import Asset, LiquidityResource, SpotTrade, calculate_balance

stock = Asset(
    symbol="BOVA11",
    risk_factor="bova11",
    settlement_days=2,
    daily_liquidity_limit=Decimal(1000000),
    independent=False,
    independent_set=None,
)
purchase = SpotTrade(
    asset=stock, quantity=1, settled=False, settlement_day=2, price=Decimal("164.69")
)
result = calculate_balance(
    [],
    scenarios=Scenarios({"bova11": np.array([[164.69] + [135.0458] * 10])}),
    collateral=Decimal(0),
    asset_positions=[purchase],
    liquidity=LiquidityResource(limit=Decimal(1000), eligible=frozenset({"BOVA11"})),
)
print(result.margin_call)
```

| Tipo | Campos |
|------|--------|
| `Asset` | `symbol`, `risk_factor`, `settlement_days` (2 para ações, 1 para cotas de ETF de renda fixa), `daily_liquidity_limit`, `independent` e `independent_set` (as marcas do `MP`, sem valor padrão) |
| `SpotTrade` | `asset`, `quantity` (positiva na compra), `settled`, `settlement_day` e `price` (obrigatórios se não liquidada), `covered` |
| `Forward` | `asset`, `quantity`, `price`, `maturity`, `covered`, `interest_factor` (venda sem cobertura depois de D+T) |
| `Loan` | `asset`, `quantity` (positiva no doador), `maturity`, `grace` (dias até o fim da carência, ou `None` se o doador não pode antecipar), `covered`, `to_collateral` |

Os prazos são dias úteis contados de hoje: D+1 é `1`. Do cálculo de ativos, só a compra e a venda à vista a liquidar de dois
ETFs de fator independente foram
[comparadas com o simulador](../validation.md#etfs-com-fator-independente).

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
