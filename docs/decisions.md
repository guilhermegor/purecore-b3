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
No mesmo `PG`, os 68 grupos das fórmulas 1, 6, 8 e 10 têm `PRAZO_MINIMO_PARA_ENCERRAMENTO` igual a 2.

### A estratégia otimizada não é montada

O contrato que não sai no primeiro dia continua levantando erro: a estratégia ainda não foi implementada, e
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

**Dados que vêm da tabela e que o pacote ainda não usa:** os instrumentos de cada PFR, o instrumento de
imunização e a transição de liquidez. A transição muda o limite diário perto do vencimento e só é aplicada quando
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
aconteceu e não se sabe se o limite recebido está atualizado, informe o dia 1.

**Como conferir:** os testes com `liquidity_transition_day` em
[`test_strategy.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_strategy.py).

## Escolhas do pacote

### Uma posição sem cobertura levanta erro

**Por quê:** ignorar a posição daria uma margem errada, sem aviso: menor que a real, ou maior quando a
posição protege outra da carteira. `UncoveredPositionError` diz o motivo.

| Motivo | Por que não é calculado |
|--------|-------------------------|
| fórmula de risco fora de 1, 6, 8 e 10 | ainda não implementada ([#7](https://github.com/guilhermegor/purecore-b3/issues/7)) |
| não encerra e liquida dentro dos dias dos cenários | o Manual prevê "tratamentos específicos" depois de D+T, [Manual, seção 7.4.1, p. 253](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=253), ainda não implementados |
| vence antes do fim do encerramento | o fator de juro do contrato deixa de existir no meio da conta |
| precisa do encerramento otimizado, ou mistura primeiros dias diferentes num grupo dele | ainda não implementado ([#5](https://github.com/guilhermegor/purecore-b3/issues/5)) |

**Como conferir:** `test_position_outside_the_scope_raises`, em [`test_core0.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0.py), tem um caso
para cada motivo.

### Fatores e conjuntos independentes são declarados por quem chama

Alguns fatores usam o extremo do próprio envelope, sem relação com os outros,
[Manual, seção 7.10.2, p. 362](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=362). O pacote não lê arquivo, então `Future` exige `independent_factors` e `independent_set`,
sem valor padrão. Um fator declarado é calculado pelos envelopes, e um conjunto declarado, pelo seu
próprio pior cenário. Só o contrato que declara o fator recebe o envelope, porque a marca é do
mapeamento do grupo de instrumentos, e o mesmo fator é dependente em outros grupos. Rejeitado: valor
padrão vazio, porque esquecer daria uma margem errada sem aviso. O caso conhecido de fator é o futuro `XFI`
(`XFIG27`, `XFIJ27`), e o de conjunto, o futuro `BIT`. Acompanhe em [#11](https://github.com/guilhermegor/purecore-b3/issues/11).

**Como conferir:** `test_position_outside_the_scope_raises`, em [`test_core0.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_core0.py).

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
| só um termo que multiplica o preço pode ser independente (preço à vista e juro nas fórmulas 1 e 8, curva forward na 10); os demais levantam `UncoveredPositionError` | a equação 7.45 dá a ponta inferior à posição comprada, que é a ponta que perde só quando o preço sobe com o fator. Na taxa do DI1, ela daria ganho e uma margem menor sem aviso. O único futuro marcado no `MP` é o `XFI` | aplicar a equação a qualquer termo, ou inverter as pontas por conta própria |
| a soma das quantidades é arredondada em 8 casas | `0.1 + 0.2 - 0.3` em binário não é zero e trocaria a ponta | comparar a soma bruta com zero |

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
| [Manual, seção 7.6.6, p. 341](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=341) | soma −63.066 e −68.078 e imprime −131.114; a soma é −131.144, como em [Manual, seção 7.4.2.6 (b), p. 316](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=316) | usa a soma certa |
| [Fórmulas, seção 2.2 n, p. 10](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=10) | fórmula 8 impressa sem `M × N` | aplica os dois |
| arquivo [`FR`](https://www.b3.com.br/pesquisapregao/download?filelist=FR261223.zip) | lista as fórmulas 14, 23 e 24, que a versão 1.19 não define | levanta `UncoveredPositionError` |
