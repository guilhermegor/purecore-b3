# **Método**

As regras que o pacote aplica e de onde vem cada uma. As páginas são as impressas no rodapé dos
documentos:

- **Manual**: B3, [Manual de Administração de Risco da Câmara B3](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf), 06/07/2026.
- **Fórmulas**: B3, [CORE – Fórmulas e Mapeamentos](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf), versão 1.19, março de 2025.

> **Veja também:** [Validação](validation.md) · [`core0`](api/core0.md)

---

## Módulos

| Módulo | O que calcula | Regra própria | Manual | Estado |
|--------|---------------|---------------|--------|--------|
| `core0` | posições alocadas, com garantia depositada pelo comitente (um fundo é um) | as posições se compensam dentro da carteira | 7.7, p. 344 | futuros listados |
| `core1` | operações ainda não alocadas, sob o participante | ganho não compensa perda | 7.8, p. 352 | [adiado](https://github.com/guilhermegor/purecore-b3/issues/14) |
| `core2` | posições à vista alocadas, com garantia depositada pelo participante | soma os N comitentes de maior risco | 7.9, p. 355 | [adiado](https://github.com/guilhermegor/purecore-b3/issues/15) |

O participante é o participante de negociação pleno (PNP) ou o participante de liquidação. O que
separa os módulos é **quem deposita a garantia** e se a operação já foi alocada a um comitente, não
se o investidor é pessoa física ou instituição.

## Etapas do `core0` para futuros

| Regra | Fonte |
|-------|-------|
| O encerramento começa no prazo mínimo do contrato e respeita o limite de liquidez diária | Manual, 7.4.1, p. 253, e 7.4.2.1 (a), p. 255-256 |
| Um contrato encerrado em um dia ainda recebe o ajuste daquele dia, liquidado no dia seguinte | Manual, figuras 7.3 e 7.4, p. 255-256 |
| O encerramento otimizado não se aplica quando tudo encerra no dia | Manual, 7.4.2.7, item B.ii, p. 318 |
| Fluxo de caixa por dia e por cenário | Manual, 7.5, p. 332-333 |
| Perda permanente: saldo negativo no fim do encerramento | Manual, 7.6.4, p. 338, equação 7.8 |
| Perda transitória: caixa que falta no caminho, além da permanente | Manual, 7.6.5, p. 338, equação 7.9 |
| Risco: a pior soma das duas perdas entre os cenários | Manual, 7.6.6, p. 340, e 7.7.1, p. 344, equação 7.13 |
| Contratos perto do vencimento: calcula com e sem eles e fica com o pior | Manual, 7.6.8, p. 341-342 |

## Ajuste diário por fórmula

`S` é o preço à vista, `i` o fator de juro, `c` o fator de custo de carregamento, `v` o preço da
curva forward, `M` o multiplicador e `N` a unidade de apregoação ou o valor nocional.

| Fórmula da B3 | Ajuste do dia `t` | Fonte |
|---------------|-------------------|-------|
| 1, taxa de câmbio | variação de `S × i / c`, vezes `M × N` | Fórmulas, p. 4 e 32 |
| 6, DI1 | `(N / i[t] − índice[t] / índice[t−1] × N / i[t−1]) × M` | Fórmulas, p. 6 e 34 |
| 8, índice | variação de `S × i / c`, vezes `M × N` | Fórmulas, p. 10 e 35 |
| 10, curva forward | variação de `v`, vezes `M` | Fórmulas, p. 11 e 36 |

## Leituras que não estão escritas no documento

- **Fórmula 8:** a B3 imprime a fórmula sem `M × N`, mas define os dois logo abaixo dela. O pacote
  aplica os dois, porque a margem teórica máxima do `WING27` é um quinto da do `INDG27`.
- **Centavos:** o resultado é truncado, não arredondado. É o que os arquivos da B3 mostram.
- **Fatores de risco independentes** (Manual, 7.10.2, p. 362-365) ainda não são tratados, e o pacote
  não tem como perceber um deles. Confira a coluna `INDICADOR_FPR_INDEPENDENTE_MODELO_GENERICO` do
  arquivo `MP` antes de usar o resultado. Acompanhe em [#11](https://github.com/guilhermegor/purecore-b3/issues/11).
