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
> [Manual de Apreçamento de Futuros, 07/11/2025, seção 3.1.4, p. 73](https://www.b3.com.br/data/files/82/03/D1/1D/12F6A9105B12E5A9AC094EA8/Manual%20de%20Aprecamento%20-%20Futuros%20-%20V59.pdf#page=73)

O Manual põe essa equação no fim da seção 3.1.4, "Todos os vencimentos na data de vencimento do primeiro
vencimento em aberto" ([Manual de Apreçamento de Futuros, 07/11/2025, seção 3.1.4, p. 71](https://www.b3.com.br/data/files/82/03/D1/1D/12F6A9105B12E5A9AC094EA8/Manual%20de%20Aprecamento%20-%20Futuros%20-%20V59.pdf#page=71)),
sem título próprio, e não diz se ela vale fora desse dia. Nenhuma das quatro sessões comparadas abaixo é uma
data de vencimento: **usá-la nelas é uma extensão nossa.**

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
| `TPre` com 3 casas e `CYI` com 4, no percentual | [`TS`](https://www.b3.com.br/pesquisapregao/download?filelist=TS261223.ex_), curvas `PRE` e `CYI`, em percentual |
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
([Manual de Apreçamento de Futuros, 07/11/2025, seção 3.1.4, p. 73](https://www.b3.com.br/data/files/82/03/D1/1D/12F6A9105B12E5A9AC094EA8/Manual%20de%20Aprecamento%20-%20Futuros%20-%20V59.pdf#page=73)). A equação 3.3 tira o custo dos próprios preços de ajuste, em relação ao primeiro
vencimento ([Manual de Apreçamento de Futuros, 07/11/2025, seção 3.1.3, p. 70](https://www.b3.com.br/data/files/82/03/D1/1D/12F6A9105B12E5A9AC094EA8/Manual%20de%20Aprecamento%20-%20Futuros%20-%20V59.pdf#page=70)).

A nossa leitura, que nenhum documento diz, é que a `CYI` do arquivo `TS` de um dia é tirada dos preços de
ajuste desse mesmo dia. Então colocá-la de volta na equação 3.7 devolve esses preços. A conta mostra **qual
preço à vista** liga as curvas do `TS` aos preços de ajuste. Ela não mostra que a equação 3.7 forma o preço
do dia sozinha. O Manual forma o primeiro vencimento pela média dos negócios ([Manual de Apreçamento de Futuros, 07/11/2025, seção 3.1.1, p. 67](https://www.b3.com.br/data/files/82/03/D1/1D/12F6A9105B12E5A9AC094EA8/Manual%20de%20Aprecamento%20-%20Futuros%20-%20V59.pdf#page=67)) e os
demais a partir dele.

Com a `CYI` do dia útil anterior, no vértice do mesmo vencimento, a equação 3.7 erra os 13 vencimentos de
`IND` por −620,9 a −495,7 pontos em 21/12, por 391,7 a 505,4 em 22/12 e por −211,6 a −171,3 em 23/12. Como a
equação está na seção do dia do vencimento, esse erro não mostra, sozinho, como a B3 apreça os vencimentos
longos em um dia comum, que é o assunto da seção 3.1.3 ([Manual de Apreçamento de Futuros, 07/11/2025, seção 3.1.3, p. 68](https://www.b3.com.br/data/files/82/03/D1/1D/12F6A9105B12E5A9AC094EA8/Manual%20de%20Aprecamento%20-%20Futuros%20-%20V59.pdf#page=68)).

**Descartados como preço à vista**, em 23/12/2026: o fechamento (166.987,43), a média do dia (166.370,10), a
abertura (165.946,42), a máxima (167.098,37), a mínima (165.299,13) e o fechamento anterior (165.944,87), todos
do arquivo `IR`.

**E a margem?** Os cenários não usam o valor de liquidação como nível de hoje: a comparação com o simulador
usa o fechamento (166.987), e as carteiras com `WING27` saem a até 12 centavos dele
([abaixo](#core0-com-os-cenarios-da-sessao)). O valor de liquidação não foi testado no lugar. O pacote calcula
com os cenários que recebe, e o preço de ajuste não entra neles.

**O que continua em aberto:**

- que 166.675 é a média das três últimas horas: os arquivos lidos não trazem os valores a cada 30 segundos;
- como a B3 forma a `CYI` do dia e os vencimentos longos em um dia comum: a equação 3.7, com a `CYI` do dia útil
  anterior, não fecha, mas o Manual a escreve na seção do dia do vencimento;
- se há um Manual de Apreçamento de Futuros mais novo que a versão V59, a citada aqui.

## Multiplicador do futuro de índice

No arquivo [`MT` de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=MT261223.zip), dia 2, a margem teórica máxima de um
contrato comprado é 30.954,5575 no `INDG27` e 6.190,9115 no `WING27`. A segunda é um quinto da primeira, a
razão entre os multiplicadores (1 e 0,2). Sem `M`, as duas seriam iguais.

## Preço de cada fórmula contra o arquivo `MT`

O preço de cada fórmula foi calculado com os níveis neutros do arquivo
[`CN`](https://www.b3.com.br/pesquisapregao/download?filelist=CN261223.zip) (cenário 9998) e
comparado com o preço de referência do arquivo
[`MT`](https://www.b3.com.br/pesquisapregao/download?filelist=MT261223.zip), os dois de 23/12/2026.
Isto confere o apreçamento e as unidades, **não a margem**. A margem das fórmulas 2, 3, 5 e 7 está
conferida [mais abaixo](#formulas-2-3-5-e-7-um-contrato-de-cada), e a das 15, 16 e 22 não foi.

| Fórmula | Contrato | Pacote | B3 | Diferença |
|---------|----------|--------|----|-----------|
| 15 | `ISPH27` | 7449,47 | 7449,5 | 0,0004% |
| 16 | `OC1F28` | 87.900 | 87.894,11 | 0,007% |
| 22 | `ARBN27` | 3,1625 | 3,163 | 0,015% |
| 7 | `DDIF28` | 94.057 | 93.795,9 | 0,28% |
| 2 | `GBPG27` | 7262,5 | 7268,113 | 0,08% |
| 3 | `CHFG27` | 6619,9 | 6629,105 | 0,14% |
| 5 | `T05H27` | 105,27 | 104,2243 | 1,0% |
| 23 | 24 contratos `EST` e `SFR` | | | até 0,03% |
| 24 | 12 contratos `TIE` | | | até 0,03% |

Nas fórmulas 23 e 24 o preço é `100.000 / (1 + r × dias / 360)`, com a taxa `r` do vértice da curva
(`ESTR`, `SFR` ou `FTIE`) cujo prazo dá o preço mais perto do publicado. O prazo não foi calculado pelo
vencimento, então isto confere o nocional e a forma da taxa, não o calendário.


As diferenças de **preço** das fórmulas 2, 3, 5 e 7 não têm causa conhecida. A margem, medida à parte,
confere.

Para repetir as linhas das fórmulas 2, 3 e 5, com o cenário 9998 do `CN` e os prazos a partir de
23/12/2026. O `GBPG27` e o `CHFG27` vencem em 15/02/2027 (54 dias corridos, 34 de saque), e o `T05H27` em
26/02/2027 (65 e 43). Os vértices do `SGP` e do `SCF` são em **dias corridos**, como o da `CUPOM`; o da `PRE`,
em dias de saque. Entre vértices vale a interpolação forward, em dias de saque.

```python
def forward(near, far, near_days, far_days, days):
    return near * (far / near) ** ((days - near_days) / (far_days - near_days))


def coupon(days):  # CUPOM: 5,62% em 40 dias corridos (26 de saque), 5,60% em 68 (44)
    return forward(1 + 0.0562 * 40 / 360, 1 + 0.0560 * 68 / 360, 26, 44, days)


rate = 1.1366 ** (34 / 252)  # PRE, 13,66% composta em 252

gbpg27 = 1000 * 5.6478 * 1.2738 * rate / coupon(34) / (1 - 0.0021 * 54 / 360)  # SGP, -0,21%
chfg27 = 1000 * 5.6478 / 0.8668 * rate / coupon(34) / 0.9933  # SCF já é fator
t05h27 = 104.1946 * coupon(43)

print(round(gbpg27, 1), round(chfg27, 1), round(t05h27, 2))  # 7262.5 6619.9 105.27
```

O que se tentou na fórmula 5, sem achar a causa:

- O arquivo `MP` dá o mesmo mapeamento aos cinco grupos, sem intervalo de vencimento: `S` é o fator do
  título (`T02Y`, `T05Y`, `T10Y`, `T10UY`, `T30Y`), `c` é o `CUPOM` (taxa, base 360) e `H` é o `DOLAR`.
  Não há outra curva para o qualificador `2`.
- Os dez contratos têm o preço de referência entre −0,6% e +0,1% de `S`. No `T10H27` os dois são iguais:
  105,8906.
- Com `c` igual ao fator do `CUPOM` para o prazo, o preço fica acima de `S` em cerca de 1% nos
  vencimentos de fevereiro, e 2,5% nos de maio (`T10M27`: 108,56 contra 105,7968).

**Leitura sem prova:** o fator do título já parece ser um preço futuro, e o `c` do preço de referência
estaria perto de 1. **A margem não:** com `S × c` ela confere com a B3, e com `c = 1` não (16.794,15 contra
17.909,97 no `T10M27` comprado). O pacote segue a fórmula, e o `c` é o que quem chama passar. Os testes das fórmulas
15, 16 e 22 estão em
[`test_market_risk.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_market_risk.py).

| Fórmulas | Conferidas só contra o documento, porque |
|----------|------------------------------------------|
| 12 e 21 | nenhum contrato dos arquivos usa a fórmula |
| 17 | o arquivo `MT` não tem contrato dela |
| 9, 11 e 20 | o preço é `I × N / c` ou o próprio `v`, e nada além disso foi comparado |

## Simulador de margem da B3

Comparação feita em 28/12/2026, das 09h48 às 10h01 UTC (carteiras de `XFI` e `BIT` depois das 10h15), no [simulador de margem](https://simulador.b3.com.br/)
por meio do cliente `integrations_b3.margin_simulator` (`integrations-b3` 0.1.3), só com posições
sintéticas. O simulador não informa a data da sessão. Fora o dólar, os valores são os do arquivo
[`MT` de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=MT261223.zip), dia 2 (o de 24/12 tem as mesmas
margens para estes instrumentos).

O teste [`test_margin_simulator.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/integration/test_margin_simulator.py) repete as relações que não
dependem da sessão. Ele chama a B3, por isso só roda com `PURECORE_B3_SIMULATOR=1` e o `integrations-b3`,
que não é dependência do pacote, instalado.

### Fórmulas 2, 3, 5 e 7: um contrato de cada

28/12/2026, 21:02 UTC, um contrato, sem recurso de liquidez. Os cenários são os de 23/12/2026 (arquivos
`CenariosTipoSpot261223.zip`, fatores 2906, 2910, 2911, 2924 e 2936, e `CenariosTipoCurva261223.zip`,
fatores 2945, 2962, 2965 e 2969), **sem as linhas 9999 e 10000**, com o prazo de cada dia contado da sessão
daquele dia. Multiplicador, unidade e sessões vêm do arquivo de instrumentos, e o limite, do `LD`, os dois de
23/12. O "limite da conta" é o quanto a margem do pacote muda quando cada dado publicado erra em meia unidade
da última casa (4 casas), com o nível de hoje no sentido contrário ao dos dias seguintes.

| Fórmula | Contrato | Lado | Pacote | Simulador = `MT`, dia 2 | Diferença | Limite da conta |
|---------|----------|------|--------|-------------------------|-----------|-----------------|
| 2 | `GBPG27` | comprado | 35.104,81 | 35.113,54 | −8,73 (−0,025%) | 32,59 |
| 2 | `GBPG27` | vendido | 35.167,52 | 35.162,57 | +4,95 (+0,014%) | 36,37 |
| 3 | `CHFG27` | comprado | 42.586,52 | 42.590,74 | −4,22 (−0,010%) | 80,38 |
| 3 | `CHFG27` | vendido | 53.588,05 | 53.613,29 | −25,24 (−0,047%) | 93,83 |
| 5 | `T10M27` | comprado | 17.913,94 | 17.909,97 | +3,97 (+0,022%) | 28,70 |
| 5 | `T10M27` | vendido | 25.786,49 | 25.780,78 | +5,71 (+0,022%) | 26,45 |
| 7 | `DDIG27` | comprado | 34.923,34 | 34.925,51 | −2,17 (−0,006%) | 7,72 |
| 7 | `DDIG27` | vendido | 34.997,34 | 34.999,64 | −2,30 (−0,007%) | 8,10 |

As oito diferenças cabem no limite da conta.

**As linhas 9999 e 10000.** Com os 10 mil registros em `levels`, o `GBPG27` sai 55.250,71 e 60.767,40, e o
`T10M27`, 22.006,95 e 29.187,13. No `CHFG27` e no `DDIG27` o resultado não muda. São posições simples: com um
conjunto independente, incluir as duas linhas também pode **baixar** a margem.

**Os dias do vértice.** A tabela usa os dias que o arquivo de curva dá a cada vértice, iguais em todos os
dias do encerramento: corridos no `SGP`, no `SCF` e na `CUPOM`, e de saque na `PRE`. Recontar os corridos a partir de cada sessão não reproduz a B3: o `DDIG27` comprado
sairia 34.711,97, o `CHFG27` comprado 42.452,90 e o `T10M27` vendido 25.320,98, todos fora do limite da
conta.

**O que isto não cobre:** um contrato por fórmula, uma sessão, um contrato de quantidade, encerramento em
D+2. Não foram medidos a transição de liquidez, o primeiro vencimento, posições maiores, outras moedas e
spreads, os demais títulos da fórmula 5, o `DDIF28` e o `T05H27`.

### Fórmulas 9, 11, 15, 16, 18, 20, 22, 23 e 24: um contrato de cada

29/12/2026 (UTC), um contrato, sem recurso de liquidez, com os mesmos cenários de 23/12/2026 e sem as linhas
9999 e 10000; o `DDIG27` repetiu os valores do dia anterior, então o simulador era o da mesma sessão. O
"limite da conta" é o da tabela acima. A diferença é pacote menos simulador, e o simulador é igual ao `MT` do
dia 2 nas 24 linhas (as 22 da tabela e as 2 do `DDIG27`).

| Fórmula | Contrato | Comprado: pacote / simulador / limite | Vendido: pacote / simulador / limite |
|---------|----------|----------------------------------------|---------------------------------------|
| 9 | `DAPQ28` | 3.523,29 / 3.526,57 / 26,46 | 4.241,68 / 4.248,84 / 27,37 |
| 11 | `AUSG27` | 4.413,74 / 4.415,76 / 6,17 | 3.844,08 / 3.845,80 / 5,45 |
| 15 | `ISPM27` | 280.225,11 / 280.233,87 / 108,48 | 265.888,70 / 265.892,05 / 116,93 |
| 16 | `OC1J27` | 128,09 / 129,66 / 17,62 | 220,12 / 218,02 / 17,64 |
| 18 | `SCSG701` | 34.997,34 / 34.999,64 / 48,64 | 34.923,34 / 34.925,44 / 47,95 |
| 18 | `SCSH701` | 35.325,32 / 35.326,36 / 52,86 | 35.151,10 / 35.152,23 / 51,60 |
| 20 | `CANG27` | 4.254,82 / 4.255,32 / 4,17 | 4.369,45 / 4.370,12 / 4,23 |
| 22 | `ARBH27` | 131,78 / 131,78 / 0,03 | 206,93 / 206,94 / 0,04 |
| 23 | `SFRH28` | 549,41 / 549,65 / 13,57 | 773,98 / 773,50 / 13,60 |
| 23 | `ESTH28` | 872,44 / 873,52 / 15,14 | 942,19 / 936,05 / 15,22 |
| 24 | `TIEH28` | 969,02 / 970,56 / 9,17 | 1.047,86 / 1.047,91 / 9,70 |

Todas as diferenças cabem no limite da conta. No `OC1J27` o limite é grande perto da margem (14%), então essa
linha confere pouco. A 18 foi calculada como já valorizando (`AccrualStarted`), e bate.

**Fórmulas 23 e 24, como os fatores foram montados.** `ESTR`, `SFR` e `FTIE` como juro simples em base 360,
com o prazo em dias corridos a partir da sessão do dia; o fator de um dia cobre os dias corridos desde a
sessão anterior. Lidos como juro composto, o `TIEH28` vendido saía 19,61 acima (limite 9,83). Com o fator de
um dia só, saíam até 10% de diferença. As duas escolhas são **leituras**, feitas sobre seis valores de uma
sessão. A primeira contraria o código `0` de capitalização do `FP`, que o pacote lê como composta em outras
curvas.

### Fórmulas 9, 16, 18, 22, 23 e 24: os contratos com liquidez

Contra o `MT` de 23/12/2026, dia 2, um contrato comprado e um vendido, montados como na tabela acima. Entram os
contratos destes prefixos com limite de liquidez maior que zero, fora o primeiro vencimento: `DAP`, `OC1`,
`SCS`, `ARB`, `SFR`, `EST` e `TIE`. A diferença em % é sobre o valor da B3.

| Fórmula | Contratos | Valores | Dentro do limite da conta | Maior diferença em reais | Maior diferença em % |
|---------|-----------|---------|---------------------------|--------------------------|----------------------|
| 9 | 19 | 38 | 38 | 39,77 | 0,41 |
| 16 | 41 | 82 | 82 | 22,71 | 23,04 |
| 18 | 4 | 8 | 8 | 5,46 | 0,02 |
| 22 | 5 | 10 | 10 | 0,02 | 0,01 |
| 23 | 22 | 44 | 44 | 31,66 | 1,63 |
| 24 | 11 | 22 | **21** | 15,44 | 0,93 |

**Um valor não confere:** o `TIEZ27` vendido. O pacote dá 869,69 e a B3, 861,64: 8,05 a mais (0,93%), com
limite da conta de 7,99. A causa não é conhecida. O comprado do mesmo contrato confere (802,21 contra 804,04).

Os 23,04% da fórmula 16 são o `OC1G27` comprado, 2,04 contra 1,66, com limite de 15,05: a margem é pequena
demais para essa comparação dizer muito. Das 66 comparações das fórmulas 23 e 24, seis são as que serviram para
escolher a leitura dos fatores; das outras 60, 59 conferem.

**Sem conferência:** a 13 não tem contrato listado, então nem o `MT` nem o simulador a respondem; a 18 antes
de valorizar (`AccrualPending`) também não tem contrato identificado; 12, 17 e 21 não têm contrato; e na 1
nenhum contrato utilizável (os de limite maior que zero são primeiros vencimentos).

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
`MT`. O arquivo de limites de liquidez de 23/12 traz 0 para `DOLG27` e `DOLH27`, e o simulador os
encerra por uma estratégia que não foi reproduzida.

**Leitura, não é texto da B3:** a diferença dos dois vem do encerramento otimizado, que fica fora do padrão
do pacote e está em [#46](https://github.com/guilhermegor/purecore-b3/issues/46). No `WDOG27`, o dia 3 do `MT` (7.703,66 / 9.010,31) é igual ao simulador ao
centavo: o contrato sai em D+3.

### Compra a liquidar

O simulador trata um preço informado na posição como uma compra ainda não paga. A regra do pacote,
`quantidade × max(preço − valor no pior cenário, 0)`, é igual ao tamanho do déficit (`−totalDeficitSurplus`)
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
`CenariosTipoSpot261223.zip`.

**Como os arquivos foram lidos.** O `MT`, o `CN`, o `FP`, os limites de liquidez e o arquivo de
instrumentos vieram dos leitores públicos do `opendata-b3` (0.6.0), o CDI publicado do `opendata-bcb`
(série SGS 12) e os calendários do `purecalendars`. Para os cenários não há leitor público
(`opendata-b3#435`): foram lidos por um módulo privado do `opendata-b3` (`_internal.utils.remote_zip`),
que baixa só o fator pedido, e para esta
conferência só os fatores `PRE` e CDI de cada sessão de dezembro. O simulador foi chamado pelo `integrations-b3`.

O `core0` da `main` rodou fora do pacote, com os fatores de prazo do
[#12](https://github.com/guilhermegor/purecore-b3/issues/12), o prazo de cada dia
pelo calendário (ver [Decisões](decisions.md)) e encerramento a partir de D+2.

| Carteira | `core0` | Simulador | Diferença | Cenário `core0` / B3 (a partir de 0) |
|----------|---------|-----------|-----------|--------------------------------------|
| `DI1F29` comprado, 1 | 3.332,48 | 3.334,31 | +1,83 | 8525 / 8525 |
| `DI1F29` vendido, 1 | 2.735,58 | 2.739,62 | +4,04 | 16 / 1231 |
| `DI1F28` comprado, 1 | 1.412,77 | 1.415,46 | +2,69 | 0 / 1227 |
| `DI1F28` vendido, 1 | 1.440,50 | 1.441,49 | +0,99 | 16 / 1231 |
| `DI1F28` comprado + `DI1F29` vendido | 1.659,79 | 1.670,04 | +10,25 | 8834 / 8834 |
| `DOLG27` e `DOLH27`, sozinhos ou em par | recusado | ver acima e abaixo | — | — |
| `XFI`, `BIT` e `WING27` | tabela própria abaixo | — | — | — |

As diferenças do DI1 cabem no arredondamento das taxas dos cenários, que têm 4 casas. Cenários de
número diferente (16 e 1231, por exemplo) dão o mesmo valor: são cenários repetidos.

**Dólar recusado.** O arquivo de limites de liquidez da B3 traz 0 para `DOLG27` e `DOLH27`, e com 0 o
pacote levanta `UncoveredPositionError`. Um contrato sem liquidez precisa da estratégia de encerramento
otimizada
([Manual, seção 7.4.2, p. 317-324](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=317)),
que o pacote não tem ([#5](https://github.com/guilhermegor/purecore-b3/issues/5)).

### Que prazo vale em cada dia: leituras testadas

Sessão de 23/12/2026, as 84 margens de DI1 do `MT` (dia 2, comprada e vendida), com o máximo dos 10 mil
cenários e o índice de CDI dos cenários. Uma margem conta como reproduzida quando a diferença cabe no
que ±0,00005 nas taxas dos cenários pode mover. `n` é o prazo de hoje em dias úteis.

| Leitura testada | Reproduzidas | Mediana da diferença |
|-----------------|--------------|----------------------|
| prazo `n - t`, CDI em todos os dias (a primeira montagem) | 17 de 84 | R$ 36,84 |
| prazo `n - t`, sem CDI no primeiro dia | 69 de 84 | R$ 4,49 |
| prazo `n - t`, sem CDI no segundo dia | 68 de 84 | R$ 5,09 |
| prazo `n - t`, sem CDI em nenhum dia | 21 de 84 | R$ 36,15 |
| prazo `n - t + 1` | 6 de 84 | R$ 70,81 |
| prazo `n - t - 2` | 20 de 84 | R$ 36,14 |
| prazo `n - t - 1` | 84 de 84 | R$ 3,24 |
| **prazo pelo calendário** | **84 de 84** | **R$ 3,24** |

**O que se pensou primeiro, e caiu.** A leitura "o primeiro ajuste não é corrigido pelo CDI" reproduzia
69 margens e foi abandonada: com o prazo certo, a fórmula 6 como está escrita reproduz todas. Não é
preciso mudar a fórmula.

**Por que `n - t - 1` também dá 84, e onde erra.** Depois de 23/12, D+1, D+2 e D+3 estão a 2, 3 e 4 dias
úteis, o mesmo que `t + 1`. A partir de D+4 o calendário dá um dia a mais (6, e não 5). Nas 574 margens
de 4 a 10 dias de encerramento, o calendário reproduz 574, e `n - t - 1`, 138.

### Todas as sessões de dezembro de 2026

As 17 sessões de 01 a 23/12, cada uma com o `PRE`, o índice de CDI dos cenários e o `MT` do próprio
dia, dias 2 a 10 de encerramento. Os prazos vêm do `purecalendars`: `DatesBRB3().is_working_day` diz
se há sessão e `DatesBRAnbima().is_working_day`, se o dia conta para a taxa. O prazo de cada contrato
hoje é o número de dias úteis até a primeira sessão do mês do vencimento. Cada célula traz quantas
margens cabem no arredondamento e, entre parênteses, a diferença mediana e a pior, em reais. A de
28/12 ainda não estava no servidor da B3.

Sem dia útil sem sessão no horizonte, o calendário e `n - t` são a mesma leitura:

| Sessão | 1º dia útil sem sessão no horizonte | Margens | calendário | `n - t` | `n - t - 1` |
|--------|-------------------------------------|---------|------------|---------|-------------|
| 01/12 | nenhum | 756 | 756 (2,62 / 23,91) | 756 (2,62 / 23,91) | 144 (36,66 / 66,28) |
| 02/12 | nenhum | 756 | 756 (2,81 / 23,31) | 756 (2,81 / 23,31) | 136 (37,27 / 66,45) |
| 03/12 | nenhum | 756 | 756 (2,85 / 22,71) | 756 (2,85 / 22,71) | 158 (36,58 / 67,33) |
| 04/12 | nenhum | 756 | 756 (2,78 / 20,03) | 756 (2,78 / 20,03) | 178 (36,73 / 65,51) |
| 07/12 | nenhum | 756 | 756 (3,01 / 20,38) | 756 (3,01 / 20,38) | 154 (36,91 / 67,14) |
| 08/12 | nenhum | 756 | 756 (2,86 / 22,46) | 756 (2,86 / 22,46) | 159 (36,94 / 67,08) |
| 09/12 | nenhum | 756 | 756 (2,83 / 23,30) | 756 (2,83 / 23,30) | 148 (36,77 / 65,36) |

Com um dia útil sem sessão no horizonte:

| Sessão | 1º dia útil sem sessão no horizonte | Margens | calendário | `n - t` | `n - t - 1` |
|--------|-------------------------------------|---------|------------|---------|-------------|
| 10/12 | D+10 | 756 | 756 (3,03 / 23,43) | 693 (3,83 / 69,12) | 196 (35,23 / 65,02) |
| 11/12 | D+9 | 756 | 756 (2,63 / 20,64) | 624 (4,19 / 68,74) | 284 (31,78 / 62,90) |
| 14/12 | D+8 | 756 | 755 (2,79 / 19,12) | 568 (5,20 / 64,05) | 334 (27,50 / 62,89) |
| 15/12 | D+7 | 754 | 754 (2,95 / 23,28) | 488 (9,97 / 126,02) | 330 (26,91 / 63,29) |
| 16/12 | D+6 | 752 | 752 (3,05 / 22,00) | 404 (16,29 / 129,66) | 341 (26,41 / 66,63) |
| 17/12 | D+5 | 750 | 750 (2,73 / 23,27) | 341 (27,93 / 126,78) | 346 (25,43 / 64,42) |
| 18/12 | D+4 | 748 | 748 (3,18 / 22,74) | 266 (38,80 / 126,27) | 353 (23,04 / 64,11) |
| 21/12 | D+3 | 746 | 746 (2,95 / 23,28) | 170 (45,71 / 129,13) | 362 (22,32 / 66,43) |
| 22/12 | D+2 | 744 | 741 (2,90 / 25,03) | 109 (53,31 / 129,54) | 362 (22,07 / 66,49) |
| 23/12 | D+1 | 742 | 742 (3,10 / 24,30) | 76 (57,80 / 127,15) | 306 (28,41 / 65,07) |

No total, o calendário reproduz 12792 de 12796 margens, `n - t`
9031 e `n - t - 1` 4291. As quatro margens que o calendário não reproduz
(uma em 14/12 e três em 22/12) passam do arredondamento em no máximo R$ 0,05.

**De onde vem o nível de hoje do CDI.** O dia 0 do índice de CDI dos cenários (fator 2924) é, nas 17
sessões, o `IDIDI2009` que a B3 publica para a sessão, lido com o `BdiEconomicIndicatorsReader` do
`opendata-b3`. Os dias seguintes mudam de um cenário para o outro. Por isso um CDI constante não
reproduz todas as margens: em 18/12, com o CDI publicado repetido em todos os dias, o calendário
reproduzia 486 de 748.

### Conferência do dólar com o `MT`

Cada dia de `holdingDay` do `MT` é um contrato encerrado naquele dia, sem estratégia. Isto confere a
montagem do preço fora do pacote, que continua a recusar o dólar.

| Conjunto, sessão de 23/12, prazo pelo calendário | Reproduzido |
|--------------------------------------------------|-------------|
| `DOLG27` e `DOLH27`, dia 2 | diferença de até R$ 4 |
| DOL, dias 2 a 10, prazo até 500 dias úteis | 210 de 270 a menos de R$ 10, pior R$ 44,58 |
| DOL, dias 2 a 10, prazo acima de 500 dias úteis | 12 de 72 a menos de R$ 10, pior R$ 156,79 |

O par `DOLG27` comprado e `DOLH27` vendido, mantido até D+10
([parâmetro 17 e seção 7.4.2, p. 317-319](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=319)),
perde no fim, no pior cenário, 2.325,63 no cenário 2419. O simulador responde 2.326,00 no mesmo
cenário.

### Contratos com liquidez: em que dia o simulador encerra

28/12/2026, 1 contrato, comprado / vendido. O limite é o do arquivo `LD` de 23/12, e o dia é o
`holdingDay` do `MT` de 23/12 igual ao simulador ao centavo.

| Contrato | Fórmula | Limite | Transição | Simulador | Dia do `MT` igual |
|----------|---------|--------|-----------|-----------|-------------------|
| `DOLF27` | 1 | 53.000 | D+3 | 34.006,58 / 34.310,50 | 2 |
| `WDOF27` | 1 | 265.000 | D+3 | 6.801,32 / 6.862,10 | 2 |
| `DDIF27` | 7 | 280 | D+2 | 33.810,02 / 34.552,30 | nenhum |
| `SCSF704` | 18 | 280 | — | 49.432,94 / 38.066,90 | 4 (o do vencimento) |
| `DDIG27` | 7 | 15.180 | — | 34.925,51 / 34.999,64 | 2 |
| `SCSG701` | 18 | 15.180 | — | 34.999,64 / 34.925,44 | 2 |
| `ESTU27` | 23 | 3.750 | — | 583,15 / 624,55 | 2 |
| `SFRU27` | 23 | 3.750 | — | 346,38 / 505,88 | 2 |
| `DAPF27` | 9 | 500 | — | 1.142,87 / 1.253,91 | 2 |
| `DAPK27` | 9 | 3.000 | — | 1.146,24 / 1.887,37 | 2 |

O `DDIF27` fica 18,43 (comprado) e 177,70 (vendido) acima do dia 2 (33.791,60 e 34.374,59). Dez contratos
de `DDIF27` e de `SCSF704` dão dez vezes um. Não há `DCO` nos arquivos de 23/12.

**Leitura, não é texto da B3:** o 1º vencimento é daqui a 4 sessões. A transição de liquidez do DDI é de 2
dias (itens 18 e 19 da
[tabela de parâmetros](https://www.b3.com.br/data/files/D8/42/26/36/88C76910B57CA369AC094EA8/Parametros_PT.pdf)),
então o `DDIF27` perderia a liquidez já em D+2 e não seria encerrado nesse dia. A do DOL e do WDO é de 1
dia, D+3, depois do encerramento em D+2. A tabela não dá transição para o SCS, que mesmo assim vai até o
vencimento, e o valor intermediário do `DDIF27` não tem explicação.

O `DDI` (fórmula 7) e o `SCS` (fórmula 18) são calculados com a transição que quem chama informar: com `liquidity_transition_day` 1 ou 2 e sem o limite novo, o encerramento em D+2 chega
ao dia da transição e levanta `UncoveredPositionError`; com `None`, o pacote aceita a afirmação de que o
limite vale em todos os dias. Veja
[Decisões](decisions.md#a-transicao-de-liquidez-e-informada-no-contrato).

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

### `core0` com fatores e conjuntos independentes

As mesmas carteiras de `XFI` e `BIT`, e o `WING27`, agora calculadas pelo pacote. Simulador em 28/12/2026, com os arquivos de 23/12/2026, sem recurso de liquidez e sem garantia. O pacote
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

**Como os arquivos foram lidos** (os cenários, com o mesmo módulo privado do `opendata-b3` citado acima):

| Entrada | Arquivo | Leitura |
|---------|---------|---------|
| preço à vista do Ibovespa | `CenariosTipoSpot`, fator 2923 | o nível de cada dia, com o fechamento (166.987) como nível de hoje |
| juro (`PRE`) e custo (`FCYBR`) | `CenariosTipoCurva`, fatores 2962 e 2951 | `convert_rates` (252, composta) e `interpolate_curve` |
| `XFI` e `BIT` | `CenariosTipoCurva`, fatores 11250 e 12867 | `interpolate_curve` sobre o preço; os envelopes do `XFI` são os cenários 10000 e 9999 |

O prazo de hoje, em dias úteis de juros, é 36 (`WING27`), 38 (`XFIG27`), 77 (`XFIJ27`), 25 (`BITF27`) e
43 (`BITG27`), e nos pregões seguintes cai 2, 3, 4, 6, 7, 8, 9, 10, 11 e 12. Os multiplicadores são 0,2
(`WING27`), 10 (`XFI`) e 0,01 (`BIT`). A primeira rodada usou 75 para o `XFIJ27`, que são as sessões; com 77 as
margens são as mesmas.

### Sinal do DI1

"Comprado" no `MT` e no simulador é comprado em **PU**, como o pacote supõe. Nos vencimentos a partir
de 320 dias úteis, o lado comprado do `MT` de 23/12 perde quase o mesmo que o PU perde no extremo de
alta da taxa (envelope do arquivo `CN`); no `DI1F29`, 3.334 contra 3.392 (alta) e 2.724 (queda). Nos
vencimentos curtos o envelope não separa os dois lados.

## Fórmula 18 no primeiro vencimento: `SCSF704`

Dez contratos, 28/12/2026, por contrato: o simulador deu 49.432,94 (comprado) e 38.066,90 (vendido), que é o
`MT` de 23/12 no **dia 4**, o do vencimento, e não no dia 2 (34.374,62 e 33.791,56). O limite do `LD` é 280,
então não é o limite. O `SCSF704` se comporta como um contrato que perdeu a liquidez 2 sessões antes do
vencimento (leitura, [Decisões](decisions.md#transicao-de-liquidez-do-1o-vencimento)). Informando essa
transição, o pacote **recusa** o contrato. Sem informá-la, ele calcula o dia 2, abaixo da B3.

## Volatilidade e nível do prêmio em 23/12/2026

Superfície do arquivo
[`CenariosTipoSuperficie261223.zip`](https://download.bmfbovespa.com.br/FTP/IPNv2/RISCO/CenariosTipoSuperficie261223.zip)
contra os prêmios de referência da mesma sessão. O preço do ativo e o desconto saem da paridade entre
compra e venda dos próprios prêmios, então o que se testa é a volatilidade. Os scripts baixam os arquivos e
não são versionados.

**Derivativos** (arquivo [`RE`](https://www.b3.com.br/pesquisapregao/download?filelist=RE261223.ex_)), todas as
séries com prêmio a partir de 0,02, que a coluna Séries conta (somam 6.531). O erro relativo e as
porcentagens abaixo da tabela são só das de prêmio a partir de 1. Nas americanas sobre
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

No `D12`, só a superfície do próprio grupo (`VL2DI`) reproduz a B3, o que confere o mapeamento. Dos dias corridos do DI,
só o prazo entre os dois vencimentos se cancela na fórmula do prêmio; os da opção são o prazo até o
vencimento e não foram descartados como causa. A leitura mais provável é
que o prêmio de referência da B3 não sai da superfície do CORE nesses vencimentos curtos. Nenhum documento
diz isso.

Seis séries reais foram recusadas porque duas volatilidades empatam. Não foram conferidas as superfícies
dos cenários de risco, que são públicas e a `opendata-b3` lê (`surface_scenarios`).

## Recurso de liquidez e garantia no simulador

Consultado em 28/12/2026, com o [simulador](https://simulador.b3.com.br/):

| Carteira | `VRL` | `riskWithoutCollateral` | `liquidityResource` | `totalDeficitSurplus` |
|----------|-------|-------------------------|---------------------|-----------------------|
| 10 `DI1F29` comprados | 0 | 33.343,05 | 0 | −33.343,05 |
| 10 `DI1F29` comprados | 1.000.000.000 | 33.343,05 | 0 | −33.343,05 |
| 1.000 `PETR4` a liquidar, a 50,00 | 0 | 50.000,00 | 0 | −50.000,00 |
| 1.000 `PETR4` a liquidar, a 50,00 | 1.000 | 50.000,00 | 1.000,00 | −49.000,00 |
| 1.000 `PETR4` a liquidar, a 50,00 | 1.000.000.000 | 50.000,00 | 28.728,00 | −21.272,00 |

**O que conferiu:** um futuro não usa o recurso, e a compra a liquidar usa o menor entre o `VRL` e o que a venda
recupera. O teste `test_resource_on_an_unsettled_purchase_matches_the_simulator` faz a mesma conta. Essa comparação é só da regra
do recurso, com o preço de venda da B3.

**O nome muda:** o `riskWithoutCollateral` da B3 é o valor antes do recurso e da garantia, e o
`totalDeficitSurplus`, o saldo depois dos dois:

| Função e campo | Campo da B3 | Recurso de liquidez | Garantia | Sinal |
|----------------|-------------|---------------------|----------|-------|
| `calculate_risk(...).risk` | `riskWithoutCollateral` | antes | antes | zero ou positivo |
| `calculate_balance(...).balance` | `totalDeficitSurplus` | depois | depois | negativo é déficit, positivo é sobra |
| `calculate_balance(...).margin_call` | o déficit de `totalDeficitSurplus` | depois | depois | zero ou positivo |

**Não conferido:**

- **a garantia em dinheiro:** o simulador recusou a linha `BRL` em garantia com `Collateral is required`, e não
  se sabe que campo ele espera;
- **os cenários do pacote:** a tabela acima confere só a regra do recurso, com o preço de venda da B3. Nenhum
  número calculado com cenários pelo pacote foi comparado aqui.

## Ordem da soma e do arredondamento

Medido em 28/12/2026 nos 10.000 cenários da B3 de 23/12/2026, com carteiras aleatórias de 1 a 4 futuros DI1,
de 8 vencimentos. Comparam-se duas ordens: ler cada perda com 8 casas e somar, ou somar em `float64` e ler uma
vez, que é a do pacote.

| Medida | Valor |
|--------|-------|
| resultados (carteira e cenário) | 103.490.000 |
| com as duas perdas | 32.881.080 |
| centavos diferentes entre as ordens | 4 |
| destes, somando primeiro dá um centavo a mais | 3 |
| destes, somando primeiro dá um centavo a menos | 1 |
| parcelas cortadas que somam mais que o risco | 0 |

Os três casos para cima são somas a menos de 0,000000005 abaixo de um centavo, como 704.313,729999995.

## ETFs com fator independente

Simulador em 28/12/2026. O `MP` marca `HASH11` e `BITH11` como de fator independente. Cada carteira tem
100 cotas, compra a R$ 1.000,00 ou venda a R$ 1,00, preços fora do mercado para que o saldo revele o preço
usado. A coluna é o déficit depois do recurso de liquidez, informado em R$ 1 bilhão.

| Carteira | Déficit (R$) | O que mostra |
|----------|--------------|--------------|
| compra de `HASH11` | 98.635,00 | vende a 13,65, a ponta inferior |
| venda de `HASH11` | 5.920,00 | recompra a 60,20, a ponta superior |
| compra de `BITH11` | 98.682,42 | |
| venda de `BITH11` | 8.883,50 | |
| compra de `HASH11` e venda de `BITH11` | 107.518,50 | soma exata: não se compensam |
| compra de `HASH11` e de `BITH11` | 197.317,42 | soma exata |
| compra e venda de `HASH11` | 99.900,00 | as quantidades se anulam, e nenhum preço entra |

Controle com fatores comuns: a compra de `PETR4` (97.127,20) e a venda de `VALE3` (6.787,50) juntas dão
103.175,98, menos que a soma de 103.914,70.

### O pacote nas mesmas carteiras

Calculado em 29/12/2026 com os envelopes do arquivo `CN` de 23/12/2026 (`HASH11`: 60,20 e 13,65;
`BITH11`: 89,835 e 13,1758), o preço do dia 35,00 e 59,89, liquidação em D+2 e os limites de liquidez
diária do arquivo (313.100 e 103.600 cotas). O déficit (`calculate_balance`) e o risco antes do recurso
(`calculate_risk`, igual ao `riskWithoutCollateral`) dão os mesmos centavos do simulador nas sete
carteiras da tabela. Na compra, o risco antes do recurso é o
pagamento inteiro: para o `HASH11`, R$ 100.000,00, contra o déficit de R$ 98.635,00 depois do recurso. O pacote calcula um fator independente só pelo envelope, então os 10 mil cenários
não entram na conta.

Uma diferença: o simulador informa o cenário 9997 nas carteiras só de fatores independentes, e o pacote,
a linha 0, porque todas as linhas perdem o mesmo.

Não conferidos: dois ativos no mesmo fator, conjuntos, termo e empréstimo. Os sete fundos imobiliários
com dois instrumentos por fator não são oferecidos pelo simulador.

## Margem de opções contra o simulador, sessão de 23/12/2026

**As opções do `calculate_risk` não foram comparadas com o simulador da B3,** que respondia HTTP 500 em
31/12/2026.

**Medido com um encerramento feito em um script à parte,** antes de as opções entrarem em `calculate_risk`,
e não refeito através dele. Os prêmios são
os do pacote, a volatilidade é a do ramo [#32](https://github.com/guilhermegor/purecore-b3/issues/32), e os
10 mil cenários são os públicos da B3. O script encerra tudo em D+5, o prazo mínimo do grupo, e liquida o
prêmio em D+6. As chamadas ao [simulador](https://simulador.b3.com.br/) foram feitas em 28/12/2026.

Opção de compra de dólar (`DOLG27`) lançada, um contrato:

| Exercício | Simulador | Pacote com 21 dias de saque | Diferença | Pacote com 19 dias de saque | Diferença |
|-----------|-----------|-----------------------------|-----------|-----------------------------|-----------|
| 5.650 | 57.925,39 | 58.241,63 | +0,546% | 57.931,40 | +0,010% |
| 6.050 | 38.590,59 | 39.053,97 | +1,201% | 38.616,22 | +0,066% |
| 6.500 | 19.458,00 | 20.263,16 | +4,138% | 19.528,86 | +0,364% |

Com dez contratos a diferença relativa é a mesma. A compra do 6.050 e a compra do 6.050 com a venda do 6.500
dão margem zero nos dois lados.

**De onde vêm os 19 dias.** O arquivo de instrumentos da B3 traz, para cada data de vencimento, os dias
corridos, os de saque e os de pregão a partir da sessão. Os cinco pregões depois de 23/12 são 28, 29 e 30/12 e
4 e 5/01, a 2, 3, 4, 6 e 7 dias de saque: 24/12 e 31/12 contam para saque e não têm pregão. O `DOLG27` tem 26
dias de saque em 23/12, então em D+5 restam 26 − 7 = 19, e não 26 − 5 = 21. O número foi lido do arquivo, não
ajustado.

**O que não explica a diferença que sobrou.** A volatilidade de hoje: somar ao cenário a distância entre a
implícita no prêmio de referência e a da superfície leva as diferenças a +0,011%, +0,106% e −0,274%. As 4
casas decimais das taxas: meia unidade da última casa muda um prêmio em no máximo R$ 2,30 por contrato.

**O número do cenário.** O simulador responde o cenário 193 e o script o 5. Os dois têm os mesmos fatores e o
mesmo prêmio: é um empate.

**Em aberto:**

- 0,364% no exercício de 6.500 (R$ 70,86 por contrato), sem causa conhecida.
- O milho (`CCMF27C009500`, 39,60 por contrato no simulador) não tem número do pacote: falta um leitor público
  da curva ([opendata-b3#435](https://github.com/guilhermegor/opendata-b3/issues/435)).
- A margem mínima não foi testada: no pior cenário ela só valeria com um delta mínimo acima de 0,59, e a B3
  não publica esse parâmetro nos arquivos conferidos.

## Opções flexíveis com barreira

Nenhum preço com barreira knock-in ou knock-out foi comparado com a B3. A conferência é contra uma integração
numérica própria, com a mesma leitura do custo de carregamento, então ela confere a conta, não a leitura.
Veja [Decisões](decisions.md#barreiras-o-custo-de-carregamento-das-formulas-35-c).

Os demais preços e fluxos de balcão também não foram comparados com a B3: só os dias dos fluxos seguem as
figuras 7.10 a 7.19 do Manual. Isso vale também para os contratos em `calculate_risk`: nenhum preço nem
fluxo foi comparado com o simulador ou com um número calculado pela B3.

## Falta conferir

A estratégia das posições simples em dólar, o `WDO`, os fatores atrasados das fórmulas 9, 15 e 17, o `INDG27` e o futuro de fórmula 10 sem fator
independente nem conjunto no `core0`, o prêmio de uma opção comprada a liquidar e a comparação numa sessão que o simulador informe.
Acompanhe em [#4](https://github.com/guilhermegor/purecore-b3/issues/4).

Os envelopes do arquivo `CN` não servem para conferir a margem: a B3 calcula a margem teórica máxima com os
cenários completos.

## Margem por unidade

`unit_margin` foi testado com os registros de `DI1F29`, `PETRA469W4`, `BOVA11`, `VALE3` e `PETR4` do `MT` e
com um exemplo **construído** a partir do `USIM5` da Nota técnica, que só confere a coluna escolhida (margem de 6.950.000 para um nocional de 5.000.000, tomando 1 real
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
As opções estão na seção seguinte. Futuros, ação emprestada, a perda no pior cenário e o deságio não foram
comparados.

### Opção comprada

Em 28/12/2026, o simulador pediu 0 para 100 opções compradas de `PETRA6` e de `PETRE485`, com preço de compra
informado e sem recurso de liquidez. A função responde o mesmo. No mesmo dia, outras 13 compradas, com
calls americanas e europeias e puts, vencendo em 30/12 e 08/01, também deram 0. As 16 vendidas de controle (100 unidades) pediram `−100 × short_value` do `MT` de
23/12/2026, com diferença abaixo de 0,01. `PETRA6` é uma opção sobre `PETR3`, e as demais de `PETR` são
sobre `PETR4`. O que isso não prova está em
[Decisões](decisions.md#premio-de-opcao-comprada-e-ainda-nao-liquidada).

## Estimativa do encerramento otimizado

`core0.estimate_risk` contra os valores do simulador da B3 já registrados para 23/12/2026. O simulador não foi
chamado de novo, e o código não foi ajustado a eles.

**Conferência dos cenários, sem estratégia.** `calculate_risk` dá 35.588,17 / 35.430,65 no `DOLG27` no dia 2
(registrado 35.591,90 / 35.431,87) e 7.703,54 / 9.010,71 no `WDOG27` no dia 3 (7.703,66 / 9.010,31).

**Cada carteira tem um contrato por posição**, em 23/12/2026. Estimativa menos B3, em R$ e em relação ao
valor da B3 (comprado / vendido). Positivo é **acima** da B3, e negativo, **abaixo**.

| Carteira | B3 | A: o 1º vencimento fica sem limite após a transição | B: ele mantém o limite |
|----------|----|-----------------------------------------------------|------------------------|
| `DOLG27` | 35.800,85 / 35.901,99 | +5.165,20 (14,4%) / +8.408,51 (23,4%) | -1,72 (0,0%) / -421,90 (1,2%) |
| `DOLH27` | 36.804,61 / 37.708,37 | +5.804,31 (15,8%) / +7.368,34 (19,5%) | +5.804,31 (15,8%) / +7.368,34 (19,5%) |
| `WDOG27` | 7.703,66 / 9.010,31 | -0,12 / +0,40 | -0,12 / +0,40 |
| `DOLG27` comprado, `DOLH27` vendido | 2.326,00 | -0,37 | -0,37 |

**A estimativa não serve para o `DOLH27`** em nenhuma das duas leituras, nem para o `DOLG27` na leitura A, que
é a do exemplo do Manual. Que a leitura B chegue perto no `DOLG27` não a decide, porque o `DOLH27` fica longe
nas duas.

**Como repetir.** Fatores 2906 (à vista), 2962 (`PRE`, composta 252) e 2945 (`CUPOM`, simples 360 em dias
corridos, interpolada em dias úteis) de `CenariosTipoSpot261223.zip` e `CenariosTipoCurva261223.zip`, sem as
linhas 9999 e 10000, com o prazo contado da sessão de cada dia. Fórmula 1, `M` 50 (`WDO` 10), `N` 1000.
Sessões de D+1 a D+10: 28, 29 e 30/12, 04 a 08/01, 11 e 12/01. `DOLF27`: 4 sessões até o vencimento, limite
53.000. Transição em D+3: `DOLG27` e `WDOG27` passam de 0 a 53.000; `DOLH27` fica em 0. Imunização: `DOLF27` em
D+1 e D+2, `DOLG27` a partir de D+3. Exposição unitária: `M × N × fator PRE / fator de cupom` de hoje (leitura
do pacote: a B3 não publica a fórmula). Sem operação estruturada nem de rolagem.

## Margem teórica bruta

A função foi testada com posições sintéticas e com um exemplo construído a partir do `USIM5`. A comparação da
soma com a carteira usou só o simulador da B3, em 29/12/2026 (01:26 UTC), sem recurso de liquidez:

| Carteira | Margem pedida | Soma das margens sozinhas |
|---|---|---|
| comprado em 1 `DOLF27` | 34.006,58 | |
| vendido em 5 `WDOF27` | 34.310,50 | |
| os dois juntos | **0** | 68.317,08 |
| comprado em 200.000 `DOLF27` | **7.361.470.430,84** | 6.801.316.099,92 |
| vendido em 1 `DOLF27` | 34.310,50 | |
| vendido em 200.000 `DOLF27` | **8.744.483.912,92** | 6.862.099.712,39 |

O limite de liquidez diária do `DOLF27` no arquivo `LD` de 23/12/2026 é 53.000 contratos.

### Um instrumento sozinho, comprado e vendido

A conferência contra o simulador é a de [Um instrumento sozinho](#um-instrumento-sozinho), de 28/12/2026,
feita com o `integrations_b3.margin_simulator`, fora do pacote. Em 31/12/2026, `calculate_theoretical_margin`
rodou sobre o mesmo `MT` de 23/12/2026 (prazo 2), com uma posição por vez e as mesmas quantidades, e o total,
truncado em centavos, ficou assim contra os valores do simulador:

| Tipo | Instrumentos, nos dois lados | Simulador menos total |
|------|------------------------------|-----------------------|
| ETF | `BOVA11`, liquidado e emprestado | 0 |
| ação | `PETR4`, liquidado e emprestado | 0 |
| opção | `PETRA469W4` e `PETRM469W4` | 0 comprada, 0,01 vendida |
| futuro | `DI1F29`, `INDG27`, `WING27`, `CCMH27` e `BGIG27` | 0 ou 0,01 |
| futuro de dólar | `DOLG27` | 208,95 e 470,12 |
| futuro de dólar | `WDOG27` | 585,28 e 1.923,94 |

No dólar o simulador pediu **mais** que a soma, já com uma só posição: veja
[Um instrumento sozinho](#um-instrumento-sozinho) e [#46](https://github.com/guilhermegor/purecore-b3/issues/46). Os 585,28 e 1.923,94 do `WDOG27` são a
diferença entre o dia 3 e o dia 2 do `MT`. Não foi feita uma nova chamada ao simulador em 31/12.
