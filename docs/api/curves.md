# **Curvas**

Módulo `purecore_b3.curves`: do cenário por vértice ao fator ou preço no prazo do contrato.

> **Veja também:** [Tipos](portfolio.md) · [Método](../method.md) · [Exemplo](../examples.md)

As duas funções também são exportadas por `purecore_b3`: `from purecore_b3 import convert_rates` e
`from purecore_b3.curves import convert_rates` dão a mesma função.

---

!!! warning "Cupom cambial"
    `interpolate_curve` faz a interpolação forward. A versão 1.22 da B3 também imprime uma linear para taxa
    simples em base 360, e não diz se ela vale para a curva `CUPOM`. Veja [Decisões](../decisions.md).

## `convert_rates(rates, *, days, year_base, compounding)`

Transforma taxas ao ano em fatores ao período de cada vértice.

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `rates` | `NDArray[float64]` | taxas em fração (`0.1366`), com o vértice no último eixo |
| `days` | sequência de `int` | dias de cada vértice: de saque se a base é 252, corridos se é 360 |
| `year_base` | `int` | `252` ou `360` |
| `compounding` | `str` | `"simple"` ou `"compound"` |

## `interpolate_curve(values, *, vertex_days, target_days)`

Lê a curva de cada cenário e dia no prazo que resta, e devolve a matriz `(cenários, dias)`.

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `values` | `NDArray[float64]` | preços ou fatores, `(cenários, dias, vértices)` |
| `vertex_days` | sequência de `int` | dias de cada vértice na base de interpolação, crescentes |
| `target_days` | sequência de `int` | prazo que resta em cada dia de `values`, na mesma base |

As duas levantam `ValueError` para um valor errado e `TypeError` para um tipo errado: um dia que não é
inteiro, outra palavra em `compounding`, ou dias que não são uma sequência. Um array do NumPy não é uma
sequência: passe `dias.tolist()`.

## Prazo fora da curva

`interpolate_curve` levanta `UncoveredPositionError` quando o prazo de **qualquer** dia fica antes do
primeiro vértice ou depois do último, e não devolve a matriz. O prazo zero, o do dia do vencimento, está
sempre fora.

- **Contrato perto do vencimento:** com o primeiro vértice em 6 dias, um contrato a 7 dias do vencimento
  levanta erro em `[7, 6, 5]`, mesmo que o encerramento não chegue ao terceiro dia. A curva não cobre esse
  contrato.
- **Colunas depois do vencimento:** não peça prazo para elas. Interpole só até o último dia antes do
  vencimento e repita a última coluna, como em [`Scenarios`](portfolio.md#scenarios).

## Dias que mudam de um dia para o outro

`days` e `vertex_days` valem para todos os dias da chamada. Se os dias de um vértice mudam com o dia do
encerramento, converta cada dia com os seus, como no [exemplo](../examples.md#dias-do-vertice-em-cada-data).
