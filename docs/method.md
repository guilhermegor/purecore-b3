# **Método**

As regras do cálculo de `core0` para futuros. Cada uma traz o que o pacote faz, o trecho da B3 em que
se apoia, o link que abre o PDF na página citada e o código que a aplica.

> **Veja também:** [Decisões](decisions.md) · [Validação](validation.md) · [`core0`](api/core0.md)

---

## Documentos

| Nome curto | Documento | Versão |
|------------|-----------|--------|
| Manual | B3, [Manual de Administração de Risco da Câmara B3](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf), capítulo 7, "Cálculo de risco" | 06/07/2026 |
| Manual 30/11/2026 | B3, [Manual de Administração de Risco da Câmara B3](https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf), usado no empréstimo e nas compromissadas de renda fixa pública (seções 8.11 e 8.12) | 30/11/2026, a versão em vigor |
| MPO | B3, [Manual de Procedimentos Operacionais da Câmara B3](https://www.b3.com.br/data/files/23/04/ED/06/335C1A108E6A2C1AAC094EA8/MPO%20da%20Camara%20B3.pdf), usado na taxa de empréstimo, no cupom e no valor da compromissada | 10/11/2026 |
| Fórmulas (ou Fórmulas 1.22) | B3, [CORE – Fórmulas e Mapeamentos](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf), capítulos 2, 3, 4, 5 e 6 | 1.22, dezembro de 2026 |
| Nota técnica | B3, [Nova métrica de margem potencial considerando-se risco de mercado de fundos de investimento](https://www.b3.com.br/data/files/8B/77/54/7D/60A4C810DC9DE3C8AC094EA8/NotaTecnica_AlavancagemFI.pdf) | abril de 2024 |

**Como conferir:** a página citada é a impressa no rodapé, que em todos os arquivos é também a página do
PDF. Os links abrem nela. Os textos entre aspas são literais. A B3 troca os arquivos quando revisa o
documento, então compare a data ou a versão com a da tabela.

As outras seções ainda citam o Manual de 06/07/2026.

**Versão das Fórmulas:** o pacote segue a 1.22. A exceção são as variáveis das opções com barreira, que seguem
a 1.19: veja [Decisões](decisions.md#barreiras-o-custo-de-carregamento-das-formulas-35-c).
A fórmula 4 (ouro) só existe na 1.19 e não é coberta.

**Como notar uma versão nova:** a B3 publica o documento na página
[Parâmetros de risco](https://www.b3.com.br/pt_br/produtos-e-servicos/compensacao-e-liquidacao/clearing/administracao-de-riscos/modelo-de-risco/parametros-de-risco/), no link "CORE: fórmulas e mapeamentos".
Cada versão tem um endereço próprio, e o link antigo continua abrindo a anterior, então um link que funciona não
quer dizer que está em dia. Compare a versão no cabeçalho do PDF publicado na página com a da tabela.

## Módulos

O Manual define exatamente três, em [Manual, seção 7.2, p. 250](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=250).

| Módulo | O que calcula | Regra própria | Fonte | Estado |
|--------|---------------|---------------|-------|--------|
| `core0` | posições alocadas, com garantia depositada pelo comitente (um fundo é um) | as posições se compensam dentro da carteira | [Manual, seção 7.7, p. 344](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=344) | futuros listados |
| `core1` | operações ainda não alocadas, sob o participante | ganho não compensa perda | [Manual, seção 7.8, p. 352](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=352) | futuros listados |
| `core2` | posições à vista alocadas, com garantia depositada pelo participante | em cada cenário, soma os N comitentes que juntos perdem mais; vale o pior cenário | [Manual, seção 7.9, p. 355](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=355) | posições à vista |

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

O ajuste de cada dia é pago no dia seguinte (`settle_next_day`):

> "é liquidado em D+2"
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
levanta `UncoveredPositionError` quando não sai. A estratégia existe só como estimativa (seção 1.6) e o cálculo não a usa: [#5](https://github.com/guilhermegor/purecore-b3/issues/5).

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

### 1.6 A estratégia otimizada, como estimativa

Código: [`optimised.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/optimised.py). **Só
[`estimate_risk`](api/core0.md) usa este módulo**: no `calculate_risk`, a posição da seção 1.4 continua
levantando erro. As regras que o
Manual deixa em aberto estão em [Decisões](decisions.md#a-estimativa-do-encerramento-otimizado).

Em cada dia, nesta ordem: encerrar o que reduz a exposição direcional ao PFR, imunizar o resto, encerrar
em conjunto o que se compensa, fazer as operações estruturadas e a rolagem.

> "Reduz-se o máximo possível de exposição direcional ao PFR, através da realização
> de operações de encerramento, respeitando-se o limite de liquidez diária de cada
> instrumento e ativo definido em (A)"
>
> [Manual, seção 7.4.2.7, item B.vi, p. 319](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=319)

> "Imuniza-se, através de operação de imunização, a maior exposição direcional
> residual possível, respeitando-se o limite de liquidez diária do instrumento de
> imunização"
>
> [Manual, seção 7.4.2.7, item B.vii, p. 319](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=319)

> "Encerram-se conjuntamente posições com exposições compradas e vendidas ao
> PFR, respeitando-se o limite de liquidez diária dos instrumentos e ativos"
>
> [Manual, seção 7.4.2.7, item B.viii, p. 319](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=319)

Enquanto a ponta curta da operação estruturada vence com as posições, ela só reduz o descasamento que
sobra depois do vencimento:

> "podem ser introduzidas no portfólio operações estruturadas para reduzir este descasamento."
>
> [Manual, seção 7.4.2.7, p. 325](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=325)

Depois que a ponta curta muda, faz-se o máximo:

> "realiza-se a
> máxima quantidade de operações estruturadas, limitadas conforme seus limites de
> liquidez diária e as quantidades das posições do portfólio."
>
> [Manual, seção 7.4.2.7, p. 330](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=330)

A rolagem leva a exposição das posições que vão vencer:

> "A quantidade necessária da operação estruturada de rolagem é obtida dividindo-se a
> exposição decorrente das posições a vencer pela exposição unitária da ponta curta da
> operação de rolagem"
>
> [Manual, seção 7.4.2.7, p. 331](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=331)

> "Na data máxima do prazo de encerramento, são encerradas as posições remanescentes do
> portfólio."
>
> [Manual, seção 7.4.2.7, item C, p. 319](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=319)

A exposição unitária, o limite diário de cada dia (já com a transição de liquidez), o instrumento de
imunização de cada dia e as operações são informados por quem chama.

Teste: [`test_optimised.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_optimised.py), com a tabela 7.22.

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

`S` é o preço à vista, `i` o fator de juro, `c` o fator de custo de carregamento ou de cupom, `s` o
spread, `v` o valor da curva forward, `H` a taxa de câmbio auxiliar, `I` um índice, `M` o
multiplicador e `N` a unidade de apregoação ou o valor nocional.

O ajuste do dia `t` é a variação do **preço** do dia `t−1` para o dia `t`, vezes a coluna "Vezes".
Quando a fórmula tem um índice, o preço de `t−1` é antes corrigido por `índice[t] / índice[t−1]`, e a
taxa `H` que está dentro do preço é a de cada dia.

| Fórmula da B3 | Preço | Vezes | Risco | Apreçamento |
|---------------|-------|-------|-------|-------------|
| "Risco de contratos futuros de taxa de câmbio (1)" | `S × i / c` | `M × N` | [Fórmulas, seção 2.2 c, p. 4](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=4) | [Fórmulas, seção 3.1 a e b, p. 33](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=33) |
| "Risco de contratos futuros de taxa de câmbio composta (relação direta) (2)" | `H × S × i / c / s` | `M × N` | [Fórmulas, seção 2.2 d, p. 5](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=5) | [Fórmulas, seção 3.1 c, p. 33](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=33) |
| "Risco de contratos futuros de taxa de câmbio composta (relação inversa) (3)" | `H × (1 / S) × i / c / s` | `M × N` | [Fórmulas, seção 2.2 e, p. 5](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=5) | [Fórmulas, seção 3.1 d, p. 34](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=34) |
| "Risco de contratos futuros de dívida externa (5)" | `S × c`; a variação é vezes `H[t]` | `M × N` | [Fórmulas, seção 2.2 f, p. 5](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=5) | [Fórmulas, seção 3.1 e, p. 34](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=34) |
| "Risco de contratos futuros de taxa de juros – DI1 (6)" | `1 / i`, com o índice `S` | `M × N` | [Fórmulas, seção 2.2 g, p. 6](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=6) | [Fórmulas, seção 3.1 f e g, p. 34-35](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=34) |
| "Risco de contratos futuros de cupom cambial – DDI (7)" | `H / c`, com o índice `S` | `M × N` | [Fórmulas, seção 2.2 k, p. 8](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=8) | [Fórmulas, seção 3.1 j, p. 35](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=35) |
| "Risco de contratos futuros de índice (8)" | `S × i / c` | `M × N` | [Fórmulas, seção 2.2 o, p. 11](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=11) | [Fórmulas, seção 3.1 n, p. 36](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=36) |
| "Risco de contratos futuros de cupom de inflação (9)" | `I / c`, com o índice `S` | `M × N` | [Fórmulas, seção 2.2 p, p. 11](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=11) | [Fórmulas, seção 3.1 o, p. 37](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=37) |
| "Risco de contratos futuros com base em curvas Forward (10)" | `v` | `M` | [Fórmulas, seção 2.2 q, p. 12](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=12) | [Fórmulas, seção 3.1 p, p. 37](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=37) |
| "Risco de contratos futuros com base em curvas Forward em moeda estrangeira (11)" | `v`; a variação é vezes `H[t]` | `M × N` | [Fórmulas, seção 2.2 s, p. 13](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=13) | [Fórmulas, seção 3.1 p, p. 37](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=37) |
| "Risco de contratos futuros com base em curvas Forward com spread (12)" | `v × s` | `M` | [Fórmulas, seção 2.2 r, p. 12](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=12) | [Fórmulas, seção 3.1 s, p. 38](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=38) |
| "Risco de contratos futuros com base em curvas Forward com spread em moeda estrangeira (15)" | `v × s`; a variação é vezes `H[t]` | `M` | [Fórmulas, seção 2.2 u, p. 14](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=14) | [Fórmulas, seção 3.1 s, p. 38](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=38) |
| "Risco de contratos futuros de taxa de juros – OC1 (16)" | `1 / (i × s)`, com os índices `I` e `S` | `M × N` | [Fórmulas, seção 2.2 h, p. 6](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=6) | [Fórmulas, seção 3.1 h, p. 35](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=35) |
| "Risco de contratos futuros de cupom cambial – DCO (17)" | `H / (c × s)`, com os índices `I` e `S` | `M × N` | [Fórmulas, seção 2.2 m, p. 9](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=9) | [Fórmulas, seção 3.1 l, p. 36](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=36) |
| "Risco de contratos futuros com base em curvas Forward em moeda estrangeira (20)" | `v`; a variação é vezes `H_BRL[t] / H_M1[t]` | `M × N` | [Fórmulas, seção 2.2 t, p. 13](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=13) | [Fórmulas, seção 3.1 p, p. 37](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=37) |
| "Risco de contratos futuros de taxa de câmbio composta com base em curvas Forward (relação direta) (21)" | `v × S × i / c` | `M × N` | [Fórmulas, seção 2.2 w, p. 14](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=14) | [Fórmulas, seção 3.1 q, p. 37](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=37) |
| "Risco de contratos futuros de taxa de câmbio composta com base em curvas Forward (relação inversa) (22)" | `S × i / c / v` | `M × N` | [Fórmulas, seção 2.2 x, p. 15](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=15) | [Fórmulas, seção 3.1 r, p. 37-38](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=37) |
| "Risco de contratos futuros de taxa de juros internacionais (relação direta) (23)" | `1 / i`, com o fator de um dia | `M × N`, e `H1 × H2` | [Fórmulas 1.22, seção 2.2 i, p. 7](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=7) | [Fórmulas 1.22, seção 3.1 i, p. 35](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=35) |
| "Risco de contratos futuros de taxa de juros internacionais (relação inversa) (24)" | `1 / i`, com o fator de um dia | `M × N`, e `H1 / H3` | [Fórmulas 1.22, seção 2.2 j, p. 7-8](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=7) | [Fórmulas 1.22, seção 3.1 i, p. 35](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=35) |
| "Risco de contratos futuros de swap de cupom cambial – SCC (13)", `T0 < 0` | `−H / c`, com o índice `S`, e a variação vezes `S[t] / S[t−1]` | `M × N` | [Fórmulas 1.22, seção 2.2 l, p. 8-9](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=8) | [Fórmulas 1.22, seção 3.1 k, p. 35-36](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=35) |
| "Risco de contratos futuros de swap de cupom cambial – SCS (18)", `T0 < 0` | `−H / (c × s)`, com os índices `I` e `S` | `M × N` | [Fórmulas 1.22, seção 2.2 n, p. 10](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=10) | [Fórmulas 1.22, seção 3.1 m, p. 36](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=36) |
| "Risco de contratos futuros de swap de cupom cambial – SCS (18)", `T0 >= 0` | valor `(1 / c_start − (c_t0 × s_t0) / (c × s)) × H / (c_t0 × s_t0)`: o valor em D+1, a variação depois | `M × N` | [Fórmulas 1.22, seção 2.2 n, p. 10-11](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=10) | [Fórmulas 1.22, seção 3.1 k e m, p. 35-36](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=35) |

Um índice de hoje (D+0) igual a zero, e na fórmula 22 um valor forward `v` igual a zero, são trocados
por `0,0000001`, o valor mínimo da B3. Um índice zero de D+1 em diante, ou negativo em qualquer dia,
levanta `ValueError`: veja [Decisões](decisions.md#zero-e-sinal-trocado-sao-recusados).

> "valor_mínimo = (10)−7"
>
> [Fórmulas, seção 2.2 g, p. 6](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=6) e [Fórmulas, seção 3.1 r, p. 38](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=38)

Nas fórmulas 10, 12 e 15 o documento não tem `N`: um `trading_unit` diferente de `1` levanta
`ValueError` nessas três.

Nas fórmulas 23 e 24 o preço de `t−1` é antes multiplicado pelo fator de um dia de `t`, `1 + i_ov`, e as
taxas de câmbio são as de `t`.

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

Um ativo (`Asset`) declara a mesma marca que um contrato, em `independent` e `independent_set`. A
exposição dele é o que o encerramento negocia em cada dia, e não o que falta negociar:

> "cujo valor é dado pela quantidade a ser liquidamente comprada (valor negativo de exposição) ou
> vendida (valor positivo de exposição) dos instrumentos, em cada data D+t, de acordo com a estratégia
> de encerramento do portfólio"
>
> [Manual, seção 7.10.2.1, p. 363](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=363)

Um dia sem negócio tem exposição zero, e leva a ponta superior. **Leitura nossa:** o principal de um
ativo tomado emprestado e entregue com atraso é avaliado por essa mesma regra; nenhum exemplo do
Manual o mostra.

Um **conjunto** de fatores independente é outra regra: os instrumentos dele têm cenários normais, mas o
pior cenário é escolhido só para eles, separado do resto da carteira.

> "As medidas de risco do subconjunto de posições J são calculadas conforme descrito na seção 7.6, implicado em
> medidas independentes daquelas calculadas para outros FPRs do portfólio."
>
> [Manual, seção 7.10.2.2, p. 364](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=364)

## 7. Garantias, recurso de liquidez e saldo

Código: [`losses.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/losses.py), [`risk.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/core0/risk.py) e [`portfolio.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/portfolio.py).

### 7.1 Garantia em dinheiro entra no primeiro dia

`calculate_balance` recebe em `collateral` o dinheiro em reais depositado, ou um `Collateral` com o dinheiro
e os ativos. O dinheiro é um fluxo positivo no primeiro dia do encerramento. Ações e cotas de ETF de renda
fixa são vendidas ao longo dele ([seção 11](#11-garantias-em-ativos)); os demais ativos em garantia não são
cobertos.

> "seus fluxos de caixa positivos são lançados no primeiro dia do período de encerramento"
>
> [Manual, seção 7.4.2.5, p. 299](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=299)

### 7.2 O recurso de liquidez reduz só a perda transitória

Equação 7.10: `PT* = min(PT + RL, 0)`.

> "A utilização do recurso de liquidez não altera a perda permanente resultante do processo"
>
> [Manual, seção 7.6.5.1, p. 339](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=339)

### 7.3 Quanto do recurso é usado

Equação 7.14: o menor entre a perda transitória das posições elegíveis, a perda transitória de todas as
posições sem as garantias, e o que resta do `VRL` do comitente (`LiquidityResource.limit`) depois que a
garantia ilíquida o usou, `VRL − RLGarIliq`. Só se antecipa o que o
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

### 7.4 Saldo de garantias e chamada de margem

Equação 7.15. Com garantia só em dinheiro, ela se reduz a
`S = garantia + min(0, pior fluxo acumulado das posições) + RL`, no pior cenário. A chamada de margem é o
déficit, equação 1.5.

> "corresponde ao valor de chamada de margem do comitente, quando negativo"
>
> [Manual, seção 7.7.2, p. 347](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=347)

### 7.5 A subcarteira usa as mesmas regras

As duas carteiras da seção 4 levam a mesma garantia e o mesmo recurso, e o saldo é o da pior delas,
equações 7.18 a 7.20.

> "o cálculo de risco também deve ser processado para outros dois conjuntos de garantias e posições"
>
> [Manual, seção 7.7.3, p. 348](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=348)

### 7.6 Fatores e conjuntos independentes

O dinheiro não tem fator de risco, então a garantia não muda com eles e paga a perda de um conjunto como
qualquer outra.

Com **fator** independente, o nível de cada dia é fixado pela exposição da carteira antes de haver fluxo, e o
recurso de liquidez é aplicado depois, sobre os fluxos já fixados (seção 6, com a citação da p. 363).

Com **conjunto** independente, as medidas do conjunto são calculadas à parte, como descreve a seção 7.6 do
Manual (seção 6, com a citação da p. 364).

A seção 7.6 do Manual inclui o recurso de liquidez, e nenhuma página diz como repartir o `VRL` entre o conjunto e o
resto. Por isso `liquidity` com um contrato em conjunto levanta `UncoveredPositionError`. **Leitura nossa:** o
grupo elegível é medido nos fluxos com o nível que a carteira inteira fixou.

## 8. Posições que entregam um ativo

Código: [`assets.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/assets.py). Os tipos públicos estão em
[`core0/assets.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/core0/assets.py).
Só posições à vista em ETFs foram comparadas com o simulador da B3, em sete carteiras
([Validação](validation.md#etfs-com-fator-independente)). Termo, empréstimo, dois ativos no mesmo fator e
conjuntos não foram ([#4](https://github.com/guilhermegor/purecore-b3/issues/4)).

### 8.1 A projeção do que cada posição entrega e recebe

| Posição | Dia projetado | Fonte |
|---------|---------------|-------|
| à vista e posição de falha | a data de liquidação | [Manual, seção 7.4.2.6, p. 306](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=306) |
| termo comprado | o vencimento, ou D+4 se vence depois | [Manual, seção 7.4.2.6, p. 307](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=307) |
| ativo tomado, recuperável pelo doador | o maior entre D+1 e o dia seguinte à carência, mais a liquidação, limitado ao vencimento e a D+T | [Manual, seção 7.4.2.6, p. 308](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=308) |
| ativo tomado, não recuperável | o vencimento ou D+T, o menor | [Manual, seção 7.4.2.6, p. 309](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=309) |
| ativo doado, recuperável | o maior entre D+2 e o dia seguinte à carência, mais a liquidação e um dia, limitado ao vencimento | [Manual, seção 7.4.2.4, p. 291](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=291) |
| ativo doado, não recuperável, que vence depois de D+T | ignorado | [Manual, seção 7.4.2.6, p. 302](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=302) |

O ativo doado com antecipação segue a p. 291, e não o texto da p. 307 (veja
[Decisões](decisions.md#problemas-encontrados-nos-documentos)):

> "Supõe-se o registro do pedido de antecipação na tarde de D+2, portanto, a liquidar em D+N+3 (N+1 dias após o
> pedido)."
>
> [Manual, seção 7.4.2.4, p. 291](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=291)

Uma venda coberta entrega a própria cobertura no mesmo dia: não há operação, só o recebimento de `Q × P`
([Manual, seção 7.4.2.2, p. 271](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=271)).

### 8.2 As operações de encerramento, por ativo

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

### 8.3 A falha de entrega adia o dinheiro

> "A última etapa da metodologia identifica essas falhas, postergando as liquidações correspondentes."
>
> [Manual, seção 7.4.2.6, etapa 3, p. 312](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=312)

A entrega acontece assim que o ativo chega, em partes se for preciso, e cada parte leva o seu dinheiro.

### 8.4 Quem tomou emprestado paga o principal enquanto falha

> "a débito do tomador e a crédito do doador, correspondente ao valor principal dos ativos (avaliado ao preço
> de fechamento do dia anterior à falha)"
>
> [Manual, seção 7.4.2.4, p. 287](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=287)

O valor volta no dia da entrega, pelo mesmo preço, como nas figuras 7.50a e 7.50b
([Manual, seção 7.4.2.4, p. 289](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=289)).

**Proventos em dinheiro** do ativo tomado (`Loan.payments`):

> "o correspondente fluxo financeiro será representado no processo de encerramento por um débito, na data mais
> próxima dentre a data de pagamento do evento corporativo pelo emissor e D+T"
>
> [Manual, seção 7.4.2.4, p. 294](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=294)

Cada `CorporatePayment` é um débito de `quantidade × amount` no dia `min(days_to_payment, T)`. Testes:
`test_payment_of_a_borrowed_asset_is_debited_on_its_day_or_on_the_last` e
`test_payments_of_one_loan_add_to_the_margin`. Nenhum número foi comparado com o simulador da B3.

### 8.5 Termo vendido sem cobertura que vence depois de D+T

> "A diferença entre os dois fluxos no vencimento, quando negativa, é provisionada e lançada em D+"
>
> [Manual, seção 7.4.2.4, p. 286](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=286)

A diferença é `Q × min(P − P2 × (1 + i), 0)`. Com vencimento até D+T, o termo é tratado como uma venda à
vista.

### 8.6 Compra à vista ainda não liquidada, e ação já liquidada

Os dois casos saem do mesmo encerramento, sem regra própria. Na compra não liquidada de uma ação que liquida em D+2, `Q × P` é pago em D+2
e a venda volta `Q × P2` em D+4. Com recurso de liquidez suficiente, sobra `Q × max(P − P2, 0)`:

> "o risco remanescente"
>
> [Manual, seção 7.4.2.2, p. 264](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=264)

A operação já liquidada (`settled=True`) não entra no encerramento: não traz ativo nem dinheiro, não cobre
outra entrega e não exige margem. Se o recurso de liquidez não cobre a venda inteira,
a margem é maior. Testes: `test_unsettled_purchase_requires_what_the_sale_does_not_recover` e
`test_settled_stock_requires_no_margin`. Conferido com o simulador da B3 em dois
ETFs: [Validação](validation.md#etfs-com-fator-independente).

### 8.7 A subcarteira sem o que liquida em D+1

> "No segundo cálculo, são desconsideradas as posições a liquidar em D+1"
>
> [Manual, seção 7.6.7, p. 341](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=341)

Saem as operações à vista, os termos e os empréstimos que liquidam em D+1, e o encerramento de cada ativo é
refeito com o que sobra. A regra vale para toda posição que liquida em D+1, inclusive a recompra, e a única
exceção é a do empréstimo doado que volta direto para a carteira de garantias:

> "são desconsideradas as posições a liquidar em D+1, exceto as posições de empréstimo doadoras a liquidar em D+1
> com a entrega do ativo diretamente na carteira de garantias B3"
>
> [Manual, seção 7.6.7, p. 341](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=341)

> "excluídas as posições a liquidar em D+1"
>
> [Manual, seção 7.7.3, p. 348](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=348)

Combinada com a seção 4, há até quatro cálculos, e vale o pior. `left_out` traz o símbolo de cada contrato ou ativo com algo fora da pior carteira.

### 8.8 Operações que o participante colateraliza ficam fora

As operações à vista cuja garantia é depositada pelo participante não entram na margem do comitente,
[Manual, seção 1.2.1, p. 13](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=13). Quem chama não as inclui em `asset_positions`.

### 8.9 Recompra registrada para quem falhou a entrega

> "a posição é considerada para fins de cálculo de risco, prevendo-se a ocorrência do fluxo financeiro devedor"
>
> [Manual, seção 7.4.2.2, p. 279](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=279)

Só a posição do devedor entra: a do credor é desconsiderada, na mesma página. No dia em que a reversão liquida,
o devedor paga (equação 3.4):

`Q × max(P − P_devedor, P_credor − P_devedor, 0)`

`P` é o preço de fechamento do cenário no dia anterior, como nas figuras 7.37a e 7.37b
([Manual, seção 7.4.2.2, p. 280](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=280)). Sobre o preço da reversão:

> "PFechamento : cotação de fechamento do ativo ao final de D_Última falha + 3"
>
> [Manual, seção 3.4, p. 82](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=82)

`P_devedor` e `P_credor` são os preços médios que constam na ordem de recompra:

> "preço médio do ativo, constante na ordem de recompra objeto da reversão"
>
> [Manual, seção 3.4, p. 82](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=82)

Nada é comprado nem vendido. Código: `measure_repurchases` e `core0.Repurchase`. Testes:
[`test_core0_repurchase.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0_repurchase.py).
Nenhum número foi comparado com o simulador da B3.

### 8.10 Renda fixa privada à vista

> "Suponha uma posição no mercado à vista de renda fixa privada a liquidar em D+1. O modelo de risco adota a hipótese de que esta operação é encerrada por meio da execução de outra operação no mercado à vista, de natureza contrária, ao preço do dia obtido no cenário de risco, e na mesma quantidade."
>
> [Manual, seção 7.4.2.3, p. 280](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=280)

A figura 7.38 mostra um único fluxo, em D+1
([Manual, seção 7.4.2.3, p. 281](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=281)):

`Q × (P1 − PN)`

`Q` é a quantidade, positiva na compra, `P1` o preço do cenário em D+1 e `PN` o preço negociado, os dois em reais
por unidade. Como a operação liquida em D+1, o segundo cálculo da seção 7.6.7 a deixa de fora (seção 8.7).

Exemplo: compra de 10 unidades a R$ 100,00, com preço de R$ 90,00 em D+1. O fluxo é `10 × (90 − 100) = −100`, e
a margem é R$ 100,00.

Código: `measure_bond_trades`, `core0.PrivateBond` e `core0.BondTrade`. Testes:
[`test_core0_bonds.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0_bonds.py).
Nenhum número foi comparado com o simulador da B3.

### 8.11 Empréstimo de renda fixa pública

> "O pior caso para as obrigações de entrega é, de forma geral, um pedido de antecipação da liquidação pelo doador em D+1, o que gera uma obrigação de entrega pelo tomador em D+5."
>
> [Manual 30/11/2026, seção 7.4.2.4, p. 322](https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=322)

> "envolve a hipótese de solicitação de antecipação da liquidação pelo doador em D+2 com recebimento do ativo em D+6."
>
> [Manual 30/11/2026, seção 7.4.2.4, p. 323](https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=323)

O recall leva 4 dias dos dois lados, e a operação à vista liquida em 1 dia. O encerramento é o das seções 8.1 a
8.4: a compra parte de D+2, respeita o limite diário e, quando não chega a tempo, há falha de entrega, como na
figura 7.59.

Exemplo: tomador de 40 títulos, limite de 10 por dia, preços de R$ 1.000, 1.010, 1.020 e 1.030 de D+2 a D+5.
Os fluxos são −10.000 em D+3, −10.100 em D+4, −20.400 em D+5 (a compra de D+4 e o débito da falha) e −100 em D+6
(a compra de D+5, menos a devolução do débito). A margem é R$ 40.600,00.

A taxa do empréstimo e o cupom entram em `Loan.payments`:

> "No dia da liquidação, por vencimento ou por liquidação antecipada, os ativos, a remuneração do contrato de empréstimo de ativos e os emolumentos são liquidados pelo saldo líquido multilateral."
>
> [MPO 10/11/2026, seção 7.6.4, p. 191](https://www.b3.com.br/data/files/23/04/ED/06/335C1A108E6A2C1AAC094EA8/MPO%20da%20Camara%20B3.pdf#page=191)

> "Na data de pagamento, o comitente tomador do empréstimo e o comitente comprador da operação compromissada são debitados e o comitente doador e o comitente vendedor de operação compromissada são creditados na janela de liquidação multilateral."
>
> [MPO 10/11/2026, seção 7.9.7, p. 271](https://www.b3.com.br/data/files/23/04/ED/06/335C1A108E6A2C1AAC094EA8/MPO%20da%20Camara%20B3.pdf#page=271)

Deixar qualquer um de fora dá uma margem que pode ficar menor que a da B3: veja
[Decisões](decisions.md#emprestimo-taxa-e-cupom-entram-por-quem-chama).

Código: `core0.PublicBond`, aceito por `core0.Loan`. Testes:
[`test_core0_public_bonds.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0_public_bonds.py).
Nenhum número foi comparado com o simulador da B3.

### 8.12 Compromissadas pré-fixadas de título público

> "O encerramento de posição em operação compromissada de renda fixa pública implica na liquidação antecipada do contrato referente a operação compromissada a ser encerrada, independentemente dos parâmetros definidos na contratação da operação."
>
> [Manual 30/11/2026, seção 7.4.2.4, p. 324](https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=324)

> "Pressupõe-se liquidação antecipada em 4 dias do pedido de antecipação e que os pedidos de antecipação ocorrem em D+2, de modo que a liquidação ocorre em D+6."
>
> [Manual 30/11/2026, seção 7.4.2.6, p. 337](https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=337)

Quem vendeu o título (recompra) o recebe e paga `Q × P` em D+6, ou no vencimento se ele vier antes, e o vende a
partir daí. Quem comprou (revenda) o entrega e recebe `Q × P`, e o compra a partir de D+2.

> "As posições de revenda com cobertura são desconsideradas na metodologia CORE."
>
> [Manual 30/11/2026, seção 7.4.2.4, p. 325](https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=325)

O `P` das figuras 7.61 e 7.62 é o valor da operação corrigido até o dia da liquidação, uma
[leitura do pacote](decisions.md#compromissadas-o-que-o-pacote-le-e-o-que-recusa):

> "Na data da liquidação, por vencimento ou por liquidação antecipada, os ativos, o valor corrigido da operação e os emolumentos são liquidados pelo saldo líquido multilateral."
>
> [MPO 10/11/2026, seção 7.7.4, p. 206](https://www.b3.com.br/data/files/23/04/ED/06/335C1A108E6A2C1AAC094EA8/MPO%20da%20Camara%20B3.pdf#page=206)

Exemplo: revenda de 10 títulos, P = R$ 1.000, preço de R$ 1.010 em D+2. Os fluxos são −10.100 em D+3 e +10.000 em
D+6, e a margem é R$ 10.100,00.

Código: `core0.Repo`. Testes: [`test_core0_repos.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0_repos.py). Nenhum número foi comparado com o simulador da B3.

## 9. Posições colateralizadas pelo participante (`core2`)

Código: [`core2/risk.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/core2/risk.py).
O Manual não traz exemplo numérico desta seção, e nenhum número foi comparado com o simulador da B3.

### 9.1 O que entra

Só o mercado à vista pode ser colateralizado pelo participante.

> "As operações de empréstimo, as operações realizadas no mercado de derivativos e as operações realizadas no
> mercado à vista decorrentes do exercício de opção devem ser colateralizadas pelo comitente."
>
> [Manual, seção 1.2.1, p. 12](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=12)

> "exceto aquelas decorrentes de exercício de opção, as posições de falha e as posições de recompra
> registradas, como parte do processo de tratamento de falha de entrega, para o comitente devedor de ativo"
>
> [Manual, seção 1.2.1, p. 14-15](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=14)

`Forward`, `Loan` e `Position` levantam `UncoveredPositionError`. A `SpotTrade` não diz se vem de exercício, de
falha ou de recompra: quem chama as deixa fora.

### 9.2 A soma dos N comitentes que mais perdem

> "sendo consideradas, para cada comitente, apenas as posições sob a modalidade de colateralização pelo
> participante P"
>
> [Manual, seção 7.9.1, p. 356](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=356)

> "sendo N parâmetro estabelecido pela B3 em valor igual ou superior a 2"
>
> [Manual, seção 7.9.1, p. 355-356](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=355)

Cada comitente tem o seu encerramento e, em cada cenário, a sua perda permanente e a sua perda transitória,
sem recurso de liquidez. O ganho de um comitente não compensa a perda de outro. `defaulting_customers` é o
`N`, obrigatório.

### 9.3 Um recurso de liquidez para os N juntos

Equação 7.36: `PA = min(soma das PT + VRL, 0) + soma das PP`.

> "como um único valor que mitiga simultaneamente as perdas transitórias das N carteiras de forma conjunta"
>
> [Manual, seção 7.9.1, p. 357](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=357)

### 9.4 A regra prática

Em cada cenário só dois grupos são somados, e vale o pior (equações 7.36.A, 7.36.B e 7.39). O pior cenário é o
risco (equação 7.38).

> "será sempre aquele composto (i) pelas N carteiras de piores perdas permanentes ou (ii) pelas N carteiras de
> piores perdas agregadas sem considerar o recurso de liquidez"
>
> [Manual, seção 7.9.1, p. 357](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=357)

Teste: `test_practical_rule_gives_the_worst_subset` compara com todos os subconjuntos (equação 7.37).

### 9.5 A subcarteira sem o que liquida em D+1

> "excluídas as posições a liquidar em D+1"
>
> [Manual, seção 7.9.4, p. 360](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=360)

O risco do participante é calculado com todas as posições e sem as de D+1, e vale o maior (equação 7.43).
`left_out` traz os símbolos que saíram.

### 9.6 Saldo de garantias

`saldo = garantia − risco` (equação 7.42).

> "com insuficiência de garantias dada por valores negativos"
>
> [Manual, seção 7.9.3, p. 359](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=359)

O pacote não tem função para o saldo: com dinheiro em reais, é essa subtração. Outros ativos em garantia
exigem o valor de crédito mínimo, que não é calculado.

## 10. CORE1: operações não alocadas

Código: [`core1`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/core1/risk.py).
O Manual não traz exemplo numérico desta seção, e nenhum número foi comparado com o simulador da B3.
Só futuros e opções listadas são cobertos: uma posição em ativo ou de balcão levanta
`UncoveredPositionError`. A opção é encerrada como no CORE0, sozinha. A margem mínima das lançadas não se
aplica:

> "Este processo é válido para o CORE 0 e CORE M."
>
> [Fórmulas 1.22, seção 6.1, p. 85](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=85)

### 10.1 Ganho não compensa perda

> "O algoritmo de mensuração do risco das operações não alocadas baseia-se na hipótese de não compensação entre
> posições ganhadoras e perdedoras, uma vez que não se pode afirmar a priori se serão alocadas para um
> mesmo comitente ou para comitentes distintos."
>
> [Manual, seção 7.8, p. 352](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=352), continua na p. 353

### 10.2 Cada posição é encerrada sozinha

> "No módulo CORE1, cada posição decorrente de uma operação não alocada, à exceção das posições
> elegíveis ao recurso de liquidez e das posições oriundas de operações estruturadas, tem sua estratégia de
> encerramento avaliada individualmente."
>
> [Manual, seção 7.8, p. 353](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=353)

> "Para cada instrumento j , uma posição comprada de tamanho Qj Compras , com Qj Compras ≥ 0 dada pela
> soma das quantidades do instrumento nas operações de compra não alocadas e não pertencentes
> ao subconjunto B"
>
> [Manual, seção 7.8, p. 353](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=353), e o mesmo para as vendas

As posições são, para cada instrumento, uma comprada com a soma das compras e uma vendida com a soma das
vendas. A perda de cada uma é o pior fluxo acumulado, nunca positivo, equações 7.28 e 7.29, e a do
conjunto é a soma das perdas no mesmo cenário, equação 7.34, [Manual, seção 7.8, p. 354](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=354).

Um futuro não está entre as posições elegíveis ao recurso de liquidez, que são compras à vista e a termo
de renda variável e posições doadoras de empréstimo, [Manual, seção 7.8, p. 353](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=353). Por isso `core1` não recebe
recurso.

### 10.3 Contas máster

> "O risco das posições não alocadas sob responsabilidade do participante de negociação pleno ou
> participante de liquidação P é dado pela maior soma, em valor absoluto, de (i) risco das operações não
> alocadas e não indicadas para conta máster elegível (ou seja, risco das operações pertencentes ao conjunto
> Anm ) e (ii) Ni maior(es) risco(s) de contas másteres elegíveis, sendo (i) e (ii) avaliados sob o mesmo
> cenário de risco"
>
> [Manual, seção 7.8, p. 355](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=355), equação 7.35

A soma está em [`unallocated.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/unallocated.py).

`Ni` "deve ser maior ou igual a 2", [Manual, seção 7.8, p. 352](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=352). O risco é calculado sem garantias.

## Margem por unidade e deságio

Código: [`unit_margin.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/unit_margin.py).
Foram comparadas com o simulador da B3 a margem da compra de ação, liquidada e não liquidada
([Validação](validation.md#compra-nao-liquidada)), e a das opções, comprada e vendida
([Validação](validation.md#opcao-comprada)), com os limites descritos lá. Futuros, ação emprestada, a perda no
pior cenário e o deságio ainda não ([#4](https://github.com/guilhermegor/purecore-b3/issues/4)).

### M.1 O que é a margem teórica máxima

O resultado do `core0` para uma carteira com uma unidade do instrumento. Os valores vêm do arquivo `MT`,
com os campos descritos no [layout do arquivo](https://www.b3.com.br/data/files/FD/11/45/61/A7155710DFA44257AC094EA8/MargemteoricaMaxima-Atualizado2.xlsx), aba `MARGEM TEÓRICA MÁXIMA`.

> "portfólio hipotético que contém apenas uma quantidade"
>
> [Manual, seção 5.4, p. 151](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=151); a mesma definição, que começa na [p. 147](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=147), com "apenas uma quantidade do instrumento i", em [Manual, seção 5.3, p. 148](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=148)

### M.2 Ação tomada em empréstimo

A margem requerida é o valor de liquidação inteiro no pior cenário, com o principal.

> "risco de mercado acrescido do principal, utilizando os preços estressados do pior cenário"
>
> [Nota técnica, seção 4.2, p. 16](https://www.b3.com.br/data/files/8B/77/54/7D/60A4C810DC9DE3C8AC094EA8/NotaTecnica_AlavancagemFI.pdf#page=16)

### M.3 Compra à vista ainda não liquidada

Com recurso de liquidez, `max(preço de compra − venda no pior cenário, 0)`; sem ele, o preço de compra.
O comprador ainda deve o preço, e a venda do encerramento recupera parte dele:

> "a ser coberto pela garantia requerida"
>
> [Manual, seção 7.4.2.2 (a), p. 264](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=264), onde o risco que sobra é `Q × (P − P2)`

**Sem recurso de liquidez, a B3 pede o preço inteiro pago.** Quem chama diz qual é o caso em
`sale_covered_by_liquidity`. No exemplo da B3:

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

### M.5 Perda no pior cenário e deságio

**Perda de uma ação**, por unidade: `max(referência − long_value, 0)` na comprada e
`max(short_value − referência, 0)` na tomada em empréstimo, com
`referência = preço de referência / PRIC_FCTR`, o preço de uma unidade. A base é a definição de risco de
mercado da Nota técnica:

> "A métrica RCF é calculada descontando-se o valor a mercado das posições do resultado do somatório de fluxo
> de caixa obtido a partir da aplicação da estratégia de encerramento da carteira no pior cenário de risco"
>
> [Nota técnica, seção 3.2, p. 9](https://www.b3.com.br/data/files/8B/77/54/7D/60A4C810DC9DE3C8AC094EA8/NotaTecnica_AlavancagemFI.pdf#page=9)

**Leitura do pacote:** o preço de referência do arquivo faz o papel do valor de mercado, `long_value` e
`short_value` o do pior cenário, e a conta é feita instrumento a instrumento, sem recurso de liquidez.

**Perda de uma opção vendida**, por unidade: `|short_value| − preço de referência / PRIC_FCTR`, em que o
preço de referência é o prêmio, o valor a mercado da definição acima. Com o prêmio igual ao custo de
recomprar, 0; com prêmio 0 ou acima desse custo, levanta `UncoveredPositionError`. A opção comprada também
levanta. A leitura e a evidência estão em
[Decisões](decisions.md#perda-de-opcao-vendida-o-custo-de-recomprar-menos-o-premio).

**Deságio:** `1 − valor mínimo / referência`, com a mesma referência de uma unidade. O arquivo traz os dois valores, no
[layout](https://www.b3.com.br/data/files/FD/11/45/61/A7155710DFA44257AC094EA8/MargemteoricaMaxima-Atualizado2.xlsx), campos `Preço de Referência` e `Valor Mínimo de Crédito de Margem (Colateral)`. A fórmula
é do pacote, e nenhum documento a imprime: veja [Decisões](decisions.md#desagio-1-valor-minimo-preco-de-referencia).

## Margem teórica bruta de uma lista de posições

Código: [`theoretical_margin.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/theoretical_margin.py).
O que foi comparado com o simulador da B3 está em [Validação](validation.md#margem-teorica-bruta).

### T.1 A margem de uma unidade é a de uma carteira com uma unidade

Por isso o total, quantidade vezes margem por unidade somada posição a posição, não compensa posições e
não vê o tamanho delas.

> "portfólio hipotético que contém apenas uma quantidade"
>
> [Manual, seção 5.3, p. 151](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=151)

### T.2 Em que a margem da carteira difere da soma

A margem da B3 para a carteira (`core0`) compensa posições e usa o recurso de liquidez
([Manual, seção 7.6, p. 337](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=337)): isso a deixa **abaixo** da soma. O limite de liquidez diária, que estica o encerramento, e o
adicional de concentração ([Manual, seção 5.3, p. 147](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=147)) a deixam **acima**. Por isso a soma não é teto nem piso.

A ação tomada em empréstimo entra com o principal, como em [M.2](#m2-acao-tomada-em-emprestimo).

### T.3 Várias compras não liquidadas do mesmo ativo

O preço médio é um por data de liquidação:

> "A atribuição de um preço médio para a soma das posições compradas e de um preço médio para a soma das
> posições vendidas, em cada data de liquidação"
>
> [Manual, seção 7.4.2.6, p. 306](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=306)

A página não prevê um preço médio que junte compras de datas de liquidação diferentes.

## Opções: apreçamento e margem mínima

Código: [`options.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/options.py).

`calculate_risk` e `calculate_balance` recebem as opções em `option_positions`, com as fórmulas `60`, `61`,
`62`, `63`, `64`, `65` e `69`. O prêmio vem desta seção, e o encerramento está em
[`option_flows.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/option_flows.py).
As demais fórmulas, e opções com fator ou conjunto independente, levantam `UncoveredPositionError`.

Na `63`, o PU de cada futuro é `N` dividido pelo fator de juro do seu prazo. A opção que vence antes do prazo
mínimo vale só o intrínseco, nunca negativo: na compra de taxa, o PU do exercício menos o do futuro, e na venda o
contrário. A comprada o recebe um dia depois
([Manual, seção 7.4.2.1 (b), p. 258](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=258), figura 7.8). No `core0`, a lançada levanta `UncoveredPositionError`: a margem
mínima compara o preço do ativo-objeto com os exercícios, e aqui o exercício é uma taxa.

Na `69`, o prêmio em moeda estrangeira é convertido pela taxa `H` do próprio dia, o qualificador `3`
([Fórmulas 1.22, seção 2.3 i, p. 19](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=19)). No `core0`, a lançada levanta
`UncoveredPositionError`: a margem mínima da seção 6.1 compara payoffs e prêmios e não diz a que taxa de câmbio.

### Encerramento de uma opção listada

Encerrar é uma operação só: vende-se a opção comprada e recompra-se a lançada.

> "supõe-se a execução de uma operação de encerramento a partir de seu prazo mínimo para execução"
>
> [Manual, seção 7.4.2.1 (b), p. 256](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=256)

O prêmio do dia da operação é o da avaliação completa nos cenários, e liquida no dia seguinte. Com o limite
diário menor que a posição, cada dia paga o prêmio dele ([Manual, seção 7.4.2.1 (b), p. 257](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=257)).

A opção que vence antes do primeiro dia em que pode ser negociada não é encerrada:

> "Para opção financeira listada com vencimento anterior ao prazo mínimo para execução das operações de
> encerramento, seu fluxo de caixa é considerado no cálculo de risco na data de liquidação esperada e
> corresponde ao valor intrínseco da opção na data de vencimento, estimado conforme cenários de risco."
>
> [Manual, seção 7.4.2.1 (b), p. 258](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=258)

O pacote lê a data de liquidação esperada como o dia seguinte ao vencimento. O `rate_business_days` do dia do
vencimento tem de ser zero.

Nas fórmulas `62`, `63`, `65` e `69`, que são sobre futuro, o campo `underlying_traded_spot` não precisa ser
informado: o pacote o toma como `False` e recusa `True`.

Nas opções sobre ações, units e cotas de ETF (`underlying_traded_spot=True`), o exercício até o prazo mínimo,
inclusive, é pago **dois** dias depois, sem limite diário:

> "o exercício gera somente uma liquidação financeira para dois dias referente ao valor intrínseco"
>
> [Manual, seção 7.4.2.4 (a), p. 283](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=283), com as figuras 7.42 e 7.43

As versões 0.2.3 e 0.2.4 do pacote pagam essas opções um dia antes.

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

A regra vale também para as opções de balcão:

> "é aplicado sobre as posições em contrato de opção (dos mercados de bolsa e de balcão) o
> procedimento de margem mínima."
>
> [Manual, seção 7.6.9, p. 342](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=342)

O payoff do passo 3 é o valor intrínseco, sem barreira, rebate ou câmbio. Por isso a única opção
flexível lançada calculada é a das fórmulas `181` a `183` sem barreira ainda ativa:

> "Calcule o payoff por meio do valor intrínseco para cada opção"
>
> [Fórmulas 1.22, seção 6.1, passo 3.c, p. 87](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=87)

O texto dos passos 4 e 6:

> "Exclusão das quantidades referentes a posições lançadoras com preços de exercício acima (para opção de compra) ou abaixo (para opção de venda) dos preços de exercício das posições titulares excluídas na etapa 4.b, até o limite da quantidade das posições de opções titulares desconsideradas."
>
> [Fórmulas 1.22, seção 6.1, passo 4.c, p. 89](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=89)

> "A quantidade liquidamente vendida para cada posição lançadora é obtida por meio da proporção entre a quantidade total das posições lançadoras e titulares"
>
> [Fórmulas 1.22, seção 6.1, passo 4.e, p. 89](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=89)

### Onde o Manual de 30/11/2026 discorda

O Manual de Administração de Risco da Câmara B3 de 30/11/2026 ([páginas com as versões em vigor](https://www.b3.com.br/pt_br/regulacao/estrutura-normativa/estrutura-normativa/pos-negociacao/)) agrupa por ativo-objeto, vencimento e tipo, e
aplica a regra a todo conjunto liquidamente vendido:

> "Agrupamento das posições em opções do portfólio do comitente por ativo-objeto, data de
> vencimento e por tipo (opção de compra e opção e venda)."
>
> [Manual de 30/11/2026, seção 7.6.9, passo 1, p. 373](https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=373)

> "Seleção dos conjuntos em que a quantidade das posições lançadoras remanescentes é maior do que
> a quantidade das posições titulares remanescentes (grupos com quantidade liquidamente vendida)."
>
> [Manual de 30/11/2026, seção 7.6.9, passo 3, p. 374](https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=374)

As Fórmulas pedem também uma lançada além do preço de exercício limite e um pior payoff negativo
além de um limite:

> "Caso as condições (ii.) e (iii.) não sejam simultaneamente satisfeitas, o processo de cálculo do
> prêmio mínimo deve ser desconsiderado."
>
> [Fórmulas 1.22, seção 6.1, passo 3.e.iv, p. 88](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=88)

O pacote segue as Fórmulas. Veja
[Decisões](decisions.md#a-margem-minima-e-a-da-versao-122-nao-a-do-manual).

### A margem mínima no cálculo

> "O tratamento de margem mínima para opções é aplicado após a adoção dos procedimentos de subcarteira."
>
> [Manual, seção 7.7.4, p. 349](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=349)

O `M*` do passo 6 toma o lugar do valor das lançadas de cada conjunto, para mais ou para menos. A exceção é o
conjunto que encerra em vários dias: a redução é deixada de fora, e um acréscimo levanta
`UncoveredPositionError`
([Fórmulas 1.22, seção 6.1, p. 91](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=91)).

A pior subcarteira é escolhida sem a margem mínima. Depois a diferença que a regra faz entra no pior
cenário dela, no dia em que o conjunto encerra, e vale o pior dos dois resultados (equação 7.21). Cenários ou
subcarteiras empatados como o pior recebem todos a regra, para a ordem deles não decidir o número. Veja as
[leituras](decisions.md#leituras-do-encerramento-das-opcoes).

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

O texto do resultado da busca:

> "Obtém-se a Volatilidade Implícita (σ) da opção que corresponde ao menor erro quadrático dentre todos os valores de σq"
>
> [Fórmulas 1.22, seção 5.1, passo 4, p. 84](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=84)

Fora da superfície, por delta ou por prazo, vale o que o spline manda:

> "Se x < y1 ⇒ σ(x) = σ(y1)" e "Se x > yN ⇒ σ(x) = σ(yN)"
>
> [Fórmulas 1.22, seção 6.4 d, p. 99](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=99)

A mesma página limita o valor interpolado ao menor e ao maior valor dos vértices.

## Balcão: valor de mercado e encerramento

Código: [`otc.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/otc.py).
`calculate_risk` e `calculate_balance` recebem esses contratos em `otc_positions`.

| Fórmula de risco | Contrato | Apreçamento (B3, CORE – Fórmulas e Mapeamentos, versão 1.22) |
|------------------|----------|------------------------|
| 151 e 152 | termo de metais e de câmbio | seção 3.4 a e b, p. 53 |
| 153 e 154 | termo de câmbio composto, direta e inversa | seção 2.5 c e d, p. 22-23, e 3.4 c e d, p. 54 |
| 121 e 122 | pontas de swap prefixada e em taxa de juros | seção 3.3 a, f e g, p. 44-47 |
| 123 e 124 | pontas de swap em índice, sem e com correção | seção 3.3 b, c, h e i, p. 44 e 47-49 |
| 125 e 126 | pontas de swap em câmbio composto, direta e inversa | seção 3.3 d, e, j e k, p. 45 e 50-52 |
| 181 a 185 | opção flexível, com barreira simples, knock-in e knock-out | seção 3.5 a a h, p. 55-62, e 6.5 a, p. 99-100 |

O risco de um swap é a ponta ativa menos a passiva (seção 2.4, p. 22).

O risco de um termo em câmbio composto é o câmbio auxiliar vezes o valor do contrato, `RM = H × P`, na direta
(`153`) e na inversa (`154`):

> "c) Risco de contratos a termo em taxa de câmbio composta – relação direta (153)"
>
> [Fórmulas 1.22, seção 2.5 c, p. 22](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=22)

> "d) Risco de contratos a termo em taxa de câmbio composta – relação inversa (154)"
>
> "Spread entre o custo de carregamento da taxa de câmbio com a taxa auxiliar no dia t, ao período e em fator,
> para o prazo do contrato"
>
> [Fórmulas 1.22, seção 2.5 d, p. 23](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=23)

O valor do contrato é `P = N × (1/c − S / (S_start × c × s))` na direta e `P = N × (1/c − S_start / (S × c × s))`
na inversa:

> "Fórmula para cálculo do MtM de um contrato a termo em taxa de câmbio composta – relação direta"
>
> "Fórmula para cálculo do MtM de um contrato a termo em taxa de câmbio composta – relação inversa"
>
> "Spread de cupom cambial, ao período e em fator, para o prazo do contrato"
>
> [Fórmulas 1.22, seção 3.4 c e d, p. 54](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=54)

A posição é transferida a valor de mercado no prazo mínimo de execução:

> "A operação de encerramento desta posição envolve a transferência de titularidade do contrato mediante
> troca de fluxo financeiro equivalente ao seu respectivo valor de mercado (MtM) calculado sob os cenários de
> risco."
>
> [Manual, seção 7.4.2.1 (c), p. 259](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=259)

Um swap ou termo que vence antes paga no próprio dia:

> "O encerramento da posição equivale ao vencimento do contrato, que gera um fluxo financeiro para liquidação
> no mesmo dia."
>
> [Manual, seção 7.4.2.1 (c), p. 259](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=259)

Uma opção flexível que vence até D+T paga o valor intrínseco no dia seguinte:

> "é gerado um fluxo financeiro para liquidação em um dia após o vencimento, no valor intrínseco da opção
> calculado no cenário de risco."
>
> [Manual, seção 7.4.2.1 (c), p. 261](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=261)

Um pagamento posterior a D+T fica em D+T ([Manual, seção 7.4.1, p. 253](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=253)).

A knock-out atingida no cenário, até o dia em que o contrato seria apreçado, encerra a posição nesse dia:

> "Neste caso, a posição é encerrada na data de acionamento da barreira e é gerado um fluxo financeiro no
> valor do rebate (no exemplo, R) definido no contrato, para liquidação em um dia."
>
> [Manual, seção 7.4.2.1 (c), p. 260](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=260)

A opção que vence sem a knock-in atingida paga o rebate:

> "Caso a barreira knock-in não seja acionada (inclusive no cenário de risco), é gerado um fluxo financeiro
> para liquidação em um dia, no valor do rebate (no exemplo, R) definido no contrato."
>
> [Manual, seção 7.4.2.1 (c), p. 261](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=261)

## 11. Garantias em ativos

Código: [`assets.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/assets.py) e
[`losses.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/losses.py). Ações e cotas de ETF de renda
fixa, em `Collateral.assets`, só em `core0.calculate_balance`. `calculate_risk`, `estimate_risk`, `core1` e
`core2` não recebem garantia. Nenhum número foi comparado com o simulador da B3.

### 11.1 A venda da garantia e o dia em que o dinheiro entra

> "Assim, tais operações também são submetidas aos parâmetros de prazo mínimo para execução e limite de
> liquidez diária"
>
> [Manual, seção 7.4.2.5, p. 298](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=298)

As vendas começam em D+2 ao preço do cenário do dia, e o valor todo entra em D+1,
[Manual, seção 7.4.2.5, p. 299](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=299). O que não é vendido até D+T levanta `UncoveredPositionError`.

### 11.2 Garantia ilíquida vale até o recurso de liquidez

Equações 7.6 e 7.7: o valor ilíquido até o `VRL` usa o recurso, e o excesso é debitado em D+1. As posições
ficam com `VRL − RLGarIliq` (equação 7.14).

> "A representação deste limite no fluxo de caixa proveniente do encerramento de garantias ilíquidas é um
> fluxo de caixa negativo"
>
> [Manual, seção 7.4.2.5, p. 299](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=299)

Quem chama diz se o ativo é líquido (`liquid`, sem valor padrão): a B3 divulga a lista,
[Manual, seção 6.3.5, p. 200](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=200).

### 11.3 O mesmo ativo em garantia e em posição

> "Neste caso prioriza-se o encerramento das garantias"
>
> [Manual, seção 7.4.2.5, p. 299](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=299)

O limite diário é um só, e a posição usa o que sobra em cada dia.

### 11.4 O que a garantia encontra na carteira

| Na carteira | O que o pacote faz |
|-------------|--------------------|
| opção listada, mesmo no ativo objeto depositado | a opção é revertida e a garantia é vendida; os fluxos se somam. Cada um tem o seu limite diário, porque o limite é por instrumento (seção 7.4.1, p. 253) |
| margem mínima de opções | calculada depois, com a garantia nos cenários (seção 7.7.4, p. 349) |
| recurso de liquidez | a garantia ilíquida usa o `VRL` primeiro, e posições e opções elegíveis ficam com o resto (equação 7.14) |
| posição comprada no mesmo ativo | o limite diário é um só, com prioridade da garantia (p. 299) |
| entrega do mesmo ativo | `UncoveredPositionError` |
| fator independente do ativo depositado em uma opção | `UncoveredPositionError`, como para um ativo da carteira |
| ativo depositado em um conjunto independente | `UncoveredPositionError` |
| subcarteiras | a garantia entra inteira em cada uma (seção 7.7.3, p. 348) |

## Opção binária comprada (fórmula 71)

> "O fluxo de caixa associado a posições titulares em opção com exercício discreto é sempre nulo."
>
> [Manual de 30/11/2026, seção 7.10.1.1.1, p. 395](https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=395)

> "O fluxo de caixa associado às posições titulares em opções com exercício contínuo é sempre nulo."
>
> [Manual de 30/11/2026, seção 7.10.1.1.2, p. 396](https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=396)

> "não são excluídas as posições em contratos de opções com fluxos de caixa independentes dos cenários de
> risco, definidas na seção 7.10.1.1."
>
> [Manual de 30/11/2026, seção 7.6.8, p. 373](https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=373)

## Prêmio ainda a pagar de uma opção comprada

> "O devido encerramento de um portfólio deve cumprir todas as obrigações pendentes e eliminar todas
> as obrigações potenciais do portfólio"
>
> [Manual de 30/11/2026, seção 7.4.1, p. 275](https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=275)

A aplicação ao prêmio é [leitura nossa](decisions.md#premio-ainda-a-pagar-de-uma-opcao-comprada-unpaid_premium).
