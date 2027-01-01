# **purecore-b3** <img src="assets/hero.jpg" align="right" width="300" style="border-radius: 15px;" alt="Gráfico financeiro em fundo escuro, com a linha azul que cai e fica vermelha">

Implementação independente, em Python, do CORE (*Closeout Risk Evaluation*), o método de margem da câmara da B3.

O pacote só calcula: recebe a carteira e os cenários de risco como argumentos e devolve a margem.
Ele não baixa arquivo nem chama sistema algum. Quem precisa dos arquivos públicos usa o
[opendata-b3](https://guilhermegor.github.io/opendata-b3/), e quem quer o número da própria B3
consulta o simulador pelo [integrations-b3](https://guilhermegor.github.io/integrations-b3/).

---

## Conteúdo

| Seção | Descrição |
|-------|-----------|
| [Uso](usage.md) | Instalação e primeiro cálculo |
| [Exemplos](examples.md) | Receitas por tarefa |
| [Método](method.md) | Cada regra do cálculo, com documento, seção e página |
| [Decisões](decisions.md) | O que foi escolhido, por quê e como conferir |
| [Validação](validation.md) | O que já foi conferido com números da B3 e o que falta |
| [Referência da API](api/index.md) | Funções e tipos |

## Módulos

O manual da B3 define exatamente três.

| Módulo | O que calcula | Regra própria | Manual | Estado |
|--------|---------------|---------------|--------|--------|
| `core0` | posições alocadas, com garantia depositada pelo comitente (um fundo é um) | as posições se compensam dentro da carteira | 7.7, p. 344 | futuros e opções listadas |
| `core1` | operações ainda não alocadas, sob o participante | ganho não compensa perda | 7.8, p. 352 | [adiado](https://github.com/guilhermegor/purecore-b3/issues/14) |
| `core2` | posições à vista alocadas, com garantia depositada pelo participante | em cada cenário, soma os N comitentes que juntos perdem mais; vale o pior cenário | 7.9, p. 355-357 | [adiado](https://github.com/guilhermegor/purecore-b3/issues/15) |

O participante é o participante de negociação pleno (PNP) ou o participante de liquidação. O que
separa os módulos é **quem deposita a garantia** e se a operação já foi alocada a um comitente, não
se o investidor é pessoa física ou instituição.

## O que já é coberto

| Posição | Estado |
|---------|--------|
| Futuros das fórmulas de risco 1 a 12, 15 a 17 e 20 a 22 | coberto |
| Fator ou preço no prazo do contrato, a partir de uma curva por vértice | coberto, entre o primeiro e o último vértice |
| Fator de risco independente, em termo que multiplica o preço | coberto, declarado no contrato |
| Conjunto independente de fatores | coberto, declarado no contrato |
| Transição de liquidez perto do vencimento | coberto, com o dia e o limite informados no contrato |
| Contrato com encerramento otimizado que não encerra no primeiro dia possível | [falta](https://github.com/guilhermegor/purecore-b3/issues/5) |
| Garantia em dinheiro, um grupo de recurso de liquidez, saldo e chamada de margem | coberto |
| Recurso de liquidez com conjunto independente de fatores | levanta erro |
| Garantia em outros ativos, mais de um grupo elegível e recurso de liquidez potencial | [falta](https://github.com/guilhermegor/purecore-b3/issues/30) |
| Futuros das fórmulas 13, 18 e 19 (SCC, SCS e termo de metais), e 14, 23 e 24 | [falta](https://github.com/guilhermegor/purecore-b3/issues/7) |
| Opções listadas com liquidação financeira, fórmulas 60, 61, 62, 64 e 65, com margem mínima | coberto; [limites](decisions.md#leituras-do-encerramento-das-opcoes) |
| Opções das fórmulas 63, 67 a 71, e com fator ou conjunto independente | levanta erro |
| Ações e cotas de ETF de renda fixa: à vista, termo e empréstimo, com falha de entrega | coberto; [o que falta](decisions.md#o-que-falta-nas-posicoes-em-ativos) |
| Renda fixa, compromissadas, eventos corporativos, recompra e garantia no próprio ativo | falta |
| Margem por unidade e deságio, do arquivo `MT` ([`unit_margin`](api/unit_margin.md)) | coberto; no simulador, a [compra de ação](validation.md#compra-nao-liquidada) e a [margem de opções](validation.md#opcao-comprada), com limites |
| Balcão: swap, termo e opção flexível | [falta](https://github.com/guilhermegor/purecore-b3/issues/10) |

A margem das fórmulas 2, 3, 5 e 7 confere com a da B3 em um contrato de cada: veja
[Validação](validation.md#formulas-2-3-5-e-7-um-contrato-de-cada).

A versão 1.19 não define as fórmulas 14, 23 e 24. A [1.22](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=7), de dezembro de 2026, define a 23 e a
24, que ainda não são cobertas ([#7](https://github.com/guilhermegor/purecore-b3/issues/7)), e não
lista mais a fórmula 4.

Uma posição fora dessa lista levanta `UncoveredPositionError`. Ela nunca conta como zero.

!!! warning "Fatores e conjuntos independentes são declarados por quem chama"
    Todo `Future` declara `independent_factors` e `independent_set`. Uma declaração errada dá uma margem
    errada sem aviso: o futuro `XFI` (como `XFIG27`) tem fator independente, e o futuro `BIT` (como
    `BITF27`) está em um conjunto. Veja
    [onde ler cada campo](usage.md#fatores-e-conjuntos-independentes).

!!! warning "Evento corporativo de um ativo tomado emprestado não é visto"
    O tomador paga o provento, e não há como informá-lo: a margem sai **menor** que a da B3. Veja
    [Decisões](decisions.md#o-que-falta-nas-posicoes-em-ativos).

!!! warning "As posições elegíveis ao recurso de liquidez também são informadas por quem chama"
    O pacote não confere `LiquidityResource.eligible`. Marcar um contrato que não é elegível reduz a
    margem sem aviso. Veja [Decisões](decisions.md#um-so-grupo-elegivel-informado-por-quem-chama).

!!! warning "A transição de liquidez também é informada por quem chama"
    Num DOL, WDO ou DDI perto do primeiro vencimento, `liquidity_transition_day=None` pode dar uma margem
    errada sem aviso. Veja [Método, 1.5](method.md#15-a-transicao-de-liquidez-muda-o-limite-perto-do-vencimento).
