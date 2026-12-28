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
