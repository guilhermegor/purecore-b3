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
os 116 grupos das fórmulas cobertas têm `PRAZO_DE_LIQUIDACAO` igual a 1.

**Limite:** isso deixa de valer quando
entrarem posições com outro prazo de liquidação, e a escolha terá que mudar.

### O ajuste de hoje não entra

**O documento:** o primeiro ajuste da conta usa "o preço de ajuste P1 simulado nos cenários",
[Manual, seção 7.4.2.1 (a), p. 255](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=255).

**Consequência:** as posições têm que estar marcadas ao preço de ajuste de hoje. Uma operação do dia, feita a
outro preço, ainda tem um ajuste a pagar ou receber que o pacote não soma. O mesmo vale para o
fluxo adicional das operações em *after hours* das fórmulas 10 e 11, [Fórmulas, seção 2.2 p e r, p. 11-12](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=11).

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
os 116 grupos das fórmulas cobertas têm `PRAZO_MINIMO_PARA_ENCERRAMENTO` igual a 2.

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
| `0` | positivo nas fórmulas 2, 3, 5, 7, 9, 17, 21 e 22 |
| `7` | positivo nas fórmulas 12, 15 e 21; na 22 não pode ser negativo, e zero vira o valor mínimo |
| `9` e `10` (índices) | não negativo hoje e positivo de D+1 em diante |

**O que nenhum documento diz:** quais termos recusar. O documento só trata o índice e o `v` iguais a
zero. Um índice zero depois de hoje apagaria a correção do dia, por isso é recusado.

**Limite:** o `S` das fórmulas 1 e 8 e o `v` das fórmulas 10, 11 e 20 aceitam qualquer sinal.

