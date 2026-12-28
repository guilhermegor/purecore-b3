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

## Preço de cada fórmula contra o arquivo `MT`

O preço de cada fórmula foi calculado com os níveis neutros do arquivo
[`CN`](https://www.b3.com.br/pesquisapregao/download?filelist=CN261223.zip) (cenário 9998) e
comparado com o preço de referência do arquivo
[`MT`](https://www.b3.com.br/pesquisapregao/download?filelist=MT261223.zip), os dois de 23/12/2026.
Isto confere o apreçamento e as unidades, **não a margem**: a margem de nenhuma fórmula foi conferida
contra um número da B3.

| Fórmula | Contrato | Pacote | B3 | Diferença |
|---------|----------|--------|----|-----------|
| 15 | `ISPH27` | 7449,47 | 7449,5 | 0,0004% |
| 16 | `OC1F28` | 87.900 | 87.894,11 | 0,007% |
| 22 | `ARBN27` | 3,1625 | 3,163 | 0,015% |
| 7 | `DDIF28` | 94.057 | 93.795,9 | 0,28% |
| 2 | `GBPG27` | 7246,2 | 7268,113 | 0,30% |
| 3 | `CHFG27` | 6582,4 | 6629,105 | 0,70% |
| 5 | `T05H27` | 105,3 a 105,8 | 104,2243 | 1,0% a 1,5% |
| 23 | 24 contratos `EST` e `SFR` | | | até 0,03% |
| 24 | 12 contratos `TIE` | | | até 0,03% |

Nas fórmulas 23 e 24 o preço é `100.000 / (1 + r × dias / 360)`, com a taxa `r` do vértice da curva
(`ESTR`, `SFR` ou `FTIE`) cujo prazo dá o preço mais perto do publicado. O prazo não foi calculado pelo
vencimento, então isto confere o nocional e a forma da taxa, não o calendário.

### Como repetir as linhas das fórmulas 2, 3, 5 e 7

Valores do cenário 9998 do `CN` e os prazos a partir de 23/12/2026. A conversão segue a coluna
`CRITERIO_DE_CAPITALIZACAO` do arquivo [`FP`](https://www.b3.com.br/pesquisapregao/download?filelist=FP261223.zip):
composta em 252 dias úteis (`PRE`) ou simples em 360 dias corridos (`CUPOM` e `SGP`). O `SCF` já vem como
fator. O vértice da `PRE`, do `SGP` e do `SCF` é contado em dias úteis, e o da `CUPOM`, em corridos.

| Termo | Fator da B3 | Vértice | Valor no `CN` |
|-------|-------------|---------|---------------|
| reais por dólar | `DOLAR` | à vista | 5,6478 |
| dólares por libra | `DOL_G` | à vista | 1,2738 |
| francos por dólar | `DOL_F` | à vista | 0,8668 |
| juro em reais | `PRE` | 26 dias úteis (40 corridos, até 01/02/2027) | 13,66% |
| cupom cambial | `CUPOM` | 40 corridos | 5,62% |
| spread da libra | `SGP` | 26 dias úteis (40 corridos) | −0,20% |
| spread do franco | `SCF` | 26 dias úteis | 0,9968 |
| cupom do `DDIF28` | `CUPOM` | 376 corridos (até 03/01/2028) | 6,05% |
| título de 5 anos | `T05Y` | à vista | 104,1946 |
| cupom do `T05H27` | `CUPOM` | 68 ou 99 corridos | 5,60% ou 5,64% |

O vencimento do `T05H27` não foi lido, por isso a linha usa os dois vértices vizinhos e dá uma faixa.

```python
def compound(rate, business_days):
    return (1 + rate) ** (business_days / 252)


def simple(rate, calendar_days):
    return 1 + rate * calendar_days / 360


rate = compound(0.1366, 26)
coupon = simple(0.0562, 40)

gbpg27 = 1000 * 5.6478 * 1.2738 * rate / coupon / simple(-0.0020, 40)  # H x S x i / c / s
chfg27 = 1000 * 5.6478 * (1 / 0.8668) * rate / coupon / 0.9968         # H x (1/S) x i / c / s
ddif28 = 100000 / simple(0.0605, 376)                                  # N / c
t05h27 = [104.1946 * simple(r, n) for r, n in ((0.0560, 68), (0.0564, 99))]  # S x c

for name, price, b3 in (("GBPG27", gbpg27, 7268.113), ("CHFG27", chfg27, 6629.105),
                        ("DDIF28", ddif28, 93795.9), ("T05H27", t05h27[0], 104.2243),
                        ("T05H27", t05h27[1], 104.2243)):
    print(name, round(price, 4), f"{100 * (price / b3 - 1):+.2f}%")
```

O preço em reais dos contratos de câmbio é por 1.000 unidades da moeda. O do `DDIF28` é em pontos: a taxa
`H` só entra no ajuste diário.

As diferenças das fórmulas 2, 3, 5 e 7 **não têm causa conhecida**.

O que se tentou na fórmula 5, sem achar a causa:

- O arquivo `MP` dá o mesmo mapeamento aos cinco grupos, sem intervalo de vencimento: `S` é o fator do
  título (`T02Y`, `T05Y`, `T10Y`, `T10UY`, `T30Y`), `c` é o `CUPOM` (taxa, base 360) e `H` é o `DOLAR`.
  Não há outra curva para o qualificador `2`.
- Os dez contratos têm o preço de referência entre −0,6% e +0,1% de `S`. No `T10H27` os dois são iguais:
  105,8906.
- Com `c` igual ao fator do `CUPOM` para o prazo, o preço ficaria acima de `S` em cerca de 1,3% nos
  vencimentos de março, e mais nos de junho.

**Leitura sem prova:** o fator do título já parece ser um preço futuro, e o `c` do preço de referência
estaria perto de 1. Nenhum documento diz isso, então o pacote segue a fórmula, e o `c` é o que quem chama
passar. Os testes das fórmulas
15, 16 e 22 estão em
[`test_market_risk.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_market_risk.py).

| Fórmulas | Conferidas só contra o documento, porque |
|----------|------------------------------------------|
| 12 e 21 | nenhum contrato dos arquivos usa a fórmula |
| 17 | o arquivo `MT` não tem contrato dela |
| 9, 11 e 20 | o preço é `I × N / c` ou o próprio `v`, e nada além disso foi comparado |

## Fórmula 18 e o simulador: `SCSF704`

O simulador de margem foi consultado em 28/12/2026, 11:15 UTC, sem recurso de liquidez, e comparado com o
arquivo [`MT` de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=MT261223.zip), por
contrato. **Nenhuma linha compara o pacote com a B3.**

| Posição | Simulador (10 contratos ÷ 10) | `MT`, dia 2 | `MT`, dia 3 | `MT`, dia 4 |
|---------|-------------------------------|-------------|-------------|-------------|
| comprado | 49.432,94 | 34.374,62 | 43.938,70 | 49.432,94 |
| vendido | 38.066,90 | 33.791,56 | 36.511,58 | 38.066,90 |

**O que isso mostra:** o simulador encerra o `SCSF704` como o dia 4 do `MT`, ao centavo, e não como o dia 2.

**Não é o limite de liquidez:** o arquivo [`LD`](https://www.b3.com.br/pesquisapregao/download?filelist=LD261223.zip)
dá 280 contratos por dia ao `SCSF704` (15.180 ao `SCSG701`, 6.090 ao `SCSH701`, 5.880 ao `SCSJ701` e 4.910
ao `SCSK703`), e 10 sairiam em um dia. O SCS está no grupo do encerramento otimizado do dólar, com DOL, WDO,
DDI e DCO (item 21 da tabela de parâmetros), que o pacote não implementa
([#5](https://github.com/guilhermegor/purecore-b3/issues/5)). Por que o dia é o 4, não se sabe.

**Consequência:** o pacote aceita um contrato de encerramento otimizado que sai no primeiro dia possível, e
calcula o fechamento em D+2. Para o `SCSF704` a B3 cobra mais que o dia 2: 44% a mais no comprado e 13% no
vendido, entre os dias 4 e 2 do `MT`.

**A fórmula contra o `MT`, dia 2: não conferida.** O dia 2 é a conferência limpa, um contrato encerrado
sozinho. Ela pede os cenários do spread (`SLT`) e do índice dele (`ISPSC`), que não temos, e as curvas não
têm leitor público ([opendata-b3#435](https://github.com/guilhermegor/opendata-b3/issues/435)).

**Início da valorização:** a negociação do `SCSF704` começou em 26/08/2026, o que sugere que já valoriza.
Nenhum arquivo lido diz, então o ramo de `T0` fica **desconhecido**.

## Falta conferir

O resultado completo ainda **não** foi comparado com o [simulador de margem](https://simulador.b3.com.br/)
da B3, que só responde em dia útil. A comparação precisa dos 10 mil cenários da sessão. Enquanto ela
não existe, não há tolerância a declarar. Acompanhe em [#4](https://github.com/guilhermegor/purecore-b3/issues/4).

Os envelopes do arquivo `CN` não servem para conferir a margem: a B3 calcula a margem teórica máxima com os
cenários completos.
