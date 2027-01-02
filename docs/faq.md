# **FAQ**

Respostas para perguntas comuns sobre o uso e o desenvolvimento desta biblioteca. Acrescente
entradas específicas do projeto conforme elas surgirem nas issues.

> **Veja também:** [Uso](usage.md) · [Exemplos](examples.md) · [Contribuindo](contributing.md).

---

## Como instalo?

```bash
pip install purecore-b3
```

## O número é a margem que a B3 vai cobrar?

Não. É uma estimativa, de uma implementação independente. A B3 usa os próprios cenários e considera a
carteira inteira e as garantias. Veja o que já foi conferido em [Validação](validation.md).

## Comprei a opção hoje. O que informo?

Em `OptionPosition.unpaid_premium`, o total em reais que falta pagar de prêmio. Sem isso a margem pode sair menor
que a da B3, sem erro. Veja [Decisões](decisions.md#premio-ainda-a-pagar-de-uma-opcao-comprada-unpaid_premium).

## De onde vêm os cenários?

De quem chama. O pacote não baixa nada. A B3 publica os cenários de cada sessão em arquivos, e eles
também podem ser sintéticos, para um teste.

## Por que um contrato levanta `UncoveredPositionError`?

Porque ele precisa de uma regra que esta versão não tem. A lista está em [Início](index.md). Contar a
posição como zero daria uma margem errada, sem aviso: menor que a real, ou maior quando ela protege
outra posição da carteira. Os motivos, com o porquê de cada um, estão em
[Decisões](decisions.md#uma-posicao-sem-cobertura-levanta-erro).

## Como adiciono ou atualizo uma dependência?

Use o Poetry para que o arquivo de lock continue sendo a fonte da verdade:

```bash
poetry add <package>          # dependência de runtime
poetry add --group dev <package>   # ferramenta somente de desenvolvimento
```

Todo pacote que o código importa deve ser uma dependência **direta** — nunca conte com ele
chegando de forma transitiva por outro pacote.

## Quais versões do Python são suportadas?

Veja a restrição `python = "..."` no `pyproject.toml`; o CI roda a matriz de testes contra cada uma.

## Como a versão é definida?

A versão é a **tag do git** (via poetry-dynamic-versioning); o `pyproject.toml` guarda um
valor provisório `0.0.0`. Faça o lançamento pelo workflow de release — veja
[Contribuindo](contributing.md).
