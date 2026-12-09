import json

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import PlainTextResponse

from .. import config
from ..database import get_db
from ..ml import servicio
from ..ml.validacion import COLUMNAS_REQUERIDAS
from ..schemas import Carga, ResumenDatos
from ..security import solo_admin, usuario_actual

router = APIRouter(prefix="/api/cargas", tags=["Carga de datos"])

_SELECT = """SELECT c.id, c.nombre_archivo, c.filas_enviadas, c.filas_cargadas, c.filas_duplicadas,
                    c.filas_invalidas, c.detalle_invalidas, c.creado_en, u.usuario AS cargado_por
             FROM cargas c JOIN usuarios u ON u.id = c.cargado_por"""


def _carga(fila) -> dict:
    d = dict(fila)
    d["detalle_invalidas"] = json.loads(d["detalle_invalidas"])
    d["mensaje"] = (f"Se enviaron {d['filas_enviadas']} filas para carga: se cargaron exitosamente "
                    f"{d['filas_cargadas']} filas, {d['filas_duplicadas']} filas no fueron cargadas por duplicidad "
                    f"y {d['filas_invalidas']} filas eran inválidas.")
    return d


@router.post("", response_model=Carga, status_code=status.HTTP_201_CREATED,
             summary="Enviar un archivo CSV: se valida fila por fila y solo se guardan las filas nuevas")
async def cargar(archivo: UploadFile = File(..., description="CSV con las 18 variables y Exam_Score"),
                 usuario=Depends(solo_admin), db=Depends(get_db)):
    if not (archivo.filename or "").lower().endswith(".csv"):
        raise HTTPException(415, "El archivo debe ser .csv")
    limite = int(config.MAX_UPLOAD_MB * 1024 * 1024)
    contenido = await archivo.read(limite + 1)
    if len(contenido) > limite:
        raise HTTPException(413, f"El archivo supera {config.MAX_UPLOAD_MB:g} MB")
    try:
        carga = servicio.procesar_carga(contenido, archivo.filename, usuario["id"])
    except ValueError as e:
        raise HTTPException(422, str(e))
    return _carga(db.execute(f"{_SELECT} WHERE c.id = ?", (carga["id"],)).fetchone())


@router.get("", response_model=list[Carga], summary="Historial de archivos cargados y su resultado")
def listar(_=Depends(usuario_actual), db=Depends(get_db)):
    return [_carga(f) for f in db.execute(f"{_SELECT} ORDER BY c.id DESC").fetchall()]


@router.get("/resumen", response_model=ResumenDatos, summary="Cuántas filas hay en la base y cuántas sirven para entrenar")
def resumen(_=Depends(usuario_actual)):
    return servicio.resumen_datos()


@router.get("/plantilla", response_class=PlainTextResponse, summary="Plantilla CSV con las columnas requeridas")
def plantilla(_=Depends(usuario_actual)):
    ejemplo = ["23", "84", "Low", "High", "No", "7", "73", "Low", "Yes", "0", "Low", "Medium", "Public",
               "Positive", "3", "No", "High School", "Near", "67"]
    contenido = ",".join(COLUMNAS_REQUERIDAS) + "\n" + ",".join(ejemplo) + "\n"
    return PlainTextResponse(contenido, media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=plantilla_carga.csv"})
