import json

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status

from ..database import get_db
from ..ml import servicio
from ..ml.entrenamiento import verificar_requisitos
from ..ml.esquema import CATEGORICAS, MIN_FILAS_ENTRENAMIENTO, NOTA_RIESGO, NUMERICAS, VARIABLES
from ..schemas import Entrenamiento, MetricasRespuesta, ModeloInfo
from ..security import solo_admin, usuario_actual

router = APIRouter(prefix="/api/modelo", tags=["Modelo"])


def _modelo(fila) -> dict:
    d = {k: fila[k] for k in fila.keys() if k not in ("artefacto", "referencia")}
    d["hiperparametros"] = json.loads(d["hiperparametros"])
    d["cumple_requisitos"] = bool(d["cumple_requisitos"])
    return d


_SELECT_ENTRENAMIENTO = """SELECT e.id, e.estado, e.filas_cargadas, e.filas_validadas, e.modelo_id, e.mensaje,
                                  e.iniciado_en, e.finalizado_en, m.version AS modelo_version,
                                  u.usuario AS solicitado_por
                           FROM entrenamientos e LEFT JOIN modelos m ON m.id = e.modelo_id
                           LEFT JOIN usuarios u ON u.id = e.solicitado_por"""


@router.get("/metricas", response_model=MetricasRespuesta,
            summary="Métricas de rendimiento del modelo activo (test y producción)")
def metricas(_=Depends(usuario_actual), db=Depends(get_db)):
    fila = db.execute("SELECT * FROM modelos WHERE estado = 'activo'").fetchone()
    if fila is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Todavía no hay un modelo entrenado")
    m = _modelo(fila)
    return {"modelo": m, "requisitos": verificar_requisitos(m), "produccion": servicio.metricas_produccion()}


@router.get("/versiones", response_model=list[ModeloInfo],
            summary="Todas las versiones del modelo con sus métricas (para ver cómo varían)")
def versiones(_=Depends(usuario_actual), db=Depends(get_db)):
    return [_modelo(f) for f in db.execute("SELECT * FROM modelos ORDER BY id DESC").fetchall()]


@router.post("/versiones/{modelo_id}/activar", response_model=ModeloInfo,
             summary="Activar una versión anterior (volver atrás)")
def activar(modelo_id: int, _=Depends(solo_admin)):
    try:
        return _modelo(servicio.activar_version(modelo_id))
    except LookupError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(e))
    except ValueError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e))


@router.get("/contrato", summary="Variables de entrada y valores permitidos")
def contrato(_=Depends(usuario_actual)):
    ref = None
    if servicio.hay_modelo():
        ref = json.loads(servicio.modelo_activo()["fila"]["referencia"])["numericas"]
    campos = {}
    for v in VARIABLES:
        if v in NUMERICAS:
            campos[v] = {"tipo": "entero", "minimo": NUMERICAS[v][0], "maximo": NUMERICAS[v][1],
                         "min_entrenamiento": ref[v]["min"] if ref else None,
                         "max_entrenamiento": ref[v]["max"] if ref else None}
        else:
            campos[v] = {"tipo": "categoria", "valores": CATEGORICAS[v]}
    return {"campos": campos, "umbral_riesgo": NOTA_RIESGO, "objetivo": "Exam_Score", "hay_modelo": ref is not None}


@router.get("/monitoreo", summary="Drift de los datos recibidos frente a los de entrenamiento (PSI)")
def monitoreo(_=Depends(usuario_actual)):
    try:
        return servicio.monitoreo()
    except servicio.SinModelo as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(e))


@router.post("/reentrenar", response_model=Entrenamiento, status_code=status.HTTP_202_ACCEPTED,
             summary="Entrenar el primer modelo o reentrenarlo con los datos reales de la base")
def reentrenar(tareas: BackgroundTasks, usuario=Depends(solo_admin), db=Depends(get_db)):
    if db.execute("SELECT 1 FROM entrenamientos WHERE estado IN ('pendiente', 'en_progreso')").fetchone():
        raise HTTPException(status.HTTP_409_CONFLICT, "Ya hay un entrenamiento en curso")
    r = servicio.resumen_datos()
    if r["filas_para_entrenar"] < MIN_FILAS_ENTRENAMIENTO:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Hay {r['filas_para_entrenar']} filas con resultado real; se necesitan al menos "
                            f"{MIN_FILAS_ENTRENAMIENTO}. Carga un archivo CSV primero.")
    cur = db.execute("INSERT INTO entrenamientos (solicitado_por, estado, filas_cargadas, filas_validadas) "
                     "VALUES (?, 'pendiente', ?, ?)",
                     (usuario["id"], r["filas_cargadas"], r["predicciones_validadas"]))
    db.commit()
    tareas.add_task(servicio.ejecutar_entrenamiento, cur.lastrowid)
    return dict(db.execute(f"{_SELECT_ENTRENAMIENTO} WHERE e.id = ?", (cur.lastrowid,)).fetchone())


@router.get("/entrenamientos", response_model=list[Entrenamiento], summary="Historial de entrenamientos")
def entrenamientos(_=Depends(usuario_actual), db=Depends(get_db)):
    return [dict(f) for f in db.execute(f"{_SELECT_ENTRENAMIENTO} ORDER BY e.id DESC").fetchall()]


@router.get("/entrenamientos/{entrenamiento_id}", response_model=Entrenamiento,
            summary="Estado de un entrenamiento")
def entrenamiento(entrenamiento_id: int, _=Depends(usuario_actual), db=Depends(get_db)):
    fila = db.execute(f"{_SELECT_ENTRENAMIENTO} WHERE e.id = ?", (entrenamiento_id,)).fetchone()
    if fila is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Entrenamiento no encontrado")
    return dict(fila)
