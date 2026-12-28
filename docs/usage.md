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
from decimal import Decimal

import numpy as np

from purecore_b3 import Future, Position, Scenarios
from purecore_b3.core0 import calculate_risk

corn = Future(
    symbol="CCMH27",
    formula_id=10,  # futuro baseado em curva forward
    risk_factors={7: "milho"},  # 7 é o qualificador da B3 para a curva forward
    multiplier=Decimal(450),
    trading_unit=Decimal(1),
    daily_liquidity_limit=Decimal(2000),
    minimum_closeout_day=2,
    days_to_maturity=54,
    near_maturity_days=3,
    optimized_closeout=False,
)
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

result = calculate_risk([Position(corn, 10)], scenarios=scenarios)
print(result.risk)  # 24660.00
print(result.worst_scenario)  # 0
```

!!! warning "O prazo de cada dia é o do calendário"
    A coluna `t` é a `t`-ésima sessão de negociação da B3, e o prazo de uma taxa nessa coluna é contado
    em dias úteis a partir da data dessa sessão, não `prazo de hoje - t`. Depois de 23/12/2026, de D+1
    a D+10, já passaram 2, 3, 4, 6, 7, 8, 9, 10, 11 e 12 dias úteis, porque 24/12 e 31/12 não têm
    sessão. É uma leitura, que nenhum documento da B3 escreve, e o pacote não conhece o
    calendário. Ver [Decisões](decisions.md).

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
