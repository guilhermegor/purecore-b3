# **Uso**

Como instalar o pacote e fazer o primeiro cálculo.

> **Veja também:** [Referência da API](api/index.md)

---

## Instalação

```bash
pip install purecore-b3
```

Ou com Poetry:

```bash
poetry add purecore-b3
```

Requer Python 3.11 ou mais novo.

---

## Uso básico

A margem de 10 contratos de milho, em dois cenários:

```python
from datetime import date
from decimal import Decimal

import numpy as np

from purecore_b3 import Future, Position, Scenarios
from purecore_b3.calendar import count_closeout_terms
from purecore_b3.core0 import calculate_risk

scenarios = Scenarios(
    {
        "milho": np.array(
            [
                [72.83, 70.10, 67.35, 66.00],  # um cenário por linha: hoje, D+1, D+2, D+3
                [72.83, 75.20, 77.49, 78.00],
            ]
        )
    }
)

terms = count_closeout_terms(
    date(2026, 12, 23),  # data do cálculo
    maturity=date(2027, 3, 15),
    last_day=scenarios.horizon,
)
corn = Future(
    symbol="CCMH27",
    formula_id=10,  # futuro baseado em curva forward
    risk_factors={7: "milho"},  # 7 é o qualificador da B3 para a curva forward
    multiplier=Decimal(450),
    trading_unit=Decimal(1),
    daily_liquidity_limit=Decimal(2000),
    minimum_closeout_day=2,
    days_to_maturity=terms.trading_sessions[0],  # em sessões de negociação
    near_maturity_days=3,
    optimized_closeout=False,
    liquidity_transition_day=None,
    independent_factors=frozenset(),
    independent_set=None,
)
result = calculate_risk([Position(corn, 10)], scenarios=scenarios)
print(result.risk)  # 24660.00
print(result.worst_scenario)  # 0
```

!!! note "Quem conta os prazos"
    `calculate_risk` recebe os prazos de quem chama e não conhece calendário.
    [`count_closeout_terms`](api/calendar.md) os conta com o calendário de regras do `purecalendars`, sem
    fechamentos extraordinários. Contar o dia `t` como a `t`-ésima sessão é uma
    [leitura](decisions.md#o-prazo-de-cada-dia-vem-de-datas), que nenhum documento da B3 escreve.

!!! warning "As linhas 9999 e 10000 dos arquivos de cenários não são cenários"
    São as pontas do envelope, com cada fator no maior e no menor valor. **Não as passe em `levels`.**
    Com elas, a margem de um `GBPG27` saiu 57% (comprado) e 73% (vendido) acima da B3, e a de um
    `T10M27`, 23% e 13%. Nas posições simples medidas ela ficou igual ou subiu; com um conjunto independente
    ela **pode cair**. Em todos os casos sai errada. Veja
    [Validação](validation.md#formulas-2-3-5-e-7-um-contrato-de-cada).

!!! warning "Fórmulas 23 e 24 (juros internacionais)"
    O fator de um dia, em `risk_factors[-1]`, cobre os dias corridos desde a sessão anterior. Veja
    [tipos](api/portfolio.md).

Os parâmetros do contrato e os cenários são de quem chama. A B3 publica os dois todo dia, e a página
de [tipos](api/portfolio.md) diz em que arquivo está cada campo.

## Erros

Uma posição que esta versão não cobre levanta `UncoveredPositionError`, com o contrato e o motivo.
Entrada errada levanta `ValueError` ou `TypeError`. Veja [Erros](api/errors.md).

---

## Executando os testes

```bash
poe unit_tests         # somente testes unitários
poe integration_tests  # somente testes de integração
poe test_cov           # testes unitários + relatório de cobertura + badge
```

---

## Lint e formatação

```bash
poe lint          # ruff check + ruff format + codespell + pydocstyle
```

---

## Publicação no PyPI

Dois workflows do GitHub Actions cuidam dos lançamentos (presentes quando o repositório tem um remoto no GitHub):

- **`release-test-pypi.yaml`** — publica primeiro no [Test PyPI](https://test.pypi.org).
- **`release-pypi.yaml`** — publica no [PyPI](https://pypi.org) e cria uma release no GitHub.

Dispare qualquer um pela aba **Actions** (`workflow_dispatch`) informando a versão a lançar.
Ambos exigem que a nova versão seja maior que a última já publicada, constroem o pacote com
Poetry e publicam por OIDC (trusted publishing), então nenhum segredo de token é necessário.

Configure uma única vez, em cada índice (pypi.org e test.pypi.org), um pending publisher:

- PyPI: workflow `release-pypi.yaml`, environment `release-pypi`.
- Test PyPI: workflow `release-test-pypi.yaml`, environment `release-test-pypi`.

Depois que a primeira execução de `release-pypi.yaml` criar a branch `gh-pages`, rode
`poe enable_pages` uma vez para publicar a documentação.

## Fatores e conjuntos independentes

`Future` exige os dois campos, sem valor padrão. Os dois vêm do arquivo
`MP` **da sessão calculada** (exemplo:
[o de 23/12/2026](https://www.b3.com.br/pesquisapregao/download?filelist=MP261223.zip)), nas linhas do
grupo de instrumentos do contrato:

| Campo | Onde ler | Sem nenhum |
|-------|----------|------------|
| `independent_factors` | qualificadores das linhas em que o nono campo, `INDICADOR_FPR_INDEPENDENTE_MODELO_GENERICO`, é 1 | `frozenset()` |
| `independent_set` | o décimo primeiro campo das linhas em que o décimo é 2 | `None` |

O décimo e o décimo primeiro campo não estão no leiaute da B3. O significado deles é uma leitura dos dados
e das margens do simulador em 28/12/2026. Para o `BIT`, essa foi a única marca encontrada.

Um fator declarado precisa dos envelopes em `Scenarios`, com o mesmo nome que tem em `levels`: o
nível inferior e o superior de cada dia, a partir de D+1.

```python
scenarios = Scenarios(
    {"XFIG27": np.full((1, 4), 3726.7)},
    envelopes={
        "XFIG27": (
            np.array([2716.501, 2714.508, 2712.517]),  # inferior: D+1, D+2, D+3
            np.array([4725.967, 4722.500, 4719.036]),  # superior
        )
    },
)
```

Para o `XFI`, são os cenários 10000 (inferior) e 9999 (superior) do arquivo `CenariosTipoCurva`, no
prazo que o contrato tem em cada dia. O dia `t` dos cenários é o `t`-ésimo pregão da B3, e o prazo da
curva conta dias úteis de juros: depois de 23/12/2026 ele cai 2 no primeiro pregão, porque 24/12 é dia
útil sem pregão. Que o envelope do Manual é esse par de cenários é uma leitura confirmada no simulador em
28/12/2026.

Um conjunto declarado não precisa de envelope. Os contratos do mesmo conjunto se compensam em cada
cenário, o conjunto escolhe o seu pior cenário, e esses fluxos entram em todos os cenários do resto da
carteira. Que o `BIT` é um conjunto é uma leitura sustentada pelo simulador em 28/12/2026, e não uma
afirmação da B3. `ETH` e `SOL` não foram testados. Para o `BIT`, a única marca encontrada é a classe 2 do
arquivo `MP`.
