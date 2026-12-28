# **Calendário**

Módulo `purecore_b3.calendar`: o prazo que falta até um vencimento, hoje e em cada dia do
encerramento, a partir de datas. Não baixa nada: o calendário é calculado.

> **Veja também:** [Exemplos](../examples.md) · [Decisões](../decisions.md)

---

## `closeout_terms(session_date, *, maturity, last_day)`

| Argumento | Descrição |
|-----------|-----------|
| `session_date` | data do cálculo (`datetime.date`), um dia com sessão de negociação |
| `maturity` | data de vencimento do contrato (`datetime.date`) |
| `last_day` | último dia do encerramento, o `T` da B3: `Scenarios.horizon` |

Devolve um `CloseoutTerms`.

## `CloseoutTerms`

Cada campo tem um valor por coluna de `Scenarios`: a posição 0 é a data do cálculo, e a posição `t` é
D+t. Um prazo conta os dias depois de uma data, até o vencimento, inclusive.

| Campo | Descrição | Contador da B3 |
|-------|-----------|----------------|
| `dates` | a data do cálculo e cada sessão do encerramento | |
| `trading_sessions` | sessões de negociação que faltam | `WRKG_DAYS` |
| `rate_business_days` | dias úteis que uma taxa conta (ANBIMA) | `WDRWL_DAYS` |
| `calendar_days` | dias corridos que faltam | |

No dia do vencimento e depois dele, os três prazos são `0`, nunca negativos.

## Erros

| Erro | Quando |
|------|--------|
| `TypeError` | uma data com hora (`datetime`) ou um argumento de outro tipo |
| `ValueError` | data do cálculo sem sessão, vencimento antes dela, `last_day` não positivo, ou data fora de 2001 a 2099 |

## Custo

O módulo usa o [`purecalendars`](https://pypi.org/project/purecalendars/), que traz o `pandas`.
`import purecore_b3` e `purecore_b3.core0` não o carregam. A primeira chamada conta os dias de cada ano
até o vencimento, e isso leva perto de um segundo num vencimento de nove anos; as seguintes, frações de
milissegundo.
