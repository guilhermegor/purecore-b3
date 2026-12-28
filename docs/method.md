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

## Margem por unidade e deságio

Código: [`unit_margin.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/unit_margin.py).
Só a compra não liquidada (M.3) foi comparada com o simulador da B3, em [Validação](validation.md#compra-nao-liquidada).
O resto ainda não ([#4](https://github.com/guilhermegor/purecore-b3/issues/4)).

### M.1 O que é a margem teórica máxima

O resultado do `core0` para uma carteira com uma unidade do instrumento. Os valores vêm do arquivo `MT`,
com os campos descritos no [layout do arquivo](https://www.b3.com.br/data/files/FD/11/45/61/A7155710DFA44257AC094EA8/MargemteoricaMaxima-Atualizado2.xlsx), aba `MARGEM TEÓRICA MÁXIMA`.

> "portfólio hipotético que contém apenas uma quantidade"
>
> [Manual, seção 5.3, p. 151](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=151); a mesma definição, com "apenas uma quantidade do instrumento i", em [Manual, seção 5.3, p. 148](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=148)

### M.2 Ação tomada em empréstimo

A margem requerida é o valor de liquidação inteiro no pior cenário, com o principal.

> "risco de mercado acrescido do principal, utilizando os preços estressados do pior cenário"
>
> [Nota técnica, seção 4.2, p. 16](https://www.b3.com.br/data/files/8B/77/54/7D/60A4C810DC9DE3C8AC094EA8/NotaTecnica_AlavancagemFI.pdf#page=16)

### M.3 Compra à vista ainda não liquidada

`max(preço de compra − venda no pior cenário, 0)`. O comprador ainda deve o preço, e a venda do
encerramento recupera parte dele:

> "a ser coberto pela garantia requerida"
>
> [Manual, seção 7.4.2.2 (a), p. 264](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=264), onde o risco que sobra é `Q × (P − P2)`

**O resultado pode ficar abaixo da margem da B3.** A fórmula supõe que o recurso de liquidez cobre todo o
valor da venda. Quando não cobre, a B3 considera um risco maior ([Manual, seção 7.4.2.2 (a) e 7.6, p. 265](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=265)).

**Sem recurso de liquidez, a B3 pede o preço inteiro pago.** O resultado da função só vale quando o
recurso cobre toda a venda. No exemplo da B3:

> "Na indisponibilidade de recursos de liquidez, esse deveria ser o valor a garantia"
>
> [Manual, seção 7.4.2, p. 304](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=304); o papel do recurso está em [Manual, seção 7.4.2.2 (a), p. 264](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=264) e [Manual, seção 7.4.2.2 (a), p. 265](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=265)

### M.4 Operações à vista colateralizadas pela corretora

O participante pode depositar a garantia das operações à vista no lugar do comitente. Essas operações
saem da margem do comitente, e a função não sabe disso: quem chama decide se a posição entra.

> "podem ser colateralizadas (i) pelo"
>
> [Manual, seção 1.2.1, p. 12](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=12)

> "excluídas as operações do mercado à vista objeto de colateralização pelo participante de negociação pleno ou participante de liquidação"
>
> [Manual, seção 1.2.1.1 (a), p. 13](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=13)

## Margem teórica bruta de uma lista de posições

Código: [`theoretical_margin.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/theoretical_margin.py).
Nada daqui foi comparado com o simulador da B3 ainda ([#23](https://github.com/guilhermegor/purecore-b3/issues/23)).

### T.1 A margem de uma unidade é a de uma carteira com uma unidade

Por isso o total, quantidade vezes margem por unidade somada posição a posição, não compensa posições e
não vê o tamanho delas.

> "portfólio hipotético que contém apenas uma quantidade"
>
> [Manual, seção 5.3, p. 151](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=151)

### T.2 O que a margem da carteira tem a mais

A margem da B3 para a carteira (`core0`) compensa posições e usa o recurso de liquidez
([Manual, seção 7.6, p. 337](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=337)). Posições acima dos limites de concentração pagam
margem adicional ([Manual, seção 5.3, p. 147](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=147)). Nenhuma das três coisas entra no total.

A ação tomada em empréstimo entra com o principal, como em [M.2](#m2-acao-tomada-em-emprestimo).

### T.3 Várias compras não liquidadas do mesmo ativo

O preço médio é um por data de liquidação:

> "A atribuição de um preço médio para a soma das posições compradas e de um preço médio para a soma das
> posições vendidas, em cada data de liquidação"
>
> [Manual, seção 7.4.2.6, p. 306](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=306)

A página não prevê um preço médio que junte compras de datas de liquidação diferentes.
