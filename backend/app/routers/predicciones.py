from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..database import get_db
from ..ml import servicio
from ..ml.esquema import NOTA_RIESGO, VARIABLES, columna_sql
from ..ml.validacion import huella, particion
from ..schemas import EstudianteEntrada, PaginaRegistros, PrediccionRespuesta, Registro, ResultadoReal
from ..security import usuario_actual

router = APIRouter(prefix="/api/predicciones", tags=["Predicciones"])

_SELECT = """SELECT p.*, m.version AS modelo_version, u.usuario AS usuario, v.usuario AS validador
             FROM predicciones p JOIN usuarios u ON u.id = p.usuario_id
             LEFT JOIN modelos m ON m.id = p.modelo_id LEFT JOIN usuarios v ON v.id = p.validado_por"""


def _registro(fila) -> dict:
    return {"id": fila["id"], "origen": fila["origen"], "carga_id": fila["carga_id"], "creado_en": fila["creado_en"],
            "codigo_estudiante": fila["codigo_estudiante"],
            "entrada": {v: fila[columna_sql(v)] for v in VARIABLES},
            "resultado_ia": fila["resultado_ia"], "riesgo": None if fila["riesgo"] is None else bool(fila["riesgo"]),
            "resultado_real": fila["resultado_real"], "validado_por": fila["validador"],
            "validado_en": fila["validado_en"], "modelo_version": fila["modelo_version"], "usuario": fila["usuario"]}


@router.post("", response_model=PrediccionRespuesta, status_code=status.HTTP_201_CREATED,
             summary="Enviar los datos de un estudiante y obtener la nota estimada por la IA")
def crear_prediccion(estudiante: EstudianteEntrada, usuario=Depends(usuario_actual), db=Depends(get_db)):
    datos = estudiante.model_dump()
    try:
        r = servicio.predecir(datos)
    except servicio.SinModelo as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e))
    # cada predicción es una fila nueva: resultado_ia lleno y resultado_real vacío hasta que un humano lo valide
    columnas = ["origen", "modelo_id", "usuario_id", "codigo_estudiante"] + [columna_sql(v) for v in VARIABLES] + \
               ["resultado_ia", "riesgo"]
    valores = ["prediccion", r["modelo_id"], usuario["id"], datos.get("codigo_estudiante")] + \
              [datos[v] for v in VARIABLES] + [r["resultado_ia"], int(r["riesgo"])]
    cur = db.execute(f"INSERT INTO predicciones ({', '.join(columnas)}) VALUES ({', '.join('?' * len(valores))})",
                     valores)
    creado = db.execute("SELECT creado_en FROM predicciones WHERE id = ?", (cur.lastrowid,)).fetchone()[0]
    return {"id": cur.lastrowid, "umbral_riesgo": NOTA_RIESGO, "creado_en": creado,
            **{k: v for k, v in r.items() if k != "modelo_id"}}


@router.get("", response_model=PaginaRegistros,
            summary="Historial: filas cargadas y predicciones, con el resultado de la IA y el real")
def historial(pagina: int = Query(1, ge=1), tamano: int = Query(20, ge=1, le=200),
              origen: Optional[Literal["carga", "prediccion"]] = Query(None, description="carga o prediccion"),
              validado: Optional[bool] = Query(None, description="Solo predicciones con (true) o sin (false) resultado real"),
              riesgo: Optional[bool] = Query(None, description="Filtrar por estudiantes en riesgo"),
              codigo: Optional[str] = Query(None, description="Buscar por código de estudiante"),
              desde: Optional[str] = Query(None, description="Fecha inicial (AAAA-MM-DD)"),
              hasta: Optional[str] = Query(None, description="Fecha final (AAAA-MM-DD)"),
              _=Depends(usuario_actual), db=Depends(get_db)):
    filtros, params = [], []
    if origen:
        filtros.append("p.origen = ?"); params.append(origen)
    if validado is not None:
        filtros.append("p.origen = 'prediccion' AND p.resultado_real IS " + ("NOT NULL" if validado else "NULL"))
    if riesgo is not None:
        filtros.append("p.riesgo = ?"); params.append(int(riesgo))
    if codigo:
        filtros.append("p.codigo_estudiante LIKE ?"); params.append(f"%{codigo}%")
    if desde:
        filtros.append("date(p.creado_en) >= date(?)"); params.append(desde)
    if hasta:
        filtros.append("date(p.creado_en) <= date(?)"); params.append(hasta)
    where = f" WHERE {' AND '.join(filtros)}" if filtros else ""
    total = db.execute(f"SELECT COUNT(*) FROM predicciones p{where}", params).fetchone()[0]
    filas = db.execute(f"{_SELECT}{where} ORDER BY p.id DESC LIMIT ? OFFSET ?",
                       params + [tamano, (pagina - 1) * tamano]).fetchall()
    return {"total": total, "pagina": pagina, "tamano": tamano, "items": [_registro(f) for f in filas]}


@router.get("/{prediccion_id}", response_model=Registro, summary="Detalle de una fila")
def detalle(prediccion_id: int, _=Depends(usuario_actual), db=Depends(get_db)):
    fila = db.execute(f"{_SELECT} WHERE p.id = ?", (prediccion_id,)).fetchone()
    if fila is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Registro no encontrado")
    return _registro(fila)


@router.put("/{prediccion_id}/resultado-real", response_model=Registro,
            summary="Validar una predicción: un humano ingresa el resultado real (se usará para reentrenar)")
def registrar_resultado_real(prediccion_id: int, cuerpo: ResultadoReal, usuario=Depends(usuario_actual),
                             db=Depends(get_db)):
    fila = db.execute("SELECT * FROM predicciones WHERE id = ?", (prediccion_id,)).fetchone()
    if fila is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Predicción no encontrada")
    if fila["origen"] != "prediccion":
        raise HTTPException(status.HTTP_409_CONFLICT, "Las filas cargadas desde un CSV ya tienen su resultado real")
    entrada = {v: fila[columna_sql(v)] for v in VARIABLES}
    h = huella(entrada, cuerpo.resultado_real)
    db.execute("UPDATE predicciones SET resultado_real = ?, validado_por = ?, validado_en = datetime('now'), "
               "huella = ?, particion = ? WHERE id = ?",
               (cuerpo.resultado_real, usuario["id"], h, particion(h), prediccion_id))
    return _registro(db.execute(f"{_SELECT} WHERE p.id = ?", (prediccion_id,)).fetchone())
