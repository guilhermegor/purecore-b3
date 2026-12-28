# **Margem teórica bruta**

Módulo `purecore_b3.theoretical_margin`: a margem que cada posição exigiria sozinha, e a soma delas.

> **Veja também:** [Margem por unidade](unit_margin.md) · [Método](../method.md) · [Decisões](../decisions.md)

---

!!! warning "Para que serve, e o que não é"
    É uma referência **por cima** para conferir uma chamada de margem, só como teste de sanidade. Nenhuma
    posição compensa outra. **Não** é a margem da B3 para a carteira (`core0`), que compensa posições, usa o
    recurso de liquidez e pode cobrar adicional de concentração. Também não é um teto rigoroso: uma posição
    acima do limite de liquidez diária, ou com adicional de concentração, pode exigir mais. Ainda não foi
    comparada com o simulador da B3.

## Uso

As margens por unidade vêm de [`calculate_required_margin`](unit_margin.md). Não passe os valores crus do
arquivo `MT`: os de ação são positivos e o pacote não consegue distingui-los.

```python
from decimal import Decimal

from purecore_b3 import MarginPosition, MaximumMargin, calculate_theoretical_margin
from purecore_b3.unit_margin import calculate_required_margin

bova11 = MaximumMargin(
    instrument_id="200003162198",
    instrument_class="equity",
    holding_day=2,
    reference_price=Decimal("164.69"),
    long_value=Decimal("135.0458"),
    short_value=Decimal("194.3342"),
)

result = calculate_theoretical_margin(
    [MarginPosition(instrument_id="200003162198", holding="borrowed", quantity=100)],
    unit_margins=[calculate_required_margin(bova11, holding="borrowed")],
)

print(result.total)  # 19433.4200
print(result.is_partial)  # False
```

## Duas compras do mesmo ativo, ainda não liquidadas

Há uma margem por unidade para cada instrumento, `holding` e prazo, e uma segunda levanta `ValueError`. Para
compras com a **mesma data de liquidação**, passe o preço médio pago, ponderado pela quantidade, e uma
posição com a quantidade somada. A B3 dá um preço médio às compras de cada data de liquidação
([Manual, seção 7.4.2.6, p. 306](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=306)).

Compras de **datas de liquidação diferentes** não entram no mesmo preço médio: chame a função uma vez para
cada data e some os totais.

```python
from decimal import Decimal

from purecore_b3 import MarginPosition, MaximumMargin, calculate_theoretical_margin
from purecore_b3.unit_margin import calculate_required_margin

bova11 = MaximumMargin(
    instrument_id="200003162198",
    instrument_class="equity",
    holding_day=2,
    reference_price=Decimal("164.69"),
    long_value=Decimal("135.0458"),
    short_value=Decimal("194.3342"),
)

# 100 a 170,00 e 300 a 150,00, com a mesma data de liquidação e recurso de liquidez
quantity = 100 + 300
average_price = (100 * Decimal("170.00") + 300 * Decimal("150.00")) / quantity

result = calculate_theoretical_margin(
    [MarginPosition(instrument_id="200003162198", holding="unsettled", quantity=quantity)],
    unit_margins=[
        calculate_required_margin(
            bova11,
            holding="unsettled",
            purchase_price=average_price,
            sale_covered_by_liquidity=True,
        )
    ],
)

print(result.total)  # 7981.6800
```

## Entrada

`MarginPosition` tem `instrument_id`, `holding` (o mesmo de `calculate_required_margin`, que diz o lado),
`quantity` (um ou mais, sem sinal) e, se preciso, `holding_day` próprio.

`calculate_theoretical_margin(positions, unit_margins=..., holding_day=2)`. O prazo é em dias úteis. O
padrão 2 é escolha deste pacote para o teste de sanidade, **não** uma regra publicada pela B3; um prazo maior
muda o número.

## Saída

`GrossTheoreticalMargin`:

| Campo | Descrição |
|-------|-----------|
| `total` | soma das linhas |
| `lines` | uma `MarginLine` por posição: quantidade, `unit_margin`, `holding_day` e o produto (`amount`) |
| `missing` | posições sem margem por unidade; **não** contam como zero |
| `is_partial` | verdadeiro quando `total` deixa posições de fora |

Levanta `ValueError` para margem por unidade de outra medida ou repetida, e para posição que só tem margem
de outro prazo.
