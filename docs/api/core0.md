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

## `calculate_risk(positions, *, scenarios, asset_positions=(), option_positions=(), minimum_margins=(), otc_positions=())`

Calcula a margem de uma carteira antes de qualquer garantia e devolve um `RiskResult`.

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `positions` | sequência de `Position` | os futuros, com cada contrato no máximo uma vez; pode ser vazia |
| `asset_positions` | sequência de `SpotTrade`, `Forward`, `Loan`, `Repurchase` e `BondTrade` | as [posições em ativos](#posicoes-em-ativos) |
| `option_positions` | sequência de `OptionPosition` | [opções listadas](portfolio.md#option); prêmio ainda a pagar vai em [`unpaid_premium`](portfolio.md#optionposition) |
| `minimum_margins` | sequência de `MinimumMargin` | uma por ativo-objeto com opção lançada |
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

## Contratos de balcão

`calculate_risk` e `calculate_balance` recebem swaps, termos e opções flexíveis em `otc_positions`. Os tipos
estão em [Tipos](portfolio.md#otcposition).

```python
from decimal import Decimal

import numpy as np

from purecore_b3 import OtcForward, OtcPosition, Scenarios
from purecore_b3.core0 import calculate_risk

# dois cenários, de D+0 a D+3
scenarios = Scenarios(
    {
        "ptax": np.array([[5.0, 5.0, 4.0, 5.0], [5.0, 5.0, 6.0, 5.0]]),
        "one": np.ones((2, 4)),  # fator de juro e de carrego
    }
)
forward = OtcForward(
    symbol="NDF1",
    formula_id=152,
    spot_factor="ptax",
    rate_factor="one",
    helper_factor=None,
    carry_factor="one",
    notional=Decimal(1000),
    start_price=Decimal(5),
    days_to_maturity=100,
    rate_business_days=(100, 99, 98, 97),
    full_guarantee=True,
    minimum_closeout_day=2,
    settlement_days=1,
)
result = calculate_risk([], scenarios=scenarios, otc_positions=[OtcPosition(forward, 1)])
result.risk  # Decimal("1000.00")
```

Levantam `UncoveredPositionError`: os termos `155` e `156`; o swap ou termo que vence depois do dia da
transferência e até D+T; o vencimento em dia de saque sem pregão; a ponta com data-base dentro do
encerramento; os casos de rebate listados em [Decisões](../decisions.md#balcao-o-que-as-formulas-e-o-manual-definem-por-inteiro);
a opção com knock-out atingida antes de hoje; um fator que outro contrato declara independente ou em um
conjunto; um contrato informado como elegível ao recurso de liquidez; um contrato sem garantia total; uma opção flexível lançada (`quantity` negativo) fora das condições abaixo; e qualquer contrato de balcão em
`core1`, `core2` e `estimate_risk`.

A opção flexível lançada é calculada, com a
[margem mínima](../method.md#margem-minima-das-opcoes-lancadas), quando é das fórmulas `181` a
`183`, não tem barreira ainda ativa (uma knock-in já atingida não conta) nem rebate, e é a única
opção da carteira, listada ou flexível, com o mesmo `spot_factor` e o mesmo `days_to_maturity`.
Ela precisa de um `MinimumMargin` em `minimum_margins`, com `underlying` igual ao `spot_factor`.
Os ativos-objeto são comparados pelo nome do fator: use o mesmo nome nas opções listadas.

## `calculate_balance(positions, *, scenarios, collateral, liquidity=None, asset_positions=(), ...)`

Calcula o saldo de garantias e a chamada de margem, com o dinheiro depositado, e devolve um
`CollateralBalance`. `collateral` é um `Decimal` em reais, zero ou mais, ou um `Collateral` com dinheiro e
ativos. `positions` e `scenarios` são os
de `calculate_risk`, como `asset_positions`, `option_positions` e `minimum_margins`. `liquidity` é um `LiquidityResource`, se alguma posição é elegível, e não é coberto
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
| `PublicBond` | `symbol`, `risk_factor` (preço em reais por unidade), `daily_liquidity_limit`, `independent`, `independent_set`; só em `Loan` e `Repo` |
| `Repo` | compromissada pré-fixada: `asset` (`PublicBond`), `quantity` (positiva na recompra, negativa na revenda), `price` (valor por unidade corrigido até o dia da liquidação, D+6 ou o vencimento se vier antes, e não o de hoje), `maturity`, `covered` (só revenda; sem fluxo do título, mas os `payments` continuam debitados), `payments` (cupons e emolumentos que a revenda deve) |
| `Loan` | `asset` (`Asset` ou `PublicBond`), `quantity` (positiva no doador), `maturity`, `grace` (dias até o fim da carência, ou `None` se o doador não pode antecipar), `covered`, `to_collateral`, `payments` (o que o tomador deve: proventos, cupons e a taxa do empréstimo; o que faltar pode deixar a margem menor que a da B3) |
| `CorporatePayment` | `amount` (reais por unidade devidos pelo tomador), `days_to_payment` (`1` é D+1) |
| `Repurchase` | do devedor que falhou: `asset`, `quantity` (positiva), `debtor_price`, `creditor_price` (preços médios da ordem de recompra), `settlement_day` (liquidação da reversão, `1` é D+1) |
| `PrivateBond` | `symbol`, `risk_factor` (preço em reais por unidade), `daily_liquidity_limit`, `independent`, `independent_set` |
| `BondTrade` | `bond`, `quantity` (positiva na compra), `price` (reais por unidade, não percentual do valor de face); liquida em D+1. Falha de entrega não é coberta e não deve ser passada como operação |

Os prazos são dias úteis contados de hoje: D+1 é `1`. Do cálculo de ativos, só a compra e a venda à vista a liquidar de dois
ETFs de fator independente foram
[comparadas com o simulador](../validation.md#etfs-com-fator-independente).

| Não coberto | O que acontece |
|-------------|----------------|
| compromissada pós-fixada ou de ativo que não é título público, empréstimo de renda fixa privada, renda fixa pública à vista, a termo ou em garantia | não há como informar; não descreva um título como `Asset` nem passe uma pós-fixada como `Repo` |
| falha de entrega em uma compromissada | levanta `UncoveredPositionError` |
| compromissada pós-fixada passada como `Repo` | o pacote não tem como notar, e devolve um número sem erro |
| `price` de uma compromissada que não é o corrigido até a liquidação | o pacote não tem como notar |
| emolumentos e cupom da compromissada não informados | o pacote não tem como notar, e a margem pode sair **menor** |
| taxa de empréstimo ou cupom não informados em `Loan.payments` | o pacote não tem como notar, e a margem pode sair **menor** que a da B3 |
| prêmio de opção comprada hoje não informado em `OptionPosition.unpaid_premium` | o pacote não tem como notar, e a margem pode sair **menor** que a da B3 ([leitura nossa](../decisions.md#premio-ainda-a-pagar-de-uma-opcao-comprada-unpaid_premium)) |
| multas por falha de entrega | não são modeladas |
| título público com fator ou conjunto independente, ou em `eligible` | levanta `UncoveredPositionError` |
| falha de entrega de renda fixa privada | não é coberta; não a passe como `BondTrade` |
| renda fixa privada com quantidade acima do limite diário, ou fator ou conjunto independente | levanta `UncoveredPositionError` |
| renda fixa privada em `core1`, `core2` ou `estimate_risk` | levanta `UncoveredPositionError` |
| símbolo de um título privado em `LiquidityResource.eligible` | levanta `UncoveredPositionError` |
| evento corporativo não informado em `Loan.payments` | o pacote não tem como notar, e a margem sai **menor** que a da B3 |
| recompra de um ativo de fator independente, ou que liquida depois do último dia | levanta `UncoveredPositionError` |
| recompra de renda fixa privada ou pública (cotas de ETF são cobertas) | não há como informar |
| ordem de recompra executada pelo credor antes da reversão | não é calculada: a margem pode sair **menor** que a da B3 |
| principal debitado no registro da recompra | suposto já no saldo do dia; se não estiver, a margem sai **menor** |
| preço da recompra | o da véspera da liquidação; se a B3 usar o do dia (`P4`) e o preço subir, a margem sai **menor** |
| preço médio zero na ordem de recompra | levanta `ValueError` |
| entrega de um ativo que também está em garantia | levanta `UncoveredPositionError` |
| empréstimo doado que volta direto para uma carteira de garantias | levanta `UncoveredPositionError` |
| ativo doado que só serve a um empréstimo tomado que vence depois de D+T | levanta `UncoveredPositionError` |
| ativo que não fecha até D+T pelo limite diário ou pelo horizonte | levanta `UncoveredPositionError` |
| venda e devolução de empréstimo no mesmo dia, entregues só em parte | levanta `UncoveredPositionError` |
| termo vendido sem cobertura, depois de D+T, acima do limite diário | levanta `UncoveredPositionError` |

## `Collateral(*, cash, assets)`

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `cash` | `Decimal` | o dinheiro depositado, em reais, zero ou mais |
| `assets` | sequência de `CollateralAsset` | os ativos depositados; vira uma tupla |

Os dois campos são obrigatórios. Só com dinheiro, passe o `Decimal` direto em `collateral`.

## `CollateralAsset(*, asset, quantity, liquid)` e `LiquidityLimit(*, limit)`

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `asset` | `Asset` | a ação ou cota depositada; o preço vem dos cenários |
| `quantity` | `int` | a quantidade aceita pela B3 |
| `liquid` | `bool` | se a B3 a lista como garantia líquida; sem valor padrão |

Garantia ilíquida só vale até o `VRL`, informado em `liquidity`: um `LiquidityResource`, ou um
`LiquidityLimit` quando nenhuma posição é elegível. Sem ele, o valor contado da garantia ilíquida é zero,
mas a venda dela ainda entra na exposição de um fator independente, e pode reduzir a chamada de margem
([Manual, seção 7.10.2.1, p. 363](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=363)).

Informe só a quantidade que a B3 aceitou. A lista de instrumentos elegíveis ao recurso de liquidez não está nos
documentos públicos lidos, e não há como informar mais de um grupo: veja [Decisões](../decisions.md).

## `estimate_risk(positions, *, scenarios, closeout, asset_positions=(), option_positions=(), otc_positions=())`

**É uma estimativa, e não a margem da B3.** Calcula a perda de futuros cujo encerramento precisa da
[estratégia otimizada](../method.md#16-a-estrategia-otimizada-como-estimativa). Nunca é usada sem
esta chamada: `calculate_risk` e `calculate_balance` continuam levantando `UncoveredPositionError`.

**Não use o resultado para o `DOLH27`**, nem para o `DOLG27` com a leitura do Manual para a transição de
liquidez. Em 23/12/2026, com um contrato, o `DOLH27` ficou **acima** da B3 em 15,8% (comprado) e 19,5%
(vendido), e o `DOLG27`, em 14,4% e 23,4%. A [medição](../validation.md#estimativa-do-encerramento-otimizado)
traz todas as carteiras, e o [#46](https://github.com/guilhermegor/purecore-b3/issues/46) acompanha a diferença.

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `positions` | sequência de `Position` | futuros, cada contrato no máximo uma vez |
| `scenarios` | `Scenarios` | os fatores de risco das posições e dos hedges |
| `closeout` | `OptimisedCloseout` | os parâmetros da estratégia de um principal fator de risco |
| `asset_positions`, `option_positions`, `otc_positions` | sequências | precisam estar vazias: fora da estimativa |

`OptimisedCloseout` traz `unit_exposures` (por símbolo, das posições encerradas pela estratégia e dos
hedges), `immunisation` (o instrumento de cada dia, ou `None`), `hedges` (instrumentos que a carteira não
tem), `structured` (`Structured`) e `rolling` (`Rolling`). Quem chama tira esses dados da tabela de
parâmetros da B3; a B3 não publica a fórmula da exposição unitária.

Devolve `RiskEstimate`, que **não** é um `RiskResult`: `risk`, `permanent_loss`, `transitory_loss`,
`worst_scenario`, `left_out`, `estimated_symbols`, `planned_quantities` (contratos abertos em D+1 a D+T) e
`notice`, o aviso de estimativa.

Ficam de fora, com `UncoveredPositionError`: ações, empréstimos e opções; fatores e conjuntos
independentes; e uma transição de liquidez sem o limite de depois dela.
