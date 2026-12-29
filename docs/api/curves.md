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
| `target_days` | sequência de `int` | prazo que resta em cada dia de `values`, na mesma base: [`count_closeout_terms`](calendar.md) conta |

!!! warning "`target_days` segue o calendário"
    É uma leitura, que nenhum documento da B3 escreve. A coluna `t` é a `t`-ésima sessão de negociação da B3 depois da data do cálculo, e o prazo dela é
    contado a partir da data dessa sessão. Por isso um dia útil sem sessão também conta: depois de
    23/12/2026, um contrato a 26 dias úteis do vencimento usa `[26, 24, 23, 22, 20]`, e não
    `[26, 25, 24, 23, 22]`. [`count_closeout_terms`](calendar.md) conta esses prazos a partir das datas. Ver
    [Decisões](../decisions.md) e [Validação](../validation.md).

!!! warning "`target_days` segue o calendário"
    É uma leitura, que nenhum documento da B3 escreve. A coluna `t` é a `t`-ésima sessão de negociação da B3 depois da data do cálculo, e o prazo dela é
    contado a partir da data dessa sessão. Por isso um dia útil sem sessão também conta: depois de
    23/12/2026, um contrato a 26 dias úteis do vencimento usa `[26, 24, 23, 22, 20]`, e não
    `[26, 25, 24, 23, 22]`. `DatesBRB3().is_working_day` e `DatesBRAnbima().is_working_day`, do
    `purecalendars`, dizem se há sessão e se o dia conta para a taxa. Ver
    [Decisões](../decisions.md) e [Validação](../validation.md).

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
- **Dia do vencimento:** para fator de juro e de custo de carregamento, use `1`. Não resta prazo, e as
  fórmulas de capitalização dão 1 com zero dias. **Não repita a coluna anterior:** o `core0` usa a coluna do
  vencimento quando o encerramento termina nesse dia, e a margem sai errada sem aviso. Interpole só até a
  véspera e junte a coluna de uns:

  ```python
  factors = np.column_stack(
      [
          interpolate_curve(values[:, :2], vertex_days=vertex_days, target_days=[2, 1]),
          np.ones(len(values)),
      ]
  )
  ```

- **Depois do vencimento:** repita o `1`. O `core0` lê essas colunas e exige que sejam finitas, e positivas
  para juro e carregamento, mas elas não somam ao risco, como em [`Scenarios`](portfolio.md#scenarios).
- **Preço forward (fórmula 10):** não há regra parecida. O preço no vencimento não é 1, a curva não o
  cobre, e o pacote não diz qual usar.
- **Preço forward igual a zero:** `interpolate_curve` só aceita valores positivos, mesmo no prazo de um
  vértice. Uma curva com preço zero vai direto para `Scenarios`, sem passar pela função.

## Os dias dos vértices não mudam de um dia para o outro

`days` e `vertex_days` valem para todos os dias da chamada. Nas curvas da B3, passe os dias do arquivo, os
mesmos em cada dia do encerramento; só `target_days` acompanha as sessões. Refazer a contagem dos dias
corridos a partir de cada sessão não reproduz a margem da B3: veja
[Decisões](../decisions.md#os-dias-de-um-vertice-em-d1-d2-e-seguintes-os-do-arquivo) e o
[exemplo](../examples.md#os-dias-do-vertice-sao-os-do-arquivo).
