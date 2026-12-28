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

**Detalhe:** as perdas permanente e transitória são somadas em `float64`, a soma é lida **uma vez** com 8 casas,
para que 0,29 guardado como 0,28999999999999998 não vire 0,28, e só então cortada. O mesmo vale para o saldo,
a chamada de margem e a escolha da pior carteira. Somar primeiro e arredondar depois é decisão do dono do
projeto (28/12/2026). Foi descartado ler cada perda com 8 casas e depois somar.

O que vale:

- O risco pode ficar até 0,000000005 acima da soma em `float64`, e isso só muda o centavo quando a soma está a
  essa distância, abaixo, de um centavo inteiro. Acontece em cenários reais: veja
  [Validação](validation.md#ordem-da-soma-e-do-arredondamento).
- `permanent_loss` e `transitory_loss` são lidas e cortadas cada uma por si. A soma delas pode ficar um centavo
  **abaixo** do risco e, em um caso de fronteira, um centavo **acima**: perdas de 0,009999996 e 0,999999998 dão
  risco 1,00 e parcelas 0,01 e 1,00. Na medição com cenários reais a soma nunca passou do risco.
- Sem garantia, a chamada de margem é o mesmo número que o risco, a menos do último bit do `float64`, porque as
  duas somas são feitas por caminhos diferentes.

**Como conferir:** `test_losses_are_added_before_they_are_read`, `test_margin_call_adds_before_it_reads` e
`test_real_scenarios_add_before_they_read`, em
[`test_core0.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0.py).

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

### Garantia em dinheiro, ações ou cotas de ETF de renda fixa

**Por quê:** um valor de mercado não pode passar como dinheiro. `collateral` é só dinheiro em reais, e um
ativo entra pela quantidade em `collateral_assets`, com o preço dos cenários. Não há argumento para o valor de
um ativo.

**Ilíquida sem `liquidity`:** o `VRL` é zero, então o valor todo é excesso e a garantia não dá benefício. É o
mesmo que o pacote faz para as posições sem recurso, e nunca reduz a margem. `LiquidityLimit` informa o `VRL`
quando nenhuma posição é elegível.

**Venda coberta e empréstimo coberto:** o ativo separado como cobertura não é garantia. Não o conte de novo em
`collateral_assets`, ou ele reduz a margem duas vezes, sem aviso.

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

**Escolha:** `LiquidityResource` descreve um grupo, e não há como informar outro. Sem ela, nenhum recurso é usado, que é a leitura que
pode aumentar a margem.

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

**Como conferir:** `test_among_scenarios_with_no_loss_the_smallest_balance_is_the_worst` e
`test_balance_with_no_loss_comes_from_the_portfolio_with_least_excess`.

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

### O que o encerramento de ativos ainda recusa

- ativo que não fecha até D+T, pelo limite diário ou por um horizonte curto
- termo vendido sem cobertura, depois de D+T, em quantidade acima do limite diário: a figura 7.47 mostra uma
  só compra a termo
- posição de recompra do devedor: o texto usa o preço `P4` e a figura 7.37a usa `P3`,
  [Manual, seção 7.4.2.2, p. 279](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=279). Não há função para ela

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

`settled` não tem valor padrão, e uma operação não liquidada sem preço ou sem dia levanta `ValueError`, para
que nenhuma margem zero apareça por omissão.

**Cuidado:** a margem `preço pago − pior preço de venda` só vale quando o recurso de liquidez cobre a venda
inteira. Sem `LiquidityResource`, a margem é o valor todo da compra.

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

### O que falta nas posições em ativos

| Não coberto | O que acontece |
|-------------|----------------|
| renda fixa privada e pública, operações compromissadas | não há como informar; não descreva um título como `Asset` |
| eventos corporativos do ativo tomado emprestado | não há como informar, e a margem sai **menor** que a da B3 |
| posição de recompra do devedor | não há como informar |
| entrega de um ativo que também está em garantia | levanta `UncoveredPositionError` |
| empréstimo doado que volta direto para uma carteira de garantias | levanta `UncoveredPositionError` |
| ativo doado que só serve a um empréstimo tomado que vence depois de D+T | levanta `UncoveredPositionError` |
| ativo que não fecha até D+T pelo limite diário ou pelo horizonte | levanta `UncoveredPositionError` |
| venda e devolução de empréstimo no mesmo dia, entregues só em parte | levanta `UncoveredPositionError` |
| termo vendido sem cobertura, depois de D+T, acima do limite diário | levanta `UncoveredPositionError` |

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

## Problemas encontrados nos documentos

| Onde | Problema | O que o pacote faz |
|------|----------|--------------------|
| [Manual, seção 7.7.1, p. 347](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=347) | soma −63.066 e −38.078 e imprime −101.114; a soma é −101.144 | usa a soma certa |
| [Manual, seção 7.4.2.2, p. 277](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=277) | o texto do exemplo fala em perda de R$ 37.994 e valor recuperável de R$ 188.331, que não saem dos fluxos da figura 7.34 (saldo final −12.371) | segue a figura |
| [Manual, seção 7.7.1, p. 346](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=346) | imprime −207.974 para `PT_SemGar`, que pela definição é −68.078 | segue a definição |
| [Manual, seção 7.6.6, p. 341](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=341) | soma −63.066 e −68.078 e imprime −131.114; a soma é −131.144, como em [Manual, seção 7.4.2.6 (b), p. 316](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=316) | usa a soma certa |
| [Fórmulas, seção 2.2 n, p. 10](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=10) | fórmula 8 impressa sem `M × N` | aplica os dois |
| arquivo [`FR`](https://www.b3.com.br/pesquisapregao/download?filelist=FR261223.zip) | lista as fórmulas 14, 23 e 24, que a versão 1.19 não define | levanta `UncoveredPositionError` |
