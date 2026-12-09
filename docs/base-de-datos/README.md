# Base de datos

Motor: **SQLite** (un solo archivo, `backend/storage/edupredict.db`, sin instalar un servidor).
Todo vive dentro de la base: los datos de los estudiantes, las predicciones y también el modelo entrenado
(columna `artefacto` de tipo BLOB). El sistema **no trabaja con archivos**: los CSV que se suben se leen
fila por fila, se guardan en la tabla `predicciones` y el archivo se descarta.

![Diagrama entidad-relación](diagrama_er.png)

| Tabla | Para qué sirve |
|---|---|
| `usuarios` | Docentes y administradores que usan la API (contraseña con bcrypt, rol). |
| `cargas` | Cada CSV enviado desde la interfaz: cuántas filas llegaron, cuántas se cargaron, cuántas eran duplicadas y cuántas inválidas (con el motivo de las primeras 50). |
| `predicciones` | La tabla central. Cada fila es un estudiante con sus 18 variables y **dos columnas de resultado**: `resultado_ia` (lo calcula el modelo) y `resultado_real` (la nota verdadera). |
| `modelos` | Cada versión entrenada: el pipeline serializado, sus hiperparámetros, métricas de test, si cumple los requisitos y su estado (`activo`, `archivado`, `rechazado`). |
| `entrenamientos` | Cada solicitud de entrenamiento: cuántas filas cargadas y validadas usó, su estado y el modelo que produjo. |

## Las dos columnas de resultado

| `origen` | `resultado_ia` | `resultado_real` | Cómo se crea |
|---|---|---|---|
| `carga` | vacío | lleno | Fila de un CSV subido desde la interfaz (`POST /api/cargas`). |
| `prediccion` | lleno | vacío | El docente pide una predicción (`POST /api/predicciones`). |
| `prediccion` | lleno | lleno | Una persona registró la nota real en *Validar resultados* (`PUT /api/predicciones/{id}/resultado-real`). |

Un `CHECK` en la tabla impide combinaciones inválidas (por ejemplo, una fila cargada sin nota real).
El reentrenamiento usa **solo** las filas con `resultado_real`: las cargadas y las predicciones validadas por una persona.

## Duplicados y partición

- `huella`: SHA-256 de las 18 variables más la nota real. Si una fila nueva tiene la misma huella que una
  existente, se cuenta como duplicada y no se inserta.
- `particion`: se deriva de la huella (`train` u `test`, 80/20). Como depende solo del contenido de la fila,
  una fila de test nunca se usa para entrenar en ninguna versión, y al reentrenar el modelo nuevo y el
  activo se comparan sobre el mismo conjunto de test.

## Cómo generarla

El script es [`schema.sql`](schema.sql) (copia de `backend/db/schema.sql`). Hay tres formas:

1. **Automática**: al arrancar la API (`uvicorn app.main:app`) se ejecuta el script y se crean los usuarios. La base empieza vacía, sin datos ni modelo.
2. **Script de Python** (desde `backend/`): `python scripts/init_db.py` (con `--reiniciar` la borra y la crea de nuevo vacía).
3. **Consola de SQLite** (solo las tablas): `sqlite3 storage/edupredict.db < db/schema.sql`

El diagrama se genera desde [`diagrama_er.mmd`](diagrama_er.mmd) (Mermaid); GitHub lo muestra directamente.
