# **Calendário**

Módulo `purecore_b3.calendar`: o prazo que falta até um vencimento, hoje e em cada dia do
encerramento, a partir de datas. Não baixa nada: o calendário é calculado. Que cada dia do encerramento
é uma sessão de negociação é uma [leitura](../decisions.md#o-prazo-de-cada-dia-vem-de-datas), que nenhum
documento da B3 escreve.

> **Veja também:** [Exemplos](../examples.md) · [Decisões](../decisions.md)

---

## `count_closeout_terms(session_date, *, maturity, last_day)`

| Argumento | Descrição |
|-----------|-----------|
| `session_date` | data do cálculo (`datetime.date`), um dia com sessão de negociação |
| `maturity` | data de vencimento do contrato (`datetime.date`), um dia útil da taxa; pode ser um dia sem sessão |
| `last_day` | último dia do encerramento, o `T` da B3: `Scenarios.horizon` |

Devolve um `CloseoutTerms`.

Os prazos são os **do contrato**. Os dias dos vértices de uma curva da B3 não se contam com esta função: são
os do arquivo, em todos os dias ([Curvas](curves.md#os-dias-dos-vertices-nao-mudam-de-um-dia-para-o-outro)).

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

Um vencimento num dia útil sem sessão, como 24/12, é aceito: as curvas têm prazo nessa data. Nele,
`trading_sessions` chega a `0` antes do dia do vencimento. Se já for `0` hoje, [`Future`](portfolio.md)
recusa o contrato, e nada passa calado.

### Prazo zero e as curvas

Vale para o contrato que vence dentro do encerramento. O `core0` recusa de qualquer modo a posição cujo
encerramento passa do vencimento.

[`interpolate_curve`](curves.md) **recusa** o prazo `0`, que está fora de qualquer curva. Interpole só as
colunas antes do vencimento e complete o fator de juro ou de custo de carregamento com `1`. Se o contrato
vence hoje, não resta coluna para interpolar:

```python
days = terms.rate_business_days
alive = sum(day > 0 for day in days)  # colunas antes do vencimento
factors = np.ones((len(values), len(days)))
if alive:
    factors[:, :alive] = interpolate_curve(
        values[:, :alive], vertex_days=vertex_days, target_days=days[:alive]
    )
```

Um preço forward no vencimento não é `1`: veja [Curvas](curves.md#prazo-fora-da-curva).

## Erros

| Erro | Quando |
|------|--------|
| `TypeError` | uma data com hora (`datetime`) ou um argumento de outro tipo |
| `ValueError` | data do cálculo sem sessão, vencimento que não é dia útil da taxa ou é anterior a ela, `last_day` não positivo, ou data fora de 2001 a 2099 |

## Custo

O módulo usa o [`purecalendars`](https://pypi.org/project/purecalendars/), que traz o `pandas`.
`import purecore_b3` e `purecore_b3.core0` não o carregam. A primeira chamada conta os dias de cada ano
até o vencimento, e isso leva perto de um segundo num vencimento de nove anos; as seguintes, frações de
milissegundo.
