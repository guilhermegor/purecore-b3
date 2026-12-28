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

## Volatilidade e nível do prêmio em 23/12/2026

Superfície do arquivo
[`CenariosTipoSuperficie261223.zip`](https://download.bmfbovespa.com.br/FTP/IPNv2/RISCO/CenariosTipoSuperficie261223.zip)
contra os prêmios de referência da mesma sessão. O preço do ativo e o desconto saem da paridade entre
compra e venda dos próprios prêmios, então o que se testa é a volatilidade. Os scripts baixam os arquivos e
não são versionados.

**Derivativos** (arquivo [`RE`](https://www.b3.com.br/pesquisapregao/download?filelist=RE261223.ex_)), todas as
séries com prêmio a partir de 0,02. A tabela mostra as de prêmio a partir de 1. Nas americanas sobre
futuro, o preço do futuro é o de referência do arquivo `MT`.

| Ativo | Fórmula | Séries | Diferença mediana (pacote − B3) | Erro relativo, 10% a 90% |
|-------|---------|--------|---------------------------------|--------------------------|
| `DOL` | 60 | 2.156 | −0,029 | −0,9% a +0,4% |
| `WDO` | 60 | 114 | 0,000 | −0,4% a +0,4% |
| `IDI` | 61 | 1.790 | +0,002 | −2,2% a +5,0% |
| `BGI` | 65 | 594 | +0,050 | −0,3% a +1,7% |
| `CCM` | 65 | 578 | +0,069 | +0,5% a +4,9% |
| `ETH` | 65 | 21 | +0,176 | −2,7% a +2,4% |
| `GLD` | 69 | 110 | +0,642 | −4,6% a +2,3% |
| `ICF` | 69 | 137 | +0,310 | +0,2% a +3,0% |
| `SJC` | 69 | 181 | +0,020 | +0,7% a +7,1% |
| `ISP` | 69 | 106 | −1,116 | −14% a +1% |
| `D12` | 63 | 80 | +0,005 | 0% a +1,3% |
| `D13` | 63 | 72 | −0,005 | −1,2% a +0,6% |
| `D17` | 63 | 176 | +0,362 | −3% a +2,1% |
| `D11` | 63 | 42 | +0,735 | 0% a +173% |
| `D15` | 63 | 78 | −51,0 | −64% a 0% |
| `BIT` | 61 | 82 | −7,3 | −0,5% a +0,3% |
| `ETR` | 61 | 76 | −0,105 | −0,7% a 0% |
| `SOL` | 61 | 68 | −0,002 | −0,4% a +0,1% |
| `WDT` | 60 | 70 | +1,08 | −4% a +90% |

Entre as 6.046 séries com prêmio a partir de 1, 69% ficam a menos de 1% da B3 e 91% a menos de 5%.
Os dias de saque são os do arquivo de instrumentos da B3 (`WDRWL_DAYS`).

**Americanas sobre futuro: o prêmio de referência da B3 é o europeu.** Com a mesma volatilidade, a fórmula
`62` (Black) fica a menos de 1% da B3 em 81% das séries, e a `65` (americana) em 44%. Os desvios medianos da
`65` (`CCM` +2,6%, `SJC` +2,1%, `ICF` +1,0%) viram 0,2% ou menos com a `62`. O pacote mantém a `65`, que é a que
o documento do CORE manda usar no risco.

**Ações e índices** (arquivo [`PE`](https://www.b3.com.br/pesquisapregao/download?filelist=PE261223.ex_)), em que
a B3 também publica a volatilidade de cada série. Em 28.636 séries (as que têm o preço do ativo pela
paridade, de 54.668), pacote menos B3, em pontos de volatilidade: mediana −0,08; 10% a 90% de −2,9 a +0,6. Nas
opções de compra, de 87% a 91% ficam a menos de 1 ponto. Nas de venda, só 49%: a B3 publica para a venda uma
volatilidade diferente da compra de mesmo exercício (em 87% dos pares), e a superfície do CORE tem uma só. A
diferença mediana de prêmio é de −R$ 0,009.

### Diferenças que sobraram

`BIT`, `ETR` e `SOL` divergiam porque a conferência estimava os dias de saque por interpolação, e errava
nos vencimentos semanais. Com os dias da B3, concordam. O erro era do script de conferência, não do pacote.

Para as que sobraram, a volatilidade implícita no prêmio da B3 foi calculada de volta com as mesmas
fórmulas:

| Ativo | O que se vê | O que foi descartado |
|-------|-------------|----------------------|
| `D15` | 6 dias: a B3 usa cerca de 0,32 onde a superfície do grupo (`VL5DI`) dá 0,252. 129 dias: mediana −6% no prêmio | nenhuma das 8 superfícies de DI reproduz os prêmios; dias de saque conferem; o preço do futuro da paridade é o PU do `DI1` |
| `D11` | 6 dias: perto do dinheiro a B3 usa cerca de 0,12, onde a superfície dá 0,255 | o mesmo |
| `WDT` | 2 dias: a B3 usa cerca de metade da volatilidade do primeiro vértice da superfície, que é de 6 dias | o grupo aponta para a superfície do dólar, a mesma do `DOL`, que concorda |
| `ISP` | opções fora do dinheiro cerca de 3% abaixo em volatilidade | parte é a fórmula americana contra a europeia; o resto não foi explicado |

No `D12`, só a superfície do próprio grupo (`VL2DI`) reproduz a B3, o que confere o mapeamento. Os prazos em
dias corridos do DI se cancelam na fórmula do prêmio, então não causam diferença. A leitura mais provável é
que o prêmio de referência da B3 não sai da superfície do CORE nesses vencimentos curtos. Nenhum documento
diz isso.

Seis séries reais foram recusadas porque duas volatilidades empatam. Não foram conferidas as superfícies
dos cenários de risco, que são públicas e a `opendata-b3` lê (`surface_scenarios`).

## Falta conferir

O resultado completo ainda **não** foi comparado com o [simulador de margem](https://simulador.b3.com.br/)
da B3, que só responde em dia útil. A comparação precisa dos 10 mil cenários da sessão. Enquanto ela
não existe, não há tolerância a declarar. Acompanhe em [#4](https://github.com/guilhermegor/purecore-b3/issues/4).

Os envelopes do arquivo `CN` não servem para conferir a margem: a B3 calcula a margem teórica máxima com os
cenários completos.
