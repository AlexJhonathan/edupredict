# Backend · Servicio de IA de EduPredict

API REST hecha con **FastAPI** que expone el modelo de predicción del rendimiento académico.
Todo se guarda en **SQLite**: las filas cargadas, las predicciones, su validación humana y el propio modelo
(como BLOB). Permite cargar CSV validados fila por fila, entrenar y reentrenar sin detener el servicio y
monitorear el drift. No se guardan archivos en disco.

## Estructura

```
backend/
├── app/
│   ├── main.py            # aplicación, CORS y registro de rutas
│   ├── config.py          # configuración leída de .env
│   ├── database.py        # conexión SQLite y creación de tablas
│   ├── security.py        # contraseñas (bcrypt) y tokens JWT
│   ├── schemas.py         # validación de entradas y salidas (Pydantic)
│   ├── ml/
│   │   ├── esquema.py         # variables, valores permitidos y requisitos de aceptación
│   │   ├── validacion.py      # validación de cada fila, huella (duplicados) y partición train/test
│   │   ├── entrenamiento.py   # pipeline, búsqueda de hiperparámetros y evaluación
│   │   └── servicio.py        # cargas, modelo activo, predicción, reentrenamiento y monitoreo
│   └── routers/           # auth, cargas, predicciones, modelo
├── db/schema.sql          # script de la base de datos
├── scripts/               # init_db, exportar_openapi, cargar_demo
├── tests/                 # pruebas automáticas del flujo completo (pytest)
└── storage/               # se crea al ejecutar: solo el archivo edupredict.db
```

## Instalación y ejecución

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate     Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Swagger: http://localhost:8000/docs · ReDoc: http://localhost:8000/redoc

## Base de datos

Al arrancar, la API ejecuta `db/schema.sql` (con `CREATE TABLE IF NOT EXISTS`) y crea los usuarios
de `.env`. La base empieza **vacía**: no hay datos ni modelo hasta la primera carga y el primer entrenamiento.

```bash
python scripts/init_db.py               # crea la base si no existe
python scripts/init_db.py --reiniciar   # la borra y la deja vacía (para la demo)
sqlite3 storage/edupredict.db < db/schema.sql   # solo las tablas, con la consola de SQLite
```

## Carga de datos (`POST /api/cargas`)

Se envía un CSV con las 18 variables y `Exam_Score`. El archivo **no se guarda**: cada fila se procesa así:

1. **Inválida** si falta un valor, un número está fuera de rango o una categoría no es válida → no se carga y se informa el motivo.
2. **Duplicada** si su huella (SHA-256 de las 18 variables + la nota) ya existe en la base o se repite en el mismo archivo → no se carga.
3. **Nueva** → se inserta en `predicciones` con `origen = 'carga'`, `resultado_real` = la nota y `resultado_ia` vacío.

La respuesta incluye los conteos y el mensaje *"Se enviaron N filas para carga: se cargaron exitosamente X filas,
Y filas no fueron cargadas por duplicidad y Z filas eran inválidas."*

## Seguridad

- **JWT**: `POST /api/auth/login` devuelve un token que se envía como `Authorization: Bearer <token>`.
- **Roles**: `docente` puede predecir, consultar y validar resultados reales; `admin` además carga datos, entrena y activa versiones.
- **CORS**: solo se aceptan los orígenes de `CORS_ORIGINS` (por defecto el frontend en `http://localhost:5173`).

## Reentrenamiento

`POST /api/modelo/reentrenar` (sin cuerpo) responde `202` y entrena en segundo plano con **todas las filas
que tienen resultado real**: las cargadas por CSV y las predicciones validadas por una persona
(`PUT /api/predicciones/{id}/resultado-real`). Las predicciones sin validar nunca se usan.

- Cada fila tiene una partición fija (`train`/`test`, 80/20) derivada de su huella, así que una fila de test
  nunca se usa para entrenar en ninguna versión.
- El **primer** modelo se activa directamente. Los siguientes son **retadores**: se evalúan junto al modelo
  activo en el mismo test y **solo se activan si cumplen los requisitos y su MAE es igual o menor**; si no,
  quedan como `rechazado`.
- El estado se consulta en `GET /api/modelo/entrenamientos/{id}`.

## Utilidades

```bash
python -m pytest -q                      # pruebas (requiere requirements-dev.txt)
python scripts/exportar_openapi.py       # actualiza docs/api/openapi.json y openapi.yaml
python scripts/cargar_demo.py --csv ../ciencia-datos/data/cargas/carga_3.csv --cantidad 40 --validar 0.5
                                         # envía predicciones con datos reales y valida la mitad (API encendida, con modelo)
```
