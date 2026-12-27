# **Validação**

O que foi conferido com números que a B3 publica e o que ainda falta.

> **Veja também:** [Método](method.md)

---

## Conferido

Cada linha é um teste do repositório, salvo a última.

| O que | Número da B3 | Pacote |
|-------|--------------|--------|
| Ajustes da posição vendida em dólar do exemplo do Manual, 7.4.2.6 (b), p. 315 | 109.651 + 113.009 | 222.660,00 |
| Perda permanente do mesmo exemplo, p. 317 e 340 | −63.066 | −63.066 |
| Perda transitória do mesmo exemplo, p. 340 | −68.078 | −68.078 |
| Preço de ajuste do `DOLG27` em 23/12/2026, com os fatores do arquivo `CN` | 5.687,41 | 5.687,4 (os fatores publicados têm 4 casas) |
| Margem teórica máxima em 23/12/2026: `WDOG27` é um quinto do `DOLG27`, e `WING27` do `INDG27` | arquivo `MT` | mesma proporção dos multiplicadores |

## Falta conferir

O resultado completo ainda **não** foi comparado com o [simulador de margem](https://simulador.b3.com.br/)
da B3, que só responde em dia útil. A comparação precisa dos 10 mil cenários da sessão. Enquanto ela
não existe, não há tolerância a declarar. Acompanhe em [#4](https://github.com/guilhermegor/purecore-b3/issues/4).
