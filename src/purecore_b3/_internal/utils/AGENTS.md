# AGENTS.md — `_internal/utils/`

Private helpers. They ship inside the wheel but are not part of the public API.

- `typing/` is the runtime type checker, vendored from BlueprintX and unchanged. Take fixes from
  the template instead of editing it here.
- `dates.py` and `schema_regimes.py` are scaffold examples that nothing uses, like `main.py` at
  the package root. Their removal deletes tests, so it waits for the owner (#16).
