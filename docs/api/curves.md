# **Curvas**

Módulo `purecore_b3.curves`: do cenário por vértice ao fator ou preço no prazo do contrato.

> **Veja também:** [Tipos](portfolio.md) · [Método](../method.md) · [Exemplo](../examples.md)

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

As duas levantam `ValueError` para entrada errada. `interpolate_curve` levanta `UncoveredPositionError`
quando o prazo fica antes do primeiro vértice ou depois do último.
