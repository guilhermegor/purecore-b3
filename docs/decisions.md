# **Decisões**

O que foi escolhido, por quê, o que foi descartado e como conferir. As regras que a B3 escreve estão em
[Método](method.md). Aqui ficam as escolhas do pacote e as leituras que nenhum documento diz com todas
as letras.

> **Veja também:** [Método](method.md) · [Validação](validation.md)

---

## Leituras dos documentos

Cada uma pode estar errada, e a comparação com o simulador da B3 é o que vai decidir ([#4](https://github.com/guilhermegor/purecore-b3/issues/4)).

### O resultado é truncado em centavos

**Escolha:** cortar as casas que sobram, sem arredondar. Foi descartado arredondar para o centavo mais
próximo, que pode publicar um valor maior que o calculado.

**O que nenhum documento diz:** com quantas casas a B3 fecha a margem. As duas casas são escolha do
pacote, por ser um valor em reais. O corte em vez do arredondamento segue o que a B3 faz com quatro casas.

**Evidência do corte em quatro casas:** no arquivo [`MT` de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=MT261223.zip), o `DOLG27` comprado vale 35.591,9044 e o `WDOG27` vale 7.118,3808. Um
quinto do primeiro é 7.118,38088, que arredondado seria 7.118,3809. A B3 publicou o valor truncado.

**Detalhe:** as perdas permanente e transitória são somadas em `float64`, a soma é lida **uma vez** com 8 casas,
para que 0,29 guardado como 0,28999999999999998 não vire 0,28, e só então cortada. O mesmo vale para o saldo,
a chamada de margem e a escolha da pior carteira. Somar primeiro e arredondar depois é decisão do dono do
projeto (28/12/2026). Foi descartado ler cada perda com 8 casas e depois somar.

O que vale:

- A garantia e o limite do recurso de liquidez são subtraídos em `Decimal`, antes da leitura com 8 casas. Se a
  garantia tiver mais de 8 casas, a nona é arredondada: 1,009999999999 sem nenhuma perda é lido como 1,01.
- O risco pode ficar até 0,000000005 acima da soma em `float64`, e isso só muda o centavo quando a soma está a
  essa distância, abaixo, de um centavo inteiro. Acontece em cenários reais: veja
  [Validação](validation.md#ordem-da-soma-e-do-arredondamento).
- `permanent_loss` e `transitory_loss` são lidas e cortadas cada uma por si. A soma delas pode ficar um centavo
  **abaixo** do risco e, em um caso de fronteira, um centavo **acima**: perdas de 0,009999996 e 0,999999998 dão
  risco 1,00 e parcelas 0,01 e 1,00. Na medição com cenários reais a soma nunca passou do risco.
- Sem garantia e sem recurso de liquidez usado, a chamada de margem é o mesmo número que o risco, a menos do
  último bit do `float64`, porque as duas somas são feitas por caminhos diferentes.

**Como conferir:** `test_losses_are_added_before_they_are_read`, `test_margin_call_adds_before_it_reads` e
`test_real_scenarios_add_before_they_read`, em
[`test_core0.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0.py).

### O contrato conta como perto do vencimento a partir de X dias, inclusive

**O documento:** exclui as posições "a X dias dos respectivos vencimentos", sem dizer se o próprio X
entra, [Manual, seção 7.6.8, p. 342](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=342).

**Escolha:** incluir (`days_to_maturity <= near_maturity_days`). Incluir põe mais contratos perto do
vencimento, o que pode aumentar ou diminuir a margem em relação a não incluir, porque muda quais contratos
a segunda carteira deixa de fora. A carteira inteira é sempre calculada, e o resultado nunca fica abaixo
dela.

**Caso sem segunda carteira:** quando todos os contratos estão perto do vencimento, retirar todos deixa a
carteira vazia, de risco zero. Só a carteira inteira é calculada.

### A subcarteira 1 não muda o resultado de futuros

**O documento:** repete o cálculo sem "as posições a liquidar em D+1", [Manual, seção 7.6.7, p. 341](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=341).

**Leitura:** essas são compras e vendas à vista que liquidam no dia seguinte, como no exemplo da seção. Um
futuro não é liquidado por entrega em D+1. A regra vale para operações à vista, termos e empréstimos.

### Cada fluxo fica no dia em que o dinheiro se move

**O documento:** o ajuste de D+1 é pago em D+2 e o de D+2 em D+3, [Manual, seção 7.4.2.1 (a), p. 255](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=255), figura 7.3.
Os fluxos de ativos já são lançados no dia da liquidação, e os dois se somam dentro do mesmo dia.

**Escolha:** o ajuste do dia `t` entra em D+`t`+1. Uma versão anterior deixava o ajuste no dia do cálculo, o
que só não mudava nada enquanto a carteira tinha apenas futuros. Com um ativo junto, um ganho chegava um dia
antes e pagava uma compra que vence antes dele, e a margem saía menor que a devida.

**Depois de D+T:** o Manual representa essas liquidações "na própria data D+T após alguns ajustes" ou as
exclui, conforme a posição, [Manual, seção 7.4.1, p. 253](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=253). O pacote mantém em D+T o que liquidaria depois. Hoje
isso não acontece com futuros, porque um encerramento cujo último ajuste não liquida até D+T levanta
`UncoveredPositionError`.

**Como conferir:** `test_futures_gain_arrives_the_day_after_its_adjustment`,
`test_futures_loss_is_paid_the_day_after_its_adjustment` e, para quem só tem futuros, o resultado não muda.
Evidência do prazo: no arquivo [`PG` de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=PG261223.zip),
os 68 grupos das fórmulas 1, 6, 8 e 10 têm `PRAZO_DE_LIQUIDACAO` igual a 1.

### O ajuste de hoje não entra

**O documento:** o primeiro ajuste da conta usa "o preço de ajuste P1 simulado nos cenários",
[Manual, seção 7.4.2.1 (a), p. 255](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=255).

**Consequência:** as posições têm que estar marcadas ao preço de ajuste de hoje. Uma operação do dia, feita a
outro preço, ainda tem um ajuste a pagar ou receber que o pacote não soma. O mesmo vale para o
fluxo adicional das operações em *after hours* das fórmulas 10 e 11, [Fórmulas, seção 2.2 q e s, p. 12-13](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=12).

### Quantidade positiva ganha quando o preço de ajuste sobe

**Consequência no DI1:** o preço de ajuste é o PU, `N / i`, [Fórmulas, seção 3.1 g, p. 34](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=34), que cai quando a taxa sobe.
Quem está comprado em taxa tem quantidade negativa aqui.

**A confirmar:** a B3 publica margens comprada e vendida diferentes para o DI1, e falta verificar qual lado
ela chama de comprado ([#4](https://github.com/guilhermegor/purecore-b3/issues/4)).

### O encerramento otimizado é decidido contrato a contrato, dentro do grupo

**O documento:** a dispensa vale quando todas as posições do grupo podem encerrar no dia,
[Manual, seção 7.4.2.7, item B.ii, p. 318](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=318).

**Escolha:** testar cada contrato. O resultado é o mesmo: se um contrato do grupo não encerra no primeiro
dia possível, ele levanta erro, e o cálculo inteiro para. Isso só vale se todos do grupo puderem encerrar
a partir do mesmo dia, então primeiros dias diferentes no mesmo grupo também levantam erro.

**Como o grupo é informado:** `closeout_group`, um rótulo do principal fator de risco (PFR). O Manual diz
que os instrumentos e os fatores constam na tabela de parâmetros do modelo de risco,
[Manual, seção 7.4.2.7, p. 318](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=318). A
[tabela](https://www.b3.com.br/data/files/D8/42/26/36/88C76910B57CA369AC094EA8/Parametros_PT.pdf) lista três PFR: dólar à vista, juro prefixado e cupom de IPCA. O arquivo
[`PG` de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=PG261223.zip) não tem coluna
de PFR nem de estratégia otimizada, então não há código da B3 para copiar. Sem o rótulo, o contrato é
tratado como se fosse de qualquer grupo, que é a leitura que recusa mais.

**Descartado:** trocar `optimized_closeout` pelo nome do grupo (quebraria quem já o usa) e supor grupos
diferentes quando o rótulo falta (calcularia sem poder conferir a condição).

**Como conferir:** [`test_strategy.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_strategy.py).
No mesmo `PG`, os 116 grupos das fórmulas cobertas têm `PRAZO_MINIMO_PARA_ENCERRAMENTO` igual a 2.

### A estratégia otimizada não é montada

O contrato que não sai no primeiro dia continua levantando erro: o cálculo ainda não usa a estratégia, e
nenhuma função objetivo foi inventada.

**O que a tabela de parâmetros traz.** A B3 publica a
[tabela de parâmetros do modelo de risco](https://www.b3.com.br/data/files/D8/42/26/36/88C76910B57CA369AC094EA8/Parametros_PT.pdf) (PDF criado em 25/04/2025), na página
[Parâmetros do modelo de risco](https://www.b3.com.br/pt_br/produtos-e-servicos/compensacao-e-liquidacao/clearing/administracao-de-riscos/risco-intradiario/parametros-do-modelo-de-risco/):

| Item | O que diz |
|------|-----------|
| 17, data máxima do encerramento | D+10 |
| 18 e 19, transição de liquidez | DOL e WDO 1 dia, DDI 2 dias, um vencimento; não se aplica aos demais |
| 20, dia de rolagem | nenhuma operação de rolagem |
| 21, PFR dólar à vista | futuros de DOL, WDO, DDI e DCO e swaps cambiais de SCS; imunização pelo DOL 1º vencimento |
| 22, PFR juro prefixado | futuro de DI1; sem imunização |
| 23, PFR cupom de IPCA | futuro de DAP com vencimento em 1 ano ou mais; sem imunização |

Nos três PFR, a tabela diz que nenhuma operação estruturada e nenhuma de rolagem será incluída. O exemplo do
Manual, [p. 320-332](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=320), usa as duas, então não descreve os parâmetros dessa tabela.

**Dados que vêm da tabela e que o pacote ainda não usa:** os instrumentos de cada PFR e o instrumento de
imunização. A transição de liquidez, que muda o limite diário perto do vencimento, é aplicada quando
informada, como diz "A transição de liquidez é informada no contrato".

**Regras que o texto do Manual deixa em aberto:**

| O que falta | Onde |
|-------------|------|
| a exposição unitária ao PFR é definida como uma derivada, sem fórmula por instrumento (item B.iii) | [p. 318-319](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=318) |
| a ordem entre instrumentos quando mais de um pode reduzir a exposição (itens B.vi e B.viii) | [p. 319](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=319) |
| o arredondamento das quantidades | [p. 324](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=324) |
| quando a operação estruturada só reduz o descasamento (D+2) e quando usa o máximo (D+3); não se aplica enquanto a tabela não incluir estruturadas | [p. 326](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=326) e [p. 330](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=330) |

**Como conferir:** abra a tabela no link acima. A tabela 7.1 do Manual é o caso de
`test_position_of_the_manual_that_outlasts_the_first_day_raises`.

### A estimativa do encerramento otimizado

[`optimised.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/optimised.py) aplica a melhor leitura do Manual e
devolve as quantidades abertas em cada dia. **É uma estimativa**: ela não
bate com o simulador da B3 em todas as carteiras. Por isso só
`core0.estimate_risk` a usa, e quem a chama pede a estimativa. O resultado é um `RiskEstimate`, que não
herda de `RiskResult`, para não passar por margem. A estimativa também recusa fatores independentes,
porque o extremo deles é escolhido pela exposição do encerramento simples.\n\n**Um principal fator de risco vale também para os hedges.** Os instrumentos de imunização são os do conjunto
do mesmo PFR, [Manual, seção 7.4.2.7, item vi, p. 317](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=317), e o exemplo diz o mesmo das pontas das
operações estruturadas e de rolagem, [p. 322](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=322). Por isso um hedge com outro `closeout_group` é
recusado; sem rótulo, ele é aceito.

**Instrumento da estratégia perto do vencimento.** O segundo cálculo retira as posições originais a X dias\ndo vencimento, [Manual, seção 7.6.8, p. 342](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=342), e o Manual não diz se a estratégia ainda pode negociar esse\ncontrato como hedge ou ponta de operação. Quando a imunização ou uma operação usa um contrato retirado, a\nestimativa levanta `UncoveredPositionError` com o nome dele. **Descartado:** manter o contrato disponível com\nquantidade zero, que seria um número sem regra; e retirá-lo das operações, que mudaria a estratégia pedida.\n**Como conferir:** `test_strategy_instrument_left_out_near_maturity_is_refused`.

**Por quê:** a decisão é entregar a leitura atual e registrar a diferença conhecida, em vez de esperar as
regras que faltam.

**Leituras do pacote** (o Manual não as escreve):

| Regra | Leitura | Descartado, e por quê |
|-------|---------|-----------------------|
| arredondamento | ao contrato mais próximo; no primeiro lado do encerramento em conjunto, para baixo, para não fechar mais que o outro lado compensa | para baixo dá 36 no lugar de 37 (36,6) e 14.981 no lugar de 14.982; para cima dá 19 no lugar de 18 (18,13) |
| quando a operação estruturada só reduz o descasamento | quando o primeiro vencimento em carteira é o da ponta curta | comparar com qualquer vencimento em carteira: o `DDI 2º` vence no mesmo prazo do `DOL 2º`, e a tabela 7.22 deixa de fechar |
| ordem entre instrumentos | o que vence antes, depois o nome | o exemplo não exercita; a ordem de quem chama faria o resultado depender dela |
| ordem entre operações estruturadas | a de ponta longa mais curta | o exemplo não exercita |
| ponta curta | soma as exposições das pontas longas e arredonda uma vez; sem limite diário | o limite impresso é 0, e a tabela 7.23 negocia a ponta curta |
| quantidade da rolagem | exposição líquida do que vence, limitada pelo limite da rolagem | o exemplo só tem um caso, 4.982 |
| limite do instrumento de imunização | o que sobra depois dos encerramentos do dia, e o que ela usa não sobra para o encerramento em conjunto | um limite novo para a imunização deixaria o instrumento passar do limite diário |
| exposição unitária | informada por quem chama | o Manual a define como derivada, sem fórmula por instrumento |

**Tabela 7.22.** As 42 células de dia impressas (D+1 a D+6 e D+T) fecham, e concordam com as operações
da tabela 7.23. D+7 a D+9 são a coluna "..." da tabela, e o teste repete nelas o valor de D+6.

**Diferença contra a B3**, registrada em [#46](https://github.com/guilhermegor/purecore-b3/issues/46). Em 23/12/2026, com um contrato por posição, a
estimativa ficou **acima** da B3 no `DOLH27` em 15,8% (comprado) e 19,5% (vendido), e no `DOLG27` em 14,4% e
23,4% quando o 1º vencimento fica sem limite após a transição, que é a leitura do exemplo do Manual. Por isso
ela **não serve** para essas carteiras. A [medição](validation.md#estimativa-do-encerramento-otimizado) traz
os valores.

**Como conferir:** [`test_optimised.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_optimised.py).

### A transição de liquidez é informada no contrato

**O documento:** o limite passa ao vencimento seguinte alguns dias antes do primeiro vencimento, e quem o
perde "também pode ter" o seu atualizado, [Manual, seção 7.4.1, p. 253](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=253). O arquivo
`LD` de 23/12/2026 traz um limite por instrumento, sem a mudança.

**Escolha:** dois campos, o dia D+t a partir do qual o limite muda e o limite novo. O dia não tem padrão:
`None` é a afirmação de que o limite vale em todos os dias. O dia vale
para os dois contratos, o que perde e o que recebe. Sem o limite novo, o encerramento que chega a esse dia
levanta `UncoveredPositionError`: o Manual não diz o valor, e o zero do exemplo é "neste exemplo"
([p. 320](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=320)). Com o dia `None`, o limite dado vale sempre.

**Descartado:** um padrão `None` no dia (quem o esquecesse perto do vencimento receberia uma margem errada
sem aviso), deduzir a transição do código de negociação, supor zero ou o limite antigo, e somar o limite
transferido ao que o contrato já tinha (o exemplo troca 5.000 por 50.000).

**O DDI, de prazo 2:** na tabela 7.4, a ponta curta da FRC, o DDI 1º vencimento de 5 dias, muda "dois dias
antes de seu vencimento (D+3)", [Manual, seção 7.4.2.7, p. 321](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=321). Ela mostra o dia da
troca do instrumento, e não imprime o limite depois dele.

**Limite:** o pacote não confere se um `None` está certo para o contrato. Se ela já
aconteceu e não se sabe se o limite recebido está atualizado, informe o dia 1. Dois contratos de DOL com dias de transição
diferentes também não são detectados: nada no contrato diz que são da mesma mercadoria.

**Como conferir:** os testes com `liquidity_transition_day` em
[`test_strategy.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_strategy.py).

### Os qualificadores de cada fórmula vêm do arquivo `MP`

**O documento:** dá os termos de cada fórmula, e não o número do qualificador de cada um.

**Escolha:** usar os do arquivo [`MP` de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=MP261223.zip):

| Fórmula | Qualificadores e termos |
|---------|-------------------------|
| 2 e 3 | `0` `S`, `1` `i`, `2` `c`, `3` `H`, `5` `s` |
| 5 | `0` `S`, `2` `c`, `3` `H` |
| 7 | `0` `c`, `3` `H`, `9` índice `S` |
| 9 | `0` `c`, `6` `I`, `9` índice `S` |
| 11 | `3` `H`, `7` `v` |
| 15 | `3` `H`, `5` `s`, `7` `v` |
| 16 | `1` `i`, `5` `s`, `9` índice `I`, `10` índice `S` |
| 17 | `0` `c`, `3` `H`, `5` `s`, `9` índice `I`, `10` índice `S` |
| 20 | `3` `H_BRL`, `7` `v`, `8` `H_M1` |
| 22 | `0` `S`, `1` `i`, `2` `c`, `7` `v` |

**Sem evidência:** o arquivo não tem grupo nas fórmulas 12 e 21. O pacote usa o mesmo número que o
termo tem nas outras: forward com spread `7` e `5`, e a 21 como a 22.

### Os qualificadores das opções

O arquivo `MP` de 23/12/2026 traz os das fórmulas 60 (`0`, `1`, `2`, `4`), 61 e 65 (`0`, `1`, `4`) e 69 (`0`,
`1`, `3`, `4`).

**Leitura do pacote:** ele não traz grupo nas fórmulas **62** e **64**. O pacote usa o número que cada termo tem
nas outras: `0`, `1` e `4` na 62, e `0`, `1`, `2` e `4` na 64. O conjunto tem que ser exatamente esse: outro
levanta `ValueError`, que diz quais são esperados.

A fórmula **70** segue recusada: nenhum contrato desse arquivo a usa, então ninguém precisa dela e nada poderia
conferi-la.

### Na fórmula 15, `v` é o fator de carrego e `s` é o índice à vista

**O documento:** chama `v` de valor da curva forward e `s` de spread.

**Leitura:** o produto `v × s` não muda, mas o que cada fator da B3 guarda muda o que se passa em
`Scenarios`. O qualificador `7` é a curva `FCISP`, uma taxa que o chamador transforma em fator, e o `5`
é o `ISPSP`, o nível do índice. Os dois têm que ser positivos.

**Evidência:** `7378,44 × (1 + 0,0403 × 86 / 360)` = 7449,47, e o preço do `ISPH27` é 7449,5.

### Zero e sinal trocado são recusados

Um termo zero ou negativo pode dar uma margem zero ou de sinal errado, sem aviso.

| Termo | Regra |
|-------|-------|
| `1`, `2`, `3`, `5`, `6`, `8` | sempre positivo |
| `0` | positivo nas fórmulas 1, 2, 3, 5, 7, 8, 9, 17, 21 e 22 |
| `7` | positivo nas fórmulas 12, 15 e 21; na 22 não pode ser negativo, e zero vira o valor mínimo |
| `9` e `10` (índices) | não negativo hoje e positivo de D+1 em diante |

**O que nenhum documento diz:** quais termos recusar. O documento só trata o índice e o `v` iguais a
zero. Um índice zero depois de hoje apagaria a correção do dia, por isso é recusado.

**Limite:** o `v` das fórmulas 10, 11 e 20 aceita qualquer sinal.

**O `S` das fórmulas 1 e 8:** é o preço de um ativo ou o nível de um índice. No arquivo `CN` de 23/12/2026,
os 49 fatores que o `MP` usa nelas (o dólar na 1, índices e ações na 8) têm todos o menor nível positivo.

**Como conferir:** `test_level_that_would_hide_an_error_raises`, em
[`test_market_risk.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_market_risk.py).

### O fator de um dia das fórmulas 23 e 24 é o qualificador `-1`

**O documento:** o ajuste usa `(1 + i_ov)`, "Taxa de juros de 1 dia [overnight]", [Fórmulas 1.22, seção 2.2 i e j, p. 7-8](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=7).
O arquivo [`MP` de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=MP261223.zip) não dá
qualificador a essa taxa: os grupos têm só o `1` (`ESTR`, `SFR` ou `FTIE`), o `3` e o `8`.

**Escolha do pacote:** o contrato nomeia o cenário dela em `risk_factors[-1]`. O número é negativo para não
colidir com um da B3. O valor é um **fator**, como as outras taxas do pacote.

**Que fator passar (leitura, medida):** o que cobre os **dias corridos desde a sessão anterior**,
`1 + r × dias / 360`, com `r` o primeiro vértice da curva no dia. Depois de 23/12/2026 o D+1 é 28/12, e
são 5 dias. Passando o fator de um dia só, a margem de 23 e 24 saiu até 10% **menor** que a da B3, sem
aviso. Veja [Validação](validation.md#formulas-9-11-15-16-18-20-22-23-e-24-um-contrato-de-cada).

**Trava:** o fator tem que ficar entre 0,99 e 1,01. Sem ela, uma taxa (`0,0244`) ou um fator anual
(`1,0244`) mudariam a margem sem aviso. Os limites são escolha do pacote.

**Descartado:** ler o primeiro vértice da curva do qualificador `1`, porque o pacote não recebe curvas, e sim
o fator de cada prazo. E levantar `UncoveredPositionError`, porque o documento define a fórmula por inteiro.

**Como conferir:** `test_overnight_that_is_not_a_factor_of_one_day_raises`, em
[`test_market_risk.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_market_risk.py).

### As taxas de câmbio das fórmulas 23 e 24 vêm dos qualificadores `3` e `8`

**O documento:** `H1` são reais por dólar, `H2` dólares por moeda do contrato e `H3` moeda do contrato por
dólar.

**Leitura:** a 23 multiplica os fatores `3` e `8`, e a 24 divide o `3` pelo `8`. Na 23 a ordem não importa:
no grupo do `SOFR` o `3` é o fator `NOSHOX1X`, que vale 1, e o `8` é o `DOLAR`; no do `ESTR` o `3` é o
`DOLAR` e o `8` o `DOL_E`. Na 24 o `3` é o `DOLAR` (5,6478) e o `8` o `DOL_M` (19,8965 pesos por dólar).

### O contrato diz se o swap já começou a valorizar

**O documento:** as fórmulas 13 e 18 têm um ramo para `T0 < 0` (já começou) e outro para `T0 >= 0` (ainda
não), [Fórmulas 1.22, seção 2.2 l, p. 8-9](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=8) e [Fórmulas 1.22, seção 2.2 n, p. 10-11](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=10).

**Escolha do pacote:** `Future.start` diz o ramo: `AccrualStarted()` ou `AccrualPending(...)`. Sem ele, o
valor é `None` e a fórmula levanta `UncoveredPositionError`. **Descartado:** um ramo por omissão, que daria
uma margem errada sem aviso.

**Como se conta `T0`:** o documento o conta em "dias de saque", dias úteis da taxa, **inclusive os dias sem
pregão**. O dia `t` dos cenários é o `t`-ésimo **pregão** da B3. Os dois não se subtraem: o pacote nunca tira
`t` de um prazo. Por isso `T0` não é um campo. Os cenários trazem, para cada dia, o fator para o prazo até o
início (`risk_factors[-2]` e `[-3]`), calculado por quem chama, e `AccrualPending.sessions_to_start` conta em
**pregões** quanto falta para o início.

**Início dentro dos dias dos cenários:** se `sessions_to_start` é menor que esse número de dias, o contrato
muda de ramo no meio do encerramento, e nenhuma fórmula cobre o dia da troca. Levanta
`UncoveredPositionError`.

**Como conferir:** os testes `test_swap_*` e `test_accrual_that_starts_inside_the_scenarios_raises`, em
[`test_market_risk.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_market_risk.py).

### O "primeiro dia do encerramento" da fórmula 18 é D+1

**O documento:** com `T0 >= 0`, a 18 paga o valor inteiro "se Data-Atual = Primeiro dia do encerramento", e a
variação do valor nos outros dias, [Fórmulas 1.22, seção 2.2 n, p. 10](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=10).

**Leitura:** o primeiro dia é D+1, o primeiro que tem fluxo no pacote. O valor de D+0 não é subtraído.

### A fórmula 13 multiplica o índice mais uma vez

**O documento:** com `T0 < 0`, o ajuste da 13 é a diferença entre parênteses **vezes `S_t / S_t−1`**, além do
`S_t / S_t−1` que já corrige o dia anterior, [Fórmulas 1.22, seção 2.2 l, p. 8](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=8). A 18, ao lado, não tem o segundo.

**Escolha:** calcular como está impresso. **Não se sabe** se é um erro do documento, e nenhum contrato usa a
13 em 23/12/2026 para conferir.

### Os qualificadores das fórmulas 13 e 18

**O documento:** dá os termos, e não os números.

**Escolha:** os da 18 vêm do arquivo [`MP`](https://www.b3.com.br/pesquisapregao/download?filelist=MP261223.zip):
`0` cupom, `3` câmbio, `5` spread, `9` índice DI e `10` índice do spread. A 13 não tem grupo no arquivo: usa
`0`, `3` e `9` (**inferidos**). Os fatores para o prazo até o início, `c_t0` e `s_t0`, não têm número da B3:
o pacote usa `-2` e `-3`, negativos para não colidir.

### O `auction_factor` até 0,5 é recusado

**O documento:** pede o cupom do leilão como fator, e não dá limites.

**Escolha:** recusar um fator até `0.5` com `ValueError`. **Leitura do pacote.**

**Por quê:** uma taxa passada no lugar (`0.05` no lugar de `1.05`) faz `1 / c_start` valer 20 e muda a
margem sem aviso. Um fator de 0,5 pediria um cupom vezes prazo de -50%.

**Descartado:** um teto, porque um prazo longo leva o fator bem acima de 1. Um valor em percentual, como
`5`, continua aceito.

**Como conferir:** `test_auction_factor_that_is_not_a_factor_raises`.

### O que fica sem cálculo entre as fórmulas 13, 14, 18 e 19

Acompanhado em [#39](https://github.com/guilhermegor/purecore-b3/issues/39).

| Fórmula | O que impede |
|---------|--------------|
| 13 com `T0 >= 0` | o documento dá só o **valor** do dia `t`, sem separar o primeiro dia dos outros como faz na 18, [Fórmulas 1.22, seção 2.2 l, p. 8](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=8). Pagar o valor todo dia somaria várias vezes o mesmo dinheiro |
| 14 (índice S&P) | nenhuma fórmula na versão 1.22, [Fórmulas 1.22, seção 2.2, p. 4-15](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=4) |
| 19 (termo de metais) | o documento dá o **valor** `P_M`, e não o fluxo de cada dia, [Fórmulas 1.22, seção 2.2 v, p. 14](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=14). Nem ele nem o Manual dizem como o encerramento o transforma em fluxo |

**Descartado:** supor para a 13 a mesma regra da 18. É provável, e nenhum documento diz.

### As fórmulas 2, 3, 5 e 7 são calculadas apesar da diferença de preço

**O que se viu:** o preço calculado com os níveis do arquivo `CN` difere do preço de referência do
arquivo `MT`, de 0,08% a 1,0%. Veja [Validação](validation.md#preco-de-cada-formula-contra-o-arquivo-mt).

**Escolha:** calcular, porque a fórmula é a do documento e a margem confere.

**Por quê:** em um contrato de cada fórmula, comprado e vendido, a margem do pacote fica a no máximo 0,047%
da B3, dentro do que as casas publicadas explicam, [Validação](validation.md#formulas-2-3-5-e-7-um-contrato-de-cada).
A diferença de preço continua sem causa conhecida, e não muda essa conta.

**Descartado:** levantar `UncoveredPositionError`.

**Como conferir:** a tabela e os passos em [Validação](validation.md#formulas-2-3-5-e-7-um-contrato-de-cada).

### As fórmulas cobertas são iguais nas versões 1.19 e 1.22

**O que se fez:** as fórmulas de risco (p. 4-16) e de apreçamento (p. 33-38) da
[versão 1.22](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=4), de dezembro de 2026, foram lidas como páginas e comparadas com o código.

**Resultado:** 1, 2, 3, 5 a 12, 15 a 17 e 20 a 22 não mudaram. A fórmula 4 (ouro) saiu, na parte de
risco e na de apreçamento.

**Escolha:** retirar a 4. Um contrato com ela levanta `UncoveredPositionError`.

**Por quê:** a [versão 1.22](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=4), a atual, não a define, e os arquivos `MP` de 18, 21, 22 e 23
de dezembro de 2026 não têm contrato com ela. Os futuros de ouro usam a fórmula 11. As versões 0.1.0, 0.1.1 e
0.1.2 do pacote calculavam a 4, e a 0.2.0 a retirou, como mudança incompatível. A conferência, com os números, está no
[#27](https://github.com/guilhermegor/purecore-b3/issues/27#issuecomment-8148586527).

**Descartado:** manter a fórmula da 1.19, que calcularia um contrato que a B3 não mapeia mais.

**Como conferir:** `test_formula_without_coverage_raises`, em
[`test_market_risk.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_market_risk.py),
e a coluna da fórmula do arquivo [`MP`](https://www.b3.com.br/pesquisapregao/download?filelist=MP261223.zip).

### Garantia em dinheiro, ações ou cotas de ETF de renda fixa

**Por quê:** um valor de mercado não pode passar como dinheiro. Um `Decimal` em `collateral` é só dinheiro em
reais, e um ativo entra pela quantidade em `Collateral.assets`, com o preço dos cenários. Não há campo para o
valor de um ativo.

**Ilíquida sem `liquidity`:** o `VRL` é zero, então o valor todo é excesso e o valor contado da garantia é
zero. `LiquidityLimit` informa o `VRL` quando nenhuma posição é elegível.

**Fator independente:** mesmo com valor contado zero, a venda da garantia entra na exposição do fator, e por
isso pode mudar o preço das posições e reduzir a margem. O Manual conta a "exposição do conjunto de garantias e
posições nos demais instrumentos", pela quantidade que a estratégia compra ou vende,
[Manual, seção 7.10.2.1, p. 363](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=363). Medido: 100 ações ilíquidas depositadas e 50 vendidas de outro ativo do mesmo fator, com
envelope de 8 a 12 e venda a 1, dão chamada de 350, contra 550 sem o depósito. Com as mesmas 100 ações líquidas, o saldo passa de −550 a 450: 800
da venda da garantia e mais 200 porque as 50 passam a ser compradas a 8, e não a 12. Teste:
`test_liquid_collateral_can_move_the_balance_by_more_than_its_sale`.

**Venda coberta e empréstimo coberto:** o ativo separado como cobertura não é garantia. Não o conte de novo em
`Collateral.assets`, ou ele reduz a margem duas vezes, sem aviso.

**Qual ativo é ilíquido:** `liquid` não tem valor padrão. A B3 divulga a lista das garantias líquidas e
ilíquidas, [Manual, seção 6.3.5, p. 200](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=200).

**Mesmo ativo com entrega:** se alguma posição no ativo depositado tem que entregá-lo (venda, empréstimo
tomado, termo vendido), o pacote levanta `UncoveredPositionError`. O trecho sobre o limite comum só fala de
vendas, [Manual, seção 7.4.2.5, p. 299](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=299), e nenhuma página diz se a garantia entrega o ativo ou se é vendida e o
ativo recomprado.

**Limites de depósito:** a B3 dá valor nulo ao que excede os limites da seção 6.3, que não estão nos arquivos
públicos. Informe só a quantidade aceita: informar mais reduz a margem sem aviso.

**Não coberto:** títulos, moedas e os demais ativos aceitos em garantia.

**Como conferir:** [`test_core0_collateral.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0_collateral.py).

### `PT_SemGar` é a perda transitória das posições sozinhas

**O documento:** define `PT_SemGar` como a perda transitória "de todas as posições, excluindo-se as
garantias", [Manual, seção 7.7.1, p. 345](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=345). No exemplo da [p. 346](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=346) imprime −207.974 para ela.
Pelos fluxos do próprio exemplo, sem a garantia de 139.896, a equação 7.9 dá −68.078. O número impresso é
o pior fluxo das posições (−271.040) menos a perda permanente **com** garantia (−63.066).

**Escolha:** seguir a definição. Ela nunca dá um recurso maior que a outra conta, então a margem nunca sai
menor por causa dessa dúvida. No exemplo as duas dão RL de 30.000.

**Como conferir:** `test_resource_of_the_manual_is_the_limit`, em [`test_losses.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_losses.py).

### Um só grupo elegível, informado por quem chama

**O documento:** a lista de instrumentos elegíveis fica na tabela de parâmetros do modelo de risco, e há um
grupo por conjunto de posições, sem compensação entre grupos, [Manual, seção 7.6.5.1, p. 339](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=339). A equação 7.14
mostra um grupo, e não diz como somar o recurso de vários. A
[tabela publicada](https://www.b3.com.br/data/files/D8/42/26/36/88C76910B57CA369AC094EA8/Parametros_PT.pdf),
criada em 25/04/2025 e conferida em 27 e 28/12/2026, não traz a lista de grupos. O Manual diz que ela está nessa tabela
([Manual, seção 7.4.2.7, p. 318](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=318) e [Manual, seção 7.6.5.1, p. 339](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=339)). O documento de fórmulas 1.22, de dezembro de 2026, também não a traz.
Foram lidos o Manual de 06/07/2026 e esses dois documentos.

A equação 7.14 é escrita para um grupo `GN`, e nenhuma página procurada diz como repartir o `VRL` entre
vários, ou se os recursos se somam.

**Escolha:** `LiquidityResource` descreve um grupo, e não há como informar outro. Com `liquidity=None`, nenhum recurso é usado,
que é a leitura que pode aumentar a margem. Não ter posição elegível é outra coisa: um `LiquidityLimit` informa
o `VRL` sem grupo, a garantia ilíquida conta até ele, e as posições não usam nada.

**Cuidado:** o pacote não confere se o contrato é mesmo elegível. Marcar um contrato que não é reduz a
margem sem aviso. Para futuros de moeda, a B3 escreve que "Posições em futuros de moedas e dinheiro não
geram recurso de liquidez" ([Nota técnica, seção 3, p. 11](https://www.b3.com.br/data/files/8B/77/54/7D/60A4C810DC9DE3C8AC094EA8/NotaTecnica_AlavancagemFI.pdf#page=11)). O Manual, por outro lado, diz
que posições com encerramento otimizado podem se tornar elegíveis, [p. 318](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=318), por isso o
pacote não recusa nenhuma fórmula.

**Recusado:** um símbolo em `eligible` sem posição levanta `ValueError`, para que um erro de digitação não
tire o recurso em silêncio.

### Sem perda em vários cenários, vale o menor saldo

**O documento:** o saldo é o do cenário que gera a pior perda agregada, [Manual, seção 7.7, p. 344](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=344). Quando a
garantia cobre tudo, a perda é zero em todos, e ele não diz qual escolher.

**Leitura:** o que o mesmo trecho chama de "pior saldo de garantias": o menor. Vale também entre as duas
carteiras da subcarteira. Sem garantia, todos os empatados têm saldo zero, e o resultado é o mesmo de antes.

**Perdas iguais com 8 casas:** a mesma leitura vale quando a perda não é zero. O saldo do desempate mantém 10
casas, porque uma garantia com mais de 8 casas pode transformar uma diferença menor em um centavo. Diferenças
abaixo de 1e-10 contam como ruído do `float64`, e vale o primeiro cenário.

**Como conferir:** `test_among_scenarios_with_no_loss_the_smallest_balance_is_the_worst`,
`test_order_of_the_scenarios_does_not_hide_a_cent`,
`test_equal_loss_of_two_portfolios_gives_the_smallest_balance` e
`test_balance_with_no_loss_comes_from_the_portfolio_with_least_excess`.

### Com recurso de liquidez e valores muito altos, a chamada pode sair um centavo menor

**Escolha (dono do pacote, 31/12/2026):** os fluxos, o teto recuperável do recurso de liquidez e a ordem dos
cenários ficam em `float64`. Perto de R$ 1 bilhão, o `float64` só distingue valores a cerca de 0,0000001 um do
outro, e isso basta para mudar um resultado que esteja na borda de um centavo.

**Exemplos**, um contrato de fórmula 10 com multiplicador 1, elegível ao recurso e sem garantia. A chamada certa é
0,01, e o pacote devolve 0,00:

| Onde | Preços, a partir de hoje | Primeiro dia | Limite do recurso |
|------|--------------------------|--------------|-------------------|
| teto do recurso | `[0, -1e9, 0, -0.01, -0.01]` | D+3 | 1.000.000.000 |
| ordem dos cenários | `[0, -1e9, 0, 0]` e `[0, -0.009999994, -0.009999994, -0.009999994]` | D+2 | 999.999.999,99 |

**Medido:** trocando 1e9 por 1e5, 1e6, 1e7, 1e8 e 1e10, os dois casos dão 0,01. São exemplos feitos para cair na
borda, e não uma prova de que outros valores estejam livres do erro.

**Descartado:** calcular em `Decimal` o teto e os cenários quase empatados. Seria mais código no núcleo e mais
lento quando muitos cenários empatam, e os fluxos, que entram em `float64`, continuariam com o mesmo limite.

**Como conferir:** chamar `calculate_balance` com as linhas da tabela.

### As operações são refeitas dia a dia, a partir da data em que liquidam

**O documento:** manda comprar o pior déficit e vender o mínimo do superávit, [Manual, seção 7.4.2.6, p. 310](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=310). Ele
não diz como repartir isso quando passa do limite diário.

**Leitura:** em cada dia, a partir de D+2, o pacote compra o pior déficit e vende o superávit, os dois
contados do dia em que a operação liquidaria, até o limite. Sem limite, dá as mesmas operações do exemplo da
[p. 311](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=311). Um déficit que se resolve antes de uma compra poder liquidar não gera compra.

**Como conferir:** `test_trades_of_the_manual_example_of_five_steps`.

### Entregas atrasadas saem na ordem em que venceram

**O documento:** não diz a ordem. **Leitura:** a mais antiga primeiro. Venda e devolução de empréstimo que
vencem no mesmo dia e só podem ser entregues em parte levantam `UncoveredPositionError`, porque cada uma
movimenta um valor diferente. As vendas do mesmo dia se somam ao preço médio, [Manual, seção 7.4.2.6, p. 307](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=307).

### O principal do empréstimo é lançado uma vez

**O documento:** lança o principal no dia da falha e o devolve no retorno. As figuras 7.50a e 7.50b, com mais
de um dia de atraso, mostram um só lançamento, pelo preço do dia anterior à primeira falha,
[Manual, seção 7.4.2.4, p. 289](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=289). O pacote segue as figuras.

### Cada termo vendido longo é provisionado sozinho

**O documento:** mostra a provisão da diferença de "uma posição vendida a termo" quando negativa,
[Manual, seção 7.4.2.4, p. 286](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=286). A compensação por preço médio é descrita para o que liquida na mesma data à vista e em
posições de falha, [Manual, seção 7.4.2.6, p. 306](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=306), e não para termos.

**Leitura:** o ganho de um termo não paga o déficit de outro, mesmo com o mesmo vencimento. **Descartado:**
compensar pelo preço médio, que reduz a margem sem texto que autorize. Com preços iguais, separar ou somar dá o
mesmo número.

**Como conferir:** `test_long_forward_sales_are_provisioned_one_by_one`, e o simulador da B3 com dois termos de
preços diferentes ([#4](https://github.com/guilhermegor/purecore-b3/issues/4)).

### O limite diário da compra a termo é separado do limite da compra à vista

**O documento:** o limite de liquidez diária é "para cada instrumento ou operação estruturada",
[Manual, seção 7.4.1, p. 253](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=253), e a cobertura do termo vendido pode ser feita "no mercado a termo", [Manual, seção 7.4.2.4, p. 285](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=285).

**Leitura:** termo e à vista são instrumentos diferentes, e cada um tem o seu limite. O pacote usa o mesmo número,
`Asset.daily_liquidity_limit`, para os dois, porque não há outro campo para o do termo. Os termos vendidos do
mesmo ativo dividem o limite entre si. **Descartado:** um limite comum, que recusaria o caso em que à vista e
termo somados passam do número.

**Como conferir:** no simulador, um termo vendido longo junto de uma venda à vista que use o limite inteiro.

### O fator de juros do termo não pode ser independente nem de um conjunto

**Leitura:** o termo não tem como declarar como o seu fator de juros é medido. Se um futuro declara o mesmo fator
como independente ou em um conjunto, o cálculo levanta `UncoveredPositionError`, como acontece entre dois futuros
que discordam. **Descartado:** usar o nível do cenário para o termo e o envelope ou o conjunto para o futuro.

**Como conferir:** `test_interest_factor_that_a_future_declares_raises`.

### Recompra: o preço é o da véspera da liquidação

**O documento:** o texto diz preço `P4` "simulado nos cenários de risco em D+3", [Manual, seção 7.4.2.2, p. 279](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=279). A figura
7.37a usa `P3`, e o capítulo 3 usa o fechamento de três dias depois da última falha, com a reversão no quarto,
[Manual, seção 3.4, p. 82](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=82).

**Leitura:** o preço do dia anterior à liquidação, como nas figuras. O `P4` do texto não bate com o "em D+3" da
mesma frase. **Descartado:** o preço do dia da liquidação.

**Qual dá a margem maior:** nenhum dos dois sempre. Se o preço do cenário sobe do terceiro para o quarto dia, o
`P4` daria margem maior; se cai, o `P3` dá. Vale o mesmo para o ETF, entre o dia 1 e o dia 2.

**Quem chama informa** os dois preços médios da ordem de recompra e o dia da liquidação da reversão. O pacote
calcula a reversão, e não a execução da ordem pelo credor antes dela, cujo preço não é conhecido. O débito do
principal lançado no dia do registro da recompra já está no saldo desse dia, e não entra.

**Limites conhecidos:** a margem pode sair **menor** que a da B3 em três casos: a ordem executada antes pelo
credor, o principal que ainda não estivesse no saldo, e a B3 usar o `P4` do texto com o preço subindo no dia da
liquidação.

**Subcarteira 1:** uma recompra que liquida em D+1 sai do segundo cálculo, como toda posição a liquidar em D+1,
[Manual, seção 7.6.7, p. 341](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=341) e [Manual, seção 7.7.3, p. 348](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=348). O cálculo com a carteira inteira mantém o débito, e o pior dos
dois é o resultado.

### O que o encerramento de ativos ainda recusa

- ativo que não fecha até D+T, pelo limite diário ou por um horizonte curto
- termo vendido sem cobertura, depois de D+T, em quantidade acima do limite diário: a figura 7.47 mostra uma
  só compra a termo
- recompra de um ativo de fator independente: ela não negocia nada, então não há exposição que escolha
  uma ponta do envelope
- recompra que liquida depois do último dia dos cenários: o dia da liquidação não tem coluna de fluxo de caixa

### A subcarteira 1 é aplicada como o texto manda, mesmo quando pesa muito

**O documento:** o segundo cálculo desconsidera tudo o que liquida em D+1, [Manual, seção 7.6.7, p. 341](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=341). No
portfólio da [Manual, seção 7.4.2.6 (a), p. 300](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=300), isso tira os 31.000 ativos que voltam de empréstimo e a venda de
18.200, e as duas compras ficam para pagar: a margem passa de R$ 13.080 (carteira inteira, o número do
Manual) para R$ 361.496.

**Escolha:** seguir o texto. O exemplo do Manual é o da estratégia de encerramento, e não mostra o cálculo de
risco completo. **A conferir no simulador** ([#4](https://github.com/guilhermegor/purecore-b3/issues/4)).

**Como conferir:** `test_manual_portfolio_is_measured_without_what_settles_on_the_first_day`.

### Compra já liquidada não participa de nada

**Por quê:** a ação paga não exige margem (decisão do dono do projeto,
[#13](https://github.com/guilhermegor/purecore-b3/issues/13)). Ela também não serve para entregar outra venda:
para isso a venda tem que ser marcada como coberta. **Descartado:** usar a ação em custódia para cobrir
vendas em silêncio, o que reduziria a margem sem que ninguém tivesse separado o ativo.

A operação liquidada também não declara fator nem conjunto ao resto da carteira. O cenário do preço do ativo
continua exigido, e o envelope, se o fator for independente. Uma operação liquidada com `settlement_day` levanta
`ValueError`: uma marca errada tiraria a margem inteira.

`settled` não tem valor padrão, e uma operação não liquidada sem preço ou sem dia levanta `ValueError`, para
que nenhuma margem zero apareça por omissão.

**Cuidado:** a margem `preço pago − pior preço de venda` só vale quando o recurso de liquidez cobre a venda
inteira. Sem `LiquidityResource`, a margem é o valor todo da compra.

### Proventos do ativo tomado emprestado

**O documento:** o fluxo em dinheiro do evento é um débito da posição tomadora, na data do pagamento ou em D+T,
[Manual, seção 7.4.2.4, p. 294](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=294).

**Leitura:** o tomador coberto também deve o provento: a cobertura separa o ativo, não o dinheiro. O valor por
unidade é o que o tomador deve, informado por quem chama; o pacote não calcula imposto. Um evento em ativo
(desdobramento, grupamento) só pode ser informado depois de concluído: veja abaixo.

**Subcarteira 1:** o segundo cálculo desconsidera "as posições a liquidar em D+1",
[Manual, seção 7.6.7, p. 341](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=341), e não fala dos proventos. **Leitura:** um empréstimo que vence depois continua nos dois cálculos
com todos os proventos, inclusive o de D+1. Um empréstimo que vence em D+1 sai do segundo cálculo, e com ele o
provento de D+1; um provento posterior continua, porque a devolução do ativo não o paga. **Descartado:** tirar o
provento posterior junto com o empréstimo, que pode deixar a margem menor que a da B3. Teste:
`test_payment_in_the_calculation_without_what_settles_on_the_first_day`.

**Evento em ativo (desdobramento, grupamento, bonificação em ações):** um evento com data futura não é modelado.
Informe `quantity` só de um evento já concluído, com preços e cenários na mesma base. A B3 reflete o ajuste das
garantias em D+3 do evento, [Manual, seção 6.7.2, p. 247](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=247). Ajustar antes multiplica a quantidade com o preço antigo: numa compra, o
encerramento conta um dinheiro que não vai receber, e a margem sai **menor** que a da B3; num ativo tomado, sai
maior.

**Datas:** o débito fica no dia do pagamento, ou em D+T, mesmo que o encerramento devolva o ativo antes, e mesmo
que o pagamento seja depois do vencimento do empréstimo. Um pagamento em D+0 (`days_to_payment=0`) levanta
`ValueError`: o trecho projeta o débito no processo de encerramento, que começa em D+1, e um provento de hoje já
está no saldo do dia.

**Descartado:** exigir que todo empréstimo declare os proventos. Quebraria quem já usa `Loan`, e o pacote não
teria como conferir uma lista vazia.

**Doador:** o trecho fala da posição tomadora. `payments` em um empréstimo doado levanta `ValueError`.

**Como conferir:** `test_covered_borrower_still_owes_the_payment`.

### Renda fixa privada: o que a seção 7.4.2.3 não diz

**O que a seção diz:** uma operação à vista a liquidar em D+1 é encerrada pela operação contrária, na mesma
quantidade, ao preço do cenário, com um fluxo em D+1
([Manual, seção 7.4.2.3, p. 280-281](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=280)).

**Leituras do pacote:**

- as operações de um mesmo título se compensam, cada uma com o seu preço;
- o preço é em reais por unidade, e não em percentual do valor de face;
- a quantidade líquida acima de `daily_liquidity_limit` levanta erro: a seção não diz como dividir em dias;
- fator ou conjunto independente levanta erro: o pacote ainda não faz a busca própria deles para o título;
- o recurso de liquidez nunca se aplica ao título: a lista da p. 353 não inclui renda fixa privada. O símbolo
  de um título em `eligible` levanta erro, em vez de ser ignorado;
- falha de entrega não é coberta, e não há como informá-la: não a passe como `BondTrade`.

**O que foi rejeitado:** descrever o título como `Asset`. A recompra sairia em D+1 e liquidaria em D+2, e o crédito
da venda em D+1 poderia compensar outro débito, com margem **menor** que a da figura 7.38.

**Como conferir:** `test_one_flow_on_the_first_day` e `test_uncovered_trade_raises`, em
[`test_core0_bonds.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0_bonds.py).
Nenhum número foi comparado com o simulador da B3.

### Empréstimo: taxa e cupom entram por quem chama

**O que as figuras não mostram:** nenhum fluxo de taxa de empréstimo nem de cupom. O Manual de Procedimentos
Operacionais de 10/11/2026 faz o tomador pagar a remuneração do contrato na liquidação
([MPO 10/11/2026, seção 7.6.4](https://www.b3.com.br/data/files/23/04/ED/06/335C1A108E6A2C1AAC094EA8/MPO%20da%20Camara%20B3.pdf#page=191)) e o cupom de renda fixa pública na data do pagamento
([MPO 10/11/2026, seção 7.9.7](https://www.b3.com.br/data/files/23/04/ED/06/335C1A108E6A2C1AAC094EA8/MPO%20da%20Camara%20B3.pdf#page=271)).

**Leitura:** os dois entram em `Loan.payments`, em ações, cotas de ETF e títulos públicos. **Deixar qualquer um de
fora dá uma margem que pode ficar menor que a da B3**, sem erro. O que o doador receberia não é creditado, e a
margem não fica menor por isso.

**Não modeladas:** as multas por falha de entrega. Se a B3 as contar no risco, a margem sai **menor**.

### Renda fixa pública: o que o texto não diz

- a [p. 336 do Manual 30/11/2026](https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=336) escreve "renda fixa pública ou cotas de ETF de renda fixa" para o prazo de 4 dias, e o item anterior dá 1
  dia às cotas: o pacote usa 4 dias para os títulos, como a figura 7.58;
- o tomador que não pode ser chamado a devolver está na lista da [p. 333](https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=333) e não tem texto de projeção: vale o menor
  entre o vencimento e D+T, como em ações;
- fator ou conjunto independente levanta erro;
- um título em `eligible` levanta erro, e a margem nunca usa o recurso de liquidez para ele.

**Como conferir:** [`test_core0_public_bonds.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0_public_bonds.py).

### Compromissadas: o que o pacote lê e o que recusa

**Leitura:** o Manual de Administração de Risco não define o `P` das figuras 7.61 e 7.62 nem aponta para outro
documento. O pacote o lê como o "valor corrigido da operação" do Manual de Procedimentos Operacionais de
10/11/2026 ([seção 7.7.4, p. 206](https://www.b3.com.br/data/files/23/04/ED/06/335C1A108E6A2C1AAC094EA8/MPO%20da%20Camara%20B3.pdf#page=206); a taxa do contrato corrige o valor inicial,
[p. 95](https://www.b3.com.br/data/files/23/04/ED/06/335C1A108E6A2C1AAC094EA8/MPO%20da%20Camara%20B3.pdf#page=95)). Quem chama informa o valor por unidade, corrigido até D+6 ou até o vencimento.

**Recusado, ou não coberto:**

- falha de entrega do título na revenda levanta erro: o texto só tem regra própria para o empréstimo. Vale para
  a carteira inteira e para cada subcarteira calculada, e alcança também a devolução atrasada de um empréstimo
  do mesmo título;
- compromissada pós-fixada não é coberta: nada diz como projetar o indexador. O pacote não a distingue de uma
  pré-fixada, então **não a passe**;
- compromissada de título privado ou de ação não tem seção de encerramento;
- os emolumentos liquidam com o valor e o pacote não os calcula: a recompra pode somá-los a `price`, e a revenda
  informá-los em `payments`. Se faltarem, a margem pode sair **menor**;
- a revenda coberta não gera fluxo do título nem de `price`, porque o Manual a desconsidera (p. 325). Os
  `payments` dela continuam debitados: **leitura do pacote**. O texto nada diz do cupom, que o Manual de
  Procedimentos cobra do comprador, e o débito dá a margem maior;
- um cupom não informado em `Repo.payments`, na revenda, deixa a margem **menor**;
- o Manual de Procedimentos conta os dias "em que há reserva bancária", e o pacote conta os dias dos cenários.

**Como conferir:** [`test_core0_repos.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0_repos.py).

### O que falta nas posições em ativos

| Não coberto | O que acontece |
|-------------|----------------|
| compromissada pós-fixada ou de ativo que não é título público, empréstimo de renda fixa privada, renda fixa pública à vista, a termo ou em garantia | não há como informar; não descreva um título como `Asset` nem passe uma pós-fixada como `Repo` |
| falha de entrega em uma compromissada | levanta `UncoveredPositionError` |
| taxa de empréstimo ou cupom não informados em `Loan.payments` | o pacote não tem como notar, e a margem pode sair **menor** que a da B3 |
| multas por falha de entrega | não são modeladas |
| título público com fator ou conjunto independente, ou em `eligible` | levanta `UncoveredPositionError` |
| falha de entrega de renda fixa privada | não é coberta; não a passe como `BondTrade`, porque o pacote não a distingue de uma operação |
| renda fixa privada com quantidade acima do limite diário, ou fator ou conjunto independente | levanta `UncoveredPositionError` |
| evento corporativo não informado em `Loan.payments` | o pacote não tem como notar, e a margem sai **menor** que a da B3 |
| provento recebido pelo doador | não há como informar; o crédito não entra, e a margem não fica menor por isso |
| recompra de renda fixa privada ou pública (cotas de ETF são cobertas) | não há como informar |
| recompra de um ativo de fator independente, ou que liquida depois do último dia | levanta `UncoveredPositionError` |
| entrega de um ativo que também está em garantia | levanta `UncoveredPositionError` |
| empréstimo doado que volta direto para uma carteira de garantias | levanta `UncoveredPositionError` |
| ativo doado que só serve a um empréstimo tomado que vence depois de D+T | levanta `UncoveredPositionError` |
| ativo que não fecha até D+T pelo limite diário ou pelo horizonte | levanta `UncoveredPositionError` |
| venda e devolução de empréstimo no mesmo dia, entregues só em parte | levanta `UncoveredPositionError` |
| termo vendido sem cobertura, depois de D+T, acima do limite diário | levanta `UncoveredPositionError` |

### Duas convenções de sinal no arquivo `MT`

**O que nenhum documento diz:** o layout não explica o sinal das colunas.

**Leitura:** em futuros e opções o número é uma perda, zero ou negativa, e a coluna comprada de uma opção é sempre 0; em ações, units, ETFs e BDRs é o
valor de liquidação no pior cenário, zero ou positivo, com a coluna comprada nunca acima da vendida. Sinais
fora disso levantam `UncoveredPositionError`. A classe vem de quem chama, e nunca do sinal ou do código.

**Evidência:** no [`MT` de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=MT261223.zip), dia 2, não há linha com um lado positivo e o outro negativo, nem
linha com os dois lados positivos e o comprado acima do vendido. Exemplos: `DI1F29` −3334,305 / −2739,6157;
`PETRA469W4` 0 / −6,5292; `BOVA11` 135,0458 / 194,3342.

**Como conferir:** `test_signs_of_another_convention_raise`, em [`test_unit_margin.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_unit_margin.py).

### Zero nos dois lados não é margem zero

**Escolha:** um registro com 0 nas colunas comprada e vendida levanta `UncoveredPositionError`. A exceção é a
margem requerida que não lê o arquivo: opção comprada (0), ação liquidada (0) e compra não liquidada sem
recurso de liquidez (o preço de compra).

**Contagem**, no `MT261223`, prazo 2, com a classe tirada do cadastro de instrumentos da B3 pelo código:

| Classe | Linhas com 0 e 0 |
|---|---|
| Ação, unit, ETF, BDR | nenhuma |
| Futuro | 5, como `BITZ26`, `BTCZ26`, `GLDZ26` e `ETRZ26` |
| Opção (e códigos de opção sem cadastro) | 7.976 |

Somando todos os prazos, são 124.922 linhas no dia 23/12; em 18, 21 e 22/12 são 130.088, 136.432 e 144.365.

**Por que o zero não é um valor calculado:** nas opções sobre futuro de dólar são 4.648 de 4.664 linhas, e há
opções com preço de referência alto, como uma venda de `IBOV` a 5.921, com 0 dos dois lados. Vender uma opção
assim tem risco. Em ações, onde o zero nunca aparece, ele só pode ser um registro sem valor.

**Limite:** a leitura de que o zero significa "não calculado" não está em documento da B3.

### Valor no pior cenário além do preço de referência

**Escolha:** na perda, levanta `UncoveredPositionError` a ação comprada com `long_value` acima do preço de
referência, e a tomada em empréstimo com `short_value` abaixo dele. Antes o resultado era 0, sem aviso.

**Contagem**, ações e ETFs, prazo 2, classe do cadastro da B3:

| Sessão | Comprada acima da referência | Vendida abaixo da referência |
|---|---|---|
| 18/12/2026 | 126 | 380 |
| 21/12/2026 | 127 | 363 |
| 22/12/2026 | 125 | 370 |
| 23/12/2026 | 126 | 354 |

**A causa**, vista no [`MT` de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=MT261223.zip): os códigos do mercado fracionário (sufixo `F`) e do mercado
21 do cadastro (sufixos `M` e `Q`) trazem as margens do código principal (425 de 425 e 2.532 de 2.532), mas um
preço de referência próprio, que não anda entre as sessões. Exemplo: `TECK11` tem referência 131,20 e
`TECK11Q`, com as mesmas margens, tem 50,00. Das linhas além da referência, 471 são desses códigos; as outras
9, do mercado principal, são papéis de centavos (`FNAM11`, `RAIZ44`) e índices (`IBOV11`, `IGCT11`), quase
todos com fator de cotação diferente de 1: veja a seção seguinte.

**O mercado é informado (dono do pacote, 28/12/2026):** a mesma referência velha pode ficar **dentro** da faixa,
e aí nada a denuncia: só 21 das 2.532 linhas dos sufixos `M` e `Q` têm a mesma referência do código principal. Por
isso o registro de ação exige `market`, sem padrão, e a perda de `odd_lot` e `block_lot` levanta erro. A margem
requerida não usa o preço de referência. Os nomes seguem a B3: lote padrão, fracionário e, para o código 21,
`BLOCK LOT`, com sufixo `M` no Midpoint e `Q` no BBT ([FAQ de grandes lotes](https://www.b3.com.br/data/files/0C/B7/4A/15/CA27D910973186D9AC094EA8/FAQ%20-%20Negociacao%20Grandes%20Lotes%20_PT_%20-%20V2.pdf), perguntas 20 e 41,
atualizado em 02/04/2026). No cadastro de 23/12/2026 o mercado 21 tem 2.821 códigos: 1.371 com `M`, 1.371 com
`Q` e **79 com `R`, que o FAQ não explica**. Eles entram em `block_lot` pelo código de mercado, não pelo sufixo.
Foi descartado deduzir o mercado do código de negociação, que o pacote não recebe.

### Prêmio de opção comprada e ainda não liquidada

**Escolha:** a margem requerida de uma opção comprada é 0, com o prêmio pago ou não, e a função não pergunta.

**O documento:** o Manual descreve o encerramento da posição titular como uma venda da mesma opção, com o
prêmio dessa venda como saldo positivo ([Manual, seção 7.4.2.1 (b), p. 257](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=257)). Ele não fala do
prêmio da compra original ainda a pagar.

**Evidência:** simulador da B3 em 28/12/2026, 100 opções compradas: `PETRA6` a 6,49, a 20,00 e sem preço, sem
recurso de liquidez e com 1.000.000, e `PETRE485` a 7,05 sem recurso: déficit 0 em todas. A venda de 100
`PETRA6`, no mesmo envio, pede 1.800,20 (`PETRA6` é uma opção sobre `PETR3`). Nas ações, o preço informado muda o resultado; nas opções, não muda.

**Limite:** o simulador não tem um campo que diga "não liquidada". Se ele apenas ignora o preço de opções, o
resultado não prova que a câmara não chama o prêmio. Foi descartado, por ora, exigir do chamador um estado que
levantaria erro.

### Opção comprada que pode ser exercida dentro do encerramento

**Os dois casos:** a opção americana, exercível em qualquer dia, e a europeia que vence em 10 pregões ou menos.
Depois do exercício, a posição passa a ser uma compra (call) ou uma venda (put) de ações a liquidar.

**Escolha:** a margem requerida da opção comprada continua 0, enquanto ela for opção.

**Depois de exercida, ela não é mais uma opção.** Uma call exercida deve ser informada como **compra da ação
não liquidada, ao preço de exercício** (`holding="unsettled"`), e essa posição é chamada em margem. Uma put
exercida é uma **venda** não liquidada, que o pacote **não cobre**.

**O documento:** a posição titular é encerrada vendendo a mesma opção, e o exercício até o prazo mínimo de
encerramento gera só o crédito do valor intrínseco ([Manual, seção 7.4.2.4 (a), p. 282-283](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=282)):

> "o exercício gera somente uma liquidação financeira para dois dias referente ao valor"
>
> [Manual, seção 7.4.2.4 (a), p. 283](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=283)

A operação à vista que vem do exercício é garantida pelo comitente ([Manual, seção 1.2.1, p. 12](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=12)).
As páginas 281 a 283 **não dizem nada sobre o exercício antecipado de opções americanas**.

**Evidência:** simulador da B3 em 28/12/2026, sem recurso de liquidez, 100 unidades. Todas as compradas deram 0:

| Caso | Opções testadas | Vendida (controle) |
|---|---|---|
| Call americana, dentro, no e fora do dinheiro, 08/01 e 30/12 | `PETRA369W1`, `PETRA434W1`, `PETRA494W1`, `PETRL374W5`, `PETRL434W5` | 484,08 a 1.676,79 |
| Call europeia, dentro e fora, 30/12 e 08/01 | `BOVAL150W5`, `BOVAL194W5`, `BOVAA160W1`, `BOVAA194W1` | 164,07 a 4.441,34 |
| Put europeia, dentro e fora, 30/12 e 08/01 | `PETRX494W5`, `PETRX374W5`, `PETRM494W1`, `PETRM369W1` | 586,57 a 1.840,89 |

Já a ação que sobra do exercício é chamada: 100 `PETR4` compradas a 34,66 pedem 3.466,00, e vendidas a 47,16
pedem 414,00.

Entre as compradas, cinco são americanas, e o simulador respondeu 0 para as cinco.

**Limites:** o simulador não tem como receber "exercida"; **o exercício no mesmo dia não foi testado**, e o
vencimento mais próximo foi 30/12; e a **venda** à vista a liquidar, que a put exercida gera, não é coberta por este módulo.

### O preço de referência é de `PRIC_FCTR` unidades

**Escolha:** o registro exige `price_factor`, sem padrão, e a perda usa `reference_price / price_factor`.

**Fonte:** campo `PRIC_FCTR` (`PricFctr`) do [cadastro de instrumentos de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=IN261223.zip). Não encontramos um
documento que liste os valores possíveis, então qualquer inteiro positivo é aceito. No arquivo aparecem 1, 10,
100 e 1000.

**Evidência**, [`MT`](https://www.b3.com.br/pesquisapregao/download?filelist=MT261223.zip), prazo 2: 7 ações do mercado principal têm fator diferente de 1, e sem a divisão a
perda saía errada sem aviso. `IBOV11`, fator 100: referência 166.987,43, ou 1.669,87 por unidade, com o pior
cenário em 1.369,30 e 1.970,45. `SMLL11`, fator 10: 200,91 por unidade, entre 164,75 e 237,08.

**Conta:** o quociente é truncado em 400 dígitos quando não termina.

### Em futuro, a margem e a perda são iguais

**Escolha:** para futuros as duas medidas devolvem o mesmo número.

**É uma leitura do pacote.** A Nota técnica define o risco de capital como o pior cenário menos o cenário neutro, e
no exemplo dela o cenário neutro de uma carteira de futuros **não é zero**: entra o juro sobre o ajuste, −98.525
([Nota técnica, seção 4.1, p. 13](https://www.b3.com.br/data/files/8B/77/54/7D/60A4C810DC9DE3C8AC094EA8/NotaTecnica_AlavancagemFI.pdf#page=13)). O arquivo `MT` não traz o fluxo neutro, então a igualdade
deixa de fora esse carrego, e o número pode diferir do RCF nesse valor.

**Descartado:** levantar `UncoveredPositionError`, que tiraria a perda de todo futuro por um carrego que o
arquivo não informa; e estimar o fluxo neutro, que pede a curva de juros e a estratégia de encerramento, dados que
este módulo não recebe.

**Como conferir:** calcular o cenário neutro de um futuro com o `core0`, na mesma sessão e no mesmo prazo, e
comparar o pior cenário menos o neutro com a coluna do `MT`. Ainda não foi feito.

### Perda de opção vendida: o custo de recomprar menos o prêmio

**Escolha:** `|short_value| − reference_price / price_factor`. Com o prêmio igual ao custo, 0. Com prêmio 0 ou acima
do custo, levanta `UncoveredPositionError`.

**Fonte:** o risco de capital desconta o valor a mercado do fluxo do pior cenário
([Nota técnica, seção 3.2, p. 9](https://www.b3.com.br/data/files/8B/77/54/7D/60A4C810DC9DE3C8AC094EA8/NotaTecnica_AlavancagemFI.pdf#page=9)). Para quem vendeu a opção, o valor a mercado é o prêmio, a receber
com sinal negativo. **A Nota não traz exemplo de opção vendida**; o único exemplo de opção é o de uma comprada
([seção 4.8, p. 25-27](https://www.b3.com.br/data/files/8B/77/54/7D/60A4C810DC9DE3C8AC094EA8/NotaTecnica_AlavancagemFI.pdf#page=25)).

**O preço de referência é o prêmio do dia**, no `MT` de 23/12/2026: ele muda a cada sessão (`PETRA6`, opção sobre
`PETR3`: 5,08, 5,95, 6,42 e 6,49), nenhuma call americana de `PETR4` fica abaixo do valor intrínseco, e, por ativo e
vencimento, o prêmio nunca sobe com o preço de exercício.

**O fator importa:** as opções de `IBOV` têm `PRIC_FCTR` 100. `IBOVA141` tem referência 25.908, prêmio de 259,08 por
unidade e recompra de 557,0575: perda de 297,9775.

**Quando levanta:** no prazo 2 são 161 linhas de opção com o prêmio acima do custo, quase todas com o prêmio no
piso de 0,01, como `GFSAA200` (0,01 contra 0,0038). Nenhuma com fator diferente de 1.

### Zero em um lado só

**Escolha:** num futuro, o lado que o arquivo traz como 0 levanta `UncoveredPositionError`, nas duas medidas. O
outro lado é respondido.

**Contagem:** no `MT261223` são 6 linhas, `DI1F27` e `OC1F27` nos prazos 2 a 4, com o comprado 0; nas sessões de
18, 21 e 22/12 não há nenhuma. São contratos a poucos dias do vencimento. O 0 pode ser um valor calculado, mas
não encontramos documento da B3 que diga isso, e não conferimos no simulador. Pela regra do pacote, o que não
se confirma não vira zero.

**Como conferir:** `test_future_side_with_zero_raises` (o lado 0 levanta nas duas medidas) e
`test_future_side_with_a_value_is_answered` (o outro lado é respondido), em [`test_unit_margin.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_unit_margin.py).

**Em ação, o zero de um lado é respondido.** A comprada em 0 com a vendida positiva diz que a venda no
pior cenário não recupera nada: a ação comprada perde o preço de referência inteiro, e a compra não
liquidada exige o preço de compra. No `MT261223` são 10.283 linhas assim, 1.135 no prazo 2, como `BDLL3`
(referência 4,5, comprada 0, vendida 13,5) e `FNAM11` (vendida 0,0016). Levantar erro tiraria a resposta de
todas elas, e o resultado é o maior possível para quem comprou, nunca uma margem menor. Que esse 0 é um valor
calculado é uma leitura, sem documento da B3 que a diga. **Como conferir:**
`test_bought_stock_worth_nothing_in_the_worst_scenario`.

### Duas medidas, sem padrão

**Escolha (dono do pacote, 27/12/2026):** `calculate_required_margin` se compara com o IMBARQ014, e
`calculate_worst_scenario_loss` com o RCF. Em futuro as duas são iguais; na opção vendida, não. Ação liquidada exige 0, porque quem pagou não
deve nada à câmara; essa é uma leitura, e não uma frase dos documentos. Foi descartado um parâmetro com
valor padrão, que escolheria a medida sem o chamador ver.

**Leitura na perda:** a compra não liquidada perde o mesmo que a liquidada, `referência − valor comprado`,
porque o preço pago não muda o quanto o ativo cai.

**Opção comprada (27/12/2026):** a margem requerida é 0, e a perda levanta `UncoveredPositionError`. O 0 do
arquivo diz que não se exige margem, e não que nada se perde: o titular pode perder o prêmio. Pela mesma
regra da ação comprada, a perda seria o preço de referência menos o valor no pior cenário, que o arquivo não
traz. Foi descartado devolver 0 e devolver o prêmio inteiro, que não é o resultado do pior cenário.
Conferido em 27/12/2026 no `MT261223`: nas 588.960 linhas com código de opção, de todos os prazos, a coluna
comprada é sempre 0. O arquivo não tem coluna de classe, então essa conferência reconhece a opção pelo
formato do código.

**Sem preço de referência:** há instrumentos com preço 0 no arquivo. A perda de uma ação não tem como ser
calculada, e levanta `UncoveredPositionError`.

**Limite:** venda à vista ainda não liquidada não é coberta.

### O chamador diz se há recurso de liquidez

**Escolha (dono do pacote, 28/12/2026):** a compra não liquidada exige `sale_covered_by_liquidity`, sem
padrão. Com `True`, `max(preço de compra − venda no pior cenário, 0)`; com `False`, o preço de compra.

**O documento:** [Manual, seção 7.4.2.2 (a), p. 264](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=264), [Manual, seção 7.4.2.2 (a), p. 265](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=265) e [Manual, seção 7.4.2, p. 304](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=304).

**Evidência:** simulador da B3 em 28/12/2026, 100 `BOVA11`, déficit em reais:

| Preço de compra | Com o recurso | Sem o recurso |
|---|---|---|
| 130,00 | 0 | 13.000,00 |
| 164,69 | 2.964,42 | 16.469,00 |
| 170,00 | 3.495,42 | 17.000,00 |

**Descartado:** continuar supondo o recurso e só avisar, o que daria margem menor que a da B3 sem o
chamador ver. Um recurso que cobre só uma parte também fica de fora.

### Deságio: `1 − valor mínimo / preço de referência`

**Escolha do pacote.** Não é o `PercDeságio` do Manual, que é um percentual fixado pela câmara. A diferença
`preço − valor mínimo` é exata, porque um valor com mais de 20 dígitos inteiros ou 40 casas é recusado
(o layout do arquivo tem no máximo 14 e 7), e só a divisão arredonda: 28 dígitos significativos, **para cima**
(`ROUND_UP`). Uma dízima, como preço 3 e valor 2,99, sai arredondada.

**Por que não truncar:** a regra de truncar vale para valores em reais, para não inflar um número. O deságio
é uma razão, e quem corre o risco é quem recebe a garantia: para essa parte o prudente é nunca mostrar um
deságio menor que o real, que é o que truncar faria.

**`phi1` e `phi2`:** não encontramos, no Manual, nas Fórmulas 1.22, nos parâmetros, na Nota técnica nem no
layout, o que separa os dois valores mínimos. Por isso a função recebe o valor e quem chama escolhe. No
[`MT` de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=MT261223.zip), dia 2, os dois são iguais nos 1.919 instrumentos que os trazem.

**O valor mínimo já é de uma unidade, em reais:** no `MT` de 23/12/2026, dia 2, ele é igual ao `long_value` nos
1.192 instrumentos que trazem os dois, e as colunas de margem são por unidade mesmo com fator diferente de 1
(`IBOV11`: referência 166.987,43 e pior cenário entre 1.369,30 e 1.970,45). Por isso só a referência é dividida
pelo `PRIC_FCTR`. É uma leitura: no [cadastro do mesmo dia](https://www.b3.com.br/pesquisapregao/download?filelist=IN261223.zip), nenhum
instrumento com valor mínimo tem fator diferente de 1.

**Título público internacional:** a referência está na moeda do título, para 100 de valor de face, e o valor
mínimo em reais, para 1. O `Note 20271031` traz 100,191273 e 4,9794: sem converter, o deságio sairia 0,95. O
cadastro dá a moeda (`USD`) e não dá `PRIC_FCTR`. A função recebe dois números e não tem como perceber: quem
chama converte.

**Referência antiga não afeta o deságio:** nas quatro sessões (18, 21, 22 e 23/12), nenhuma linha dos
mercados 20 e 21 do cadastro (sufixos `F`, `M` e `Q`) traz valor mínimo de colateral; no dia 23/12 são
30.450 linhas com margem e nenhuma com colateral.

**Valor mínimo 0:** dá deságio 1, o ativo não vale nada como garantia. No `MT261223` são 1.980 das 19.190
linhas com valor mínimo, nenhuma no prazo 2. Ler como "não publicado" foi descartado: um deságio inteiro é o
lado prudente, e o campo vazio já é o jeito do arquivo dizer que não há valor.

**Quando não há deságio:** preço 0, ou valor mínimo acima do preço. Os dois casos existem no arquivo (o
segundo em códigos como `PETR4 BZ`) e levantam `UncoveredPositionError`, em vez de 0 ou de um número negativo.

### O total não compensa posições e usa o prazo de 2 dias

**Para que serve:** uma referência para conferir uma chamada de margem, só como teste de sanidade. **Não é um
teto nem um piso.** Posições que se compensam fazem a soma ficar acima da margem da carteira. Uma posição acima
do limite de liquidez diária encerra em mais dias, e a B3 pede mais que a soma; o adicional de concentração
também fica de fora. Os dois lados foram medidos no simulador, em [Validação](validation.md#margem-teorica-bruta).

**Prazo padrão:** `holding_day=2`, em dias úteis, é escolha do pacote (dono, 27/12/2026), não regra da B3.
Um prazo maior muda o número. Cada posição pode informar o seu, porque um ativo emprestado pode precisar de
um prazo maior. Uma margem por unidade de outro prazo que não o pedido levanta `ValueError`.

**O que é somado:** só a margem requerida (`required_margin`). A perda no pior cenário é recusada. Assim uma opção comprada
conta com a margem requerida, que é 0, e a perda dela, que o arquivo não traz, nunca entra como zero em uma
soma de perdas, porque o pacote não soma perdas.

**Posição sem margem por unidade:** vai para `missing`, e `is_partial` fica verdadeiro; o total cobre só as
linhas listadas. Quem usa decide o que fazer com um contrato que a B3 não cobre. Foi descartado levantar erro,
que jogaria fora o total das outras posições. Um erro das regras continua levantando erro.

**Entradas que se contradizem:** um instrumento com margem de `long` ou `short` e também de ação levanta
`ValueError`. Duas posições iguais são dois lotes, e somam.

**Limite:** uma margem negativa de futuro tirada direto do `MT` é recusada. Uma margem de ação tirada direto
do arquivo é positiva e **não tem como ser distinguida**: use sempre `calculate_required_margin`.

### Um preço médio por data de liquidação

**O documento:** dá um preço médio à soma das compras em cada data de liquidação, [Manual, seção 7.4.2.6, p. 306](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=306).

**Escolha:** a chave continua sendo instrumento, `holding` e prazo, sem data. O chamador passa o preço médio
de uma data, e para outra data faz outro cálculo e soma os totais. **Leitura:** a página diz "preço médio",
e a ponderação pela quantidade é o sentido usual, não uma fórmula impressa ali.

**Efeito de separar as datas:** cada data tem o seu piso em zero, então uma compra barata de uma data não
reduz a margem de uma compra cara de outra. A soma nunca fica abaixo da conta com um preço médio só.

### Balcão: o que as fórmulas e o Manual definem por inteiro

**Escolha:** os termos 151 e 152, as pontas de swap 121 a 126 e a opção flexível 181 a 185, com as barreiras
da seção 3.5, em `calculate_risk` e `calculate_balance`, por `otc_positions`.

**Leituras que nenhum documento diz:**

- o valor de um termo é o de quem ganha quando o ativo-objeto sobe;
- a data de referência do valor base de um swap é D+0: o índice de referência é o nível de hoje, e o prazo
  decorrido no dia `t` é contado nos dias da ponta, e não em `t` (veja a última leitura desta lista);
- numa opção flexível, a knock-out vista no cenário vale até o dia em que o contrato seria apreçado, inclusive
  o da transferência: ela vence a transferência, e o rebate é pago no dia seguinte. Depois desse dia não muda
  nada ([Manual, seção 7.4.2.1 (c), p. 260](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=260));
- no dia do vencimento e depois, os fatores de juro e de carrego valem 1, porque o contrato paga o que define,
  sem desconto ([Manual, seção 7.4.2.1 (c), p. 259](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=259));
- o prazo entre a transferência e o pagamento é o `PRAZO_DE_LIQUIDACAO` do arquivo `PG`, informado por quem
  chama;
- o expoente das fórmulas conta dias de saque, e a coluna `t` é o `t`-ésimo pregão. Quando há dia de saque sem
  pregão, as duas contagens diferem, e o Manual não diz que uma serve pelas duas. Por isso quem chama sempre
  informa `rate_business_days`, os dias de saque que restam em cada coluna (o mesmo de
  `CloseoutTerms`); `days_to_maturity`, em pregões, só coloca o vencimento de uma opção na coluna. O
  fator vale 1 quando não resta dia de saque. **Descartado:** um padrão igual à contagem de pregões, que apreça
  com um prazo menor perto de um feriado só da bolsa;
- o prazo decorrido das pontas 123 a 126 é derivado de `rate_business_days` (base 252) ou de `calendar_days`
  (base 360), para as duas contagens não poderem divergir.

**Compensação com o resto da carteira.** O texto mais próximo:

> "Incorporar ao cálculo de risco, de forma robusta, os hedges naturais existentes entre os diversos
> instrumentos e ativos, incluindo aqueles que constituem garantias"
>
> [Manual, seção 7.1, p. 249](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=249)

A CORE também se aplica ao balcão "com garantia" ([p. 8](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=8)), e a perda permanente soma os fluxos
de todas as posições (equação 7.8, [p. 338](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=338)). **Nenhuma página diz com essas palavras** que um
contrato de balcão compensa um listado: o pacote compensa, e a leitura é dele. Se a B3 não compensasse, o erro
seria para **menos** margem que a dela.

Um contrato **sem garantia total** é recusado (`full_guarantee=False`). A B3 não responde pela liquidação do que
é "sem garantia", nem de um lado do "com garantia parcial" ([p. 39](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=39)), e compensar um ganho que
ela não garante daria uma margem menor que a real.

**Sub-carteira de vencimento próximo.** O contrato de balcão nunca é retirado:

> "As garantias e as posições originais, excluídas as posições em derivativos listados financeiros e de
> commodities a X dias dos respectivos vencimentos."
>
> [Manual, seção 7.6.8, p. 342](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=342)

O documento cita só os listados e não fala do balcão. Se a B3 também retirasse o balcão, o erro poderia ser para
qualquer lado, porque a margem é o pior conjunto que se calcula; com o texto, o pacote calcula os dois conjuntos
que ele descreve.

**Sub-carteira 1.** São "desconsideradas as posições a liquidar em D+1"
([Manual, seção 7.6.7, p. 341](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=341)). O pacote lê assim o contrato de balcão que se liquida em D+1
pelos próprios termos: o swap ou termo que vence em D+1, e a opção cuja knock-out é atingida pelo preço de hoje,
que paga o rebate no dia seguinte. A transferência do encerramento não conta.

**Termos em câmbio composto, 153 e 154.** As duas fórmulas impressas estão certas: são **uma só posição cotada
de dois jeitos** ([p. 54](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=54)). A 153 cota `S` em moeda auxiliar por unidade da moeda estrangeira, e a
154 o inverso, como as pontas de swap da [p. 45](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=45). O segundo termo da 153 é a ponta composta,
**subtraída**: por isso ela cai quando a taxa sobe. Uma versão anterior desta página dizia que uma das fórmulas
estava trocada; era engano, por comparar o termo inteiro com uma ponta só.

Nas duas, quem tem o valor recebe o nocional na moeda auxiliar (cupom `c`) e paga a moeda estrangeira (cupom
`c × s`), e o valor é zero na paridade coberta: `S_start = S / s` na 153 e `S x s` na 154.

**Duas leituras que a B3 não escreve, e que não foram comparadas com ela:**

- o nocional `N` está na moeda auxiliar: é o único jeito de `H × N` ser em reais;
- `quantity` positivo é o lado que a fórmula avalia, que ganha quando a moeda estrangeira perde valor. O
  [Manual, seção 5, p. 126](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=126)
  só diz que a posição comprada é a ativa no ativo-objeto de referência, sem dizer qual é nestes contratos.

`S_start` zero é recusado, em vez de trocado pelo valor mínimo de `10^-7`, que inventaria um preço.

**Fica fora, levantando erro ou sem função:**

| O que | Por quê |
|-------|---------|
| swap ou termo que vence depois do dia da transferência e até D+T | o Manual só mostra a transferência em D+T. No `PG` de 23/12/2026, grupos de balcão permitem D+5 |
| vencimento pago no encerramento em um dia de saque sem pregão | o último pregão ainda tem um dia de saque pela frente, e o valor dele não é o que o contrato paga. Nenhum documento diz qual preço fixa o pagamento |
| opção com knock-out atingida antes de hoje | o rebate venceu no máximo hoje ([Manual, p. 260](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=260)), então não há o que encerrar: deixe o contrato fora da carteira |
| termos 155 e empréstimo 156 | são contratos sobre ações ([#9](https://github.com/guilhermegor/purecore-b3/issues/9)) |
| pontas 121 e 122 com data-base dentro do encerramento | depois dela `H` passaria a contar de D+0, antes da data-base |
| pontas 123 a 126 com data-base dentro do encerramento | depois dela o expoente impresso passa a contar de D+0, antes da data-base |
| rebate com nocional diferente de 1 | a p. 55 multiplica `R` por `N`, e a p. 62 paga `R` no vencimento sem `N` |
| rebate com barreira simples e knock-in ainda não atingida | na fórmula da p. 59 o `R` das duas opções se cancela, e a p. 62 diz que ele é pago |
| knock-out atingida antes da knock-in, do mesmo lado | a fórmula da p. 60 daria um preço negativo |
| rebate com juro tão negativo que `λ` não existe | a p. 58 não define o caso |
| opção flexível lançada com barreira ainda ativa, rebate, ou das fórmulas `184` e `185` | o payoff do passo 3.c é o valor intrínseco simples ([Fórmulas 1.22, p. 87](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=87)): nenhum documento diz como a barreira, o rebate ou o câmbio entram |
| opção flexível lançada com outra opção no mesmo ativo-objeto e vencimento | as p. 86 e 89 agrupam também por mercado, e o passo 3.a da p. 86 e a p. 88 não: nenhum documento diz se o balcão se soma ao conjunto listado, nem a outro contrato de balcão. O ativo-objeto é comparado pelo nome do fator, então duas opções sobre o mesmo ativo têm de usar o mesmo nome: com nomes diferentes o pacote não vê o compartilhamento e calcula um caso que deveria recusar, com uma margem que pode ficar abaixo da B3 |
| opção flexível comprada ao lado de listadas | ela não entra na contagem das titulares de um conjunto listado, o que só pode aumentar a margem |
| contrato de balcão sem garantia total | veja a leitura da compensação, acima |
| contrato de balcão elegível ao recurso de liquidez | nenhuma página lida diz que um contrato de balcão usa o recurso |
| fator de balcão que outro contrato declara independente ou em um conjunto | o encerramento desses fatores é calculado à parte, e nenhum documento diz como o balcão entra |
| contrato de balcão em `core1`, `core2` e `estimate_risk` | não foi definido como entram |

**Outras leituras das pontas 123 a 126:** `H`, `T`, `T0` e `T1` são recebidos já contados na unidade do vértice
(dias corridos na base 360, dias de saque na base 252), e `T1` sempre em dias corridos; a ponta 124 não divide a
taxa pelo acréscimo desde a data-base, porque a p. 49 não imprime essa condição; a taxa de câmbio zero é
recusada, em vez de trocada pelo valor mínimo; com a data-base já alcançada, os fatores até ela valem 1, então os
ramos com `S_start` zero e diferente de zero coincidem (p. 48); uma barreira simples que não esteja acima do
strike numa compra, ou abaixo dele numa venda, é recusada, porque daria prêmio zero ou negativo.

**Como conferir:** [`test_otc.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_otc.py):
paridade entre compra e venda, um swap à taxa de mercado vale zero hoje, a ponta a 100% sem juro adicional
acompanha o índice, e os dias dos fluxos das figuras 7.10 a 7.19.

### Dias de saque repetidos em uma ponta em índice

A B3 pode ter pregão em um dia sem liquidação bancária, e então o prazo em dias de saque se
repete em duas colunas. Nas fórmulas `123` e `124`, com curva de carregamento de base 252, `H`
é contado em dias de saque, o fator do contrato usa `T + H − T0`, que não muda de uma coluna
para outra, e nada pede que `H` cresça a cada uma
([Fórmulas 1.22, p. 47 a 49](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=47)),
então o pacote aceita a contagem repetida. Na base 360 os dias são corridos e têm de crescer:
uma contagem repetida é um erro de entrada.

**Como conferir:** `test_index_leg_on_business_days_takes_a_flat_count` e
`test_index_leg_on_business_days_refuses_a_falling_count`, em
[`test_otc.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_otc.py).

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

### No CORE1, a compra e a venda de um contrato não dividem o limite diário

**Atenção:** com esta leitura o risco **pode sair menor que o da B3**.

**O documento:**

> "No módulo CORE1, cada posição decorrente de uma operação não alocada, à exceção das posições
> elegíveis ao recurso de liquidez e das posições oriundas de operações estruturadas, tem sua estratégia de
> encerramento avaliada individualmente."
>
> [Manual, seção 7.8, p. 353](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=353)

**Leitura nossa:** a frase acima é o motivo da escolha. Uma posição avaliada sozinha usa o limite de liquidez
diária inteiro: a compra, a venda e cada conta máster. As operações de um mesmo lado, no mesmo grupo, são
somadas antes.

**O que o Manual não diz:** se essas posições dividem o limite, que indica, para cada instrumento, "sua
quantidade máxima acumulada passível de execução, por dia",
[Manual, seção 7.4.1, p. 253](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=253). Há uma estratégia para o conjunto sem conta máster e outra para
cada conta máster, [Manual, seção 7.8, p. 352](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=352). A única regra de limite conjunto que achamos é a
de garantias e posições do mesmo portfólio, vendidas à vista,
[Manual, seção 7.4.2.5, p. 299](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=299).

**Quanto pode mudar:** 2.000 contratos comprados e 2.000 vendidos, limite de 2.000 por dia, prazo mínimo D+2,
`M` de 450 e o preço andando 1 ponto por dia, para baixo num cenário e para cima no outro:

| Como o limite é usado | Risco |
|-----------------------|-------|
| cada lado com o limite inteiro (este pacote) | R$ 1.800.000,00 |
| dividido na proporção das quantidades | R$ 2.250.000,00 |
| um lado encerra em D+2 e o outro em D+3 | R$ 2.700.000,00 |

Este exemplo não é o máximo da diferença.

**O que foi rejeitado:** medimos em 3.000 sorteios de uma compra e uma venda de 1.000 a 4.000 contratos,
limite de 2.000, sete dias e dois cenários, contra todas as ordens de prioridade entre os dois lados, dia a
dia.

- **Dividir na proporção das quantidades.** Não é o pior caso: alguma ordem de prioridade deu um risco maior
  em 65% dos sorteios. Uma prioridade fixa, o mesmo lado sempre primeiro, também não: perdeu para a que muda
  de dia para dia em 1,7%.
- **Um teto para qualquer divisão,** em que cada posição toma, a cada dia, a pior entre a quantidade aberta
  quando encerra sozinha e quando encerra por último. Nunca ficou abaixo de uma ordem de prioridade, mas ficou
  acima de todas em 9,4% dos sorteios, até o dobro: ele supõe que todas as posições são as últimas ao mesmo
  tempo, o que nenhuma divisão faz.

Nenhuma divisão fixa é o pior caso, porque ele depende do caminho dos preços.

**Como conferir:** `test_a_purchase_and_a_sale_each_take_the_whole_limit` e
`test_trades_of_one_side_share_the_daily_limit`, em [`test_core1.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core1.py), conferem só a leitura
escolhida. Os valores de R$ 2.250.000,00 e R$ 2.700.000,00 e as porcentagens dos sorteios foram medidos à parte,
e nenhum teste os confere. Para refazer os sorteios: `numpy.random.default_rng(14)`; em cada um,
`integers(1, 5, size=2) * 1000` contratos (compra e venda) e depois `integers(-3, 4, size=(2, 7))`, a variação
diária do preço em cada cenário; o encerramento começa em D+2. Nada foi comparado com a B3.

### No CORE1, o fator e o conjunto independentes valem por posição

**O documento:** o nível do fator independente sai da exposição "para cada portfólio", [Manual, seção 7.10.2.1, p. 363](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=363),
e o conjunto independente tem medidas próprias, [Manual, seção 7.10.2.2, p. 364](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=364). Nenhuma página diz o que é a
carteira no CORE1.

**Leitura nossa:** a carteira é a posição, que é avaliada individualmente. Cada uma leva a ponta do envelope
em que perde, e cada contrato de um conjunto leva o seu próprio pior cenário.

**O que foi rejeitado:** somar a exposição ou escolher o cenário do conjunto com todas as operações não
alocadas, porque faria uma compra compensar uma venda. A nossa leitura não dá margem menor que essa.

**Como conferir:** `test_an_independent_factor_takes_the_losing_envelope_of_each_position` e
`test_each_contract_of_an_independent_set_takes_its_own_worst_row`.

### No CORE1, as maiores contas máster são escolhidas em cada cenário

**O documento:** equação 7.35, [Manual, seção 7.8, p. 355](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=355): a "maior soma" das operações sem conta máster com as `Ni`
maiores contas, no mesmo cenário.

**Leitura nossa:** em cada cenário entram as `Ni` contas que mais perdem nele. Com menos contas que `Ni`,
entram todas. `master_count` não tem valor padrão: é um parâmetro que a B3 define, e 2 é só o mínimo.

**O que foi rejeitado:** escolher as contas pelo pior cenário de cada uma e depois somar num cenário, o que
pode dar uma soma que não é a maior.

**Como conferir:** `test_only_the_largest_master_accounts_count` e
`test_master_accounts_are_added_in_one_scenario`.

### No CORE1, nenhum contrato é retirado perto do vencimento

As subcarteiras retiram posições da carteira. Como cada posição do `core1` perde zero ou mais, sozinha,
retirar uma nunca aumenta o risco: a carteira inteira é sempre a pior, e só ela é calculada.

**O documento:** o procedimento de subcarteira 2 calcula a medida com e sem as posições perto do vencimento e
toma a pior, [Manual, seção 7.6.8, p. 341](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=341).

**O que foi rejeitado:** calcular as duas carteiras. A menor nunca é a pior, então o número seria o mesmo.

**Como conferir:** `test_a_contract_near_maturity_stays_in`.

### O que o `core1` não recebe

- **Operações estruturadas,** avaliadas por estrutura, [Manual, seção 7.8, p. 353](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=353): não há tipo para elas. Passar as
  pernas como posições separadas não compensa uma com a outra, mas o encerramento por estrutura não é
  modelado, e **o risco pode sair menor que o da B3**.
- **Quantidade líquida:** quem chama passa as operações, ou a soma de cada lado. Uma compra já compensada
  com uma venda dá margem menor, e o pacote não tem como perceber.
- **Elegibilidade da conta máster,** [Manual, seção 7.8, p. 352](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=352): depende do cadastro, e quem chama informa só as
  elegíveis. As operações de uma conta não elegível vão em `positions`.

## Escolhas do pacote

### Uma posição sem cobertura levanta erro

**Por quê:** ignorar a posição daria uma margem errada, sem aviso: menor que a real, ou maior quando a
posição protege outra da carteira. `UncoveredPositionError` diz o motivo.

| Motivo | Por que não é calculado |
|--------|-------------------------|
| fórmula de risco 13 ou 18 sem `Future.start`, 13 ainda sem valorizar, ou 19 | veja [o que fica sem cálculo](#o-que-fica-sem-calculo-entre-as-formulas-13-14-18-e-19) |
| fórmula de risco 4 (ouro) | a versão 1.19 a define, e a 1.22 a retirou |
| fórmula de risco 14, ou outra fora da lista de futuros | nem a versão 1.19 nem a 1.22 a definem como futuro |
| não encerra e liquida dentro dos dias dos cenários | o Manual prevê "tratamentos específicos" depois de D+T, [Manual, seção 7.4.1, p. 253](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=253), ainda não implementados |
| vence antes do fim do encerramento | o fator de juro do contrato deixa de existir no meio da conta |
| chega à transição de liquidez sem o novo limite | o limite dado deixa de valer e o novo não se deduz |
| precisa do encerramento otimizado, ou mistura primeiros dias diferentes num grupo dele | ainda não implementado ([#5](https://github.com/guilhermegor/purecore-b3/issues/5)) |

**Como conferir:** `test_position_outside_the_scope_raises`, em [`test_core0.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0.py), tem um caso
para cada motivo, menos a transição de liquidez. A transição de liquidez sem o novo limite é conferida por
`test_first_ddi_inside_the_liquidity_transition_raises`, no mesmo arquivo.

### Garantia e recurso de liquidez com fatores e conjuntos independentes

**O documento:** o fator independente tem o nível fixado pela exposição da carteira, [Manual, seção 7.10.2.1, p. 363](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=363),
e o conjunto independente tem medidas próprias pela seção 7.6, [Manual, seção 7.10.2.2, p. 364](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=364).

**Escolha:** garantia em dinheiro e fator independente são calculados. Recurso de liquidez com um contrato em
conjunto levanta `UncoveredPositionError`, mesmo que o contrato do conjunto não seja elegível, porque a equação
7.14 usa a perda transitória de todas as posições.

**Descartado:** aplicar o recurso sobre os fluxos somados do conjunto e do resto, que pode antecipar o dinheiro
de um para o outro e reduzir a margem sem aviso.

**Como conferir:** `test_resource_with_an_independent_set_raises`,
`test_collateral_covers_the_loss_of_an_independent_set` e
`test_resource_applies_to_the_fixed_levels_of_an_independent_factor`.

### Só `calculate_balance` recebe garantia e recurso de liquidez

**Por quê:** o simulador da B3 chama de `riskWithoutCollateral` o valor antes do recurso, e de
`totalDeficitSurplus` o saldo depois do recurso e da garantia. Com o recurso em `calculate_risk`, quem
comparasse o risco com o primeiro campo leria uma margem menor, sem aviso: 21.272 contra 50.000 em
[Validação](validation.md#recurso-de-liquidez-e-garantia-no-simulador).

**Descartado:** um argumento `liquidity` em `calculate_risk`.

**Como conferir:** `test_risk_takes_no_liquidity_resource`, e a tabela em
[`core0`](api/core0.md#qual-funcao-devolve-o-que).

### Fatores e conjuntos independentes são declarados por quem chama

Alguns fatores usam o extremo do próprio envelope, sem relação com os outros,
[Manual, seção 7.10.2, p. 362](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=362). O pacote não lê arquivo, então `Future` exige `independent_factors` e `independent_set`,
sem valor padrão. Um fator declarado é calculado pelos envelopes, e um conjunto declarado, pelo seu
próprio pior cenário. A marca é do mapeamento do grupo de instrumentos, e a carteira em que dois
contratos declaram coisas diferentes sobre o mesmo fator é recusada, como diz a tabela abaixo. Rejeitado: valor
padrão vazio, porque esquecer daria uma margem errada sem aviso. O caso conhecido de fator é o futuro `XFI`
(`XFIG27`, `XFIJ27`), e o de conjunto, o futuro `BIT`. Acompanhe em [#11](https://github.com/guilhermegor/purecore-b3/issues/11).

**Como conferir:** `test_independent_factor_matches_the_simulator` e
`test_each_independent_set_picks_its_own_worst_scenario`, em [`test_core0.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0.py).

### Como o fator independente é calculado

O cálculo segue a equação 7.45, em `independent.py`. Cada subcarteira calcula a própria exposição, porque
o Manual a define "para cada portfólio". O que o Manual não
diz foi lido assim:

| Leitura | Evidência | Rejeitado |
|---------|-----------|-----------|
| a exposição de um futuro é a quantidade que recebe o ajuste do dia, antes do que se encerra no dia | com o que sobra depois, a exposição é zero no último dia e uma posição comprada passaria à ponta superior, ganhando ao encerrar | o que sobra no fim do dia |
| a exposição dos demais instrumentos é a quantidade negociada em cada dia, e não o que falta negociar | o texto diz "quantidade a ser liquidamente comprada [...] ou vendida [...] em cada data", e o preço do dia só afeta o que se negocia nele | o acumulado a negociar |
| os envelopes por dia são argumento, e não o maior e o menor cenário | o Manual diz que os cenários são cortados no envelope, e não que o alcançam, [seção 7.5.1, p. 334](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=334) | tirar o envelope da matriz de cenários |
| o pior cenário do conjunto é o de maior perda agregada dos fluxos dele, e esses fluxos se somam aos outros dia a dia | o Manual usa os preços desse cenário nas posições do conjunto, [seção 7.10.2.2, p. 364](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=364), e o simulador deu 2,40 a menos que a soma dos riscos | somar o risco do conjunto ao do resto |
| só um termo que multiplica o preço pode ser independente (preço à vista e juro nas fórmulas 1 e 8, curva forward na 10); os demais, e todas as outras fórmulas, levantam `UncoveredPositionError` | a equação 7.45 dá a ponta inferior à posição comprada, que é a ponta que perde só quando o preço sobe com o fator. Na taxa do DI1, ela daria ganho e uma margem menor sem aviso. O único futuro marcado no `MP` é o `XFI` | aplicar a equação a qualquer termo, ou inverter as pontas por conta própria. Nas outras fórmulas, nenhum contrato está marcado, e o efeito do termo não é sempre do mesmo sinal: o câmbio que converte o ajuste (5, 11, 15 e 20) multiplica um ajuste positivo ou negativo, o índice corrige o preço de ontem (6, 7, 9, 16 e 17), e nas demais (2, 3, 4, 12, 21 e 22) não há medida |
| o documento soma "quantidade" ([seção 7.10.2.1, p. 363](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=363)); o pacote só soma contratos de mesma fórmula, mesmo tamanho (`multiplier × trading_unit`) e mesmos fatores, e senão levanta `UncoveredPositionError` | com contratos diferentes, o sinal da contagem pode ser o contrário do sinal da exposição em dinheiro, e a margem sairia menor sem aviso. O `MP` de 23/12/2026 não tem um par de futuros de tamanhos diferentes no mesmo fator para o simulador decidir | somar as quantidades como estão, ou somar em dinheiro sem documento que o diga |
| têm a maior perda os cenários do conjunto a até R$ 0,01 dela, e vale em cada dia o menor saldo acumulado entre eles; o conjunto que perde menos de um centavo não soma fluxo nenhum, e o que perde um centavo conta. A soma em `float64` de perdas iguais no papel difere por muito menos que isso, a margem é publicada em centavos, e um cenário a mais no empate só pode aumentar a margem | o Manual não diz como desempatar. Sem perda, todos os cenários empatam em zero, e o ganho de um deles pagaria perda de outra posição | pegar a primeira linha, o que faz a margem depender da ordem dos cenários |
| `Scenarios` recusa um envelope de tamanho errado, invertido, ou com algum cenário do fator fora dele | o Manual corta os cenários no envelope, e nos 8 arquivos de curva e de preço conferidos, de 23/12/2026 (`XFI`, `BIT`, `PRE`, `CUPOM`, `FCYBR`, dólar, IDI e Ibovespa), nenhum valor dos 9.998 outros cenários fica fora das linhas 9999 e 10000. Um envelope estreito demais, de outro prazo ou outra unidade, daria uma margem menor sem aviso | aceitar o envelope como vier |
| dois contratos que usam o mesmo fator têm de declarar o mesmo sobre ele: independente ou não, e o mesmo conjunto ou nenhum; senão `UncoveredPositionError` | a declaração é por contrato, e uma diferença pode ser engano de quem chama. O `MP` marca por grupo de instrumentos, e o mesmo fator é independente num grupo e dependente em outro (621 dos 638, em ações e balcão): essa carteira é recusada mesmo estando certa, até haver uma medida de como a B3 a calcula. Nos futuros cobertos hoje isso não acontece | calcular cada contrato pela própria declaração |
| a soma das quantidades é arredondada em 8 casas | `0.1 + 0.2 - 0.3` em binário não é zero e trocaria a ponta | comparar a soma bruta com zero |

### Ativo com fator ou conjunto independente

`Asset` exige `independent` e `independent_set`, sem valor padrão, pela mesma razão de `Future`. O que
os documentos não dizem levanta `UncoveredPositionError`:

| Recusado | Por quê |
|----------|---------|
| um futuro e um ativo no mesmo fator independente | contratos e unidades de um ativo não são uma quantidade que se some |
| compra a termo do encerramento, para um termo vendido longo, em ativo de fator independente | nenhuma página diz o que ela faz com a exposição |
| recurso de liquidez com um ativo em conjunto | o mesmo caso dos contratos, acima |
| garantia em um ativo de um conjunto | nenhuma página diz em qual medida do conjunto a venda da garantia entra |

A venda de um ativo depositado em garantia entra na exposição do fator, junto com o que as
posições negociam, e a garantia é avaliada em cada subcarteira.

No simulador da B3, dois ETFs de fator independente não se compensam: veja
[Validação](validation.md#etfs-com-fator-independente).

**Como conferir:** `test_two_independent_assets_do_not_net`,
`test_two_assets_on_one_independent_factor_net_their_trades` e
`test_long_forward_sale_of_an_independent_asset_raises`, em
[`test_core0_assets.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0_assets.py).

Os instrumentos de um mesmo fator independente se compensam, porque a exposição é de "todos os
instrumentos mapeados" nele, e cada vencimento de uma curva é um fator. A ponta é escolhida a cada dia, porque a exposição e o fator têm o índice do dia.

Não testados: `ETH`, `SOL` e a carteira com dois conjuntos, coberta só com dados sintéticos.

**Como conferir:** [`test_independent.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_independent.py). A B3 não imprime um exemplo numérico. A coluna
`INDICADOR_FPR_INDEPENDENTE_MODELO_GENERICO` do arquivo `MP` de 23/12/2026 marca 638 grupos: 637 de renda
variável (ETFs e fundos) e o do futuro `XFI`.

#### O que o simulador da B3 mostrou

Margens sem recurso de liquidez e sem garantia, medidas em 28/12/2026 com os arquivos de 23/12/2026.
A coluna "esperado" é a conta feita antes da medida.

| Carteira | Esperado (R$) | Simulador (R$) | O que mostra |
|----------|---------------|----------------|--------------|
| +1 `XFIG27` | 10.121,91 | 10.121,9185 | confirma a ponta inferior |
| -1 `XFIG27` | 9.992,67 | 9.992,6744 | confirma a ponta superior |
| +1 `XFIG27`, -1 `XFIJ27` | 69,41 | 20.184,0085 | **refuta** a compensação: é a soma das pontas |
| +2 `XFIG27`, -1 `XFIJ27` | 10.181,75 | 30.305,9271 | **refuta** a compensação |
| +1 `WING27`, +1 `XFIG27` | | 16.312,8300 | soma exata das duas |
| +1 `WING27`, -1 `XFIG27` | | 16.148,9162 | 34,67 abaixo da soma |
| +1 `BITF27`, -1 `BITG27` | | 7,5863 | o `BIT` compensa entre vencimentos |
| +2 `BITF27`, -1 `BITG27` | | 1.357,7138 | idem |
| +1 `WING27`, +1 `BITF27` | | 7.541,0390 | soma exata das duas |
| +1 `WING27`, -1 `BITF27` | | 7.531,4360 | 2,40 abaixo da soma |

O que se lê disso, sem que o Manual diga:

- **Cada vencimento da curva é um fator `f` da equação 7.45.** A exposição não se soma pelo nome `XFI`.
  O Manual fala só em "f-ésimo FPR",
  [seção 7.10.2.1, p. 362](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=362).
- **O envelope são os cenários 9999 (superior) e 10000 (inferior) do arquivo de curva**
  (`CenariosTipoCurva`), no prazo que o contrato tem em cada dia.
- **As partes se somam dia a dia, e não pelo risco de cada uma.** A ponta vendida de `XFIG27` perde
  9.992,6744 acumulados em D+1 e 9.958,0047 em D+2. Sozinha, vale o pior dia, D+1. Com o `WING27`, o pior
  dia da soma é D+2, e por isso o total é o do `WING27` mais 9.958,0047: 34,67 a menos. Com o `BITF27`
  vendido é igual: 1.342,9238 em D+1 e 1.340,5245 em D+2, 2,40 a menos.
- **O `BIT` se comporta como o conjunto independente da seção 7.10.2.2:** compensa por cenário entre os
  seus contratos e tem o pior cenário escolhido separado do resto. O arquivo `MP` não o marca no indicador
  de fator independente. `ETH` e `SOL` não foram testados.

A conta que refaz as margens de `XFIG27`, `BITF27` e `BITG27` usa os arquivos de curva, com interpolação
exponencial entre os vértices, o preço de referência do arquivo `MT`, multiplicador 10 (`XFI`) e 0,01
(`BIT`). O prazo hoje é de 38 (`XFIG27`), 25 (`BITF27`) e 43 (`BITG27`) dias úteis de juros, e em D+1 e
D+2 caem 2 e 3 dias, porque 24/12 é dia útil sem pregão.

### Os dados entram como argumento

O pacote não baixa nem lê arquivo. Assim um teste pode usar cenários sintéticos, e uma mudança de layout da
B3 não altera o cálculo. `Future` e `Scenarios` guardam uma cópia do que recebem, para que uma matriz
reaproveitada depois não misture cenários de versões diferentes. A cópia é só de leitura. Isso evita um
engano, e não quem reativa a escrita de propósito pelo NumPy.

**Como conferir:** `test_scenarios_keep_their_own_levels` e `test_levels_refuse_a_write`, em
[`test_portfolio.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_portfolio.py). Nenhum módulo de `src/` importa rede ou abre arquivo.

### O preço vem do documento da B3, e não de outra biblioteca

**O documento:** define o preço de cada instrumento, [Fórmulas, seção 3, p. 33](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=33) a 69, e até a
matemática auxiliar: a normal acumulada com os coeficientes, [Fórmulas, seção 6.2 a, p. 92](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=92), e o
código da bivariada, [Fórmulas, seção 6.2 c, p. 93](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=93).

**Escolha:** implementar aqui essas fórmulas. Foram descartadas duas alternativas:

- **Depender de uma biblioteca de preços**, como as planejadas `purepricing`
  ([greenfield#50](https://github.com/guilhermegor/greenfield/issues/50)) e `purepricing-br`
  ([greenfield#51](https://github.com/guilhermegor/greenfield/issues/51)). Elas dizem quanto vale o
  instrumento, e este pacote diz quanto a B3 pede de margem. Um método melhor lá afastaria a margem daqui.
- **Receber a função de preço como argumento.** Só a do documento é válida, e outra daria uma margem errada
  sem aviso.

**Custo:** uma fórmula como a de Black-Scholes pode existir nos dois lugares. É de propósito, porque cada
cópia segue um dono diferente.

**Uso previsto:** uma
biblioteca de preços pode servir de comparação nos testes, com tolerância, como dependência só de
desenvolvimento.

**Como conferir:** as dependências de execução em
[`pyproject.toml`](https://github.com/guilhermegor/purecore-b3/blob/main/pyproject.toml) não têm nenhuma
biblioteca de preços.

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

O resultado de uma etapa sozinha parece uma margem e não é. Só `calculate_risk` e `calculate_balance` são públicos. `core0` é um
subpacote para que `core1` e `core2` possam ter uma função de mesmo nome.

**Como conferir:** as etapas estão em `src/purecore_b3/_internal/closeout/`, e nenhuma aparece no
[índice de nomes públicos](api/reference.md).

### O prazo de cada dia vem de datas

**Decisão do dono, 28/12/2026:** `count_closeout_terms` recebe a data do cálculo, o vencimento e o último dia
do encerramento, e conta os prazos. O `purecalendars` é dependência **obrigatória**, e só
`_internal/utils/dates.py` o importa. Contar à mão é fácil de errar: com o prazo caindo um dia útil
por dia, 76 de 742 margens de `DI1` do arquivo `MT` batiam; com o calendário, as 742
([#4](https://github.com/guilhermegor/purecore-b3/issues/4)).

**Leitura, nenhum documento a escreve:** o dia `t` dos cenários é a `t`-ésima sessão de negociação, e
o prazo de uma taxa em D+t conta os dias úteis a partir da data dessa sessão. Por que `days_to_maturity`
conta sessões, e o que não se sabe de `near_maturity_days`, está
[abaixo](#days_to_maturity-conta-sessoes).

**Vencimento:** um que não é dia útil da taxa, como 25/12 ou um sábado, levanta `ValueError`: quase
sempre é erro de digitação. Um dia útil sem sessão, como 24/12, é aceito e contado: os prazos de uma
curva existem nessa data, e um contrato sem sessão pela frente não passa calado, porque `Future` recusa
`days_to_maturity=0`. No arquivo de instrumentos de 23/12/2026, nenhum dos 624 futuros com vencimento de
hoje em diante vence num dia assim.

**Conferência com o mesmo arquivo:** os dias úteis da taxa batem com `WDRWL_DAYS` nos 624 futuros. As
sessões batem com `WRKG_DAYS` em 622: no `DAPK55` e no `DAPQ60`, que vencem em 2055 e 2060, a B3 conta 2
e 3 sessões a mais.

**Como conferir:** no arquivo de instrumentos de 23/12/2026, o `DOLG27` tem `WDRWL_DAYS` 26 e
`WRKG_DAYS` 24, o `DI1F27` 6 e 4, e o `DI1F28` 257 e 253. São os casos de
[`test_calendar.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_calendar.py).

**Limites:** o calendário é calculado por regra (feriados nacionais, 24/12 e o último dia útil do ano),
não é o publicado pela B3. Um fechamento extraordinário não aparece. Até 2021 a B3 também fechava em
feriados de São Paulo, que ele não tira: datas de cálculo antigas não foram conferidas.

**Rejeitado:** dependência opcional; receber o prazo já contado; um campo novo em `Scenarios`; o prazo
`n - t`; o prazo `n - t - 1`, que só coincide com o calendário nos primeiros dias depois de 23/12; e
deixar de corrigir o primeiro ajuste do DI1 pelo CDI, que a fórmula 6 manda corrigir
([Fórmulas 1.22, seção 2.2 g, p. 6](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=6)).
Os resultados contra o `MT` estão em [Validação](validation.md).

**Custo:** o `purecalendars` traz o `pandas`. Numa instalação limpa do Python 3.11 no Linux, o
`site-packages` passou de 109 MB para 210 MB. `import purecore_b3.core0` continua sem carregar o
`pandas`; importar `purecore_b3.calendar` custa perto de um segundo, medido numa máquina de
desenvolvimento.

## `days_to_maturity` conta sessões

**Decisão (leitura, nenhum documento lido a escreve):** `days_to_maturity` é o número de sessões de
negociação até o vencimento (`WRKG_DAYS`), e não o de dias úteis da taxa (`WDRWL_DAYS`). Em 23/12/2026
o `DOLG27` tem 24 sessões e 26 dias úteis.

São dois usos do número, e a evidência vale só para o primeiro.

**1. Checagem do vencimento no encerramento: sessões.** O `core0` compara o número com o último dia do
encerramento, que é contado nas colunas dos cenários, e uma coluna é uma sessão. Passar 26 no lugar de 24
faz um contrato parecer mais longe do vencimento do que está: perto de um feriado, a checagem pode passar
quando deveria recusar.

**2. Subcarteira de vencimento próximo (`near_maturity_days`): não se sabe.** O Manual conta "dias" sem
nomear o calendário
([seção 7.6.8, p. 341-342](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=341)),
e nada lido diz em que calendário está o `PRAZO_PARA_SUBCARTEIRA`. O pacote usa o mesmo
`days_to_maturity`, em sessões. Como toda sessão é um dia útil da taxa, a contagem em sessões nunca é
maior, e pode pôr **mais** contratos perto do vencimento. Isso pode aumentar ou diminuir a margem: a
segunda carteira do máximo passa a deixar de fora também esses contratos, no lugar da carteira que a B3
mediria, e some quando todos ficam perto.

**Teste em aberto:** na sessão de 28/12/2026, o `DI1F27` tem 3 sessões e 4 dias úteis até o vencimento, e o
limite dele é 3. A carteira de `DI1F27` contra `DI1F28` então difere entre os dois calendários. Quando o
simulador passar a essa sessão, enviar o par e comparar com o `DI1F28` sozinho
([#4](https://github.com/guilhermegor/purecore-b3/issues/4)).

A transição de liquidez também é contada em "dias" sem calendário nomeado
([seção 7.4.1, p. 253](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=253)).

**Como conferir os contadores:** o arquivo de instrumentos da B3 traz os dois por vencimento, e o
`purecalendars` os reproduz (`DatesBRB3` e `DatesBRAnbima`).

## Transição de liquidez do 1º vencimento

**Leitura (nenhum documento lido a escreve):** em 23/12/2026 o 1º vencimento é daqui a 4 sessões. O do
`DDI`, com transição de 2 dias, perde a liquidez a partir de D+2. O do `DOL` e do `WDO`, com 1 dia, a
partir de D+3, depois do encerramento em D+2. O `SCSF704` se comporta como o `DDIF27` mantido até o
vencimento, embora a
[tabela de parâmetros](https://www.b3.com.br/data/files/D8/42/26/36/88C76910B57CA369AC094EA8/Parametros_PT.pdf)
(itens 18 e 19) não dê transição para o `SCS`.

**Consequência:** `DOLF27` e `WDOF27` são iguais ao `MT` do dia 2. No `DDI`, no `DOL` e no `SCS`, informe
`liquidity_transition_day` no 1º vencimento dentro da transição: sem o limite novo, o encerramento que
chega a esse dia é recusado. Para o `SCS`, use a do `DDI`, 2 sessões antes do vencimento: é leitura
nossa, medida em 28/12/2026. O valor do `DDIF27` não é igual a nenhum dia do `MT` e não tem explicação.

**Como conferir:** a tabela em [Validação](validation.md).

## Opções

As funções de [`options.py`](https://github.com/guilhermegor/purecore-b3/blob/main/src/purecore_b3/_internal/closeout/options.py)
dão o prêmio que o encerramento usa. Os testes estão em
[`test_options.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_options.py) e em
[`test_core0_options.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0_options.py).
As páginas abaixo são da [versão 1.22 das Fórmulas](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=85), que o
[Método](method.md) cita com link.

### A margem mínima é a da versão 1.22, não a do Manual

O [Manual, seção 7.6.9, p. 342](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=342),
de 06/07/2026, ainda descreve o procedimento por delta. As Fórmulas 1.22, seção 6.1, p. 85 a 91, de
dezembro de 2026, o substituem pelo procedimento por preço de exercício limite e payoff.

**Escolha:** seguir o documento mais novo. **Descartado:** o procedimento por delta, e o maior dos dois.

O [Manual de 30/11/2026, seção 7.6.9, p. 373 a 377](https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=373), já abandona o delta, mas
**discorda das Fórmulas** sobre quando a regra vale: nele, ela vale para todo conjunto
liquidamente vendido depois dos passos 2.2 e 2.3, agrupado por ativo-objeto, vencimento e tipo,
e as Fórmulas pedem também uma lançada além do preço de exercício limite (passo 2.b) e um pior
payoff negativo além de um limite (passo 3.e), somando compras e vendas. As citações estão em
[Método](method.md#onde-o-manual-de-30112026-discorda).

**Escolha:** continuar nas Fórmulas, mais novas e mais precisas, até o simulador da B3 responder
([#66](https://github.com/guilhermegor/purecore-b3/issues/66)). Se ele responder, segue-se o
simulador. Se não responder na semana de 04/01/2027, o pacote passa a usar a maior das duas
leituras: na dúvida, ele não fica abaixo da B3. O mesmo vale para a opção flexível
lançada. **A margem do pacote pode ficar abaixo da da B3.** Medido com um script à parte, com os
cenários públicos de 23/12/2026 do dólar, 10 calls `DOLG27` lançadas no dinheiro e 10 futuros
comprados, em que o pior cenário é uma queda:

| `minimum_delta` | pacote (Fórmulas) | regra do Manual | diferença |
|-----------------|-------------------|-----------------|-----------|
| 0 | R$ 406.156 | R$ 470.567 | +15,9% |
| 0,05 | R$ 406.156 | R$ 500.217 | +23,2% |
| 0,25 | R$ 406.156 | R$ 618.817 | +52,4% |

Uma call e uma put lançadas no dinheiro, 10 de cada, dão +7,8%, +11,5% e +25,9% com os mesmos
deltas. A linha de delta 0 é o piso: não depende de nenhum valor suposto para o `minimum_delta`,
que a B3 não publica. Os números maiores valem só com o delta de cada linha.
São hipóteses do script, e não dados da B3: volatilidade de 15%, taxas constantes, os dois deltas e,
para o pior payoff de cada tipo, os preços simulados das Fórmulas, que o Manual não define.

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
| opção flexível lançada, sozinha no ativo-objeto e vencimento | as p. 85 a 91 não a distinguem da listada, e o Manual, p. 342, inclui o balcão | o contrato é um conjunto: `P_p` é o valor de hoje, `P_cen` o do dia em que ele encerra (vencimento ou transferência), o multiplicador é o nocional e `S` é o `spot_factor`. O que a regra muda é pago no dia em que a opção é paga. Nunca comparado com a B3 |
| passos 4.c e 4.e, p. 89 | contam quantidades, e não tratam de tamanhos de contrato diferentes | com compra e venda de multiplicadores diferentes no mesmo conjunto, levanta `UncoveredPositionError`: uma compra pequena cobriria uma venda grande e a margem sairia menor. Descartado: somar em unidades do ativo |

### Leituras do encerramento das opções

| Ponto | O que o documento diz | O que o pacote faz, e por quê |
|-------|----------------------|-------------------------------|
| opção sobre ação que vence até o prazo mínimo, Manual p. 282-283 | "liquidação financeira para dois dias" | paga em vencimento + 2, e o chamador informa `underlying_traded_spot`; sem ele, levanta `UncoveredPositionError` nas fórmulas `60`, `61` e `64`; nas `62`, `63`, `65` e `69`, sobre futuro, a resposta é `False` pela própria fórmula. Dois `True` e `False` para o mesmo ativo-objeto levantam `ValueError`. O que cair depois de D+T fica em D+T, como todo fluxo ([Manual, seção 7.4.1, p. 253](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=253)). Descartado: um valor padrão, que paga no dia errado sem aviso. As versões 0.2.3 e 0.2.4 pagam um dia antes. No dia do prazo mínimo, a opção financeira é encerrada por operação, que liquida no mesmo dia que o exercício dela. Num conjunto cujas opções são pagas em dias diferentes, a margem mínima que o muda levanta `UncoveredPositionError`: nenhuma página diz como reparti-la |
| liquidação no vencimento, Manual p. 258 | "data de liquidação esperada" | o dia seguinte ao vencimento, como o prêmio de uma operação. Descartado: o próprio dia, que adianta o pagamento sem documento |
| vence depois do primeiro dia possível e antes do fim do encerramento | o Manual só descreve o vencimento anterior ao prazo mínimo | levanta `UncoveredPositionError` |
| `P_cen` com encerramento em vários dias | não diz qual dia usar | se a regra acrescentaria pagamento em algum dos dias, levanta `UncoveredPositionError` |
| unidades de negociação diferentes no mesmo ativo-objeto e vencimento | não trata | levanta `UncoveredPositionError`: os exercícios estão em escalas diferentes, e a regra poderia desligar sem aviso |
| cenários empatados como o pior | "apenas o pior cenário" | cada um recebe o próprio pagamento, e vale o pior. Descartado: a primeira linha, que faz a margem depender da ordem dos cenários |
| conjunto em que a margem mínima fica abaixo dos prêmios, Fórmulas p. 91 | `max(Σ min(...); Pay_min)` toma o lugar do valor das lançadas | o conjunto paga menos e abate o acréscimo dos outros; vale o pior entre a carteira com a regra inteira e sem ela (Manual p. 349). Descartado: só os acréscimos, que o documento não diz. Num conjunto que encerra em vários dias, a redução é deixada de fora. Quando o conjunto das compras e o das vendas do mesmo objeto e vencimento se qualificam, cada um tem o mesmo `Pay_min` de piso, "por conjunto"; descartado: um só piso na soma dos dois. Conferir: comparar com o simulador |
| momento da margem mínima, Manual p. 349 | "após a adoção dos procedimentos de subcarteira" | só a pior subcarteira recebe a regra, ou todas as empatadas como pior |
| opção elegível ao recurso de liquidez | o recurso usa os fluxos das posições elegíveis | o prêmio entra nos fluxos elegíveis, e o que a margem mínima muda no conjunto também, quando todas as lançadas dele são elegíveis. Com só parte delas elegível e a regra mudando o conjunto, levanta `UncoveredPositionError`: nenhuma página diz como o `M*` se divide entre as opções |
| PU dos futuros na fórmula 63, Fórmulas seção 3.1 h | `PU = N / i` | `N` é o `trading_unit`, e o `i` de cada prazo vem de um cenário. O arquivo `MP` só traz os qualificadores `1` e `4`: o fator do futuro-objeto é informado em `di_terms` |
| exercício de opção sobre DI1 antes do prazo mínimo, Manual p. 258, figura 7.8 | "valor intrínseco da opção na data de vencimento", também na opção sobre futuro | fluxo em dinheiro um dia depois. A página não trata a posição em DI1 que o exercício gera, e o pacote não a projeta |
| opção lançada da fórmula 63, Fórmulas seção 6.1 | compara o preço do ativo-objeto com os exercícios | levanta `UncoveredPositionError`: o exercício é uma taxa, e o documento não diz como compará-los |
| opção lançada da fórmula 69, Fórmulas seção 6.1 | não trata moeda estrangeira | levanta `UncoveredPositionError`. Descartado: converter o payoff pela taxa do dia ou do cenário, que o documento não diz e pode dar margem menor. |
| opção comprada ainda não liquidada | o Manual não cita o prêmio | [`unpaid_premium`](#premio-ainda-a-pagar-de-uma-opcao-comprada-unpaid_premium), leitura nossa |

**Como conferir:** os testes de `test_core0_options.py`. Nenhum número do encerramento foi comparado com o
simulador através de `calculate_risk`, ver [Validação](validation.md).

### Exercício de opção sobre futuro de DI (fórmula `63`) dentro do encerramento

Esta é uma **exceção** à regra de nunca aproximar em silêncio.

- **O que o pacote faz:** paga o valor intrínseco, em dinheiro, um dia depois, como o Manual
  descreve para a opção listada que vence antes do prazo mínimo, "como opção sobre índice ou opção
  sobre futuro" ([Manual, seção 7.4.2.1 (b), p. 258, figura 7.8](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=258)).
- **O que se sabe:** o exercício abre uma posição no futuro
  ([MPO 10/11/2026, seção 7.2, p. 148-149](https://www.b3.com.br/data/files/23/04/ED/06/335C1A108E6A2C1AAC094EA8/MPO%20da%20Camara%20B3.pdf#page=148); no DI1, OC 034/2025-VPC, cláusula 4,
  [p. 30](https://www.b3.com.br/data/files/BB/B1/68/03/49818910A3717F79AC094EA8/OC%20034-2025-VPC%20ALTERACAO%20DO%20CONTRATO%20FUTURO%20DE%20DI%20E%20REPUBLICACAO%20DOS%20CONTRATOS%20DE%20JUROS_PT.pdf#page=30) e [p. 36](https://www.b3.com.br/data/files/BB/B1/68/03/49818910A3717F79AC094EA8/OC%20034-2025-VPC%20ALTERACAO%20DO%20CONTRATO%20FUTURO%20DE%20DI%20E%20REPUBLICACAO%20DOS%20CONTRATOS%20DE%20JUROS_PT.pdf#page=36)). Para o encerramento, o Manual de Administração de
  Risco mostra só o valor intrínseco.
- **O que não se sabe:** se o CORE projeta essa posição. Se projeta, faltam os ajustes depois do primeiro,
  e **a margem pode ficar abaixo da da B3, sem erro nenhum**.
- **Vale além da `63`:** para as outras opções sobre futuro em que o contrato entrega o futuro (`62` e
  `65`). As opções de dólar e de Ibovespa liquidam em dinheiro.
- **Decisão:** esperar o simulador da B3 ([#66](https://github.com/guilhermegor/purecore-b3/issues/66)). Se ele não responder, o pacote passa a
  levantar erro neste caso.
- **Como conferir:** [#76](https://github.com/guilhermegor/purecore-b3/issues/76) e o simulador
  da B3 ([#66](https://github.com/guilhermegor/purecore-b3/issues/66)).

### Leituras do apreçamento

- **Normal acumulada, p. 92:** a fórmula impressa dá a cauda à esquerda de `−|x|`. Para `x > 0` o pacote usa
  `1 − N`. Conferido contra `math.erfc`.
- **Limites `lim` da fórmula americana, p. 40 a 42:** `min(γ; 300/log(S))` só é aplicado quando a base é
  maior que 1. Com base menor ou igual a 1 o limite impresso ficaria negativo ou indefinido, e a potência não
  estoura. `log` é lido como logaritmo natural.
- **Aproximação americana sem valor confiável:** o pacote levanta `UncoveredPositionError` se o resultado não
  for finito, passar do preço do ativo, ficar abaixo do valor intrínseco ou abaixo do europeu por mais de
  0,1% do maior entre preço e exercício, ou se ficar negativo (a folga aceitaria um prêmio de −0,10 num
  exercício de 100; um resíduo de arredondamento até 1e-9 do exercício vira zero). A aproximação fica um pouco abaixo do europeu em alguns casos, e a
  folga de 0,1% é escolha do pacote.
- **`float64` no lugar de `Decimal`:** prêmio é resultado de modelo aproximado.
- **Sem cobertura:** fórmula `68`, porque a seção 2.3 j, p. 19, define `F = F(S; i; c)` e usa `S` na fórmula;
  a `67` e a `71` lançada, abaixo; e as opções flexíveis
  ([#10](https://github.com/guilhermegor/purecore-b3/issues/10)).

### Fórmulas 67 e 71: o que está definido

**Opção comprada da fórmula 71:** o fluxo é zero. O [Manual de 30/11/2026, seção 7.10.1.1, p. 395 e 396](https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=395)
diz que ele é "sempre nulo", com exercício discreto ou contínuo, e a [seção 2.3 k das Fórmulas, p. 21](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=21)
dá zero ao lado comprado. Ela fica na subcarteira 2, [Manual de 30/11/2026, seção 7.6.8, p. 373](https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=373).
Fica fora dos conjuntos da margem mínima, que só existe com opção lançada. O único fator pedido é o do
qualificador `1`, o que o arquivo `MP` de 23/12/2026 traz nos seus quatro grupos.

**Opção lançada da fórmula 71:** levanta `UncoveredPositionError`. O valor está definido (a maior quantidade
lançada do vencimento paga 100 pontos), e o dia do pagamento também, no contrato da opção de Copom: a
liquidação "ocorrerá no dia de sessão de negociação subsequente ao vencimento",
[Ofício Circular 034/2025-VPC, Anexo 7, p. 42](https://www.b3.com.br/data/files/BB/B1/68/03/49818910A3717F79AC094EA8/OC%20034-2025-VPC%20ALTERACAO%20DO%20CONTRATO%20FUTURO%20DE%20DI%20E%20REPUBLICACAO%20DOS%20CONTRATOS%20DE%20JUROS_PT.pdf#page=42). Não conferimos se uma circular posterior o revogou.
Falta:

- a margem mínima: a seção 7.6.9 do Manual usa o valor intrínseco e o prêmio, que a opção binária não tem, e
  nenhum texto a inclui ou exclui;
- a seção 2.3 k tem um caso de resultado já conhecido (`du ≤ dp` e `K = S`) que o Manual não tem, e não
  achamos onde a B3 publica o `dp`.

**Rejeitado:** calcular a lançada só com o pagamento, sem margem mínima, que nenhum documento dispensa.

**Fórmula 67:** levanta `UncoveredPositionError`. A [seção 2.3 b, p. 16](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=16) define o ajuste
diário, mas a seção 7.4.2.1 do Manual só descreve o encerramento de futuro, (a), e de opção com prêmio, (b):
faltam o encerramento de uma opção com ajuste, o dia de cada pagamento e do exercício, e a margem mínima. O
arquivo `MP` de 23/12/2026 não traz grupo nessa fórmula.

Sobre a margem mínima há um indício antigo: as Fórmulas [1.8, p. 72](https://www.b3.com.br/data/files/06/D0/66/A2/F1E62610D290A226790D8AA8/CORE%20-%20F%C3%B3rmulas%20e%20Mapeamentos%20-%20V1.8.pdf#page=72), [1.12, p. 78](https://www.b3.com.br/data/files/D9/F4/BF/BE/844148101E311E28AC094EA8/CORE%20-%20F%C3%B3rmulas%20e%20Mapeamentos%20-%20V1.12.pdf#page=78) e
[1.19, p. 84](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=84) a calculavam só sobre "a carteira de opções sem ajuste". A [1.22, seção 6.1,
p. 85](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=85) não diz mais "sem ajuste", e nenhum texto em vigor diz se a opção com ajuste lançada
entra.

**Nos outros módulos:** o `core1` usa os mesmos fluxos, zero na comprada, e recusa a lançada. O `core2`
recusa toda opção, porque derivativo é garantia do comitente. O `estimate_risk` continua sem aceitar opções. No
`core0`, a lançada é recusada na entrada, antes das subcarteiras. A comprada não pede cenário.

**Como conferir:** os testes com `binary` no nome, em [`test_core0_options.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0_options.py).

### Conferência com os prêmios de referência da B3

No arquivo de [prêmios de referência de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=RE261223.ex_),
`compra − venda` não depende da volatilidade, e confere as convenções:

- **Dólar (60) e IDI (61):** o mesmo fator de desconto sai dos dois, e o IDI dá o mesmo preço à vista em todos
  os vencimentos.
- **DI1 (63):** `compra − venda` é linear em `(1 + i_k)^(−Δds/252)`, e os dois coeficientes são os PUs do DI1.
  Isso confirma que a "compra" é uma compra de **taxa**.

Isso não confere o valor do prêmio em si, que depende da volatilidade. A aproximação americana é conferida
contra uma árvore binomial.

### O prazo de cada dia do encerramento é em dias de saque

**O documento:** o prazo das fórmulas é `ds / 252`, com `ds` o "Número de dias de saque para o vencimento do
contrato", Fórmulas 1.22, seção 3.2 a, p. 39. No dia `t` do encerramento, `t` conta **pregões**.

**Escolha:** quem chama passa os dias de saque que restam na data do `t`-ésimo pregão, e não os de hoje menos
`t`. Já `days_to_maturity`, `near_maturity_days` e `liquidity_transition_day` contam **pregões**.

**Evidência:** no simulador, a diferença das três opções de dólar cai de até 4,1% para até 0,4% quando o prazo
em D+5 é o do calendário da B3, ver [Validação](validation.md). Só foi medido em opções de compra de dólar, em
um encerramento de um dia.

**Como obter os prazos:** [`count_closeout_terms`](api/calendar.md) de `purecore_b3.calendar`, com a data da
sessão, o vencimento e o último dia do encerramento. O campo `rate_business_days` do resultado vai para o
campo de mesmo nome da `Option`, com hoje e os dias de D+1 a D+T.

## Volatilidade

As páginas são da versão 1.22 das Fórmulas, ver [Método](method.md). Os testes estão em
[`test_volatility.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_volatility.py).

| Ponto | O que o documento diz | O que o pacote faz, e por quê |
|-------|----------------------|-------------------------------|
| delta de uma opção de venda, p. 70 e 83 | `ΔG` com `φ`, que é negativo na venda | usa o delta de **compra** para as duas. A superfície vai de 0,01 a 0,99, e os prêmios de derivativos da B3 cumprem a paridade, o que pede uma só volatilidade por exercício. Conferido: ler a venda com o módulo do delta dela se afasta mais da B3 |
| índice do spline no prazo, p. 80 | não diz se são dias corridos ou de saque | dias de saque, como o `T` das fórmulas. Os dados não separam as duas leituras, porque quase todo vencimento cai em um vértice |
| volatilidade zero | a fórmula de prêmio a troca por 10⁻⁷, p. 38 | aceita zero na superfície (a do IDI tem zeros) e usa 10⁻⁷ no delta |
| volatilidade positiva abaixo de 10⁻⁷ no delta | a troca da p. 38 é da fórmula de prêmio; o delta, p. 70 e 83, usa `σ` sem troca | usa `max(σ, 10⁻⁷)` no delta, para não dividir por zero. Descartado: trocar só `σ ≤ 0`, que numa superfície sintética `[10⁻¹², 0,001]` muda a volatilidade implícita de 0,0005000000005 para 10⁻¹² |
| várias volatilidades servem | fica a de menor erro, p. 84 | segue o documento; só levanta se duas empatarem no menor erro |
| `Q = 1.000`, p. 82 | define o passo para `151 < Q < 1.000`, `151` e `1.001`, e nunca para `1.000`, o máximo | levanta `UncoveredPositionError`. Exige um *smile* com quase 100 pontos de amplitude |
| `P` e `Q` não inteiros, p. 80 e 82 | `Q` arredonda para cima; `P` não diz | `P` arredonda para baixo, para a partição não passar do último delta |

**Cenários:** a superfície é "para o cenário de risco analisado". O arquivo público
`CenariosTipoSuperficie261223.zip` traz todos, 10 mil cenários e os dias 0 a 10 de cada fator, e a `opendata-b3` o lê
(`surface_scenarios`). Eles entram como argumento.

## Problemas encontrados nos documentos

| Onde | Problema | O que o pacote faz |
|------|----------|--------------------|
| [Manual, seção 7.4.2.2, p. 277](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=277) | o texto do exemplo fala em perda de R$ 37.994 e valor recuperável de R$ 188.331, que não saem dos fluxos da figura 7.34 (saldo final −12.371) | segue a figura |
| [Manual, seção 7.7.1, p. 347](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=347) | soma −63.066 e −38.078 e imprime −101.114; a soma é −101.144 | usa a soma certa |
| [Manual, seção 7.7.1, p. 346](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=346) | imprime −207.974 para `PT_SemGar`, que pela definição é −68.078 | segue a definição |
| [Manual, seção 7.6.6, p. 341](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=341) | soma −63.066 e −68.078 e imprime −131.114; a soma é −131.144, como em [Manual, seção 7.4.2.6 (b), p. 316](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=316) | usa a soma certa |
| [Manual, seção 7.4.2.6, p. 307](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=307) | para o ativo doado com antecipação em D+2, o texto espera a liquidação em D+3 (ações) e D+2 (ETF); a [p. 291](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=291) e as figuras 7.52a e 7.52b dizem D+N+3, ou seja, D+5 e D+4 | **Leitura:** segue a p. 291, que as figuras repetem. **Descartado:** o D+3 (D+2) da p. 307, que conta com o ativo dois dias antes e pode reduzir a margem. Conferir: `test_lent_asset_returns_when_it_can_be_recalled` |
| arquivo [`FR`](https://www.b3.com.br/pesquisapregao/download?filelist=FR261223.zip) | lista a fórmula 14, que nem a 1.19 nem a [1.22](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf) definem. A 23 e a 24 só estão na 1.22. | levanta `UncoveredPositionError` na 14 |

## Curvas por vértice

### Duas funções, e os dias vêm de quem chama

**Escolha:** `convert_rates` transforma a taxa de cada vértice em fator, e `interpolate_curve` lê a curva no
prazo do contrato em cada cenário e dia. A entrada é `(cenários, dias, vértices)` e a saída é a matriz
`(cenários, dias)` que `Scenarios` guarda. Uma curva forward de preços usa só a segunda função.

**Por quê:** as funções de curva recebem os prazos prontos e não dependem de `purecore_b3.calendar`. Quem
chama dá os dias de cada vértice e o prazo que resta em cada coluna, que
[`count_closeout_terms`](api/calendar.md) conta, e por isso elas não supõem que o prazo cai um por coluna. As duas bases podem diferir: o arquivo
[`FP` de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=FP261223.zip) traz a curva `CUPOM` com base 360 e base de interpolação 252.

**Descartado:** uma função única, que receberia as duas contagens de dias de uma vez e não serviria à curva
de preços.

**Como conferir:** o [exemplo](examples.md#do-vertice-a-margem).

### A interpolação é a forward, sobre o fator

**O documento:** a versão 1.22 define quatro interpolações ([Fórmulas 1.22, seção 6.4, p. 96](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=96)) e não diz qual vale para cada curva.

**Leitura:** a forward (a) é a que o documento escreve para "preço ou fator ao período". A (b) entrega uma
taxa contínua, a (c), linear, é nova e está na seção seguinte, e a (d), spline, é a das curvas de
volatilidade.

**Entre vértices, na `PRE`:** nos arquivos `CN` nenhum vencimento de `IND` cai em um vértice da `PRE`. O arquivo
[`TS`](https://www.b3.com.br/pesquisapregao/download?filelist=TS261223.ex_) traz a `PRE` nesses prazos, com 3 casas no percentual. A forward, calculada
a partir dos valores do próprio `TS` nos prazos dos vértices do `CN` e arredondada em 3 casas, reproduz os 52
casos das sessões de 18, 21, 22 e 23/12/2026. A interpolação linear da taxa reproduz 22.

**Limite:** é uma curva composta em base 252, e o `TS` é de taxas de referência, não de cenários. Os vencimentos
de DI1 e de dólar conferidos abaixo caem em vértices, e não distinguem os métodos. A curva `CUPOM` continua em
aberto, na seção seguinte.

### Curvas de taxa simples em base 360: o método está em aberto

**O documento:** a versão 1.22 acrescenta a interpolação "Linear (360)", para taxa de juros linear em base
360 ([Fórmulas 1.22, seção 6.4 c, p. 97](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=97)). Ela não diz quais curvas a usam. A conversão de taxas e a forward não mudaram em
relação à 1.19.

**A curva afetada:** `CUPOM` é uma taxa simples em base 360. Mas o arquivo `FP` de 23/12/2026 traz para ela
`BASE_DE_INTERPOLACAO` 252, em dias de saque, e a fórmula linear conta dias corridos. Nenhuma curva de taxa
simples dos cenários tem base de interpolação 360.

**A fórmula impressa:** o último fator é `(n − DCa) / 360`. Uma interpolação linear dividiria por
`DCp − DCa`. Como está impressa, o valor quase não sai do vértice anterior.

**Escolha:** manter a forward e não implementar a linear. Descartado: implementar a fórmula impressa, ou
corrigir o denominador por conta própria.

**Quanto muda**, no cenário 9998 de 23/12/2026, para o prazo de 25 dias úteis (37 corridos), entre os
vértices de 12 e 40 dias corridos, com a curva `PRE` e o dólar do mesmo cenário:

| Leitura | Fator do cupom | Preço do dólar futuro |
|---------|----------------|-----------------------|
| forward, em dias úteis | 1,006041 | 5.685,65 |
| linear com o denominador corrigido | 1,005809 | 5.686,96 |
| linear como impressa | 1,002465 | 5.705,93 |

Entre a forward e a linear corrigida, a maior diferença de fator no primeiro ano é 0,054% (5 dias corridos),
e na curva toda é 0,12%.

**O que falta:** um texto da B3 que diga o método de cada curva, ou um preço dela entre dois vértices.

### Os dias de um vértice em D+1, D+2 e seguintes: os do arquivo

**Leitura, nenhum documento lido a escreve:** o arquivo `CN` traz um valor por vértice, sem a data de cada
dia do encerramento. Os dias de cada vértice, inclusive os corridos da `CUPOM`, são os do arquivo em todos os
dias. Só o prazo do contrato é contado por sessão.

**Como se sabe:** com os cenários de 23/12/2026 e um contrato de cada, encerrando em D+2:

| Posição | Dias do arquivo | Corridos contados de novo | B3 |
|------------------|-----------------|---------------------------|----|
| `DDIG27` comprado | 34.923,34 | 34.711,97 | 34.925,51 |
| `CHFG27` comprado | 42.586,52 | 42.452,90 | 42.590,74 |
| `T10M27` vendido | 25.786,49 | 25.320,98 | 25.780,78 |

A primeira coluna fica dentro do que as casas decimais publicadas explicam, e a segunda, fora. O
`GBPG27` também confere com os dias do arquivo. Veja
[Validação](validation.md#formulas-2-3-5-e-7-um-contrato-de-cada).

**Rejeitado:** manter fixos os dias de saque do vértice e contar os corridos a partir de cada sessão.

**Limite:** medido em uma sessão e quatro contratos, um por fórmula. Os vértices contados em dias de saque não mudam nas duas
leituras, e outra leitura não foi testada.

### No dia do vencimento o fator é 1

**O que o documento diz:** o fator é `i × t / T + 1` ou `(1 + i)^(t / T)`
([Fórmulas 1.22, seção 6.3 b e c, p. 96](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=96)), e os dois valem 1 com `t = 0`.

**Escolha do pacote:** nenhum documento lido diz o que pôr na coluna do dia do vencimento. A nossa leitura é
que o fator de juro e o de custo de carregamento são 1. Repetir a coluna anterior muda a margem sem aviso:
num índice que vence no último dia do encerramento, com fator de 1,005 na véspera, ela sai pela metade.
`interpolate_curve` continua a recusar o prazo zero, e quem chama preenche a coluna.

**Limite:** um preço forward não tem valor definido por essa conta.

### O que a conta não consegue distinguir levanta erro

**Taxa simples perto do limite:** o documento dá o valor mínimo para `i ≤ −T / t`, e só então o pacote o usa.
Logo acima do limite, `i × t / T + 1` se cancela: o que sobra é ruído binário, ou zero. Um fator abaixo de
`1e-7` com a taxa acima do limite levanta `ValueError`. **Descartado:** trocar pelo mínimo, que seria um
número cerca de um bilhão de vezes maior que o verdadeiro.

**Vértices muito distantes:** entre dois vértices, uma razão `Vj+1 / Vj` que não é um número normal do
`float64` perdeu precisão, e levanta `ValueError`. **Descartado:** interpolar em logaritmos, que mudaria o
último dígito dos resultados comuns. No prazo exato de um vértice vale o valor guardado, sem a razão.

**Como conferir:** `test_a_simple_rate_just_above_the_limit_is_refused` e
`test_vertices_too_far_apart_are_refused`, em
[`test_curves.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_curves.py).

### Fora dos vértices levanta erro

**O documento:** a fórmula usa o vértice "imediatamente anterior" e o "imediatamente posterior" ao prazo
([Fórmulas 1.22, seção 6.4 a, p. 97](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=97)), e não diz o que fazer quando falta um deles. A regra de repetir o primeiro ou o último
valor aparece só na spline ([Fórmulas 1.22, seção 6.4 d, p. 99](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=99)).

**Escolha:** `UncoveredPositionError`. **Descartado:** repetir a ponta, que daria um fator de outro prazo sem
aviso.

### A taxa entra em fração

O documento fala em taxa "em percentual", e a função recebe `0,1366` para 13,66%, como o arquivo
[`CN`](https://www.b3.com.br/pesquisapregao/download?filelist=CN261223.zip). Passar `13.66` não levanta erro e dá um fator errado.

### Conferência com os preços de referência de 23/12/2026

Cenário 9998 do arquivo [`CN`](https://www.b3.com.br/pesquisapregao/download?filelist=CN261223.zip), contra o preço de referência do arquivo
[`MT`](https://www.b3.com.br/pesquisapregao/download?filelist=MT261223.zip). Os códigos de capitalização do
`FP` (0 composta, 1 simples) são leitura deste confronto.

| Contratos | Curvas | Resultado |
|-----------|--------|-----------|
| dólar, até 1.258 dias úteis | `PRE` composta 252 e `CUPOM` simples 360 | `DOLG27` dá 5.687,39, contra 5.687,41; o maior desvio é 1,9 ponto |
| DI1 | `PRE` | de 0 a 22 pontos de PU, sempre acima; inferimos que o `CN` corta a taxa na quarta casa (abaixo) |
| `IND` e `WIN`, 36 a 493 dias úteis | `PRE` e `FCYBR` compostas 252 | não fecha com o `IBVSP` do `CN`, que é o fechamento |

**O índice:** o preço à vista que liga as curvas ao preço de ajuste é o valor de liquidação do Ibovespa, e não
o fechamento que o `CN` traz
([Validação](validation.md#preco-de-ajuste-do-futuro-de-ibovespa)). Com o valor de liquidação e as taxas do
arquivo [`TS`](https://www.b3.com.br/pesquisapregao/download?filelist=TS261223.ex_), a equação 3.7 do Manual de Apreçamento fecha nos 13 vencimentos de `IND`.
O Manual a escreve na seção do dia do vencimento do primeiro vencimento (3.1.4), e nenhuma das quatro sessões é um
dia desses: usá-la nelas é uma extensão nossa.
A `CYI` usada é a do mesmo dia, e o Manual pede a do dia útil anterior ([Manual de Apreçamento de Futuros, 07/11/2025, seção 3.1.4, p. 73](https://www.b3.com.br/data/files/82/03/D1/1D/12F6A9105B12E5A9AC094EA8/Manual%20de%20Aprecamento%20-%20Futuros%20-%20V59.pdf#page=73)). Por isso a
conta é em parte circular: ela mostra qual preço à vista a B3 usa, e não que a equação forma o preço do dia.

**As 4 casas do `CN`, uma inferência:** nenhum documento lido diz como o `CN` reduz as taxas a 4 casas. O que
se mediu, nas quatro sessões de 18 a 23/12/2026, comparando a `PRE` do cenário 9998 com a do `TS`:

- nos 43 vértices, a do `CN` nunca fica acima, e fica no máximo 0,0001 abaixo;
- só de 26 a 29 dos 43 ficam a até meia unidade da quarta casa, o máximo que um arredondamento deixaria;
- a `FCYBR` está na mesma relação com a curva `CYI`, nunca acima e a no máximo 0,0001 abaixo.

Daí inferimos que o `CN` **corta** a taxa na quarta casa. Com a `PRE` do `TS`, o PU dos 42 vencimentos de DI1
sai a no máximo 0,005 do preço de ajuste, nas quatro sessões, e por isso atribuímos ao corte os até 22 pontos
da tabela.

**Os arquivos completos de cenários não mostram o corte:** em 23/12/2026, o nível de hoje dos fatores 2962
(`PRE`, 43 vértices) e 2951 (`FCYBR`, 14) fica a no máximo meia unidade da quarta casa da `PRE` e da `CYI` do
`TS`, para cima e para baixo, como num arredondamento.

**O que isto muda no pacote:** nada. Ele calcula com os cenários que recebe.

## Posições colateralizadas pelo participante (`core2`)

O Manual, seção 7.9, não tem exemplo numérico. A conferência é contra a própria equação 7.37, somando todos os
subconjuntos. Nenhum número foi comparado com a B3.

| Escolha | Por quê | Descartado | Como conferir |
|---------|---------|------------|---------------|
| `N` é argumento obrigatório, 2 ou mais | é parâmetro da B3, que pode mudar por participante (7.9.2) | usar 2 como padrão | perguntar o `N` à B3 |
| com recurso de liquidez, o símbolo de toda operação a liquidar tem de estar em `eligible` | a equação 7.36 aplica o `VRL` à soma de todas as perdas transitórias, e a 7.6.5.1 só o dá a posições elegíveis; nenhuma página diz como juntar as duas | aplicar o `VRL` a posição não elegível, ou repartir o recurso | um cálculo da B3 com uma posição não elegível |
| conjunto independente de fatores levanta erro | o conjunto tem o seu próprio pior cenário, e a equação 7.36 precisa da perda de cada comitente em cada cenário | somar o pior do conjunto em todo cenário | um cálculo da B3 com um conjunto |
| fator independente usa a exposição de cada comitente, não a dos N somados | a estratégia é definida por carteira (7.9.1) | fixar o envelope pela exposição somada | um cálculo da B3 com um ETF independente em dois comitentes |
| o limite de liquidez diária vale para cada comitente | a mesma razão | dividir o limite entre os N | um cálculo da B3 com volume acima do limite |
| a subcarteira sem D+1 é a do participante inteiro | a equação 7.43 compara a perda do participante nos dois conjuntos | escolher o pior conjunto de cada comitente | comparar com a B3 uma carteira com D+1 |
| empate entre cenários vale a primeira linha | o valor é o mesmo | nenhum | não muda o risco |

Fora do cálculo: a definição do `N` (7.9.2), o valor das garantias que não são dinheiro em reais (7.9.3) e o
saldo operacional intradiário. A equação citada como (7.33) na p. 357 é, pelo texto, a 7.37.

**Desempenho:** a escolha dos N é feita cenário a cenário em Python. Com muitos comitentes, levar essa conta
para `_internal/closeout/` em `numpy`.

### Opções no `core1` sem margem mínima

**Escolha:** não aplicar. As Fórmulas 1.22, seção 6.1, p. 85, limitam o processo ao CORE 0 e ao CORE M, e o
Manual só o aplica na seção 7.7.4, do CORE0.

**O texto contrário:** o [Manual, seção 7.6.9, p. 342](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=342) descreve a margem mínima para as
posições em opções sem citar módulo. Lida assim, ela valeria no `core1`, e o número seria **maior** que o do
pacote.

**Como conferir:** com o risco de operações não alocadas que a B3 informar a um participante.

## Prêmio ainda a pagar de uma opção comprada (`unpaid_premium`)

**Esta é uma leitura nossa.** O Manual não cita o prêmio da operação original.

**Escolha:** `OptionPosition.unpaid_premium` é opcional, o total em reais ainda a pagar pela posição, 0 por
padrão. É um pagamento em D+1, igual em todos os cenários, somado aos fluxos do encerramento.

**Por quê:** o prêmio é pago na sessão seguinte à operação, e o encerramento "deve cumprir todas as obrigações
pendentes", com "a liquidação de obrigações pendentes" entre os procedimentos,
[Manual de 30/11/2026, seção 7.4.1, p. 275](https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=275). Na compra à vista ainda não liquidada o Manual conta
o pagamento de `Q × P` como fluxo, [seção 7.4.2.2 (a), p. 288](https://www.b3.com.br/data/files/40/F5/17/4E/25C22A100E75222AAC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=288).

**Como entra na conta:**

- é dívida já assumida, então fica em todas as subcarteiras, também naquela que deixa a opção de fora por estar
  perto do vencimento;
- fica fora dos fluxos elegíveis ao recurso de liquidez, o que dá a margem maior. Nenhum texto trata disso;
- não muda os conjuntos da margem mínima;
- no `core1`, os prêmios das compras do mesmo contrato são somados;
- só vale para posição comprada. Na lançada seria um valor a receber, que diminuiria a margem, e nenhum texto o
  cobre: levanta `ValueError`.

**O que foi rejeitado:** um preço por contrato (só parte da quantidade pode ser de hoje); um argumento geral de
pagamentos pendentes em `calculate_risk` (nenhum outro caso pede); um campo obrigatório.

**Limites:** com o campo em zero numa opção comprada hoje, a margem pode sair **menor** que a da B3, sem erro. Uma
opção comprada e vendida no mesmo dia não tem posição, então o prêmio líquido não pode ser informado aqui. O
simulador da B3 não tem campo de "não liquidada": nele a margem de opções compradas deu 0 com qualquer preço
([acima](#premio-de-opcao-comprada-e-ainda-nao-liquidada), sobre a margem por unidade), o que não mostra o que a
câmara faz com o prêmio pendente.

**Como conferir:** os testes com `unpaid` no nome, em [`test_core0_options.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0_options.py).
