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

## Margem de opções contra o simulador, sessão de 23/12/2026

**Medido com um encerramento feito em um script à parte:** este ramo ainda não encerra opções. Os prêmios são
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

## Falta conferir

O resultado completo ainda **não** foi comparado com o [simulador de margem](https://simulador.b3.com.br/)
da B3, que só responde em dia útil. A comparação precisa dos 10 mil cenários da sessão. Enquanto ela
não existe, não há tolerância a declarar. Acompanhe em [#4](https://github.com/guilhermegor/purecore-b3/issues/4).

Os envelopes do arquivo `CN` não servem para conferir a margem: a B3 calcula a margem teórica máxima com os
cenários completos.
