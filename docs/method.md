# **Método**

As regras do cálculo de `core0` para futuros. Cada uma traz o que o pacote faz, o trecho da B3 em que
se apoia, o link que abre o PDF na página citada e o código que a aplica.

> **Veja também:** [Decisões](decisions.md) · [Validação](validation.md) · [`core0`](api/core0.md)

---

## Documentos

| Nome curto | Documento | Versão |
|------------|-----------|--------|
| Manual | B3, [Manual de Administração de Risco da Câmara B3](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf), capítulo 7, "Cálculo de risco" | 06/07/2026 |
| Fórmulas | B3, [CORE – Fórmulas e Mapeamentos](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf), capítulos 2 e 3 | 1.19, março de 2025 |
| Nota técnica | B3, [Nova métrica de margem potencial considerando-se risco de mercado de fundos de investimento](https://www.b3.com.br/data/files/8B/77/54/7D/60A4C810DC9DE3C8AC094EA8/NotaTecnica_AlavancagemFI.pdf) | abril de 2024 |

**Como conferir:** a página citada é a impressa no rodapé, que nos três arquivos é também a página do
PDF. Os links abrem nela. Os textos entre aspas são literais. A B3 troca os arquivos quando revisa o
documento, então compare a data ou a versão com a da tabela.

## Módulos

O Manual define exatamente três, em [Manual, seção 7.2, p. 250](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=250).

| Módulo | O que calcula | Regra própria | Fonte | Estado |
|--------|---------------|---------------|-------|--------|
| `core0` | posições alocadas, com garantia depositada pelo comitente (um fundo é um) | as posições se compensam dentro da carteira | [Manual, seção 7.7, p. 344](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=344) | futuros listados |
| `core1` | operações ainda não alocadas, sob o participante | ganho não compensa perda | [Manual, seção 7.8, p. 352](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=352) | [adiado](https://github.com/guilhermegor/purecore-b3/issues/14) |
| `core2` | posições à vista alocadas, com garantia depositada pelo participante | em cada cenário, soma os N comitentes que juntos perdem mais; vale o pior cenário | [Manual, seção 7.9, p. 355](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=355) | [adiado](https://github.com/guilhermegor/purecore-b3/issues/15) |

## 1. Estratégia de encerramento

Código: [`strategy.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/strategy.py).

### 1.1 O encerramento começa no prazo mínimo do contrato

Nenhum contrato é encerrado antes de `minimum_closeout_day`.

> "o prazo mínimo para execução indica a data futura a partir da qual pode ser realizada a operação
> de encerramento"
>
> [Manual, seção 7.4.1, p. 253](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=253)

Para futuros esse prazo é 2:

> "se consideram operações de encerramento somente a partir de D+2"
>
> [Manual, seção 7.4.2.1 (a), p. 255](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=255)

### 1.2 O limite de liquidez diária divide o encerramento em dias

A cada dia saem no máximo `daily_liquidity_limit` contratos, o quanto antes.

> "o limite de liquidez diária indica, para cada instrumento ou operação estruturada utilizados em
> operações de encerramento, sua quantidade máxima acumulada passível de execução, por dia"
>
> [Manual, seção 7.4.1, p. 253](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=253)

### 1.3 O contrato encerrado em um dia ainda recebe o ajuste daquele dia

A quantidade que multiplica o ajuste é a que estava aberta no começo do dia. No exemplo da B3, com
limite de metade da posição, os fluxos são `Q × A1`, `Q × A2` e `Q/2 × A3`:

> "o segundo referente ao ajuste médio A2 da posição de quantidade"
>
> [Manual, seção 7.4.2.1 (a), p. 256](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=256), figura 7.4

Teste: `test_half_of_the_position_takes_the_third_adjustment`, em [`test_core0.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0.py).

### 1.4 O encerramento otimizado só importa quando a posição não sai em um dia

A B3 encerra alguns grupos com uma estratégia que preserva hedges. Ela mesma dispensa essa estratégia
quando tudo encerra no dia:

> "Caso todas as posições sejam passíveis de encerramento no dia atual do horizonte de encerramento,
> não há necessidade de aplicação da estratégia de encerramento do tipo otimizado"
>
> [Manual, seção 7.4.2.7, item B.ii, p. 318](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=318)

Por isso um contrato com `optimized_closeout=True` é calculado quando sai no primeiro dia possível, e
levanta `UncoveredPositionError` quando não sai. Falta implementar a estratégia: [#5](https://github.com/guilhermegor/purecore-b3/issues/5).

## 2. Fluxos de caixa

Código: [`market_risk.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/market_risk.py).

### 2.1 Um fluxo por posição, dia e cenário

Os fluxos das posições se somam dentro do mesmo cenário e do mesmo dia, equações 7.1 e 7.2:

> "O fluxo de caixa consolidado no período"
>
> [Manual, seção 7.5, p. 333](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=333)

O cenário é o caminho de todos os fatores de risco ao mesmo tempo, equação 7.4. Por isso a linha `k` tem
que ser o mesmo cenário em todas as matrizes de `Scenarios`.

> "um cenário de risco mapeia um estado da natureza em um conjunto único de realizações dos fatores de
> risco"
>
> [Manual, seção 7.5.1, p. 336](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=336)

### 2.2 Ajuste diário por fórmula

`S` é o preço à vista, `i` o fator de juro, `c` o fator de custo de carregamento, `v` o preço da
curva forward, `M` o multiplicador e `N` a unidade de apregoação ou o valor nocional.

| Fórmula da B3 | Ajuste do dia `t` | Risco | Apreçamento |
|---------------|-------------------|-------|-------------|
| "Risco de contratos futuros de taxa de câmbio (1)" | variação de `S × i / c`, vezes `M × N` | [Fórmulas, seção 2.2 c, p. 4](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=4) | [Fórmulas, seção 3.1 a e b, p. 32](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=32) |
| "Risco de contratos futuros de taxa de juro – DI1 (6)" | `(N / i[t] − índice[t] / índice[t−1] × N / i[t−1]) × M` | [Fórmulas, seção 2.2 h, p. 6](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=6) | [Fórmulas, seção 3.1 g, p. 33](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=33) e [Fórmulas, seção 3.1 h, p. 34](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=34) |
| "Risco de contratos futuros de índice (8)" | variação de `S × i / c`, vezes `M × N` | [Fórmulas, seção 2.2 n, p. 10](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=10) | [Fórmulas, seção 3.1 n, p. 35](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=35) |
| "Risco de contratos futuros com base em curvas Forward (10)" | variação de `v`, vezes `M × N`, com `N = 1` | [Fórmulas, seção 2.2 p, p. 11](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=11) | [Fórmulas, seção 3.1 p, p. 36](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=36) |

Na fórmula 6, um `índice[t−1]` igual a zero é trocado por `0,0000001`, o valor mínimo da B3:

> "valor_mínimo = (10)−7"
>
> [Fórmulas, seção 2.2 h, p. 6](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=6)

## 3. Perdas

Código: [`losses.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/losses.py).

### 3.1 Perda permanente

O saldo no fim do encerramento, quando negativo, equação 7.8.

> "A perda permanente corresponde à perda final incorrida com a execução da estratégia de
> encerramento em um dado cenário de risco."
>
> [Manual, seção 7.6.4, p. 338](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=338)

### 3.2 Perda transitória

O que falta de caixa no pior momento, além da perda permanente, equação 7.9.

> "A perda transitória é o montante de recursos adicionais necessários para realizar o fluxo de
> pagamentos associados aos instrumentos nas datas de liquidação esperadas."
>
> [Manual, seção 7.6.5, p. 338](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=338)

### 3.3 Perda agregada e risco

As duas perdas se somam em cada cenário (equação 7.11), e o risco é o pior resultado entre os
cenários, com o sinal trocado (equação 7.13).

> "Define-se como risco residual do comitente a pior perda agregada resultante do processo de
> encerramento de suas posições"
>
> [Manual, seção 7.6.6, p. 340](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=340) e [Manual, seção 7.7.1, p. 344](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=344)

Sem garantia depositada, esse número é a margem requerida:

> "Para um portfólio contendo apenas posições em derivativos, o valor da margem requerida publicado
> pela CCP é dado pelo maior risco sem colateral (RwC)"
>
> [Nota técnica, seção 2, p. 7](https://www.b3.com.br/data/files/8B/77/54/7D/60A4C810DC9DE3C8AC094EA8/NotaTecnica_AlavancagemFI.pdf#page=7) e [Nota técnica, seção 2, p. 8](https://www.b3.com.br/data/files/8B/77/54/7D/60A4C810DC9DE3C8AC094EA8/NotaTecnica_AlavancagemFI.pdf#page=8)

## 4. Contratos perto do vencimento

Código: [`risk.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/core0/risk.py).

Um hedge que está para vencer deixa de proteger a carteira. A B3 antecipa isso calculando duas vezes,
com e sem os contratos perto do vencimento, e fica com o pior resultado:

> "as posições originais, excluídas as posições em derivativos listados financeiros e de commodities a
> X dias dos respectivos vencimentos"
>
> [Manual, seção 7.6.8, p. 342](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=342)

O "X" é o campo `near_maturity_days`, que a B3 publica por grupo de instrumentos no arquivo `PG`, coluna
`PRAZO_PARA_SUBCARTEIRA`. `RiskResult.left_out` diz quais contratos ficaram fora da pior carteira.

## Opções: apreçamento e margem mínima

Código: [`options.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/options.py).

**Estas funções ainda não entram em `calculate_risk`.** Uma carteira com opções não é calculada
([#8](https://github.com/guilhermegor/purecore-b3/issues/8)).

Esta seção cita a versão **1.22** das Fórmulas, de dezembro de 2026:
[CORE – Fórmulas e Mapeamentos](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf).

| Fórmula | Prêmio de um contrato | Fórmulas 1.22 |
|---------|-----------------------|---------------|
| `60` Garman | `P_G(S×N; K; i; c) × M` | [seção 2.3 a, p. 15](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=15) |
| `61` Black & Scholes | `P_G(S; K; i; 0) × M` | [seção 2.3 c, p. 16](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=16) |
| `62` Black sobre futuro | `P_G(F; K; i; i) × M` | [seção 2.3 e, p. 17](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=17) |
| `63` Black modificado (DI1) | `P_DI(F; K; i_k; σ; prazos)` | [seção 2.3 f, p. 17](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=17), e [seção 3.2 b, p. 39](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=39) |
| `64` americana sobre disponível | `P_A(S; K; i; c) × M`; na venda, `P_A(K; S; c; i) × M` | [seção 2.3 g, p. 18](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=18) |
| `65` americana sobre futuro de curva forward | a `64` com `c = i` | [seção 2.3 h, p. 19](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=19) |
| `67` Garman com ajuste | `P_G(S×N; K; 0; c−i) × M` | [seção 2.3 b, p. 16](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=16) |
| `69` americana em moeda estrangeira | a `65` vezes a taxa de câmbio `H` | [seção 2.3 i, p. 19](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=19) |
| `70` Black & Scholes com spread | `P_G(S×I; K; i; 0) × M` | [seção 2.3 d, p. 16](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=16) |

`P_G` é a [seção 3.2 a, p. 38](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=38); `P_A` (Bjerksund e Stensland, chamada de `Haug`) é a [seção 3.2 c, p. 40](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=40) a
43; o valor intrínseco no vencimento é a [seção 3.2 d, p. 43](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=43). A normal acumulada é a da [seção 6.2 a, p. 92](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=92),
e a bivariada é o código `CBND` da [seção 6.2 c, p. 93](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=93) a 95. As taxas `i` e `c` são anuais e de
capitalização contínua, e o prazo é `dias de saque / 252`.

Exercício zero e volatilidade zero ou negativa são trocados pelo valor mínimo:

> "valor_mínimo = (10)−7"
>
> [Fórmulas 1.22, seção 3.2 a, p. 38](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=38)

### Margem mínima das opções lançadas

> "O cálculo do Prêmio Mínimo de opções deve ocorrer considerando-se apenas a carteira de opções do
> participante, e apenas o pior cenário de risco obtido pelo CORE."
>
> [Fórmulas 1.22, seção 6.1, p. 85](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=85)

1. Preços de exercício limite: `S × (1 + Env_inf)` e `S × (1 + Env_sup)` ([p. 85](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=85)).
2. Só segue o conjunto (compra ou venda, ativo-objeto e vencimento) com opção lançada além do limite ([p. 86](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=86)).
3. O pior payoff é o menor entre os preços `K_min`, todos os exercícios, o preço do cenário neutro e
   `K_max`, somando compras e vendas do mesmo ativo-objeto e vencimento. Só segue se ele for negativo e sair
   além de um limite ([p. 86 a 88](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=86)).
4. Saem as opções compradas além do limite, e a mesma quantidade das lançadas ainda mais longe. Da sobra,
   cada lançada tem a fração `1 − titulares / lançadoras` do que restou nela liquidamente vendida ([p. 89](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=89)).
5. Prêmio mínimo: `S × δ_min × |Env| + P_p` ([p. 90](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=90)).
6. O valor das lançadas do conjunto passa a ser `max(Σ min(M_p; (Q − Q_liq) × P_cen + Q_liq × P_min); Pay_min)`
   ([p. 91](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=91)).

### Volatilidade de uma opção

Código: [`volatility.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/volatility.py).
A superfície entra como argumento, e ainda não é ligada ao cálculo da margem. `implied_volatilities` lê
todos os cenários de um dia em uma chamada, com uma superfície para cada um ou uma para todos, e levanta
erro, com o número do cenário (a partir de 0), se algum deles não tiver resposta.

> "Obter o mapa da superfície de volatilidade implícita publicada pela B3 para o cenário de risco
> analisado."
>
> [Fórmulas 1.22, seção 5.1, p. 80](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=80)

1. Para cada delta, spline cúbico natural no prazo, o que dá o *smile* do vencimento ([seção 5.1, p. 80](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=80)).
2. Menor e maior volatilidade do *smile* numa partição de delta de passo 0,01, com até 150 pontos
   ([seção 5.1, p. 81](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=81)).
3. Grade entre as duas: pelo menos 150 intervalos, ou passo 0,001 ([seção 5.1, p. 82](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=82)).
4. Para cada volatilidade da grade, o delta de Garman ([seção 4.1, p. 70](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=70)), a volatilidade do *smile*
   nesse delta e o erro quadrático ([seção 5.1, p. 83](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=83)). Vale a de menor erro ([seção 5.1, p. 84](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=84)).

Fora da superfície, por delta ou por prazo, vale o que o spline manda:

> "Se x < y1 ⇒ σ(x) = σ(y1)" e "Se x > yN ⇒ σ(x) = σ(yN)"
>
> [Fórmulas 1.22, seção 6.4 d, p. 99](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=99)

A mesma página limita o valor interpolado ao menor e ao maior valor dos vértices.
