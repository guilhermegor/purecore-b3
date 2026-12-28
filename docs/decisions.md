# **Decisões**

O que foi escolhido, por quê, o que foi descartado e como conferir. As regras que a B3 escreve estão em
[Método](method.md). Aqui ficam as escolhas do pacote e as leituras que nenhum documento diz com todas
as letras.

> **Veja também:** [Método](method.md) · [Validação](validation.md)

---

## Leituras dos documentos

Cada uma pode estar errada, e a comparação com o simulador da B3 é o que vai decidir ([#4](https://github.com/guilhermegor/purecore-b3/issues/4)).

### A fórmula 8 usa `M × N`

**O documento:** a fórmula de futuros de índice sai sem multiplicador, mas `M` e `N` são definidos logo
abaixo dela, [Fórmulas, seção 2.2 n, p. 10](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=10).

**Escolha:** aplicar os dois, como nas demais fórmulas.

**Evidência:** no arquivo [`MT` de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=MT261223.zip), dia 2, a margem teórica máxima de um
contrato comprado é 30.954,5575 no `INDG27` e 6.190,9115 no `WING27`. A segunda é um quinto da primeira, a
razão entre os multiplicadores (1 e 0,2). Sem `M`, as duas seriam iguais.

### O resultado é truncado em centavos

**Escolha:** cortar as casas que sobram, sem arredondar. Foi descartado arredondar para o centavo mais
próximo, que pode publicar um valor maior que o calculado.

**O que nenhum documento diz:** com quantas casas a B3 fecha a margem. As duas casas são escolha do
pacote, por ser um valor em reais. O corte em vez do arredondamento segue o que a B3 faz com quatro casas.

**Evidência do corte em quatro casas:** no mesmo arquivo `MT`, o `DOLG27` comprado vale 35.591,9044 e o `WDOG27` vale 7.118,3808. Um
quinto do primeiro é 7.118,38088, que arredondado seria 7.118,3809. A B3 publicou o valor truncado.

**Detalhe:** antes do corte, o valor binário é lido com 8 casas, para que 0,29 guardado como
0,28999999999999998 não vire 0,28. O risco é cortado depois da soma das perdas, então as duas perdas somadas
nunca passam dele. A leitura com 8 casas pode subir cada perda em até 0,000000005, e portanto o risco, que é a
soma das duas, em até 0,00000001. Ela só muda o centavo de um resultado que esteja a essa distância dele. A escolha da pior carteira também é feita antes do corte.

### O contrato conta como perto do vencimento a partir de X dias, inclusive

**O documento:** exclui as posições "a X dias dos respectivos vencimentos", sem dizer se o próprio X
entra, [Manual, seção 7.6.8, p. 342](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=342).

**Escolha:** incluir (`days_to_maturity <= near_maturity_days`). É a leitura que pode aumentar a margem, e
nunca a que pode diminuí-la, porque fica o pior dos dois resultados.

**Caso sem segunda carteira:** quando todos os contratos estão perto do vencimento, retirar todos deixa a
carteira vazia, de risco zero. Só a carteira inteira é calculada.

### A subcarteira 1 não muda o resultado de futuros

**O documento:** repete o cálculo sem "as posições a liquidar em D+1", [Manual, seção 7.6.7, p. 341](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=341).

**Leitura:** essas são compras e vendas à vista que liquidam no dia seguinte, como no exemplo da seção. Um
futuro não é liquidado por entrega em D+1. A regra entra junto com as ações ([#9](https://github.com/guilhermegor/purecore-b3/issues/9)).

### As colunas ficam no dia do ajuste, não no da liquidação

**O documento:** o ajuste de D+1 é pago em D+2, [Manual, seção 7.4.2.1 (a), p. 255](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=255), figura 7.3.

**Escolha:** manter o valor no dia do ajuste. Todos os futuros têm o mesmo atraso de um dia, então mover
todas as colunas juntas não muda nem o saldo final nem o pior saldo do caminho.

**Evidência:** no arquivo [`PG` de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=PG261223.zip),
os 68 grupos das fórmulas 1, 6, 8 e 10 têm `PRAZO_DE_LIQUIDACAO` igual a 1.

**Limite:** isso deixa de valer quando
entrarem posições com outro prazo de liquidação, e a escolha terá que mudar.

### O ajuste de hoje não entra

**O documento:** o primeiro ajuste da conta usa "o preço de ajuste P1 simulado nos cenários",
[Manual, seção 7.4.2.1 (a), p. 255](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=255).

**Consequência:** as posições têm que estar marcadas ao preço de ajuste de hoje. Uma operação do dia, feita a
outro preço, ainda tem um ajuste a pagar ou receber que o pacote não soma.

### Quantidade positiva ganha quando o preço de ajuste sobe

**Consequência no DI1:** o preço de ajuste é o PU, `N / i`, [Fórmulas, seção 3.1 h, p. 34](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=34), que cai quando a taxa sobe.
Quem está comprado em taxa tem quantidade negativa aqui.

**A confirmar:** a B3 publica margens comprada e vendida diferentes para o DI1, e falta verificar qual lado
ela chama de comprado ([#4](https://github.com/guilhermegor/purecore-b3/issues/4)).

### O encerramento otimizado é decidido contrato a contrato

**O documento:** a dispensa vale quando todas as posições do grupo podem encerrar no dia,
[Manual, seção 7.4.2.7, item B.ii, p. 318](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=318).

**Escolha:** testar cada contrato. O resultado é o mesmo: se um contrato do grupo não encerra no primeiro
dia possível, ele levanta erro, e o cálculo inteiro para. Isso só vale se todos puderem encerrar a partir
do mesmo dia, então primeiros dias diferentes também levantam erro.

**Limite:** o contrato não diz a que grupo pertence. A comparação é entre todos os contratos com
encerramento otimizado da carteira, e recusa também dois grupos que tenham primeiros dias diferentes.

**Evidência:** no arquivo [`PG` de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=PG261223.zip),
os 68 grupos das fórmulas 1, 6, 8 e 10 têm `PRAZO_MINIMO_PARA_ENCERRAMENTO` igual a 2.

### Balcão: o que as fórmulas e o Manual definem por inteiro

**Escolha:** os termos 151 e 152, as pontas de swap 121 a 126 e a opção flexível 181 a 185, com as barreiras
da seção 3.5, como funções que ainda não entram em `calculate_risk`.

**Leituras que nenhum documento diz:**

- o valor de um termo é o de quem ganha quando o ativo-objeto sobe;
- a data de referência do valor base de um swap é D+0, então o prazo decorrido no dia `t` é `t`, e o índice
  de referência é o nível de hoje;
- no dia do vencimento e depois, os fatores de juro e de carrego valem 1, porque o contrato paga o que define,
  sem desconto ([Manual, seção 7.4.2.1 (c), p. 259](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=259));
- o prazo entre a transferência e o pagamento é o `PRAZO_DE_LIQUIDACAO` do arquivo `PG`, informado por quem
  chama.

**Fica fora, levantando erro ou sem função:**

| O que | Por quê |
|-------|---------|
| swap ou termo que vence depois do dia da transferência e até D+T | o Manual só mostra a transferência em D+T. No `PG` de 23/12/2026, grupos de balcão permitem D+5 |
| termos 153 e 154 | a fórmula impressa da relação direta (p. 54) cai quando a taxa sobe, e a do swap de câmbio composto direto (p. 45) sobe: uma das duas está trocada |
| termos 155 e empréstimo 156 | são contratos sobre ações ([#9](https://github.com/guilhermegor/purecore-b3/issues/9)) |
| pontas 121 e 122 com data-base futura | ainda não implementado |
| pontas 123 a 126 com data-base dentro do encerramento | depois dela o expoente impresso passa a contar de D+0, antes da data-base |
| rebate com nocional diferente de 1 | a p. 55 multiplica `R` por `N`, e a p. 62 paga `R` no vencimento sem `N` |
| rebate com barreira simples e knock-in ainda não atingida | na fórmula da p. 59 o `R` das duas opções se cancela, e a p. 62 diz que ele é pago |
| knock-out atingida antes da knock-in, do mesmo lado | a fórmula da p. 60 daria um preço negativo |
| rebate com juro tão negativo que `λ` não existe | a p. 58 não define o caso |

**Outras leituras das pontas 123 a 126:** `H`, `T`, `T0` e `T1` são recebidos já contados na unidade do vértice
(dias corridos na base 360, dias de saque na base 252), e `T1` sempre em dias corridos; a ponta 124 não divide a
taxa pelo acréscimo desde a data-base, porque a p. 49 não imprime essa condição; a taxa de câmbio zero é
recusada, em vez de trocada pelo valor mínimo; com a data-base já alcançada, os fatores até ela valem 1, então os
ramos com `S_start` zero e diferente de zero coincidem (p. 48); uma barreira simples que não esteja acima do
strike numa compra, ou abaixo dele numa venda, é recusada, porque daria prêmio zero ou negativo.

**Como conferir:** [`test_otc.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_otc.py):
paridade entre compra e venda, um swap à taxa de mercado vale zero hoje, a ponta a 100% sem juro adicional
acompanha o índice, e os dias dos fluxos das figuras 7.10 a 7.19.

### Barreiras: o custo de carregamento das fórmulas 3.5 c

Isto é uma **leitura do pacote**, não uma afirmação da B3.

| Versão | Variáveis `A` a `D` | `μ` | Onde |
|--------|---------------------|-----|------|
| 1.19 | `S e^(−cT)` | `(i − c − σ²/2) / σ²` | [p. 56-57](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=56) |
| 1.22 | `S e^((c−i)T)` | `(c − σ²/2) / σ²` | [p. 57-58](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=57) |

**Escolha:** a forma da 1.19, com um só `c` no pacote inteiro, o rendimento que entra na fórmula de Garman.
As linhas da 1.22 viram exatamente as da 1.19 quando se troca o `c` delas por `i − c`. Elas estão certas se o
`c` delas for o custo de carregamento, e erradas se for o rendimento.

**Por que o rendimento:** a própria 1.22 diz que, atingida a barreira, `P_Kin(S;K;i;c;…) = P_G(S;K;i;c;…)`
([p. 56](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=56)), com o mesmo `c`, e `P_G` usa `S e^(−cT)` ([p. 38](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=38)). Com o
rendimento, só a forma da 1.19 concorda com as duas páginas, e knock-in mais knock-out sem rebate volta a ser a
opção simples.

**Descartado:** as linhas da 1.22 como estão (a soma de knock-in e knock-out não dá a opção simples), passar um
`c` diferente só para as barreiras (a p. 56 passa o mesmo) e continuar recusando.

**Outras leituras das barreiras:**

- a barreira é comparada sem o ajuste `H′`, a partir do nível de hoje (D+0), e uma vez atingida continua
  atingida ([p. 57](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=57));
- `was_breached` não tem padrão, para nunca ser esquecido;
- preço do ativo, strike, barreira ou volatilidade zero são recusados, em vez de trocados pelo valor mínimo;
- o `λ` dentro de `N` em `F` é o sem limite, e o `λ_lim` só entra nos expoentes, como impresso
  ([p. 57-58](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=57)).

**O que a B3 define e surpreende:** com as barreiras knock-in e knock-out em lados opostos, a fórmula enquanto a
knock-in não é atingida ignora a knock-out ([p. 60-62](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=60)). O pacote segue o documento.

**Como conferir:** em [`test_otc.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_otc.py),
os preços sem o ajuste são comparados com uma integração numérica que não usa as variáveis da B3, nas oito
combinações de `η`, `φ` e `K` contra `H`, com e sem rebate. `H′` é testado à parte.

## Escolhas do pacote

### Uma posição sem cobertura levanta erro

**Por quê:** ignorar a posição daria uma margem errada, sem aviso: menor que a real, ou maior quando a
posição protege outra da carteira. `UncoveredPositionError` diz o motivo.

| Motivo | Por que não é calculado |
|--------|-------------------------|
| fórmula de risco fora de 1, 6, 8 e 10 | ainda não implementada ([#7](https://github.com/guilhermegor/purecore-b3/issues/7)) |
| não encerra e liquida dentro dos dias dos cenários | o Manual prevê "tratamentos específicos" depois de D+T, [Manual, seção 7.4.1, p. 253](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=253), ainda não implementados |
| vence antes do fim do encerramento | o fator de juro do contrato deixa de existir no meio da conta |
| precisa do encerramento otimizado, ou mistura primeiros dias diferentes nele | ainda não implementado ([#5](https://github.com/guilhermegor/purecore-b3/issues/5)) |

**Como conferir:** `test_position_outside_the_scope_raises`, em [`test_core0.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0.py), tem um caso
para cada motivo.

### Fatores de risco independentes não são detectados

Alguns instrumentos usam o pior extremo do próprio fator, sem relação com os outros, [Manual, seção 7.10.2, p. 362](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=362).
O pacote ainda não faz isso e **não tem como perceber**. Antes de usar o resultado, confira a coluna
`INDICADOR_FPR_INDEPENDENTE_MODELO_GENERICO` do arquivo `MP` da sessão, como o
[de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=MP261223.zip). Acompanhe em [#11](https://github.com/guilhermegor/purecore-b3/issues/11).

### Os dados entram como argumento

O pacote não baixa nem lê arquivo. Assim um teste pode usar cenários sintéticos, e uma mudança de layout da
B3 não altera o cálculo. `Future` e `Scenarios` guardam uma cópia do que recebem, para que uma matriz
reaproveitada depois não misture cenários de versões diferentes. A cópia é só de leitura. Isso evita um
engano, e não quem reativa a escrita de propósito pelo NumPy.

**Como conferir:** `test_scenarios_keep_their_own_levels` e `test_levels_refuse_a_write`, em
[`test_portfolio.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_portfolio.py). Nenhum módulo de `src/` importa rede ou abre arquivo.

### Os cenários são níveis, não choques

É o que a equação 7.4 define: a realização do fator em cada dia, [Manual, seção 7.5.1, p. 336](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=336). Choques obrigariam o
pacote a saber se cada fator varia em percentual ou em pontos-base.

**Como conferir:** a coluna `FORMATO_DE_VARIACAO` do arquivo
[`FP`](https://www.b3.com.br/pesquisapregao/download?filelist=FP261223.zip) traz os dois formatos.

### `float64` na conta e `Decimal` nas pontas

São 10 mil cenários por até 10 dias ([Nota técnica, seção 2, p. 6](https://www.b3.com.br/data/files/8B/77/54/7D/60A4C810DC9DE3C8AC094EA8/NotaTecnica_AlavancagemFI.pdf#page=6)), e o resultado é uma estimativa por natureza. Os
parâmetros do contrato e o resultado são `Decimal`, porque são valores exatos. Um valor grande demais para
`float64` levanta `ValueError`, e nunca vira uma margem `NaN`.

A soma e o corte usam um contexto decimal próprio, de 400 dígitos, que comporta qualquer `float64` finito com
8 casas. Assim a precisão que o programa chamador configurou no `decimal` não altera a margem
(`test_precision_of_the_caller_does_not_change_the_margin`).

**Como conferir:** `test_amount_stored_just_below_the_cent_keeps_it`,
`test_amount_just_below_a_cent_is_not_rounded_up` e `test_portfolio_too_large_for_a_float_raises`, em
[`test_core0.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0.py).

### As etapas ficam privadas

O resultado de uma etapa sozinha parece uma margem e não é. Só `calculate_risk` é público. `core0` é um
subpacote para que `core1` e `core2` possam ter uma função de mesmo nome.

**Como conferir:** as etapas estão em `src/purecore_b3/_internal/closeout/`, e nenhuma aparece no
[índice de nomes públicos](api/reference.md).

## Opções

As funções de [`options.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/options.py)
ainda não entram no cálculo da margem. Os testes estão em
[`test_options.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_options.py).
As páginas abaixo são da [versão 1.22 das Fórmulas](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=85), que o
[Método](method.md) cita com link.

### A margem mínima é a da versão 1.22, não a do Manual

O [Manual, seção 7.6.9, p. 342](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=342),
de 06/07/2026, ainda descreve o procedimento por delta. As Fórmulas 1.22, seção 6.1, p. 85 a 91, de
dezembro de 2026, o substituem pelo procedimento por preço de exercício limite e payoff.

**Escolha:** seguir o documento mais novo. **Descartado:** o procedimento por delta, e o maior dos dois.

### Leituras da margem mínima

| Ponto | O que está impresso | O que o pacote faz, e por quê |
|-------|---------------------|-------------------------------|
| passo 2.a, p. 86 | "`S_i > K^LimiteSup`" para compra, com `S_i` definido como o preço do ativo-objeto | compara o **preço de exercício**. Como está impresso, nunca seria verdade, e o título do passo e o passo 4.b falam do exercício |
| conjuntos, p. 86 a 89 | o passo 3 agrupa por ativo-objeto e vencimento; os passos 2 e 4, também por mercado | o payoff soma compras e vendas; a seleção e a quantidade líquida separam as duas |
| passo 3.e, p. 88 | não diz o que fazer quando vários preços dão o mesmo pior payoff | basta um deles estar além do limite, o que só pode aumentar a margem |
| passo 4.c, p. 89 | não diz **quais** lançadas saem, nem em que ordem as titulares excluídas as alcançam | saem tantas quantas for possível. A margem é calculada com as duas escolhas extremas, e levanta `UncoveredPositionError` se elas diferirem |
| passo 4.e, p. 89 | "quantidade total" das lançadas do conjunto selecionado | `P` e `Q_liq` usam a quantidade que **sobra** depois dos passos 4.b e 4.c, em cada posição |
| passo 6, p. 91 | não diz como vale a quantidade excluída no passo 4.c | continua no prêmio do cenário `P_cen`: ela não entra em `Q_liq` |
| payoff e prêmios, p. 87 a 91 | não usa o multiplicador | multiplica o payoff e o termo `S × δ_min × |Env|` pelo multiplicador, para somar reais com reais |
| fórmula do passo 6, p. 91 | não define o sinal | valores de fluxo de caixa: quantidade lançada negativa, pagamento negativo |
| preço neutro | "cenário neutro do CORE" | entra como argumento |

**O que falta para ligar:** com o encerramento em vários dias, `P_cen` muda de dia para dia, e o documento
não diz qual usar.

### Leituras do apreçamento

- **Normal acumulada, p. 92:** a fórmula impressa dá a cauda à esquerda de `−|x|`. Para `x > 0` o pacote usa
  `1 − N`. Conferido contra `math.erfc`.
- **Limites `lim` da fórmula americana, p. 40 a 42:** `min(γ; 300/log(S))` só é aplicado quando a base é
  maior que 1. Com base menor ou igual a 1 o limite impresso ficaria negativo ou indefinido, e a potência não
  estoura. `log` é lido como logaritmo natural.
- **Aproximação americana sem valor confiável:** o pacote levanta `UncoveredPositionError` se o resultado não
  for finito, passar do preço do ativo, ficar abaixo do valor intrínseco ou abaixo do europeu por mais de
  0,1% do maior entre preço e exercício. A aproximação fica um pouco abaixo do europeu em alguns casos, e a
  folga de 0,1% é escolha do pacote.
- **`float64` no lugar de `Decimal`:** prêmio é resultado de modelo aproximado.
- **Sem cobertura:** fórmula `68`, porque a seção 2.3 j, p. 19, define `F = F(S; i; c)` e usa `S` na fórmula;
  a `71` (digital do COPOM), que é calculada em conjunto por posição; e as opções flexíveis
  ([#10](https://github.com/guilhermegor/purecore-b3/issues/10)).

### Conferência com os prêmios de referência da B3

No arquivo de [prêmios de referência de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=RE261223.ex_),
`compra − venda` não depende da volatilidade, e confere as convenções:

- **Dólar (60) e IDI (61):** o mesmo fator de desconto sai dos dois, e o IDI dá o mesmo preço à vista em todos
  os vencimentos.
- **DI1 (63):** `compra − venda` é linear em `(1 + i_k)^(−Δds/252)`, e os dois coeficientes são os PUs do DI1.
  Isso confirma que a "compra" é uma compra de **taxa**.

Isso não confere o valor do prêmio em si, que depende da volatilidade. A aproximação americana é conferida
contra uma árvore binomial.

## Problemas encontrados nos documentos

| Onde | Problema | O que o pacote faz |
|------|----------|--------------------|
| [Manual, seção 7.7.1, p. 347](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=347) | soma −63.066 e −38.078 e imprime −101.114; a soma é −101.144 | usa a soma certa |
| [Manual, seção 7.6.6, p. 341](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=341) | soma −63.066 e −68.078 e imprime −131.114; a soma é −131.144, como em [Manual, seção 7.4.2.6 (b), p. 316](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=316) | usa a soma certa |
| [Fórmulas, seção 2.2 n, p. 10](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=10) | fórmula 8 impressa sem `M × N` | aplica os dois |
| arquivo [`FR`](https://www.b3.com.br/pesquisapregao/download?filelist=FR261223.zip) | lista as fórmulas 14, 23 e 24, que a versão 1.19 não define | levanta `UncoveredPositionError` |
