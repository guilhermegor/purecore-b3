# **Índice de nomes públicos**

Os tipos e os erros são importados direto de `purecore_b3`. O cálculo vem do módulo, como
`purecore_b3.core0`.

> **Veja também:** [Visão geral](index.md)

---

| Nome | O que é | Página |
|------|---------|--------|
| `core0.calculate_risk` | calcula a margem de uma carteira | [`core0`](core0.md) |
| `core0.calculate_balance` | calcula o saldo de garantias e a chamada de margem | [`core0`](core0.md) |
| `calendar.count_closeout_terms` | conta os prazos até um vencimento | [Calendário](calendar.md) |
| `calendar.CloseoutTerms` | os prazos de cada dia | [Calendário](calendar.md) |
| `curves.convert_rates` | taxa ao ano em fator ao período | [Curvas](curves.md) |
| `curves.interpolate_curve` | curva por vértice no prazo do contrato | [Curvas](curves.md) |
| `Future` | um contrato futuro e os parâmetros dele | [Tipos](portfolio.md) |
| `Position` | contratos mantidos em um futuro | [Tipos](portfolio.md) |
| `Option` | uma opção listada e os parâmetros dela | [Tipos](portfolio.md) |
| `OptionPosition` | contratos mantidos em uma opção | [Tipos](portfolio.md) |
| `MinimumMargin` | o que a margem mínima das opções vendidas precisa saber de um ativo-objeto | [Tipos](portfolio.md) |
| `Scenarios` | o caminho de cada fator de risco | [Tipos](portfolio.md) |
| `RiskResult` | resultado do cálculo | [Tipos](portfolio.md) |
| `LiquidityResource` | recurso de liquidez e posições elegíveis | [`core0`](core0.md) |
| `CollateralBalance` | saldo de garantias e chamada de margem | [`core0`](core0.md) |
| `PurecoreB3Error` | base dos erros | [Erros](errors.md) |
| `UncoveredPositionError` | posição que esta versão não cobre | [Erros](errors.md) |
