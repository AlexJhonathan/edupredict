"""EduPredict API: servicio de IA para predecir el rendimiento académico."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import config
from .database import init_db
from .ml import servicio
from .routers import auth, cargas, modelo, predicciones

DESCRIPCION = """
API REST del sistema **EduPredict**. Estima la nota del examen final de un estudiante
(`Exam_Score`, 0-100) a partir de sus hábitos y su entorno, y marca en **riesgo** a quien
tenga una nota estimada menor a 65 para ofrecerle tutoría.

**Flujo:** la base de datos empieza vacía → se carga un CSV (cada fila se valida y solo se
guardan las nuevas) → se entrena el modelo → se predice → un humano valida el resultado real
de las predicciones → se reentrena con las filas cargadas más las validadas.

**Cómo probarla aquí:** pulsa *Authorize*, ingresa `admin` / `admin123` (o `docente` / `docente123`).

* **Docente**: predecir, validar resultados reales, ver historial, métricas y monitoreo.
* **Administrador**: además carga archivos CSV, entrena/reentrena y activa versiones.
"""

TAGS = [
    {"name": "Autenticación", "description": "Inicio de sesión con JWT."},
    {"name": "Carga de datos", "description": "Cargar CSV a la base de datos, validando fila por fila."},
    {"name": "Predicciones", "description": "Predecir, consultar el historial y validar el resultado real."},
    {"name": "Modelo", "description": "Entrenamiento, reentrenamiento, métricas, versiones y monitoreo."},
    {"name": "Sistema", "description": "Estado del servicio."},
]


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    init_db()       # crea las tablas vacías y los usuarios; el primer modelo se entrena tras la primera carga
    yield


app = FastAPI(title="EduPredict API", version="2.0.0", description=DESCRIPCION, openapi_tags=TAGS,
              lifespan=ciclo_de_vida, contact={"name": "Alex Jhonathan Choque Olguera"})

# CORS: el frontend corre en otro origen (otro puerto), así que se autorizan sus orígenes
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_credentials=True,
                   allow_methods=["GET", "POST", "PUT", "OPTIONS"],
                   allow_headers=["Authorization", "Content-Type"],
                   expose_headers=["Content-Disposition"])

for r in (auth.router, cargas.router, predicciones.router, modelo.router):
    app.include_router(r)


@app.get("/api/salud", tags=["Sistema"], summary="Estado del servicio y del modelo activo")
def salud():
    if not servicio.hay_modelo():
        return {"estado": "ok", "modelo_activo": None, "mae": None}
    m = servicio.modelo_activo()["fila"]
    return {"estado": "ok", "modelo_activo": m["version"], "mae": round(m["mae"], 4)}
