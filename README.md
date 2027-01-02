<!-- readme-archetype: library -->
# purecore-b3

<p align="center"><img src="https://raw.githubusercontent.com/guilhermegor/purecore-b3/main/assets/hero.jpg" width="600" alt="Gráfico financeiro em fundo escuro, com a linha azul que cai e fica vermelha"></p>

[![Project Status: Active](https://www.repostatus.org/badges/latest/active.svg)](https://www.repostatus.org/#active)
![Python Version](https://img.shields.io/badge/python-3.11%2B-blue.svg)
[![PyPI](https://img.shields.io/pypi/v/purecore-b3.svg)](https://pypi.org/project/purecore-b3/)
[![Downloads](https://img.shields.io/pepy/dt/purecore-b3)](https://pepy.tech/projects/purecore-b3)
[![Docs](https://img.shields.io/badge/docs-latest-blue.svg)](https://guilhermegor.github.io/purecore-b3/)
[![Linting](https://img.shields.io/badge/linting-ruff_%7C_codespell-blue)](https://github.com/astral-sh/ruff)
[![Mypy](https://img.shields.io/badge/type--checked-mypy-blue)](https://mypy-lang.org)
![Test Coverage](https://raw.githubusercontent.com/guilhermegor/purecore-b3/badges/coverage.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)
![Open Issues](https://img.shields.io/github/issues/guilhermegor/purecore-b3)
![Contributions Welcome](https://img.shields.io/badge/contributions-welcome-darkgreen.svg)

<!-- slug: overview -->
## Visão geral

Implementação independente, em Python, do CORE, o método de margem da câmara da B3

O pacote só calcula: recebe a carteira e os cenários de risco e devolve a margem. Não baixa arquivo
nem chama sistema algum.

<!-- slug: features -->
## Funcionalidades

- **`core0` para futuros listados:** fórmulas de risco 1 a 3, 5 a 12, 15 a 18 e 20 a 24 da B3, e a 13 já valorizando, como
  câmbio, DI1, DDI, índice, cupom de inflação e curva forward.
- **Opções listadas** das fórmulas 60, 61, 62, 64 e 65, e 63, 69 e 71 compradas (o prêmio ainda a pagar vai em `unpaid_premium`), com o encerramento e a margem mínima das
  lançadas.
- **`core1` para operações não alocadas:** os mesmos futuros e opções, sem compensar ganho com perda, com as
  contas máster. Não foi comparado com o simulador da B3, e o risco pode sair menor que o dela quando compra, venda ou contas
  máster disputam o limite de liquidez diária, ou em operações estruturadas, que não são modeladas.
- **`core2` para operações à vista colateralizadas pelo participante:** em cada cenário, soma os `N`
  comitentes que juntos mais perdem; o `N` da B3 é informado por quem chama.
- **Margem por unidade e deságio** a partir do arquivo `MT`, com um só sinal. Em compra à vista não
  liquidada, quem chama diz se há recurso de liquidez.
- **Margem teórica bruta** de uma lista de posições: a soma sem compensação, que não é a margem da carteira.
- **Balcão com liquidação financeira:** swap, termo de metais e de câmbio e opção flexível, transferidos a
  valor de mercado. Nenhum preço nem fluxo foi comparado com a B3.
- **Curvas por vértice:** converte as taxas e interpola no prazo do contrato.
- **Encerramento com limite de liquidez diária** e perdas permanente e transitória.
- **Ações e cotas de ETF de renda fixa:** à vista, termo e empréstimo, com falha de entrega.
- **Garantia em dinheiro, ações e cotas de ETF de renda fixa, e recurso de liquidez**, com saldo de garantias e chamada de margem. As
  posições elegíveis são informadas por quem chama, e o pacote não confere.
- **Posição sem cobertura levanta erro**, nunca conta como zero. Fatores e conjuntos de risco
  independentes são declarados em cada contrato e calculados. Uma declaração errada, como não informar a
  transição de liquidez de um DOL perto do vencimento, dá uma margem errada sem aviso.
- **Prazos a partir de datas:** `count_closeout_terms` conta sessões, dias úteis e dias corridos de cada
  dia do encerramento.
- **Cada regra com a fonte:** documento, seção e página da B3, em
  [Método](https://guilhermegor.github.io/purecore-b3/latest/method/).

O encerramento otimizado é recusado por `calculate_risk`. `core0.estimate_risk` o **estima**, sem ser a
margem da B3 ([#46](https://github.com/guilhermegor/purecore-b3/issues/46)).

No cálculo de carteira (`core0`), ainda não são cobertas as garantias em outros ativos que não
dinheiro, ações e cotas de ETF de renda fixa. Da renda fixa, só são cobertos o empréstimo e a
compromissada pré-fixada de título público e a operação à vista privada a liquidar em D+1 (a margem por unidade, acima, é à parte).
O resultado só foi comparado com a B3 em parte:

- **comparadas com o simulador:** as fórmulas 6 (DI1), 8 (índice) e 10 (`XFI` e `BIT`), e as 2, 3, 5,
  7, 9, 11, 15, 16, 18, 20, 22, 23 e 24 em um ou dois contratos de cada;
- **comparadas com o arquivo `MT`:** as 9, 16, 18, 22, 23 e 24 nos contratos com liquidez, fora o
  primeiro vencimento, onde um valor da 24 não confere (`TIEZ27` vendido, 0,93% acima);
- **não comparadas:** as fórmulas 1, 12, 13, 17 e 21, a 18 antes de começar a valorizar
  e o encerramento de opções.

Veja [Validação](https://guilhermegor.github.io/purecore-b3/latest/validation/).

<!-- slug: documentation -->
## Documentação

O site de documentação fica em https://guilhermegor.github.io/purecore-b3/. Para servi-lo localmente, rode `poetry run poe docs_serve`.

<!-- slug: getting-started -->
## Primeiros passos

O Python 3.11+ é o único pré-requisito; o `bin/venv.sh` instala o [Poetry](https://python-poetry.org/) quando ele estiver ausente.

<!-- slug: install -->
### Instalação

#### Como dependência

```bash
pip install purecore-b3
poetry add purecore-b3
```

#### Para desenvolver

```bash
git clone https://github.com/guilhermegor/purecore-b3.git
cd purecore-b3
bash bin/venv.sh
poetry run poe init
```

O `poe` vive dentro do virtualenv, então o `bin/venv.sh` o cria primeiro; em seguida o
`poetry run poe init` o executa sem ativar nada. Se o `poetry` não estiver no `PATH` (por exemplo
logo depois de o `bin/venv.sh` instalá-lo com `--user`), use `bash bin/poe_exec.sh init`, que
encontra o `poe` do venv sozinho. Atrás de um proxy com inspeção TLS e com `bin/corporate_ca.pem`
no lugar, rode o `init` por `bash bin/poe_exec.sh init`, para que o bundle de CAs seja usado nos downloads.

<!-- slug: usage -->
### Uso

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

<!-- slug: project-structure -->
## Estrutura do projeto

```text
purecore-b3/
├── .github/        workflows, CODEOWNERS e template de PR
├── .specs/         specs de funcionalidades e trackers de backlog
├── bin/            scripts de gate e utilitários
├── docs/           documentação publicada
├── src/            código do pacote
├── tests/
│   ├── unit/
│   └── integration/
├── pyproject.toml
└── poe_tasks.toml  pontos de entrada do task runner
```

<!-- slug: development -->
## Desenvolvimento

Depois do bootstrap descrito em Instalação, qualquer tarefa pode ser executada com
`poetry run poe <task>`; e `poetry run poe` sem tarefa lista todas elas.

```bash
poetry run poe unit_tests
poetry run poe integration_tests
```

Quando o deploy da documentação do primeiro release tiver criado a branch `gh-pages`, rode
`poetry run poe enable_pages` uma vez: até que essa branch exista, o `init` deixa o Pages intocado.

### `poetry run poe` ou `bash bin/poe_exec.sh`?

Os dois rodam a mesma tarefa do mesmo `poe` do venv. Use `poetry run poe`, o comando que a
comunidade conhece; o `bin/poe_exec.sh` cobre os casos em que ele não basta:

| Situação | `poetry run poe` | `bash bin/poe_exec.sh` |
|---|---|---|
| Máquina comum, `poetry` no `PATH` | funciona | funciona |
| `poetry` fora do `PATH` (ex.: recém-instalado com `--user` pelo `bin/venv.sh`) | falha: `poetry: command not found` | funciona: acha `.venv/bin/poe` (ou `.venv/Scripts/poe.exe` no Windows) sem o `poetry` |
| Rede corporativa com inspeção TLS (`bin/corporate_ca.pem` presente) | tarefas que baixam algo podem falhar com erro de certificado | funciona: monta o bundle de CAs e exporta `REQUESTS_CA_BUNDLE`, `SSL_CERT_FILE`, `CURL_CA_BUNDLE` e `PIP_CERT` antes de rodar a tarefa |
| `poe` não instalado | erro genérico do Poetry | lista as formas de instalar (`bin/venv.sh`, `pipx`, plugin do Poetry) |

<!-- slug: public-api -->
## API pública

Os tipos e os erros vêm de `purecore_b3`, e o cálculo vem de `purecore_b3.core0`. Tudo o que está em
`_internal/` é privado. Veja a
[referência da API](https://guilhermegor.github.io/purecore-b3/latest/api/).

<!-- slug: publishing -->
## Publicação

Os lançamentos saem dos workflows de release em `.github/workflows/`; a tag do git é a versão.

O caminho da 0.x até a 1.0.0, e o gate de lançamento que o protege, está em
[docs/releasing-1-0-0.md](docs/releasing-1-0-0.md).

<!-- slug: contributing -->
## Contribuindo

Veja o [CONTRIBUTING.md](CONTRIBUTING.md) para as regras de branch, commit e revisão.

<!-- slug: license -->
## Licença

Este projeto é licenciado sob MIT; veja [LICENSE](LICENSE).

<!-- slug: authors -->
## Autores

- guilhermegor — [GitHub](https://github.com/guilhermegor) | [LinkedIn](https://www.linkedin.com/in/guilhermegor)

<!-- slug: useful-links -->
## Links úteis

- [Repositório no GitHub](https://github.com/guilhermegor/purecore-b3)
- [Issue Tracker](https://github.com/guilhermegor/purecore-b3/issues)
- [Documentação](https://guilhermegor.github.io/purecore-b3/)

---

<sub>Gerado a partir do template lib-minimal via [BlueprintX](https://github.com/guilhermegor/blueprintx). Implementação independente, sem patrocínio, endosso ou revisão da B3. O resultado é uma estimativa: vale o cálculo da B3. Imagem de capa: [Rafael Minguet Delgado no Pexels](https://www.pexels.com/pt-br/foto/grafico-financeiro-que-exibe-as-tendencias-de-mercado-39511471/).</sub>
<!-- disclaimers and credits go inside the sub tag above, never in the body: e.g. "Unofficial, community library. Not affiliated with or endorsed by ORG_NAME." and "Logo photo by AUTHOR on Pexels." -->
