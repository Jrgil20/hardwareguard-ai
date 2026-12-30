# Guía 2: añadir una regla eléctrica

Las reglas están en `src/hardwareguard/domain/rules.py`. Son funciones puras: reciben un `Circuit` y devuelven hallazgos.

## 1. Escribe la regla en palabras

Antes de programar, añade a [`docs/implementacion.md`](../implementacion.md):

- cuándo es **falla**;
- cuándo es **no concluyente** y qué dato falta;
- qué **no** comprueba.

Si no puedes separar «falla» de «falta un dato», la regla todavía no está lista.

## 2. Añade primero los casos

En `tests/unit/test_rules.py`, `CASES` relaciona un circuito con los resultados esperados. Incluye como mínimo:

1. un circuito correcto parecido al que falla;
2. la falla;
3. el mismo circuito con un dato desconocido;
4. el valor justo en el límite.

Las pruebas de orden se aplican solas a cada caso.

## 3. Programa la regla

```python
def check_mi_regla(circuit: Circuit) -> Iterator[Finding]:
    """HG004: qué detecta."""
    for net in circuit.nets:
        pins = circuit.pins_in(net.id)
        ...
        yield _finding(
            "HG004",
            Outcome.FAULT,
            Severity.CRITICAL,
            "Explicación breve para la persona.",
            pins,
            [net.id],
            values=_voltages(pins),
        )
```

- Usa solo la biblioteca estándar en `domain/`.
- Un GPIO de salida puede estar en nivel alto o bajo: considera el caso más desfavorable.
- Un valor `None` significa desconocido. No lo sustituyas por un valor habitual.
- Para seguir un camino a través de componentes, usa `reachable_nets`.

## 4. Regístrala

En `domain/assessment.py`, añade la regla a `_RULES` y sus límites a `_LIMITATIONS`. Los códigos no se reutilizan.

## 5. Comprueba

```bash
uv run ruff check . && uv run ruff format --check . && uv run pytest
```

Después cambia a propósito una comparación, por ejemplo `>` por `>=`. Si ninguna prueba falla, falta un caso.
