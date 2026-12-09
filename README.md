# EduPredict · Predicción del rendimiento académico

Sistema de IA que estima la **nota del examen final** de un estudiante (`Exam_Score`, de 0 a 100) a partir de sus hábitos y su entorno, y marca **en riesgo** a quien tenga una nota estimada menor a 65 para ofrecerle tutoría a tiempo.

Proyecto final de **Taller de Sistemas Inteligentes** · Universidad Católica Boliviana "San Pablo", Tarija.
Autor: Alex Jhonathan Choque Olguera.

![Arquitectura](docs/arquitectura.png)

## Componentes

El repositorio tiene dos proyectos **independientes** que se comunican solo por la API REST, y la parte de ciencia de datos:

| Carpeta | Qué contiene | Tecnología |
|---|---|---|
| [`ciencia-datos/`](ciencia-datos) | Notebook con las fases 1 a 4 de CRISP-ML(Q), dataset original y los CSV de carga (60/30/10) | Python, scikit-learn, Jupyter |
| [`backend/`](backend) | Servicio de IA: API REST, modelo, reentrenamiento, monitoreo y base de datos | FastAPI, SQLite, scikit-learn, JWT |
| [`frontend/`](frontend) | Aplicación web que consume todos los endpoints de la API | React, Vite, Recharts |
| [`docs/`](docs) | Informe, Swagger, diagrama de base de datos, cronograma, capturas | — |

## Puesta en marcha rápida

Requisitos: **Python 3.11+** y **Node.js 20.19+** (recomendado Node 22 LTS).

```bash
# 1) Servicio de IA (terminal 1)
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate     Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # en Windows: copy .env.example .env
uvicorn app.main:app --reload --port 8000

# 2) Aplicación web (terminal 2)
cd frontend
npm install
cp .env.example .env            # en Windows: copy .env.example .env
npm run dev
```

- Aplicación web: http://localhost:5173
- Swagger (documentación interactiva de la API): http://localhost:8000/docs
- Usuarios de prueba: `admin / admin123` (administrador) y `docente / docente123` (docente)

La primera vez que arranca, la API crea la base de datos **vacía** con [`backend/db/schema.sql`](backend/db/schema.sql) (solo los usuarios). No hay datos ni modelo hasta que se cargan desde la interfaz.

## Flujo de uso (versión 2.0, examen final)

El sistema **no trabaja con archivos**: los datos y el propio modelo viven en la base de datos.

1. **Base vacía.** Para empezar de cero: `python scripts/init_db.py --reiniciar` (desde `backend/`).
2. **Carga inicial desde la interfaz** (*Datos y entrenamiento*): se sube [`carga_1_inicial.csv`](ciencia-datos/data/cargas). Cada fila se valida y se inserta en la tabla `predicciones`; el archivo se descarta. La pantalla muestra, por ejemplo: *"Se enviaron 3964 filas para carga: se cargaron exitosamente 3823 filas, 0 filas no fueron cargadas por duplicidad y 141 filas eran inválidas"*.
3. **Entrenar** el primer modelo (v1) con esas filas y ver sus **métricas**.
4. **Predecir.** Cada predicción es una fila nueva con `resultado_ia` (lo calcula el modelo) y `resultado_real` vacío.
5. **Validar resultados** (pantalla aparte, opcional): una persona registra la nota real de cada predicción.
6. **Cargas siguientes** (`carga_2.csv`, `carga_3.csv`): las filas inválidas y las que ya existen en la base no se cargan; solo crecen las nuevas.
7. **Reentrenar** con las filas cargadas + las predicciones validadas por una persona, y comparar cómo cambian las métricas entre versiones.

| Origen de la fila | `resultado_ia` | `resultado_real` |
|---|---|---|
| Carga CSV | vacío | lleno |
| Predicción sin validar | lleno | vacío |
| Predicción validada | lleno | lleno |

## Endpoints de la API

| Requisito | Método y ruta |
|---|---|
| Enviar datos al modelo y obtener la predicción | `POST /api/predicciones` |
| Historial de predicciones (datos enviados y resultado) | `GET /api/predicciones` · `GET /api/predicciones/{id}` |
| Validar una predicción con su resultado real | `PUT /api/predicciones/{id}/resultado-real` |
| Métricas de rendimiento del modelo | `GET /api/modelo/metricas` |
| Reentrenar el modelo con información actualizada | `POST /api/modelo/reentrenar` · `GET /api/modelo/entrenamientos/{id}` |
| Cargar datos (CSV validado fila por fila hacia la base) | `POST /api/cargas` · `GET /api/cargas` · `GET /api/cargas/resumen` · `GET /api/cargas/plantilla` |
| Versiones, monitoreo de drift y contrato de entrada | `GET /api/modelo/versiones` · `GET /api/modelo/monitoreo` · `GET /api/modelo/contrato` |
| Autenticación | `POST /api/auth/login` · `GET /api/auth/yo` |

Documento Swagger exportado: [`docs/api/openapi.yaml`](docs/api/openapi.yaml) ([JSON](docs/api/openapi.json)).

## Base de datos

![Diagrama entidad-relación](docs/base-de-datos/diagrama_er.png)

Script de creación: [`backend/db/schema.sql`](backend/db/schema.sql). Detalles en [`docs/base-de-datos`](docs/base-de-datos).

## Resultados del modelo

Modelo: regresión de Huber (lineal robusta) con codificación ordinal, one-hot para las binarias y estandarización.
`GridSearchCV` (validación cruzada de 5 particiones) elige `epsilon` y `alpha` en cada entrenamiento.

Ejecución de la demo con los CSV de carga (test fijo por fila, 20 %):

| Versión | Filas de entrenamiento | MAE | RMSE | R² | Recall de riesgo | Precisión de riesgo |
|---|---|---|---|---|---|---|
| v1 (carga 1) | 3.053 | 0,561 | 2,699 | 0,624 | 1,000 | 0,850 |
| v2 (cargas 1 y 2 + validadas) | 4.597 | 0,502 | 2,406 | 0,668 | 1,000 | 0,820 |

Requisitos de aceptación: MAE ≤ 1 punto, mejora ≥ 50 % frente a predecir el promedio, R² ≥ 0,60,
recall de riesgo ≥ 0,90 y precisión de riesgo ≥ 0,70. En el notebook (dataset completo, imputando nulos)
el modelo llegó a MAE 0,376 y R² 0,819; la diferencia en R² se debe a qué notas atípicas caen en el test.

## Flujo de trabajo en Git

Ramas: `main` (versión entregable), `develop` (integración) y tres ramas de trabajo que se integran a `develop` con pull requests:
`feature/ciencia-datos`, `feature/api` y `feature/interfaz`. Detalle en [`docs/flujo_git.md`](docs/flujo_git.md).
Cada pull request ejecuta la integración continua (pruebas del backend y compilación del frontend) en GitHub Actions.

## Documentación

- Informe (CRISP-ML(Q), servicio y cliente web): [`docs/informe`](docs/informe)
- Cronograma CRISP-ML(Q): [`docs/cronograma`](docs/cronograma)
- Capturas de la aplicación (flujo completo desde la base vacía): [`docs/capturas`](docs/capturas)

Dataset: [Student Performance Factors](https://www.kaggle.com/datasets/lainguyn123/student-performance-factors) (Kaggle).
