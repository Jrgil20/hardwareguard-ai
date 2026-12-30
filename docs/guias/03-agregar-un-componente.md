# Guía 3: añadir un componente al catálogo

Cada componente es un archivo JSON en `src/hardwareguard/catalog/data/`. Un límite sin cita completa impide cargar el archivo.

## 1. Descarga el datasheet oficial

Usa la página del fabricante, no una tienda ni un repositorio de PDFs. Calcula su huella:

```bash
sha256sum datasheet.pdf
```

No subas el PDF al repositorio: su licencia puede no permitirlo.

## 2. Localiza los límites

Busca «Absolute Maximum Ratings». Anota la página **del archivo PDF**, contando desde 1, aunque la numeración impresa sea otra.

Si el máximo de un pin solo aparece en las condiciones de operación, puedes usarlo con `"rating": "operating"`. No lo presentes como máximo absoluto.

## 3. Crea el archivo

Toma `atmega2560.json` como modelo. Hay dos tipos de límite:

| `kind` | Cuándo | Campos |
| --- | --- | --- |
| `fixed` | Valor fijo, como 6,0 V | `max_v` |
| `relative` | Depende de la alimentación, como VCC + 0,5 V | `supply_pin`, `offset_v` |

`quote` es un fragmento literal del PDF, con la tabla o línea que contiene el valor. `condition` indica respecto a qué o en qué condiciones se da.

Si un pin tiene una excepción que no puedes confirmar, déjalo fuera y explícalo en `notes`. El resultado será no concluyente, que es lo correcto.

## 4. Verifica la cita

```bash
uv run --group catalog python tools/verify_catalog.py ATmega2560 datasheet.pdf
```

Comprueba la huella del PDF y que cada fragmento esté en su página. **No comprueba que el número se haya interpretado bien**: léelo tú también. La extracción puede separar subíndices, por lo que quizá debas copiar el fragmento tal como lo devuelve `pdfplumber`.

## 5. Añade una prueba

En `tests/unit/test_catalog.py`, actualiza la lista de componentes y prueba un pin de cada tipo de límite.
