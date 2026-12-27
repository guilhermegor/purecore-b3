# **`core0`**

Módulo `purecore_b3.core0`: margem de posições alocadas, com garantia depositada pelo comitente.

> **Veja também:** [Tipos](portfolio.md) · [Método](../method.md) · [Erros](errors.md)

---

## `calculate_risk(positions, *, scenarios)`

Calcula a margem de uma carteira de futuros antes de qualquer garantia e devolve um `RiskResult`.

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `positions` | sequência de `Position` | a carteira, com cada contrato no máximo uma vez |
| `scenarios` | `Scenarios` | o caminho de cada fator de risco que os contratos usam |

As posições já devem estar marcadas ao preço de ajuste de hoje: o ajuste de hoje não entra no
resultado.

Levanta `ValueError` para carteira vazia, contrato repetido ou fator de risco ausente, e
`UncoveredPositionError` para uma posição que precisa de uma regra que esta versão não tem.
