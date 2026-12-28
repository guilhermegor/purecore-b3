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

## Margem comparada com o simulador da B3

Simulador em 28/12/2026, com os arquivos de 23/12/2026, sem recurso de liquidez e sem garantia. O pacote
calcula com os 10 mil cenários públicos e trunca em centavos.

| Carteira | Simulador (R$) | Pacote (R$) |
|----------|----------------|-------------|
| +1 `XFIG27` | 10.121,9185 | 10.121,91 |
| -1 `XFIG27` | 9.992,6744 | 9.992,67 |
| +1 ou -1 `XFIJ27` | 10.062,0900 | 10.062,09 |
| +1 `XFIG27`, -1 `XFIJ27` | 20.184,0085 | 20.184,00 |
| +2 `XFIG27`, -1 `XFIJ27` | 30.305,9271 | 30.305,92 |
| +1 `BITF27` | 1.350,1275 | 1.350,12 |
| -1 `BITF27` | 1.342,9238 | 1.342,92 |
| +1 `BITG27` | 1.342,7879 | 1.342,78 |
| -1 `BITG27` | 1.345,5009 | 1.345,50 |
| +1 `BITF27`, -1 `BITG27` | 7,5863 | 7,58 |
| +2 `BITF27`, -1 `BITG27` | 1.357,7138 | 1.357,71 |
| +1 `WING27` | 6.190,9115 | 6.190,79 |
| -1 `WING27` | 6.090,4438 | 6.090,56 |
| +1 `WING27`, +1 `XFIG27` | 16.312,8300 | 16.312,71 |
| +1 `WING27`, -1 `XFIG27` | 16.148,9162 | 16.148,80 |
| -1 `WING27`, -1 `XFIG27` | 16.048,4485 | 16.048,56 |
| +1 `WING27`, +1 `BITF27` | 7.541,0390 | 7.540,92 |
| +1 `WING27`, -1 `BITF27` | 7.531,4360 | 7.531,32 |

As carteiras com `WING27` diferem em até 12 centavos. As taxas são publicadas com 4 casas, e meia unidade na
quarta casa de uma delas já move esta margem em cerca de 20 centavos. As demais diferem só pelo corte em centavos. O número do pior
cenário das carteiras com `WING27` difere em 1 ou 2 do que o simulador informa, e isso não foi investigado.

**Como os arquivos foram lidos:**

| Entrada | Arquivo | Leitura |
|---------|---------|---------|
| preço à vista do Ibovespa | `CenariosTipoSpot`, fator 2923 | o nível de cada dia, com o fechamento (166.987) como nível de hoje |
| juro (`PRE`) e custo (`FCYBR`) | `CenariosTipoCurva`, fatores 2962 e 2951 | `convert_rates` (252, composta) e `interpolate_curve` |
| `XFI` e `BIT` | `CenariosTipoCurva`, fatores 11250 e 12867 | `interpolate_curve` sobre o preço; os envelopes do `XFI` são os cenários 10000 e 9999 |

O prazo de hoje, em dias úteis de juros, é 36 (`WING27`), 38 (`XFIG27`), 75 (`XFIJ27`), 25 (`BITF27`) e
43 (`BITG27`), e nos pregões seguintes cai 2, 3, 4, 6, 7, 8, 9, 10, 11 e 12. Os multiplicadores são 0,2
(`WING27`), 10 (`XFI`) e 0,01 (`BIT`).

## Falta conferir

A comparação cobre só as carteiras acima. DI1, dólar, os outros contratos e o recurso de liquidez não foram
comparados aqui, e não há uma tolerância declarada para o pacote. Acompanhe em
[#4](https://github.com/guilhermegor/purecore-b3/issues/4).

Os envelopes do arquivo `CN` não servem para conferir a margem: a B3 calcula a margem teórica máxima com os
cenários completos.
