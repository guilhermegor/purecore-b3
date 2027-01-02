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
| `core1` | operações ainda não alocadas, sob o participante | ganho não compensa perda | 7.8, p. 352 | futuros e opções listadas, sem comparação com o simulador da B3 |
| `core2` | posições à vista alocadas, com garantia depositada pelo participante | em cada cenário, soma os N comitentes que juntos perdem mais; vale o pior cenário | 7.9, p. 355-357 | posições à vista |

O participante é o participante de negociação pleno (PNP) ou o participante de liquidação. O que
separa os módulos é **quem deposita a garantia** e se a operação já foi alocada a um comitente, não
se o investidor é pessoa física ou instituição.

## O que já é coberto

| Posição | Estado |
|---------|--------|
| Futuros das fórmulas de risco 1 a 3, 5 a 12, 15 a 18 e 20 a 24, e 13 já valorizando | coberto; a 18 antes de começar a valorizar, só se o [início vem depois dos dias dos cenários, ou no último](decisions.md#o-contrato-diz-se-o-swap-ja-comecou-a-valorizar) |
| Futuro da fórmula 4 (ouro), retirada da versão 1.22 | não coberto |
| Fator ou preço no prazo do contrato, a partir de uma curva por vértice | coberto, entre o primeiro e o último vértice, com preços e fatores positivos |
| Fator de risco independente, em termo que multiplica o preço | coberto, declarado no contrato |
| Conjunto independente de fatores | coberto, declarado no contrato |
| Transição de liquidez perto do vencimento | coberto, com o dia e o limite informados no contrato |
| Contrato com encerramento otimizado que não encerra no primeiro dia possível | recusado; só como estimativa, com `estimate_risk` ([#46](https://github.com/guilhermegor/purecore-b3/issues/46)) |
| Garantia em dinheiro, um grupo de recurso de liquidez, saldo e chamada de margem | coberto |
| Garantia em ações e cotas de ETF de renda fixa | coberto |
| Recurso de liquidez com conjunto independente de fatores | levanta erro |
| Garantia em outros ativos, mais de um grupo elegível e recurso de liquidez potencial | [falta](https://github.com/guilhermegor/purecore-b3/issues/30) |
| Futuros da fórmula 13 (SCC) antes de começar a valorizar, 19 (termo de metais) e 14 | [falta](https://github.com/guilhermegor/purecore-b3/issues/39) |
| Opções listadas com liquidação financeira, fórmulas 60, 61, 62, 64 e 65, com margem mínima, e 63 e 69 compradas | coberto; [limites](decisions.md#leituras-do-encerramento-das-opcoes); em 0.2.3 e 0.2.4, opção sobre ação perto do vencimento liquida um dia antes |
| Opção comprada da fórmula 71 (binária) | coberta, com fluxo zero |
| Prêmio ainda a pagar de opção comprada (`unpaid_premium`) | coberto, [leitura nossa](decisions.md#premio-ainda-a-pagar-de-uma-opcao-comprada-unpaid_premium) |
| Opções das fórmulas 67, 68 e 70, lançada da 71, e com fator ou conjunto independente | levanta erro |
| Ações e cotas de ETF de renda fixa: à vista, termo e empréstimo, com falha de entrega | coberto; [o que falta](decisions.md#o-que-falta-nas-posicoes-em-ativos) |
| Proventos em dinheiro do ativo tomado emprestado, informados em `Loan.payments` | coberto |
| Recompra do devedor após falha de entrega, em ações e cotas de ETF de renda fixa | coberto |
| Renda fixa privada: à vista a liquidar em D+1 (`BondTrade`) | coberto em `core0`, sem falha de entrega; [limites](decisions.md#renda-fixa-privada-o-que-a-secao-7423-nao-diz); não comparado com a B3 |
| Renda fixa pública: empréstimo (`PublicBond` em `Loan`), com falha de entrega | coberto em `core0`; [limites](decisions.md#renda-fixa-publica-o-que-o-texto-nao-diz); a taxa e o cupom vêm em `Loan.payments`; não comparado com a B3 |
| Compromissadas pré-fixadas de título público (`Repo`) | coberto em `core0`, sem falha de entrega; [limites](decisions.md#compromissadas-o-que-o-pacote-le-e-o-que-recusa); não comparado com a B3 |
| Compromissadas pós-fixadas, renda fixa pública à vista, a termo e em garantia, e empréstimo e falha de entrega de renda fixa privada | falta |
| Margem por unidade e deságio, do arquivo `MT` ([`unit_margin`](api/unit_margin.md)) | coberto; no simulador, a [compra de ação](validation.md#compra-nao-liquidada) e a [margem de opções](validation.md#opcao-comprada), com limites |
| Soma da margem de cada posição sozinha ([`theoretical_margin`](api/theoretical_margin.md)) | coberto; não é a margem da carteira |
| Balcão: swap, termo e opção flexível | coberto em `core0`: swap, termos `151` a `154` e opção flexível (a comprada sem condição nova; a lançada, só nas [condições da margem mínima](api/core0.md)); [o que falta](https://github.com/guilhermegor/purecore-b3/issues/10); não comparado com a B3 |
| `core2`: operações à vista colateralizadas pelo participante | coberto; [o que falta](api/core2.md) |

A margem das fórmulas 2, 3, 5 e 7 confere com a da B3 em um contrato de cada: veja
[Validação](validation.md#formulas-2-3-5-e-7-um-contrato-de-cada).

As fórmulas 13 e 18 pedem `Future.start`. Todas as fórmulas seguem a [versão 1.22](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=7), de dezembro de 2026, salvo as [variáveis das opções com barreira](method.md#documentos), que seguem a 1.19. Veja [Decisões](decisions.md#o-que-fica-sem-calculo-entre-as-formulas-13-14-18-e-19) para as
que faltam.

Uma posição fora dessa lista levanta `UncoveredPositionError`. Ela nunca conta como zero.

!!! warning "Fatores e conjuntos independentes são declarados por quem chama"
    Todo `Future` declara `independent_factors` e `independent_set`. Uma declaração errada dá uma margem
    errada sem aviso: o futuro `XFI` (como `XFIG27`) tem fator independente, e o futuro `BIT` (como
    `BITF27`) está em um conjunto. Veja
    [onde ler cada campo](usage.md#fatores-e-conjuntos-independentes).

!!! warning "O pacote não sabe se falta um provento do ativo tomado emprestado"
    Proventos em dinheiro são calculados quando informados em `Loan.payments`, que começa vazio. Se um faltar,
    não há erro, e a margem sai **menor** que a da B3. Veja
    [Decisões](decisions.md#proventos-do-ativo-tomado-emprestado).

!!! warning "As posições elegíveis ao recurso de liquidez também são informadas por quem chama"
    O pacote não confere `LiquidityResource.eligible`. Marcar um contrato que não é elegível reduz a
    margem sem aviso. Veja [Decisões](decisions.md#um-so-grupo-elegivel-informado-por-quem-chama).

!!! warning "A transição de liquidez também é informada por quem chama"
    Num DOL, WDO, DDI ou SCS perto do primeiro vencimento, `liquidity_transition_day=None` pode dar uma margem
    errada sem aviso. Veja [Método, 1.5](method.md#15-a-transicao-de-liquidez-muda-o-limite-perto-do-vencimento).
