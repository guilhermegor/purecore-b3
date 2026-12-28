# **Validação**

O que foi conferido com números que a B3 publica, como repetir a conferência e o que ainda falta.

> **Veja também:** [Método](method.md) · [Decisões](decisions.md)

---

## Exemplo do Manual

A carteira da seção 7.4.2.6 (b) começa em [Manual, seção 7.4.2.6 (b), p. 313](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=313). Os testes estão em [`test_core0.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0.py).

| O que | Número da B3 | Onde | Pacote |
|-------|--------------|------|--------|
| Ajustes da posição vendida em dólar | 109.651 e 113.009 | [Manual, seção 7.4.2.6 (b), p. 314](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=314) | 222.660,00, a soma |
| Saldo até D+3, a maior falta de caixa | −131.144 | [Manual, seção 7.4.2.6 (b), p. 316](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=316) | entrada do teste |
| Perda permanente | −63.066 | [Manual, seção 7.6.6, p. 340](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=340) | −63.066 |
| Perda transitória | −68.078 | [Manual, seção 7.6.6, p. 340](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=340) | −68.078 |

No teste do dólar, os preços foram escolhidos para dar os ajustes que a B3 imprime. Ele confere o sinal, a
quantidade e a regra dos dois dias, não o cenário da B3.

## Preço de ajuste do `DOLG27` em 23/12/2026

O preço sai da fórmula 1, `S × i / c`, com os fatores neutros do arquivo
[`CN`](https://www.b3.com.br/pesquisapregao/download?filelist=CN261223.zip) (cenário 9998), e é comparado com o preço de referência do arquivo
[`MT`](https://www.b3.com.br/pesquisapregao/download?filelist=MT261223.zip).

| Termo | Fator da B3 | Valor | Fator para o prazo |
|-------|-------------|-------|--------------------|
| `S` | `DOLAR` | 5,6478 por dólar | × 1.000 |
| `i` | `PRE`, vértice 26 | 13,66% ao ano | `1,1366 ^ (26 / 252)` |
| `c` | `CUPOM`, vértice 40 | 5,62% ao ano | `1 + 0,0562 × 40 / 360` |

O resultado é 5.687,4, e a B3 publicou 5.687,41. A diferença cabe nas 4 casas dos fatores publicados.

**O que não fechou:** a mesma leitura não reproduz o preço do `INDG27` com a curva `FCYBR`. A causa ainda não
é conhecida ([#12](https://github.com/guilhermegor/purecore-b3/issues/12)).

## Multiplicador do futuro de índice

No arquivo [`MT` de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=MT261223.zip), dia 2, a margem teórica máxima de um
contrato comprado é 30.954,5575 no `INDG27` e 6.190,9115 no `WING27`. A segunda é um quinto da primeira, a
razão entre os multiplicadores (1 e 0,2). Sem `M`, as duas seriam iguais.

## Falta conferir

O resultado completo ainda **não** foi comparado com o [simulador de margem](https://simulador.b3.com.br/)
da B3, que só responde em dia útil. A comparação precisa dos 10 mil cenários da sessão. Enquanto ela
não existe, não há tolerância a declarar. Acompanhe em [#4](https://github.com/guilhermegor/purecore-b3/issues/4).

Os envelopes do arquivo `CN` não servem para conferir a margem: a B3 calcula a margem teórica máxima com os
cenários completos.

## Margem por unidade

`unit_margin` foi testado com os registros de `DI1F29`, `PETRA469W4`, `BOVA11`, `VALE3` e `PETR4` do `MT` e
com o exemplo de `USIM5` da Nota técnica (margem de 6.950.000 para um nocional de 5.000.000, tomando 1 real
de nocional como unidade).

### Compra não liquidada

Comparada com o simulador da B3 em 28/12/2026, com 1.000.000 de recurso de liquidez e 100 unidades. O valor é
o `totalDeficitSurplus` da resposta, com o sinal trocado.

| Posição | Simulador | `100 × max(preço − venda no pior cenário, 0)` |
|---------|-----------|-----------------------------------------------|
| `BOVA11` comprado a 130,00 | 0 | 0 |
| `BOVA11` comprado a 164,69 | 2.964,42 | 2.964,42 |
| `BOVA11` comprado a 170,00 | 3.495,42 | 3.495,42 |
| `BOVA11` liquidado | 0 | 0 |
| `PETR4` comprado a 50,00 | 2.127,20 | 2.127,20 |

A venda no pior cenário é a margem comprada do `MT` de 23/12/2026, prazo 2: 135,0458 no `BOVA11` e 28,728 no
`PETR4`.

**Sem recurso de liquidez** o simulador pede o preço inteiro pago: 13.000, 16.469 e 17.000 nas três compras de
`BOVA11`, o mesmo que a função com `sale_covered_by_liquidity=False`.

**Falta conferir:** várias compras juntas, datas de liquidação diferentes e um recurso que cobre só uma parte.
O restante de `unit_margin` não foi comparado.

## Margem teórica bruta

Testada com posições sintéticas e com o `USIM5` da Nota técnica. **A conferência com o simulador de margem da
B3 ainda não foi feita**: um instrumento sozinho, comprado e vendido, para um futuro, uma opção, uma ação e um
ETF, em dia útil. Só a compra não liquidada de um ativo foi conferida, acima. Acompanhe em [#23](https://github.com/guilhermegor/purecore-b3/issues/23).
