# **Erros**

Módulo `purecore_b3.errors`.

> **Veja também:** [Uso](../usage.md)

---

| Erro | Herda de | Quando |
|------|----------|--------|
| `PurecoreB3Error` | `Exception` | base dos erros do pacote |
| `UncoveredPositionError` | `PurecoreB3Error` | uma posição precisa de uma regra que esta versão não tem; a mensagem traz o contrato e o motivo |

Entrada errada levanta `ValueError` ou `TypeError`. A mensagem diz qual é o problema e, quando ele está em
um campo do contrato, qual é o campo.