**Como conferir:** `test_level_that_would_hide_an_error_raises`, em
[`test_market_risk.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_market_risk.py).

### O fator de um dia das fórmulas 23 e 24 é o qualificador `-1`

**O documento:** o ajuste usa `(1 + i_ov)`, "Taxa de juros de 1 dia [overnight]", [Fórmulas 1.22, seção 2.2 i e j, p. 7-8](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=7).
O arquivo [`MP` de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=MP261223.zip) não dá
qualificador a essa taxa: os grupos têm só o `1` (`ESTR`, `SFR` ou `FTIE`), o `3` e o `8`.

**Escolha do pacote:** o contrato nomeia o cenário dela em `risk_factors[-1]`. O número é negativo para não
colidir com um da B3. O valor é o **fator** de um dia, `1 + i_ov`, como as outras taxas do pacote.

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
arquivo `MT`, de 0,28% a 1,5%. Veja [Validação](validation.md#preco-de-cada-formula-contra-o-arquivo-mt).

**Escolha:** calcular, porque a fórmula é a do documento.

**Por quê:** a diferença pode vir de como os níveis foram lidos do `CN`, e os níveis são entrada de quem
chama o pacote. Nada prova que a fórmula esteja errada, e nada prova que esteja certa: a margem dessas
quatro fórmulas não foi comparada com a B3.

**Descartado:** levantar `UncoveredPositionError`. Deixaria sem cálculo nenhum posições cuja fórmula o
documento define por inteiro.

**Como conferir:** repetir a tabela de [Validação](validation.md) e comparar a margem com o simulador
([#4](https://github.com/guilhermegor/purecore-b3/issues/4)).

### As fórmulas cobertas são iguais nas versões 1.19 e 1.22

**O que se fez:** as fórmulas de risco (p. 4-16) e de apreçamento (p. 33-38) da
[versão 1.22](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=4), de dezembro de 2026, foram lidas como páginas e comparadas com o código.

**Resultado:** 1, 2, 3, 5 a 12, 15 a 17 e 20 a 22 não mudaram. A fórmula 4 (ouro) saiu, na parte de
risco e na de apreçamento.

**Escolha:** retirar a 4. Um contrato com ela levanta `UncoveredPositionError`.

**Por quê:** a [versão 1.22](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=4), a atual, não a define, e os arquivos `MP` de 18, 21, 22 e 23
de dezembro de 2026 não têm contrato com ela. Os futuros de ouro usam a fórmula 11. Nenhuma versão do
pacote tinha sido publicada, então ninguém depende dela. A conferência, com os números, está no
[#27](https://github.com/guilhermegor/purecore-b3/issues/27#issuecomment-8148586527).

**Descartado:** manter a fórmula da 1.19, que calcularia um contrato que a B3 não mapeia mais.

**Como conferir:** `test_formula_without_coverage_raises`, em
[`test_market_risk.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_market_risk.py),
e a coluna da fórmula do arquivo [`MP`](https://www.b3.com.br/pesquisapregao/download?filelist=MP261223.zip).

## Escolhas do pacote

### Uma posição sem cobertura levanta erro

**Por quê:** ignorar a posição daria uma margem errada, sem aviso: menor que a real, ou maior quando a
posição protege outra da carteira. `UncoveredPositionError` diz o motivo.

| Motivo | Por que não é calculado |
|--------|-------------------------|
| fórmula de risco 13 ou 18 sem `Future.start`, 13 ainda sem valorizar, ou 19 | veja [o que fica sem cálculo](#o-que-fica-sem-calculo-entre-as-formulas-13-14-18-e-19) |
| fórmula de risco 14, ou outra fora da lista de futuros | nem a versão 1.19 nem a 1.22 a definem como futuro |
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

### A transição de liquidez não é aplicada

**O documento:** perto do primeiro vencimento, a B3 transfere o limite de liquidez diária para o vencimento
seguinte, e o contrato que a perdeu também pode ter o limite alterado, [Manual, seção 7.4.1, p. 253](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=253).
No exemplo do Manual, o limite dele vai a zero, [Manual, seção 7.4.2.7, p. 320](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=320). A
[tabela de parâmetros do modelo de risco](https://www.b3.com.br/data/files/D8/42/26/36/88C76910B57CA369AC094EA8/Parametros_PT.pdf) (PDF de uma página, de 25/04/2025), itens 18 e 19, dá o prazo: 1 dia antes do
vencimento para DOL e WDO, e 2 dias para DDI. Não se aplica aos demais. No exemplo do Manual, a ponta de DDI
muda dois dias antes do vencimento, [Manual, seção 7.4.2.7, tabela 7.4, p. 321](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=321).

**O que o pacote faz:** usa o `daily_liquidity_limit` recebido em todos os dias, e **não tem como perceber** a
transição. O arquivo [`LD` de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=LD261223.zip)
traz um só limite por contrato, e também não a mostra.

**Quando importa:** no DOL e no WDO a 3 dias úteis ou menos do vencimento, e no DDI a 4 ou menos. Ali o pacote pode supor um
encerramento que a B3 não aceitaria. O prazo vem de três regras:

- O encerramento começa em D+2, e a transição, um dia antes do vencimento (DDI, dois).
- Os três contratos têm encerramento otimizado (item 21 da tabela). Quem leva mais de um dia para sair já
  levanta `UncoveredPositionError`, então só o limite de D+2 entra na conta. Isso exige
  `optimized_closeout=True`, como a tabela manda.
- O vencimento seguinte passa a ter um limite **maior**. Com o limite antigo, ele sai em D+2 do mesmo jeito
  ou levanta erro, e a margem não fica errada.

**Descartado:** recusar todo DOL, WDO e DDI perto do vencimento, porque o pacote não reconhece contrato pelo
nome.

**Como conferir:** a tabela e o arquivo `LD` nos links acima. Acompanhe em [#26](https://github.com/guilhermegor/purecore-b3/issues/26).

### Os dados entram como argumento

O pacote não baixa nem lê arquivo. Assim um teste pode usar cenários sintéticos, e uma mudança de layout da
B3 não altera o cálculo. `Future` e `Scenarios` guardam uma cópia do que recebem, para que uma matriz
reaproveitada depois não misture cenários de versões diferentes. A cópia é só de leitura. Isso evita um
engano, e não quem reativa a escrita de propósito pelo NumPy.

**Como conferir:** `test_scenarios_keep_their_own_levels` e `test_levels_refuse_a_write`, em
[`test_portfolio.py`](https://github.com/guilhermegor/purecore-b3/blob/main/tests/unit/test_portfolio.py). Nenhum módulo de `src/` importa rede ou abre arquivo.

### O preço vem do documento da B3, e não de outra biblioteca

**O documento:** define o preço de cada instrumento, [Fórmulas, seção 3, p. 32](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=32) a 68, e até a
matemática auxiliar: a normal acumulada com os coeficientes, [Fórmulas, seção 7.1 a, p. 88](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=88), e o
código da bivariada, [Fórmulas, seção 7.1 c, p. 89](https://www.b3.com.br/data/files/7B/80/71/20/014A591029BEEC39AC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.19.pdf#page=89).

**Escolha:** implementar aqui essas fórmulas. Foram descartadas duas alternativas:

- **Depender de uma biblioteca de preços**, como as planejadas `purepricing`
  ([greenfield#50](https://github.com/guilhermegor/greenfield/issues/50)) e `purepricing-br`
  ([greenfield#51](https://github.com/guilhermegor/greenfield/issues/51)). Elas dizem quanto vale o
  instrumento, e este pacote diz quanto a B3 pede de margem. Um método melhor lá afastaria a margem daqui.
- **Receber a função de preço como argumento.** Só a do documento é válida, e outra daria uma margem errada
  sem aviso.

**Custo:** uma fórmula como a de Black-Scholes pode existir nos dois lugares. É de propósito, porque cada
cópia segue um dono diferente.

**Uso previsto:** quando houver opções ([#8](https://github.com/guilhermegor/purecore-b3/issues/8)), uma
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

O resultado de uma etapa sozinha parece uma margem e não é. Só `calculate_risk` é público. `core0` é um
subpacote para que `core1` e `core2` possam ter uma função de mesmo nome.

**Como conferir:** as etapas estão em `src/purecore_b3/_internal/closeout/`, e nenhuma aparece no
[índice de nomes públicos](api/reference.md).

## Problemas encontrados nos documentos

| Onde | Problema | O que o pacote faz |
|------|----------|--------------------|
| [Manual, seção 7.7.1, p. 347](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=347) | soma −63.066 e −38.078 e imprime −101.114; a soma é −101.144 | usa a soma certa |
| [Manual, seção 7.6.6, p. 341](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=341) | soma −63.066 e −68.078 e imprime −131.114; a soma é −131.144, como em [Manual, seção 7.4.2.6 (b), p. 316](https://www.b3.com.br/data/files/38/C7/92/BC/3508F910FC0436F9AC094EA8/Manual%20de%20Administracao%20de%20Risco%20da%20Camara%20B3.pdf#page=316) | usa a soma certa |
| arquivo [`FR`](https://www.b3.com.br/pesquisapregao/download?filelist=FR261223.zip) | lista a fórmula 14, que nem a 1.19 nem a [1.22](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf) definem. A 23 e a 24 só estão na 1.22. Mudar as outras para a 1.22 é outra tarefa ([#27](https://github.com/guilhermegor/purecore-b3/issues/27)) | levanta `UncoveredPositionError` na 14 |

## Curvas por vértice

### Duas funções, e os dias vêm de quem chama

**Escolha:** `convert_rates` transforma a taxa de cada vértice em fator, e `interpolate_curve` lê a curva no
prazo do contrato em cada cenário e dia. A entrada é `(cenários, dias, vértices)` e a saída é a matriz
`(cenários, dias)` que `Scenarios` guarda. Uma curva forward de preços usa só a segunda função.

**Por quê:** o pacote não tem calendário. Quem chama dá os dias de cada vértice e o prazo que resta em cada
coluna, e por isso o pacote não supõe que o prazo cai um por coluna. As duas bases podem diferir: o arquivo
[`FP` de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=FP261223.zip) traz a curva `CUPOM` com base 360 e base de interpolação 252.

**Descartado:** uma função única, que receberia as duas contagens de dias de uma vez e não serviria à curva
de preços.

**Como conferir:** o [exemplo](examples.md#do-vertice-a-margem).

### A interpolação é a forward, sobre o fator

**O documento:** a versão 1.22 define quatro interpolações ([Fórmulas 1.22, seção 6.4, p. 96](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=96)) e não diz qual vale para cada curva.

**Leitura:** a forward (a) é a que o documento escreve para "preço ou fator ao período". A (b) entrega uma
taxa contínua, a (c), linear, é nova e está na seção seguinte, e a (d), spline, é a das curvas de
volatilidade.

**Evidência que falta:** os vencimentos de DI1, dólar e índice conferidos abaixo caem todos em um vértice, e
não distinguem um método do outro. Entre vértices ficam os dias do encerramento.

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

### Os dias de um vértice em D+1, D+2 e seguintes: em aberto

**O que se sabe:** o arquivo `CN` traz um valor por vértice, sem a data de cada dia do encerramento. O vértice
da `CUPOM` é contado em dias corridos, e o da `PRE`, em dias de saque. Se o vértice guarda a contagem de dias
de saque, a contagem de dias corridos muda com a data: os vértices de 6 e 26 dias de saque ficam a 12 e 40
dias corridos de 23/12/2026, e a 9 e 37 de 28/12/2026.

**O que nenhuma fonte lida diz:** se, em D+t, o vértice é um prazo fixo ou uma data fixa. Foram consultados o
Manual de 06/07/2026, as Fórmulas 1.22 e os arquivos `CN` e `FP` de 23/12/2026.

**Escolha:** o pacote não supõe nenhuma das duas. Cada chamada usa uma lista de dias, e quem chama converte
cada dia com os seus quando eles diferem, como no [exemplo](examples.md#dias-do-vertice-em-cada-data).
Passar uma lista só para todos os dias é afirmar que a contagem não muda.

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
| DI1 | `PRE` | de 0 a 22 pontos de PU, sempre acima; é o que se espera se o `CN` corta a taxa na quarta casa |
| `IND` e `WIN`, 36 a 493 dias úteis | `PRE` e `FCYBR` compostas 252 | não fecha com o `IBVSP` do `CN` |

**O índice:** com o `IBVSP` 9998 (166.987), o `INDG27` sai cerca de 0,19% acima do preço da B3. O mesmo
desvio aparece em todos os vencimentos: os 13 de `IND` fecham com um preço à vista entre 166.658 e 166.682.
A leitura mais provável é que a curva `FCYBR` está certa e que o preço à vista é outro: o desvio é o mesmo
em todos os vencimentos, e uma taxa errada o faria crescer com o prazo. Não é uma causa confirmada
([Validação](validation.md)). **O que falta:** um documento
ou arquivo que diga qual preço do Ibovespa a B3 usa no preço de referência. O número 166.675 não está nos
arquivos conferidos, e o pacote não o calcula.
