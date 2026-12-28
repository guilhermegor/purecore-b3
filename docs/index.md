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
| `core0` | posições alocadas, com garantia depositada pelo comitente (um fundo é um) | as posições se compensam dentro da carteira | 7.7, p. 344 | futuros listados |
| `core1` | operações ainda não alocadas, sob o participante | ganho não compensa perda | 7.8, p. 352 | [adiado](https://github.com/guilhermegor/purecore-b3/issues/14) |
| `core2` | posições à vista alocadas, com garantia depositada pelo participante | em cada cenário, soma os N comitentes que juntos perdem mais; vale o pior cenário | 7.9, p. 355-357 | [adiado](https://github.com/guilhermegor/purecore-b3/issues/15) |

O participante é o participante de negociação pleno (PNP) ou o participante de liquidação. O que
separa os módulos é **quem deposita a garantia** e se a operação já foi alocada a um comitente, não
se o investidor é pessoa física ou instituição.

## O que já é coberto

| Posição | Estado |
|---------|--------|
| Futuro de taxa de câmbio (fórmula 1), DI1 (6), índice (8) e curva forward (10) | coberto |
| Fator ou preço no prazo do contrato, a partir de uma curva por vértice | coberto, entre o primeiro e o último vértice |
| Contrato com encerramento otimizado que não encerra no primeiro dia possível | [falta](https://github.com/guilhermegor/purecore-b3/issues/5) |
| Garantias e recurso de liquidez | [falta](https://github.com/guilhermegor/purecore-b3/issues/6) |
| Demais fórmulas de futuros | [falta](https://github.com/guilhermegor/purecore-b3/issues/7) |
| Opções listadas com liquidação financeira | [falta](https://github.com/guilhermegor/purecore-b3/issues/8) |
| Ações, termo e empréstimo de ativos | [falta](https://github.com/guilhermegor/purecore-b3/issues/9) |
| Margem por unidade e deságio, do arquivo `MT` ([`unit_margin`](api/unit_margin.md)) | coberto; no simulador, só a [compra liquidada e a não liquidada](validation.md#compra-nao-liquidada) |
| Balcão: swap, termo e opção flexível | [falta](https://github.com/guilhermegor/purecore-b3/issues/10) |

Uma posição fora dessa lista levanta `UncoveredPositionError`. Ela nunca conta como zero.

!!! warning "Duas exceções que o pacote não percebe"
    Nos dois casos abaixo o resultado pode sair errado sem aviso.

    **DOL e WDO a 3 dias úteis ou menos do vencimento:** a B3 passa a liquidez para o vencimento seguinte, e
    o pacote usa o mesmo limite todos os dias. Veja
    [Decisões](decisions.md#a-transicao-de-liquidez-nao-e-aplicada).

    **Fator de risco independente:** o contrato é calculado como os outros. Antes de usar, confira no arquivo [`MP`](https://www.b3.com.br/pesquisapregao/download?filelist=MP261223.zip)
    da sessão se `INDICADOR_FPR_INDEPENDENTE_MODELO_GENERICO` é 0. Veja
    [Decisões](decisions.md#fatores-de-risco-independentes-nao-sao-detectados).
