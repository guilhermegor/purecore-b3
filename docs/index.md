# **purecore-b3** <img src="assets/logo.png" align="right" width="200" style="border-radius: 15px;" alt="purecore-b3">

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
| Futuros das fórmulas de risco 1 a 3, 5 a 12, 15 a 18 e 20 a 24, e 13 já valorizando | coberto |
| Futuro da fórmula 4 (ouro), retirada da versão 1.22 | não coberto |
| Fator ou preço no prazo do contrato, a partir de uma curva por vértice | coberto, entre o primeiro e o último vértice |
| Contrato com encerramento otimizado que não encerra no primeiro dia possível | [falta](https://github.com/guilhermegor/purecore-b3/issues/5) |
| Garantias e recurso de liquidez | [falta](https://github.com/guilhermegor/purecore-b3/issues/6) |
| Futuros da fórmula 13 (SCC) antes de começar a valorizar, 19 (termo de metais) e 14 | [falta](https://github.com/guilhermegor/purecore-b3/issues/39) |
| Opções listadas com liquidação financeira | [falta](https://github.com/guilhermegor/purecore-b3/issues/8) |
| Ações, termo e empréstimo de ativos | [falta](https://github.com/guilhermegor/purecore-b3/issues/9) |
| Balcão: swap, termo e opção flexível | [falta](https://github.com/guilhermegor/purecore-b3/issues/10) |

O preço das fórmulas 2, 3, 5 e 7 difere do da B3 sem causa conhecida: veja
[Validação](validation.md#preco-de-cada-formula-contra-o-arquivo-mt).

As fórmulas 13 e 18 pedem `Future.start`, e seguem a versão 1.22. As 23 e 24 seguem a [versão 1.22](https://www.b3.com.br/data/files/DD/82/A9/DF/8A732A100E75222AAC094EA8/CORE%20-%20Formulas%20e%20Mapeamentos%20-%20V1.22.pdf#page=7), de dezembro de 2026, e as outras, a 1.19. Veja [Decisões](decisions.md#o-que-fica-sem-calculo-entre-as-formulas-13-14-18-e-19) para as
que faltam.

Uma posição fora dessa lista levanta `UncoveredPositionError`. Ela nunca conta como zero.

!!! warning "Duas exceções que o pacote não percebe"
    Nos dois casos abaixo o resultado pode sair errado sem aviso.

    **DOL e WDO a 3 dias úteis ou menos do vencimento, e DDI a 4 ou menos:** a B3 passa a liquidez para o
    vencimento seguinte, e o pacote usa o mesmo limite todos os dias. Veja
    [Decisões](decisions.md#a-transicao-de-liquidez-nao-e-aplicada).

    **Fator de risco independente:** o contrato é calculado como os outros. Antes de usar, confira no arquivo [`MP`](https://www.b3.com.br/pesquisapregao/download?filelist=MP261223.zip)
    da sessão se `INDICADOR_FPR_INDEPENDENTE_MODELO_GENERICO` é 0. Veja
    [Decisões](decisions.md#fatores-de-risco-independentes-nao-sao-detectados).
