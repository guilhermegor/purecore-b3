# **Índice de nomes públicos**

Os tipos e os erros são importados direto de `purecore_b3`. O cálculo vem do módulo, como
`purecore_b3.core0`.

> **Veja também:** [Visão geral](index.md)

---

| Nome | O que é | Página |
|------|---------|--------|
| `core0.calculate_risk` | calcula a margem de uma carteira | [`core0`](core0.md) |
| `core0.estimate_risk` | **estima** a margem com o encerramento otimizado | [`core0`](core0.md) |
| `core0.OptimisedCloseout`, `core0.Structured`, `core0.Rolling` | parâmetros da estimativa | [`core0`](core0.md) |
| `core0.RiskEstimate` | o resultado da estimativa | [`core0`](core0.md) |
| `core0.calculate_balance` | calcula o saldo de garantias e a chamada de margem | [`core0`](core0.md) |
| `core1.calculate_risk` | calcula o risco das operações não alocadas | [`core1`](core1.md) |
| `core1.UnallocatedRisk` | resultado desse cálculo | [`core1`](core1.md) |
| `core2.calculate_risk` | calcula o risco das posições colateralizadas pelo participante | [`core2`](core2.md) |
| `calendar.count_closeout_terms` | conta os prazos até um vencimento | [Calendário](calendar.md) |
| `calendar.CloseoutTerms` | os prazos de cada dia | [Calendário](calendar.md) |
| `curves.convert_rates` | taxa ao ano em fator ao período | [Curvas](curves.md) |
| `curves.interpolate_curve` | curva por vértice no prazo do contrato | [Curvas](curves.md) |
| `Future` | um contrato futuro e os parâmetros dele | [Tipos](portfolio.md) |
| `AccrualStarted` | swap futuro que já valoriza | [Tipos](portfolio.md) |
| `AccrualPending` | swap futuro que ainda não valoriza | [Tipos](portfolio.md) |
| `Position` | contratos mantidos em um futuro | [Tipos](portfolio.md) |
| `DiTerms` | o futuro-objeto de uma opção sobre DI1 | [Tipos](portfolio.md) |
| `Option` | uma opção listada e os parâmetros dela | [Tipos](portfolio.md) |
| `OptionPosition` | contratos mantidos em uma opção | [Tipos](portfolio.md) |
| `MinimumMargin` | o que a margem mínima das opções vendidas precisa saber de um ativo-objeto | [Tipos](portfolio.md) |
| `OtcForward`, `FlexibleOption`, `Swap` | os contratos de balcão com liquidação financeira | [Tipos](portfolio.md) |
| `FixedLeg`, `FloatingLeg`, `IndexLeg`, `ExchangeLeg` | as pontas de um swap | [Tipos](portfolio.md) |
| `KnockBarrier` | barreira de uma opção flexível | [Tipos](portfolio.md) |
| `OtcPosition` | contratos mantidos no balcão | [Tipos](portfolio.md) |
| `Scenarios` | o caminho de cada fator de risco | [Tipos](portfolio.md) |
| `RiskResult` | resultado do cálculo | [Tipos](portfolio.md) |
| `unit_margin.calculate_required_margin` | margem requerida por unidade | [Margem por unidade](unit_margin.md) |
| `unit_margin.calculate_worst_scenario_loss` | perda por unidade no pior cenário | [Margem por unidade](unit_margin.md) |
| `unit_margin.calculate_haircut` | deságio de um ativo em garantia | [Margem por unidade](unit_margin.md) |
| `Holding`, `InstrumentClass`, `Market`, `Measure` | valores aceitos de posição, classe e medida | [Margem por unidade](unit_margin.md) |
| `MaximumMargin` | um registro do arquivo `MT` | [Margem por unidade](unit_margin.md) |
| `UnitMargin` | margem por unidade | [Margem por unidade](unit_margin.md) |
| `calculate_theoretical_margin` | soma da margem de cada posição sozinha | [Margem teórica bruta](theoretical_margin.md) |
| `MarginPosition`, `MarginLine`, `GrossTheoreticalMargin` | entrada e saída da soma | [Margem teórica bruta](theoretical_margin.md) |
| `LiquidityLimit` | recurso de liquidez sem posição elegível | [`core0`](core0.md) |
| `LiquidityResource` | recurso de liquidez e posições elegíveis | [`core0`](core0.md) |
| `CollateralBalance` | saldo de garantias e chamada de margem | [`core0`](core0.md) |
| `PurecoreB3Error` | base dos erros | [Erros](errors.md) |
| `UncoveredPositionError` | posição que esta versão não cobre | [Erros](errors.md) |
