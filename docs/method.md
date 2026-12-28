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

A estratégia é de um conjunto de instrumentos com o mesmo principal fator de risco:

> "A estratégia é definida para um determinado fator de risco"
>
> [Manual, seção 7.4.2.7, item ii, p. 317](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=317)

`closeout_group` diz qual é esse conjunto, e a condição de um não depende do outro.

Por isso um contrato com `optimized_closeout=True` é calculado quando sai no primeiro dia possível, e
levanta `UncoveredPositionError` quando não sai. Falta implementar a estratégia: [#5](https://github.com/guilhermegor/purecore-b3/issues/5).

### 1.5 A transição de liquidez muda o limite perto do vencimento

> "a transição de liquidez indica, para um dado contrato, quantos dias antes da data do seu primeiro
> vencimento se inicia a transferência do limite de liquidez diária para o instrumento de vencimento
> subsequente; o instrumento cuja liquidez tenha sido transferida também pode ter seu limite liquidez
> diária atualizado na mesma data"
>
> [Manual, seção 7.4.1, p. 253](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=253)

No exemplo, o primeiro vencimento do DOL vence em 5 dias e a transição é de 1:

> "em D+4, o instrumento DOL 2º vencimento tem seu LLD alterado de 5.000 para 50.000 (LLD do instrumento
> DOL 1º vencimento) e, neste exemplo, imediatamente após essa alteração, o instrumento DOL 1º vencimento
> tem seu limite de liquidez diária alterado para zero."
>
> [Manual, seção 7.4.2.7, p. 320](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=320)

O DDI, de prazo 2, muda a ponta curta da operação estruturada FRC, o DDI 1º vencimento de 5 dias, em D+3, que é 5 menos 2:

> "a ponta curta das operações estruturadas FRC é alterada dois dias antes de seu vencimento (D+3) devido
> às características do contrato."
>
> [Manual, seção 7.4.2.7, p. 321](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=321), tabela 7.4

A tabela mostra a troca do instrumento da ponta curta em D+3, e não imprime o limite depois dela.

A partir de `liquidity_transition_day` vale `daily_liquidity_limit_after_transition`. Os prazos de cada
contrato estão nos itens 18 e 19 da [tabela de parâmetros](https://www.b3.com.br/data/files/D8/42/26/36/88C76910B57CA369AC094EA8/Parametros_PT.pdf).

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

## 5. Fator e preço no prazo do contrato

Código: [`curves.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/curves.py).

Esta seção cita a versão 1.22, de dezembro de 2026, do documento de fórmulas. As outras seções ainda citam a
1.19 ([#27](https://github.com/guilhermegor/purecore-b3/issues/27)).

A B3 publica os cenários de taxa e de preço por vértice de curva. A fórmula de risco pede o valor no prazo
do contrato:

> "ao período e em fator, para o prazo do contrato"
>
> [Fórmulas 1.22, seção 2.2 c, p. 4](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=4)

### 5.1 Taxa ao ano vira fator ao período

Capitalização simples, `i × t / T + 1`, ou composta, `(1 + i)^(t / T)`. `T` é 252, com `t` em dias de saque,
ou 360, com `t` em dias corridos. Abaixo do limite de cada fórmula (`i ≤ −T / t` na simples, `i ≤ −1` na
composta) o fator é o valor mínimo.

> "valor_mínimo = (10)−7"
>
> [Fórmulas 1.22, seção 6.3 b e c, p. 96](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=96)

### 5.2 Interpolação forward entre dois vértices

`V = Vj × (Vj+1 / Vj)^((t − tj) / (tj+1 − tj))`, sobre o preço ou o fator, com os dias na base de
interpolação da curva.

> "Valor do Vértice no prazo j (preço ou fator ao período de acordo com a base da curva), imediatamente
> anterior ao prazo-alvo"
>
> [Fórmulas 1.22, seção 6.4 a, p. 97](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=97)

Teste: `test_interpolation_grows_at_a_constant_rate_between_vertices`, em
[`test_curves.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_curves.py).

## 6. Fatores de risco independentes

Código: [`independent.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/independent.py).
Ligado ao cálculo em [`risk.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/core0/risk.py).

Um fator independente tem o mesmo nível em todos os cenários. Os outros fatores do contrato seguem cada
cenário, então o fluxo de um contrato de fórmula 1 ou 8 com um só termo independente ainda varia. Os
fluxos se somam aos outros dentro de cada cenário e dia (seção 2.1).

> "Um FPR é definido como independente dos demais FPRs quando sua realização é invariante ao estado da
> natureza"
>
> [Manual, seção 7.10.2.1, p. 362](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=362)

O nível de cada dia é uma das pontas do envelope daquele dia, pelo sinal da exposição líquida da
carteira naquele dia (equação 7.45): exposição positiva leva a ponta inferior, e zero ou negativa, a
superior.

> "é definido, para cada portfólio, com base na exposição comprada ou vendida de todos os instrumentos
> mapeados no f-ésimo FPR independente"
>
> [Manual, seção 7.10.2.1, p. 363](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=363)

A exposição soma os instrumentos do fator: nos futuros, a quantidade em aberto, e nos demais
instrumentos e nas garantias, a quantidade a vender (positiva) ou a comprar (negativa).

> "quantidade remanescente dos instrumentos (valor positivo de exposição para posição comprada e valor
> negativo para posição vendida) em cada data"
>
> [Manual, seção 7.10.2.1, p. 363](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=363)

Um **conjunto** de fatores independente é outra regra: os instrumentos dele têm cenários normais, mas o
pior cenário é escolhido só para eles, separado do resto da carteira.

> "As medidas de risco do subconjunto de posições J são calculadas conforme descrito na seção 7.6, implicado em
> medidas independentes daquelas calculadas para outros FPRs do portfólio."
>
> [Manual, seção 7.10.2.2, p. 364](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=364)
