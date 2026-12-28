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

## Simulador de margem da B3

Comparação feita em 28/12/2026, das 09h48 às 10h01 UTC (carteiras de `XFI` e `BIT` depois das 10h15), no [simulador de margem](https://simulador.b3.com.br/)
por meio do cliente `integrations_b3.margin_simulator` (`integrations-b3` 0.1.3), só com posições
sintéticas. O simulador não informa a data da sessão. Fora o dólar, os valores são os do arquivo
[`MT` de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=MT261223.zip), dia 2 (o de 24/12 tem as mesmas
margens para estes instrumentos).

O teste [`test_margin_simulator.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/integration/test_margin_simulator.py) repete as relações que não
dependem da sessão. Ele é pulado enquanto o `integrations-b3`, que não é dependência do pacote, não
está instalado.

### Um instrumento sozinho

"Nosso" é a regra da margem por unidade ([#13](https://github.com/guilhermegor/purecore-b3/issues/13),
ainda fora da `main`) aplicada ao `MT`. Valores em reais; a diferença é simulador menos nosso.

| Caso | Nosso | Simulador | Diferença |
|------|-------|-----------|-----------|
| `BOVA11` comprado liquidado, 100 | 0,00 | 0,00 | 0 |
| `BOVA11` vendido (emprestado), 100 | 19.433,42 | 19.433,42 | 0 |
| `PETR4` comprado liquidado, 100 | 0,00 | 0,00 | 0 |
| `PETR4` vendido, 100 | 5.130,00 | 5.130,00 | 0 |
| `DI1F29` comprado / vendido, 1 | 3.334,31 / 2.739,62 | 3.334,31 / 2.739,62 | 0 |
| `INDG27` comprado / vendido, 1 | 30.954,56 / 30.452,22 | 30.954,56 / 30.452,22 | 0 |
| `WING27` comprado / vendido, 1 | 6.190,91 / 6.090,44 | 6.190,91 / 6.090,44 | 0 |
| `CCMH27` comprado / vendido, 1 | 2.464,92 / 2.097,67 | 2.464,92 / 2.097,67 | 0 |
| `BGIG27` comprado / vendido, 1 | 7.636,13 / 7.166,59 | 7.636,13 / 7.166,59 | 0 |
| `DOLG27` comprado, 1 | 35.591,90 | 35.800,85 | +208,94 |
| `DOLG27` vendido, 1 | 35.431,87 | 35.901,99 | +470,12 |
| `WDOG27` comprado / vendido, 1 | 7.118,38 / 7.086,37 | 7.703,66 / 9.010,31 | +585,28 / +1.923,94 |
| `PETRA469W4` comprada / vendida, 100 | 0 / 652,92 | 0 / 652,93 | 0 / +0,01 |
| `PETRM469W4` comprada / vendida, 100 | 0 / 1.771,87 | 0 / 1.771,88 | 0 / +0,01 |

O `WDOG27` do simulador é o `MT` do **dia 3**, não do dia 2. O `DOLG27` não é nenhum dos dias do
`MT`. A causa das duas diferenças não é conhecida; o arquivo de limites de liquidez de 23/12 traz 0
para `DOLG27` e `DOLH27`.

### Compra a liquidar

O simulador trata um preço informado na posição como uma compra ainda não paga. A regra do pacote,
`quantidade × max(preço − valor no pior cenário, 0)`, é igual ao déficit (`totalDeficitSurplus`)
quando há recurso de liquidez (R$ 1.000.000 no teste). Sem recurso, a margem é o pagamento inteiro.
Isto confirma o aviso de que a regra pode ficar abaixo da B3.

| Caso, 100 ações | Nosso | Simulador com recurso | Simulador sem recurso |
|-----------------|-------|-----------------------|-----------------------|
| `BOVA11` a 130,00 | 0,00 | 0,00 | 13.000,00 |
| `BOVA11` a 164,69 | 2.964,42 | 2.964,42 | 16.469,00 |
| `BOVA11` a 170,00 | 3.495,42 | 3.495,42 | 17.000,00 |
| `PETR4` a 50,00 | 2.127,20 | 2.127,20 | 5.000,00 |

Os dois campos da resposta, o risco antes do recurso (`riskWithoutCollateral`) e o que falta depositar
(o negativo de `totalDeficitSurplus`):

| Carteira | Recurso pedido | Antes do recurso | A depositar |
|----------|----------------|------------------|-------------|
| 100 `BOVA11` a 170,00 | 5.000 | 17.000,00 | 12.000,00 |
| 1 `WING27` comprado | 1.000.000 | 6.190,91 | 6.190,91 |
| as duas juntas | 1.000.000 | 23.190,91 | 9.686,33 |
| as duas juntas | 0 | 23.190,91 | 23.190,91 |

O recurso cobre no máximo o valor de venda da ação no pior cenário (13.504,58), e o pagamento soma à
perda do futuro sem compensação.

Uma **venda** com preço reduz a margem para `max(valor do lado vendido no `MT` − quantidade × preço, 0)`.
O pacote não cobre esse caso. O preço informado num futuro (`DI1F29`, `DOLG27`, `INDG27`) não muda o
resultado.

### `core0` com os cenários da sessão

Os 10 mil cenários são públicos, um arquivo por fator dentro dos ZIP
`https://download.bmfbovespa.com.br/FTP/IPNv2/RISCO/CenariosTipoCurva261223.zip` e
`CenariosTipoSpot261223.zip`. O `core0` da `main` rodou com os fatores de prazo do
[#12](https://github.com/guilhermegor/purecore-b3/issues/12), ainda fora da `main`, o limite de
liquidez diário do arquivo da B3 e encerramento a partir de D+2. No dólar, em que o arquivo traz 0, o
limite usado foi 1 contrato.

Os cenários são contados a partir de 0, como o `core0` e o simulador os contam.

| Carteira | `core0` | Simulador | Diferença | Cenário `core0` / B3 |
|----------|---------|-----------|-----------|----------------------|
| `DI1F29` comprado, 1 | 3.379,18 | 3.334,31 | −44,87 | 8525 / 8525 |
| `DI1F29` vendido, 1 | 2.700,99 | 2.739,62 | +38,63 | 16 / 1231 |
| `DI1F28` comprado, 1 | 1.464,33 | 1.415,46 | −48,87 | 0 / 1227 |
| `DI1F28` vendido, 1 | 1.404,75 | 1.441,49 | +36,74 | 16 / 1231 |
| `DI1F28` comprado + `DI1F29` vendido | 1.663,09 | 1.670,04 | +6,95 | 8834 / 8834 |
| `DOLG27` comprado, 1 | 35.558,77 | 35.800,85 | +242,08 | 24 / 1199 |
| `DOLG27` vendido, 1 | 35.589,33 | 35.901,99 | +312,66 | 4 / 1187 |
| `DOLH27` comprado, 1 | 36.224,26 | 36.804,61 | +580,35 | 24 / 175 |
| `DOLH27` vendido, 1 | 36.386,90 | 37.708,37 | +1.321,47 | 4 / 193 |
| `DOLG27` comprado + `DOLH27` vendido | 1.008,44 | 2.326,00 | **+1.317,56** | 52 / 2419 |
| 1 `INDG27` comprado + 5 `WING27` vendidos | não rodado (fórmula 8 sem fatores, #12) | 0,00 | — | — |

**Não há tolerância a declarar: o `core0` fica abaixo da B3 em vários casos.** No par de dólar o
valor do pacote é menos da metade do da B3.

### Causas encontradas

**DI1.** A fórmula 6 aplica `S[t] / S[t-1]` em todos os dias
([Fórmulas 1.22, seção 2.2 g, p. 6](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=6)), e o
`core0` faz isso. A B3 se comporta como se o **primeiro ajuste do encerramento não fosse corrigido**.
Conferido com o máximo dos 10 mil cenários contra as 84 margens de DI1 do `MT` de 23/12, comprada e
vendida, aceitando só o que o arredondamento das taxas (4 casas) permite:

| Leitura | Margens reproduzidas | Mediana da diferença |
|---------|----------------------|----------------------|
| correção em todos os dias (documento) | 17 de 84 | R$ 36,84 |
| sem correção no primeiro dia | 69 de 84 | R$ 4,49 |
| sem correção no segundo dia | 68 de 84 | R$ 5,09 |
| sem correção em nenhum dia | 21 de 84 | R$ 36,15 |

A terceira leitura, com 68, quase empata na contagem, mas tem diferença máxima maior (R$ 36,67
contra R$ 23,81). Usar no segundo dia o CDI do primeiro dá 71 de 84 e é indistinguível da segunda
linha. As 15 margens fora do arredondamento ficam até 3,7 vezes acima dele, por causa não conhecida. Nenhum
documento lido diz isto: o
[Manual, seção 7.4.2.1 (a), p. 255](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=255)
só diz que o primeiro ajuste usa o preço `P1` simulado. No par `DI1F28` × `DI1F29` as duas leituras
ficam a menos de R$ 13 da B3 e não se separam. Os cenários de número diferente (16 e 1231) dão o mesmo
valor: são cenários repetidos.

**Dólar.** `DOLG27` e `DOLH27` têm limite de liquidez 0, e o `core0` não tem os dois passos que o
Manual descreve para a estratégia otimizada do `core0`
([seção 7.4.2, p. 317-319](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=319)):
imunizar a exposição direcional com o DOL de 1º vencimento (item 21 da tabela de parâmetros) e
encerrar o que sobrar na data máxima, D+10 (item 17). Com a posição mantida até D+10:

| Carteira | `core0` atual | Até D+10, imunizado com `DOLF27` desde D+2 (só posição simples) | Simulador |
|----------|---------------|-----------------------------------------------------------------|-----------|
| `DOLG27` comprado / vendido | 35.558,77 / 35.589,33 | 36.460,23 / 35.649,99 | 35.800,85 / 35.901,99 |
| `DOLH27` comprado / vendido | 36.224,26 / 36.386,90 | 37.548,72 / 36.866,27 | 36.804,61 / 37.708,37 |
| `DOLG27` comprado + `DOLH27` vendido | 1.008,44 | 2.456,38 (sem imunização) | 2.326,00 |

A estrutura se aproxima, mas não fecha (diferenças de até R$ 842). Faltam conferir a construção do
cupom cambial nos prazos intermediários, a quantidade do instrumento de imunização e o vencimento do
`DOLF27` dentro do prazo. A transição de liquidez
([#26](https://github.com/guilhermegor/purecore-b3/issues/26)) não é a causa: só vale perto do 1º
vencimento. O `WDOG27` é igual ao `MT` do dia 3, e nenhuma das duas leituras explica isso.

### Fatores independentes (`XFI`) e `BIT`

| Carteira | Simulador | Soma das pernas |
|----------|-----------|-----------------|
| `XFIG27` comprado / vendido | 10.121,92 / 9.992,67 | — |
| `XFIG27` comprado + `XFIJ27` vendido | 20.184,01 | 20.184,01 |
| 2 `XFIG27` comprados + `XFIJ27` vendido | 30.305,93 | 30.305,93 |
| `BITF27` comprado + `BITG27` vendido | 7,59 | 2.695,63 |
| `WING27` comprado + `XFIG27` comprado | 16.312,83 | 16.312,83 |
| `WING27` comprado + `XFIG27` vendido | 16.148,92 | 16.183,59 |
| `WING27` comprado + `BITF27` vendido | 7.531,44 | 7.533,84 |

Os dois vencimentos de `XFI` não se compensam; os de `BIT` se compensam quase por inteiro.

### Sinal do DI1

"Comprado" no `MT` e no simulador é comprado em **PU**, como o pacote supõe. Nos vencimentos a partir
de 320 dias úteis, o lado comprado do `MT` de 23/12 perde quase o mesmo que o PU perde no extremo de
alta da taxa (envelope do arquivo `CN`); no `DI1F29`, 3.334 contra 3.392 (alta) e 2.724 (queda). Nos
vencimentos curtos o envelope não separa os dois lados.

## Falta conferir

O que resta das diferenças no DI1 e no dólar, o índice (#12), o futuro de fórmula 10 no
`core0`, o prêmio de uma opção comprada a liquidar e a comparação numa sessão que o simulador informe.
Acompanhe em [#4](https://github.com/guilhermegor/purecore-b3/issues/4).

Os envelopes do arquivo `CN` não servem para conferir a margem: a B3 calcula a margem teórica máxima com os
cenários completos.
