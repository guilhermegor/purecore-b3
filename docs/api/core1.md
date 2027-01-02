# **`core1`**

Módulo `purecore_b3.core1`: risco das operações ainda não alocadas, sob o participante.

> **Veja também:** [Tipos](portfolio.md) · [Método](../method.md#10-core1-operacoes-nao-alocadas) · [Erros](errors.md)

---

## `calculate_risk(positions, *, scenarios, master_count, masters={})`

Calcula o risco sem garantias e devolve um `UnallocatedRisk`. Ganho não compensa perda. Só futuros e opções listadas são
cobertos, e nenhum número foi comparado com o simulador da B3.

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `positions` | sequência de `Position` e `OptionPosition` | operações não indicadas para conta máster elegível: positivo é compra, negativo é venda. O contrato pode se repetir |
| `scenarios` | `Scenarios` | o caminho de cada fator de risco que os contratos usam |
| `masters` | `Mapping[str, sequência de Position e OptionPosition]` | operações indicadas para cada conta máster elegível, por um rótulo dela |
| `master_count` | `int` | o `Ni` da B3 para o participante, 2 ou mais. Sempre obrigatório |

**Nunca passe a quantidade líquida.** Passe cada operação, ou a soma das compras e a soma das vendas de
cada contrato. Uma compra compensada com uma venda dá um risco menor, sem aviso.

**O risco pode sair menor que o da B3.** A compra, a venda e cada conta máster usam, cada uma, o limite de
liquidez diária inteiro, e o Manual não diz se o dividem. Veja
[Decisões](../decisions.md#no-core1-a-compra-e-a-venda-de-um-contrato-nao-dividem-o-limite-diario).

Operações estruturadas não são modeladas: a B3 as avalia por estrutura, e passar as pernas como posições
separadas também pode dar um risco menor que o dela.

Um contrato de balcão (`OtcPosition`) levanta `UncoveredPositionError`, como uma opção com fator ou conjunto
independente. Na comprada, o prêmio ainda a pagar vai em [`unpaid_premium`](portfolio.md#optionposition); a lançada é
recomprada; a margem mínima não se aplica.

Levanta `ValueError` se não há operação, se uma conta máster está vazia, se `master_count` é menor que 2, se um
mesmo símbolo vem descrito de duas formas ou falta um fator de risco, e `UncoveredPositionError` para uma
posição que precisa de uma regra que esta versão não tem.

```python
from decimal import Decimal

import numpy as np

from purecore_b3 import Future, Position, Scenarios
from purecore_b3.core1 import calculate_risk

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
result = calculate_risk(
    [Position(corn, 3), Position(corn, -2)],
    scenarios=Scenarios({"corn": np.array([[70.0, 69.0, 68.0, 68.0], [70.0, 71.0, 72.0, 72.0]])}),
    master_count=2,
)
print(result.risk)  # 2700.00: perdem os 3 comprados, e os 2 vendidos não compensam
```

## `UnallocatedRisk`

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `risk` | `Decimal` | risco sem garantias, zero ou positivo |
| `unlinked_loss` | `Decimal` | parte das operações sem conta máster |
| `master_loss` | `Decimal` | parte das contas máster em `masters` |
| `worst_scenario` | `int` | linha do cenário que dá o risco; com conjuntos ou fatores independentes, essa linha sozinha não refaz o risco |
| `masters` | `tuple[str, ...]` | contas máster somadas nesse cenário, em ordem de nome |

`risk`, `unlinked_loss` e `master_loss` são truncados nos centavos cada um por si, e as duas partes podem não
somar `risk`.
