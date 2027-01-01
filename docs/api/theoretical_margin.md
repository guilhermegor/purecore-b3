# **Margem teórica bruta**

Módulo `purecore_b3.theoretical_margin`: a margem que cada posição exigiria sozinha, e a soma delas.

> **Veja também:** [Margem por unidade](unit_margin.md) · [Método](../method.md) · [Decisões](../decisions.md)

---

!!! warning "Para que serve, e o que não é"
    É uma referência para conferir uma chamada de margem, só como teste de sanidade. **Não** é a margem da B3
    para a carteira (`core0`), e **pode errar para os dois lados**:

    - **para cima**, quando posições se compensam: comprado em 1 `DOLF27` e vendido em 5 `WDOF27`, a soma dá
      68.317,08 e a B3 pede 0;
    - **para baixo**, quando a posição passa do limite de liquidez diária (ou tem adicional de concentração):
      200.000 `DOLF27`, contra um limite de 53.000 por dia, pedem 8% (comprado) e 27% (vendido) mais que
      200.000 vezes um contrato;
    - **para baixo** também com uma só posição de futuro de dólar: um `WDOG27` vendido pede 9.010,31, e a
      margem por unidade do arquivo, no prazo 2, é 7.086,37. É o encerramento otimizado ([#46](https://github.com/guilhermegor/purecore-b3/issues/46)).

    Os casos foram medidos no simulador ([Validação](../validation.md#margem-teorica-bruta)).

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
    market="round_lot",
    price_factor=1,
)

result = calculate_theoretical_margin(
    [MarginPosition(instrument_id="200003162198", holding="borrowed", quantity=100)],
    unit_margins=[calculate_required_margin(bova11, holding="borrowed")],
)

print(result.total, result.is_partial)  # 19433.4200 False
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
    market="round_lot",
    price_factor=1,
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
| `lines` | uma `MarginLine` por posição com margem por unidade: quantidade, `unit_margin`, `holding_day` e o produto (`amount`) |
| `missing` | posições sem margem por unidade; **não** contam como zero |
| `is_partial` | verdadeiro quando `total` deixa posições de fora |

**Leia `is_partial` junto com `total`.** Quando ele é verdadeiro, `total` cobre só as linhas listadas em
`lines`. Passe em `positions` também a posição cuja margem por unidade foi recusada, e deixe de fora só a
margem: ela aparece em `missing`. Uma posição que não é passada não é vista, e `is_partial` fica falso. O que fazer com um contrato que a B3 não cobre é decisão de quem chama.

Uma opção entra como as demais posições, com a margem por unidade de [`unit_margin`](unit_margin.md): a
função não encerra a opção, e um `OptionPosition` levanta `TypeError`. Sem margem por unidade, a opção
aparece em `missing`.

Uma lista vazia de posições devolve `total` 0, sem nada em `missing`.

Levanta `ValueError` para margem por unidade de outra medida ou repetida, para um instrumento com margens de
futuro ou opção e também de ação, e para posição que só tem margem de outro prazo.
