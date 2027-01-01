# **`operations`**

Módulo `purecore_b3.operations`: as operações da estratégia otimizada, como quem chama as descreve. Os
nomes também estão em `purecore_b3` e em `purecore_b3.core0`.

> **Veja também:** [core0](core0.md) · [Método](../method.md#16-a-estrategia-otimizada-como-estimativa)

---

## `Structured`

Uma operação estruturada, como um FRC.

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `long_leg` | `str` | instrumento cuja posição a operação encerra |
| `short_legs` | sequência de `str` | a ponta curta de cada dia, de D+1 a D+T |
| `daily_limits` | sequência de `int` | o máximo de operações em cada dia |

## `Rolling`

Uma operação estruturada de rolagem, como o DR1.

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `short_leg` | `str` | o vencimento de onde se rola |
| `long_leg` | `str` | o vencimento para onde se rola |
| `day` | `int` | o único dia, D+t, em que é negociada, antes do último do horizonte |
| `limit` | `int` | o máximo de operações nesse dia |

Um campo de outro tipo, como um dia fracionário, levanta `TypeError`. As sequências são copiadas.
