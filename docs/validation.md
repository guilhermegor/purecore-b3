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

## Preço de ajuste do futuro de Ibovespa

A leitura do dólar não reproduz o `INDG27`, porque o preço à vista é outro. O arquivo `CN` traz no cenário
9998 o **fechamento** do Ibovespa (166.987 em 23/12/2026). A conta com o preço de ajuste só fecha com o **valor
de liquidação** (166.675). A B3 escreve a relação:

> "A partir da curva de Convenience Yield disponível é possível encontrar os preços dos futuros de IND, como
> segue:"
>
> [Manual de Apreçamento de Futuros, 07/11/2025, seção 3.1, p. 73](https://www.b3.com.br/data/files/82/03/D1/1D/12F6A9105B12E5A9AC094EA8/Manual%20de%20Aprecamento%20-%20Futuros%20-%20V59.pdf#page=73)

A equação 3.7 é `PA = IBVliq × (1 + TPre)^(DU/252) / (1 + CYI)^(DU/252)`, onde `IBVliq` é o "preço de
liquidação do Ibovespa". No vencimento, o Ibovespa de liquidação é a média dos valores do índice a cada 30
segundos nas últimas três horas, sem o call de fechamento ([Manual de Apreçamento de Futuros, 07/11/2025, seção 3.1.4, p. 71](https://www.b3.com.br/data/files/82/03/D1/1D/12F6A9105B12E5A9AC094EA8/Manual%20de%20Aprecamento%20-%20Futuros%20-%20V59.pdf#page=71)).

`DU` é o "número de dias de saque entre a data de cálculo e a data de vencimento"
([Manual de Apreçamento de Futuros, 07/11/2025, seção 3.1.3, p. 69](https://www.b3.com.br/data/files/82/03/D1/1D/12F6A9105B12E5A9AC094EA8/Manual%20de%20Aprecamento%20-%20Futuros%20-%20V59.pdf#page=69)), os dias úteis da
taxa e não as sessões de negociação. Para o `INDG27` em 23/12/2026, o arquivo de instrumentos
[`IN`](https://www.b3.com.br/pesquisapregao/download?filelist=IN261223.zip) traz 36 em `WDRWL_DAYS` e 34 em
`WRKG_DAYS`; a conta usa 36.

| Número | De onde vem, em 23/12/2026 |
|--------|----------------------------|
| valor de liquidação, 166.675 | [`IR`](https://www.b3.com.br/pesquisapregao/download?filelist=IR261223.zip), `SttlmVal` do `IBOV` |
| o mesmo, 166.675, e o preço de ajuste de cada vencimento | [`TS`](https://www.b3.com.br/pesquisapregao/download?filelist=TS261223.ex_), curva `INP`: vértice de 1 dia e vértices dos vencimentos |
| `TPre` e `CYI` com 7 casas | [`TS`](https://www.b3.com.br/pesquisapregao/download?filelist=TS261223.ex_), curvas `PRE` e `CYI`, em percentual |
| preço de ajuste | [`PR`](https://www.b3.com.br/pesquisapregao/download?filelist=PR261223.zip), `AdjstdQt`; é o preço de referência do arquivo `MT` |

A conta foi repetida em quatro sessões, com os 13 vencimentos de `IND` de cada uma e a `CYI` do **mesmo
dia**:

| Sessão | Liquidação | Fechamento | Diferença | Equação 3.7 menos o preço de ajuste |
|--------|------------|------------|-----------|--------------------------------------|
| 18/12/2026 | 164.913 | 165.061,41 | 0,090% | −0,08 a 0,20 ponto |
| 21/12/2026 | 167.060 | 167.388,40 | 0,197% | −0,17 a 0,15 ponto |
| 22/12/2026 | 165.524 | 165.944,87 | 0,254% | −0,22 a 0,18 ponto |
| 23/12/2026 | 166.675 | 166.987,43 | 0,187% | −0,10 a 0,06 ponto |

O preço de ajuste é inteiro, então as sobras são arredondamento. A diferença em relação ao fechamento muda a
cada sessão, em pontos e em percentual: ela não é uma constante que se possa aplicar.

**O que a conta prova e o que não prova.** O Manual não pede a `CYI` do mesmo dia. Na equação 3.7 ela é o
"custo de carregamento implícito no preço de ajuste do n-ésimo vencimento no dia útil imediatamente
anterior, calculado pela equação (3.3), considerando os parâmetros do dia útil imediatamente anterior"
([Manual de Apreçamento de Futuros, 07/11/2025, seção 3.1, p. 73](https://www.b3.com.br/data/files/82/03/D1/1D/12F6A9105B12E5A9AC094EA8/Manual%20de%20Aprecamento%20-%20Futuros%20-%20V59.pdf#page=73)). A equação 3.3 tira o custo dos próprios preços de ajuste, em relação ao primeiro
vencimento ([Manual de Apreçamento de Futuros, 07/11/2025, seção 3.1.3, p. 70](https://www.b3.com.br/data/files/82/03/D1/1D/12F6A9105B12E5A9AC094EA8/Manual%20de%20Aprecamento%20-%20Futuros%20-%20V59.pdf#page=70)).

A nossa leitura, que nenhum documento diz, é que a `CYI` do arquivo `TS` de um dia é tirada dos preços de
ajuste desse mesmo dia. Então colocá-la de volta na equação 3.7 devolve esses preços. A conta mostra **qual
preço à vista** liga as curvas do `TS` aos preços de ajuste. Ela não mostra que a equação 3.7 forma o preço
do dia sozinha. O Manual forma o primeiro vencimento pela média dos negócios ([Manual de Apreçamento de Futuros, 07/11/2025, seção 3.1.1, p. 67](https://www.b3.com.br/data/files/82/03/D1/1D/12F6A9105B12E5A9AC094EA8/Manual%20de%20Aprecamento%20-%20Futuros%20-%20V59.pdf#page=67)) e os
demais a partir dele.

Com a `CYI` do dia útil anterior, no vértice do mesmo vencimento, a equação 3.7 erra os 13 vencimentos de
`IND` por −620,9 a −495,7 pontos em 21/12, por 391,7 a 505,4 em 22/12 e por −211,6 a −171,3 em 23/12.

**Descartados como preço à vista**, em 23/12/2026: o fechamento (166.987,43), a média do dia (166.370,10), a
abertura (165.946,42), a máxima (167.098,37), a mínima (165.299,13) e o fechamento anterior (165.944,87), todos
do arquivo `IR`.

**O que não foi conferido:** que 166.675 é a média das três últimas horas, porque os arquivos lidos não trazem
os valores a cada 30 segundos. O Manual citado é a versão V59; não se verificou se há uma mais nova. Acompanhe
em [#35](https://github.com/guilhermegor/purecore-b3/issues/35).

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
