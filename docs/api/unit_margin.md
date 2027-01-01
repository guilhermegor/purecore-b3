# **Margem por unidade**

Módulo `purecore_b3.unit_margin`: transforma um registro do arquivo `MT` em margem por unidade, zero ou
positiva, em reais, e calcula o deságio de um ativo dado em garantia.

> **Veja também:** [Método](../method.md) · [Decisões](../decisions.md)

---

!!! warning "Ainda não conferido"
    Comparadas com o simulador da B3, em 100 unidades: a compra de ação liquidada e a não liquidada, com
    recurso de liquidez e sem ele, e, sem recurso, a opção comprada (15 opções, o simulador pede 0) e a vendida
    (16 opções, o simulador pede `−100 × short_value` do arquivo, com diferença abaixo de 0,01). Para opções, um preço informado não muda
    a resposta, o que não prova que um prêmio por pagar nunca é chamado. Futuros, ação emprestada, a perda no
    pior cenário e o deságio **não** foram comparados ([Validação](../validation.md#opcao-comprada),
    [#4](https://github.com/guilhermegor/purecore-b3/issues/4)).

## `MaximumMargin`

Um instrumento em um prazo (`holdingDay`). Importe de `purecore_b3`. Um campo vazio levanta `TypeError`:
ele nunca vira 0. Um valor com mais de 20 dígitos inteiros ou 40 casas decimais levanta `ValueError`.

| Campo | No arquivo `MT` |
|-------|-----------------|
| `instrument_id` | identificação do instrumento. O código de negociação **não** é chave |
| `instrument_class` | não está no arquivo: `future`, `option` ou `equity` (ação, unit, ETF, BDR) |
| `holding_day` | `holdingDay` |
| `reference_price` | preço de referência, cotado para `price_factor` unidades |
| `long_value` | margem teórica máxima, comprada, `phi1` |
| `short_value` | margem teórica máxima, vendida, `phi1` |
| `market` | não está no arquivo: mercado do registro, no cadastro de instrumentos. Obrigatório para ação (`round_lot`, `odd_lot` ou `block_lot`); `None` para futuro e opção. **Não há padrão** |
| `price_factor` | não está no arquivo: campo `PRIC_FCTR` do cadastro de instrumentos (`IN`). **Não há padrão** |

O preço de uma unidade é `reference_price / price_factor`. Quando a divisão não termina, o quociente é
truncado em 400 dígitos, sem depender do contexto decimal de quem chama.

| `market` | Código de mercado da B3 | Sufixo |
|---|---|---|
| `round_lot`, lote padrão | 10 (5 nos ETFs de renda fixa) | |
| `odd_lot`, fracionário | 20 | `F` |
| `block_lot`, grandes lotes (`BLOCK LOT`) | 21 | `M` e `Q` ([FAQ da B3](https://www.b3.com.br/data/files/0C/B7/4A/15/CA27D910973186D9AC094EA8/FAQ%20-%20Negociacao%20Grandes%20Lotes%20_PT_%20-%20V2.pdf)) |

No cadastro de 23/12/2026, o mercado 21 também tem 79 códigos terminados em `R`, que o FAQ não explica.
Vale o código de mercado: são `block_lot`.

A perda no pior cenário de `odd_lot` e `block_lot` levanta `UncoveredPositionError`: o preço de referência
deles é antigo. A margem requerida não usa esse preço e é respondida.

## `calculate_required_margin` e `calculate_worst_scenario_loss`

A primeira dá a margem requerida, para comparar com o IMBARQ014. A segunda dá a perda no pior cenário,
para comparar com o RCF. Não há medida padrão. As duas devolvem `UnitMargin`, com o instrumento, o
`holding`, o prazo, a medida (`measure`) e o valor (`amount`).

| `holding` | Classe | Margem requerida | Perda no pior cenário |
|-----------|--------|------------------|-----------------------|
| `long` | futuro | `−long_value` | igual, sem o fluxo neutro, e por isso pode diferir do RCF ([leitura](../decisions.md#em-futuro-a-margem-e-a-perda-sao-iguais)) |
| `long` | opção | `−long_value`, que é 0 | levanta `UncoveredPositionError` |
| `short` | futuro | `−short_value` | igual, sem o fluxo neutro |
| `short` | opção | `−short_value` | `−short_value − prêmio`, com prêmio = `reference_price / price_factor`; com prêmio 0 ou acima de `−short_value`, levanta `UncoveredPositionError` |
| `settled` | ação | 0 | `max(referência − long_value, 0)`; com referência 0, levanta `UncoveredPositionError` |
| `unsettled` | ação | com recurso: `max(preço de compra − long_value, 0)`; sem: preço de compra | `max(referência − long_value, 0)`; com referência 0, levanta `UncoveredPositionError` |
| `borrowed` | ação | `short_value` | `max(short_value − referência, 0)`; com referência 0, levanta `UncoveredPositionError` |

Em todas as linhas, levantam `UncoveredPositionError`: um `holding` que não é da classe, e um registro com 0
nas colunas comprada e vendida ([abaixo](#zero-nos-dois-lados)), menos na margem requerida que não lê o
arquivo. Num futuro, levanta o lado que o arquivo traz como 0, como o comprado do `DI1F27` a poucos dias
do vencimento. Na perda de uma ação, levanta também o valor no pior cenário além do preço de referência:
`long_value` acima dele, ou `short_value` abaixo, na tomada em empréstimo.

A opção comprada não exige margem, mas o titular pode perder o prêmio. A perda seria o preço de referência
menos o valor no pior cenário, e o arquivo não traz esse valor.

Com várias compras do mesmo ativo e da mesma data de liquidação, `purchase_price` é o preço médio pago,
ponderado pela quantidade ([Manual, seção 7.4.2.6, p. 306](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=306)). Datas de liquidação diferentes ficam
em cálculos separados. Exemplo em [Margem teórica bruta](theoretical_margin.md).

`unsettled` exige, na margem requerida, `purchase_price` e `sale_covered_by_liquidity`; nos outros casos
os dois são recusados. `sale_covered_by_liquidity=True` diz que um recurso de liquidez cobre toda a
venda; `False`, que não há recurso. **Não há padrão.** Um recurso que cobre só uma parte não é coberto:
a função não o aceita. O cálculo de carteira (`calculate_balance`) aceita a compra não liquidada como
`SpotTrade(settled=False)`, com o recurso de liquidez limitado por `LiquidityResource.limit`
([API](core0.md)).

!!! warning "Compra não liquidada"
    O número depende do recurso de liquidez: com ele sobra o que a venda não paga, sem ele a B3 pede o
    preço inteiro ([Manual, seção 7.4.2.2 (a), p. 264](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=264), [Manual, seção 7.4.2.2 (a), p. 265](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=265) e
    [Manual, seção 7.4.2, p. 304](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=304)). E o participante pode colateralizar as operações à vista no lugar do
    comitente, e então elas não entram na margem dele. Veja
    [Método](../method.md#m3-compra-a-vista-ainda-nao-liquidada).

```python
from decimal import Decimal

from purecore_b3 import MaximumMargin
from purecore_b3.unit_margin import calculate_required_margin, calculate_worst_scenario_loss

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

print(calculate_required_margin(bova11, holding="borrowed").amount)  # 194.3342
print(calculate_worst_scenario_loss(bova11, holding="borrowed").amount)  # 29.6442
print(
    calculate_required_margin(
        bova11,
        holding="unsettled",
        purchase_price=Decimal("170.00"),
        sale_covered_by_liquidity=True,
    ).amount
)  # 34.9542
```

## Zero nos dois lados

Um registro com 0 nas colunas comprada e vendida não é uma margem calculada, e levanta
`UncoveredPositionError`. A exceção é a margem requerida que não lê o arquivo: opção comprada, ação
liquidada e compra não liquidada sem recurso. Numa opção, `long_value` diferente de 0 também é recusado. Veja [Decisões](../decisions.md).

## `calculate_haircut`

`calculate_haircut(reference_price=..., minimum_value=...)` devolve `1 − minimum_value / reference_price`,
como fração (`0.18`). `minimum_value` é um dos dois valores mínimos de colateral do arquivo, `phi1` ou `phi2`.
Preço 0, ou valor acima do preço, levanta `UncoveredPositionError`. Valor mínimo 0 dá deságio 1: o ativo
não vale nada como garantia. Os dois valores são em reais, para **uma** unidade. O arquivo já traz o valor
mínimo assim; só o preço de referência é dividido pelo `PRIC_FCTR`.

!!! warning "Título público internacional"
    O preço de referência dele está na moeda do título, para 100 de valor de face. Sem converter, o
    `Note 20271031` daria um deságio de 0,95, sem erro. Veja
    [Decisões](../decisions.md#desagio-1-valor-minimo-preco-de-referencia).
