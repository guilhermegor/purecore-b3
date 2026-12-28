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

## 5. Garantias, recurso de liquidez e saldo

Código: [`losses.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/losses.py), [`risk.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/core0/risk.py) e [`collateral.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/core0/collateral.py).

### 5.1 Garantia em dinheiro entra no primeiro dia

`calculate_balance` recebe em `collateral` o dinheiro em reais depositado, e o soma como fluxo positivo no
primeiro dia do encerramento. Outros ativos em garantia não são cobertos.

> "seus fluxos de caixa positivos são lançados no primeiro dia do período de encerramento"
>
> [Manual, seção 7.4.2.5, p. 299](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=299)

### 5.2 O recurso de liquidez reduz só a perda transitória

Equação 7.10: `PT* = min(PT + RL, 0)`.

> "A utilização do recurso de liquidez não altera a perda permanente resultante do processo"
>
> [Manual, seção 7.6.5.1, p. 339](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=339)

### 5.3 Quanto do recurso é usado

Equação 7.14: o menor entre a perda transitória das posições elegíveis, a perda transitória de todas as
posições sem as garantias, e o `VRL` do comitente (`LiquidityResource.limit`). Só se antecipa o que o
encerramento recupera:

> "a utilização do recurso de liquidez deve estar limitada a esse valor recuperável"
>
> [Manual, seção 7.4.2.2, p. 264](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=264)

O `VRL` é informado por quem chama:

> "é um parâmetro, definido pelo participante de negociação pleno ou participante de liquidação"
>
> [Manual, seção 7.7.1, p. 345](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=345)

Os instrumentos elegíveis também. A B3 os define na tabela de parâmetros do modelo de risco:

> "As posições elegíveis a essa provisão de liquidez são divididas em grupos de posições sem compensação
> entre si."
>
> [Manual, seção 7.6.5.1, p. 339](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=339)

### 5.4 Saldo de garantias e chamada de margem

Equação 7.15. Com garantia só em dinheiro, ela se reduz a
`S = garantia + pior fluxo acumulado das posições + RL`, no pior cenário. A chamada de margem é o déficit,
equação 1.5.

> "corresponde ao valor de chamada de margem do comitente, quando negativo"
>
> [Manual, seção 7.7.2, p. 347](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=347)

### 5.5 A subcarteira usa as mesmas regras

As duas carteiras da seção 4 levam a mesma garantia e o mesmo recurso, e o saldo é o da pior delas,
equações 7.18 a 7.20.

> "o cálculo de risco também deve ser processado para outros dois conjuntos de garantias e posições"
>
> [Manual, seção 7.7.3, p. 348](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=348)

## 6. Posições que entregam um ativo

Código: [`assets.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/assets.py). Os tipos públicos estão em
[`core0/assets.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/core0/assets.py).
Nenhum número foi comparado com o simulador da B3 ([#4](https://github.com/guilhermegor/purecore-b3/issues/4)).

### 6.1 A projeção do que cada posição entrega e recebe

| Posição | Dia projetado | Fonte |
|---------|---------------|-------|
| à vista e posição de falha | a data de liquidação | [Manual, seção 7.4.2.6, p. 306](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=306) |
| termo comprado | o vencimento, ou D+4 se vence depois | [Manual, seção 7.4.2.6, p. 307](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=307) |
| ativo tomado, recuperável pelo doador | o maior entre D+1 e o dia seguinte à carência, mais a liquidação, limitado ao vencimento e a D+T | [Manual, seção 7.4.2.6, p. 308](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=308) |
| ativo tomado, não recuperável | o vencimento ou D+T, o menor | [Manual, seção 7.4.2.6, p. 309](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=309) |
| ativo doado, recuperável | o maior entre D+2 e o dia seguinte à carência, mais a liquidação e um dia, limitado ao vencimento | [Manual, seção 7.4.2.6, p. 307](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=307) |
| ativo doado, não recuperável, que vence depois de D+T | ignorado | [Manual, seção 7.4.2.6, p. 302](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=302) |

Uma venda coberta entrega a própria cobertura no mesmo dia: não há operação, só o recebimento de `Q × P`
([Manual, seção 7.4.2.2, p. 271](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=271)).

### 6.2 As operações de encerramento, por ativo

> "Comprar, o quanto antes possível, o equivalente ao pior saldo negativo acumulado projetado entre a primeira
> data possível de liquidação de uma operação de compra e D+T."
>
> [Manual, seção 7.4.2.6, passo 2, p. 310](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=310)

> "vender o equivalente ao valor mínimo dessa sequência para evitar que sejam geradas novas obrigações de
> entrega"
>
> [Manual, seção 7.4.2.6, passo 4, p. 310](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=310)

As operações começam em D+2 e respeitam o limite de liquidez diária. Teste:
`test_trades_of_the_manual_example_of_five_steps`.

### 6.3 A falha de entrega adia o dinheiro

> "A última etapa da metodologia identifica essas falhas, postergando as liquidações correspondentes."
>
> [Manual, seção 7.4.2.6, etapa 3, p. 312](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=312)

A entrega acontece assim que o ativo chega, em partes se for preciso, e cada parte leva o seu dinheiro.

### 6.4 Quem tomou emprestado paga o principal enquanto falha

> "a débito do tomador e a crédito do doador, correspondente ao valor principal dos ativos (avaliado ao preço
> de fechamento do dia anterior à falha)"
>
> [Manual, seção 7.4.2.4, p. 287](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=287)

O valor volta no dia da entrega, pelo mesmo preço, como nas figuras 7.50a e 7.50b
([Manual, seção 7.4.2.4, p. 289](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=289)).

### 6.5 Termo vendido sem cobertura que vence depois de D+T

> "A diferença entre os dois fluxos no vencimento, quando negativa, é provisionada e lançada em D+"
>
> [Manual, seção 7.4.2.4, p. 286](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=286)

A diferença é `Q × min(P − P2 × (1 + i), 0)`. Com vencimento até D+T, o termo é tratado como uma venda à
vista.

### 6.6 Compra à vista ainda não liquidada, e ação já liquidada

Os dois casos saem do mesmo encerramento, sem regra própria. Na compra não liquidada, `Q × P` é pago em D+2
e a venda volta `Q × P2` em D+4. Com recurso de liquidez suficiente, sobra `Q × max(P − P2, 0)`:

> "o risco remanescente"
>
> [Manual, seção 7.4.2.2, p. 264](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=264)

A ação já liquidada só traz dinheiro, e não exige margem. Se o recurso de liquidez não cobre a venda inteira,
a margem é maior. Testes: `test_unsettled_purchase_requires_what_the_sale_does_not_recover` e
`test_settled_stock_requires_no_margin`. Ainda não conferido com o simulador da B3
([#4](https://github.com/guilhermegor/purecore-b3/issues/4)).

### 6.7 A subcarteira sem o que liquida em D+1

> "No segundo cálculo, são desconsideradas as posições a liquidar em D+1"
>
> [Manual, seção 7.6.7, p. 341](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=341)

Saem as operações à vista, os termos e os empréstimos que liquidam em D+1, e o encerramento de cada ativo é
refeito com o que sobra. Combinada com a seção 4, há até quatro cálculos, e vale o pior,
[Manual, seção 7.7.3, p. 348](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=348). `left_out` traz o símbolo de cada contrato ou ativo com algo fora da pior carteira.

### 6.8 Operações que o participante colateraliza ficam fora

As operações à vista cuja garantia é depositada pelo participante não entram na margem do comitente,
[Manual, seção 1.2.1, p. 13](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=13). Quem chama não as inclui em `asset_positions`.

## 7. Garantias em ativos

Código: [`assets.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/assets.py) e
[`losses.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/losses.py). Ações e cotas de ETF de renda
fixa, em `collateral_assets`. Nenhum número foi comparado com o simulador da B3.

### 7.1 A venda da garantia e o dia em que o dinheiro entra

> "Assim, tais operações também são submetidas aos parâmetros de prazo mínimo para execução e limite de
> liquidez diária"
>
> [Manual, seção 7.4.2.5, p. 298](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=298)

As vendas começam em D+2 ao preço do cenário do dia, e o valor todo entra em D+1,
[Manual, seção 7.4.2.5, p. 299](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=299). O que não é vendido até D+T levanta `UncoveredPositionError`.

### 7.2 Garantia ilíquida vale até o recurso de liquidez

Equações 7.6 e 7.7: o valor ilíquido até o `VRL` usa o recurso, e o excesso é debitado em D+1. As posições
ficam com `VRL − RLGarIliq` (equação 7.14).

> "A representação deste limite no fluxo de caixa proveniente do encerramento de garantias ilíquidas é um
> fluxo de caixa negativo"
>
> [Manual, seção 7.4.2.5, p. 299](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=299)

Quem chama diz se o ativo é líquido (`liquid`, sem valor padrão): a B3 divulga a lista,
[Manual, seção 6.3.5, p. 200](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=200).

### 7.3 O mesmo ativo em garantia e em posição

> "Neste caso prioriza-se o encerramento das garantias"
>
> [Manual, seção 7.4.2.5, p. 299](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=299)

O limite diário é um só, e a posição usa o que sobra em cada dia.
