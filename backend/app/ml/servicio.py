"""Lógica del servicio de IA: cargas de datos, modelo activo, predicción, (re)entrenamiento y monitoreo."""
import io
import json
import threading
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd

from ..database import conexion
from .entrenamiento import entrenar, evaluar, verificar_requisitos
from .esquema import NOTA_RIESGO, NUMERICAS, TARGET, VARIABLES, columna_sql
from .validacion import COLUMNAS_REQUERIDAS, huella, particion, validar_fila

_lock = threading.Lock()
_cache: dict = {}
COLUMNAS_SQL = [columna_sql(v) for v in VARIABLES]
MAX_DETALLE_INVALIDAS = 50


def _ahora() -> str:
    # mismo formato y zona (UTC) que datetime('now') de SQLite
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class SinModelo(Exception):
    """Todavía no se entrenó ningún modelo."""


# ---------------------------------------------------------------- carga de CSV a la base de datos
def procesar_carga(contenido: bytes, nombre: str, usuario_id: int) -> dict:
    """Revisa el CSV fila por fila: las inválidas y las duplicadas se cuentan pero no se cargan;
    solo las filas nuevas y válidas se insertan en la tabla predicciones (origen = 'carga')."""
    try:
        df = pd.read_csv(io.BytesIO(contenido), dtype=str, keep_default_na=False, skipinitialspace=True)
    except Exception as e:
        raise ValueError(f"No se pudo leer el archivo como CSV: {e}")
    faltantes = [c for c in COLUMNAS_REQUERIDAS if c not in df.columns]
    if faltantes:
        raise ValueError(f"Al archivo le faltan columnas: {', '.join(faltantes)}")

    with conexion() as con:
        existentes = {r[0] for r in con.execute("SELECT huella FROM predicciones WHERE huella IS NOT NULL")}
        nuevas, invalidas, duplicadas = [], [], 0
        for i, fila in enumerate(df.to_dict("records"), start=2):     # fila 1 = encabezado
            limpia, motivo = validar_fila(fila)
            if motivo:
                invalidas.append({"fila": i, "motivo": motivo})
                continue
            h = huella(limpia, limpia[TARGET])
            if h in existentes:                       # ya está en la base o repetida dentro del archivo
                duplicadas += 1
                continue
            existentes.add(h)
            nuevas.append(limpia | {"huella": h, "particion": particion(h)})

        cur = con.execute(
            "INSERT INTO cargas (nombre_archivo, filas_enviadas, filas_cargadas, filas_duplicadas, filas_invalidas, "
            "detalle_invalidas, cargado_por) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (nombre, len(df), len(nuevas), duplicadas, len(invalidas),
             json.dumps(invalidas[:MAX_DETALLE_INVALIDAS], ensure_ascii=False), usuario_id))
        carga_id = cur.lastrowid
        columnas = ["origen", "carga_id", "usuario_id"] + COLUMNAS_SQL + ["resultado_real", "huella", "particion"]
        con.executemany(
            f"INSERT INTO predicciones ({', '.join(columnas)}) VALUES ({', '.join('?' * len(columnas))})",
            [["carga", carga_id, usuario_id] + [f[v] for v in VARIABLES] + [f[TARGET], f["huella"], f["particion"]]
             for f in nuevas])
        fila = dict(con.execute("SELECT * FROM cargas WHERE id = ?", (carga_id,)).fetchone())
    return fila


def resumen_datos() -> dict:
    with conexion() as con:
        r = con.execute("""SELECT COUNT(*) AS total,
                                  SUM(origen = 'carga') AS cargadas,
                                  SUM(origen = 'prediccion') AS predicciones,
                                  SUM(origen = 'prediccion' AND resultado_real IS NOT NULL) AS validadas,
                                  SUM(origen = 'prediccion' AND resultado_real IS NULL) AS pendientes,
                                  COUNT(DISTINCT CASE WHEN resultado_real IS NOT NULL THEN huella END) AS para_entrenar
                           FROM predicciones""").fetchone()
        cargas = con.execute("SELECT COUNT(*) FROM cargas").fetchone()[0]
    return {"total_filas": r["total"] or 0, "filas_cargadas": r["cargadas"] or 0,
            "predicciones": r["predicciones"] or 0, "predicciones_validadas": r["validadas"] or 0,
            "predicciones_pendientes": r["pendientes"] or 0, "filas_para_entrenar": r["para_entrenar"] or 0,
            "cargas": cargas}


# ---------------------------------------------------------------- modelo activo
def modelo_activo() -> dict:
    """Devuelve el modelo activo (artefacto + fila de la tabla modelos). Lo carga de la base una sola vez."""
    with _lock:
        with conexion() as con:
            fila = con.execute("SELECT * FROM modelos WHERE estado = 'activo'").fetchone()
            if fila is None:
                raise SinModelo("Todavía no hay un modelo entrenado: carga datos y entrena el modelo")
            if _cache.get("id") != fila["id"]:
                artefacto = joblib.load(io.BytesIO(fila["artefacto"]))
                _cache.clear()
                _cache.update({"id": fila["id"], "fila": {k: fila[k] for k in fila.keys() if k != "artefacto"},
                               **artefacto})
        return _cache


def hay_modelo() -> bool:
    with conexion() as con:
        return con.execute("SELECT 1 FROM modelos WHERE estado = 'activo'").fetchone() is not None


def _explicar(art: dict, X: pd.DataFrame) -> tuple[list, list]:
    """Aporte de cada variable frente a un estudiante promedio (el modelo es lineal: coeficiente x diferencia)."""
    pipeline = art["pipeline"]
    x = np.asarray(pipeline.named_steps["prep"].transform(X)).ravel()
    aportes_t = pipeline.named_steps["modelo"].coef_ * (x - np.asarray(art["media_transformada"]))
    aportes: dict[str, float] = {}
    for nombre, valor in zip(art["nombres_transformados"], aportes_t):
        variable = nombre.split("__", 1)[1]
        variable = next((v for v in VARIABLES if variable == v or variable.startswith(v + "_")), variable)
        aportes[variable] = aportes.get(variable, 0.0) + float(valor)
    orden = sorted(aportes.items(), key=lambda kv: kv[1])
    a_favor = [{"variable": v, "aporte": round(a, 2)} for v, a in reversed(orden) if a > 0.05][:3]
    en_contra = [{"variable": v, "aporte": round(a, 2)} for v, a in orden if a < -0.05][:3]
    return a_favor, en_contra


def predecir(datos: dict) -> dict:
    art = modelo_activo()
    X = pd.DataFrame([{v: datos[v] for v in VARIABLES}])
    nota = float(np.clip(art["pipeline"].predict(X)[0], 0, 100))
    a_favor, en_contra = _explicar(art, X)

    advertencias = []
    ref = json.loads(art["fila"]["referencia"])["numericas"]
    for col in NUMERICAS:
        lo, hi = ref[col]["min"], ref[col]["max"]
        if not lo <= datos[col] <= hi:
            advertencias.append(f"{col} = {datos[col]} está fuera del rango visto en el entrenamiento "
                                f"({lo:g}-{hi:g}); la estimación es menos confiable")
    return {"resultado_ia": round(nota, 2), "riesgo": nota < NOTA_RIESGO, "modelo_id": art["id"],
            "modelo_version": art["fila"]["version"], "factores_a_favor": a_favor,
            "factores_en_contra": en_contra, "advertencias": advertencias}


# ---------------------------------------------------------------- entrenamiento y versiones
def datos_entrenamiento() -> pd.DataFrame:
    """Filas con resultado real: las cargadas desde CSV + las predicciones validadas por un humano.
    Nunca se entrena con lo que generó la IA (resultado_ia)."""
    cols = ", ".join(f"{columna_sql(v)} AS {v}" for v in VARIABLES)
    with conexion() as con:
        df = pd.read_sql_query(f"SELECT {cols}, resultado_real AS {TARGET}, huella, particion, origen "
                               f"FROM predicciones WHERE resultado_real IS NOT NULL ORDER BY id", con)
    return df.drop_duplicates(subset="huella").reset_index(drop=True)


def _guardar_version(con, res, estado: str) -> int:
    version = f"v{con.execute('SELECT COUNT(*) FROM modelos').fetchone()[0] + 1}"
    buffer = io.BytesIO()
    joblib.dump({"pipeline": res.pipeline, "media_transformada": res.media_transformada,
                 "nombres_transformados": list(res.pipeline.named_steps["prep"].get_feature_names_out())}, buffer)
    m = res.metricas
    cumple = all(r["cumple"] for r in verificar_requisitos(m))
    cur = con.execute(
        """INSERT INTO modelos (version, algoritmo, hiperparametros, artefacto, filas_entrenamiento, filas_test,
           mae, rmse, r2, recall_riesgo, precision_riesgo, mae_base, cumple_requisitos, estado, referencia)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (version, "HuberRegressor", json.dumps(res.parametros), buffer.getvalue(), res.filas_train,
         len(res.y_test), m["mae"], m["rmse"], m["r2"], m["recall_riesgo"], m["precision_riesgo"],
         m["mae_base"], int(cumple), estado, json.dumps(res.referencia)))
    return cur.lastrowid


def ejecutar_entrenamiento(entrenamiento_id: int) -> None:
    """Tarea en segundo plano. Si no hay modelo, el primero se activa directamente.
    Si ya hay uno, el nuevo (retador) solo se activa si cumple los requisitos y su MAE es igual o
    menor que el del modelo actual, medidos ambos en el mismo conjunto de test."""
    with conexion() as con:
        con.execute("UPDATE entrenamientos SET estado = 'en_progreso' WHERE id = ?", (entrenamiento_id,))
    try:
        df = datos_entrenamiento()
        res = entrenar(df)
        cumple = all(r["cumple"] for r in verificar_requisitos(res.metricas))
        actual = modelo_activo() if hay_modelo() else None

        if actual is None:
            promover = True
            detalle = "primer modelo entrenado" + ("" if cumple else " (no cumple todos los requisitos)")
        else:
            m_actual = evaluar(actual["pipeline"], res.X_test, res.y_test, res.metricas["mae_base"])
            promover = cumple and res.metricas["mae"] <= m_actual["mae"]
            if promover:
                detalle = (f"MAE {res.metricas['mae']:.3f} frente a {m_actual['mae']:.3f} "
                           f"del modelo {actual['fila']['version']} en el mismo test")
            elif not cumple:
                detalle = "no cumple los requisitos de aceptación"
            else:
                detalle = (f"MAE {res.metricas['mae']:.3f} no mejora el {m_actual['mae']:.3f} "
                           f"del modelo {actual['fila']['version']}")

        with conexion() as con:
            if promover:
                con.execute("UPDATE modelos SET estado = 'archivado' WHERE estado = 'activo'")
            modelo_id = _guardar_version(con, res, "activo" if promover else "rechazado")
            version = con.execute("SELECT version FROM modelos WHERE id = ?", (modelo_id,)).fetchone()[0]
            mensaje = f"{version} {'activado' if promover else 'rechazado'}: {detalle}"
            con.execute("UPDATE entrenamientos SET estado = 'completado', modelo_id = ?, mensaje = ?, "
                        "finalizado_en = ? WHERE id = ?", (modelo_id, mensaje, _ahora(), entrenamiento_id))
    except Exception as e:
        with conexion() as con:
            con.execute("UPDATE entrenamientos SET estado = 'fallido', mensaje = ?, finalizado_en = ? WHERE id = ?",
                        (str(e)[:500], _ahora(), entrenamiento_id))


def activar_version(modelo_id: int) -> dict:
    with conexion() as con:
        fila = con.execute("SELECT * FROM modelos WHERE id = ?", (modelo_id,)).fetchone()
        if fila is None:
            raise LookupError("Versión no encontrada")
        if not fila["cumple_requisitos"]:
            raise ValueError("Solo se pueden activar versiones que cumplen los requisitos de aceptación")
        con.execute("UPDATE modelos SET estado = 'archivado' WHERE estado = 'activo'")
        con.execute("UPDATE modelos SET estado = 'activo' WHERE id = ?", (modelo_id,))
        return dict(con.execute("SELECT * FROM modelos WHERE id = ?", (modelo_id,)).fetchone())


# ---------------------------------------------------------------- monitoreo (Fase 6)
def _psi(esperado: np.ndarray, actual: np.ndarray) -> float:
    e, a = np.clip(esperado, 1e-4, None), np.clip(actual, 1e-4, None)
    return float(np.sum((a - e) * np.log(a / e)))


def monitoreo(min_predicciones: int = 30) -> dict:
    """Compara los datos de las últimas predicciones con los de entrenamiento (PSI)."""
    art = modelo_activo()
    ref = json.loads(art["fila"]["referencia"])
    cols = ", ".join(f"{columna_sql(v)} AS {v}" for v in VARIABLES)
    with conexion() as con:
        df = pd.read_sql_query(f"SELECT {cols} FROM predicciones WHERE origen = 'prediccion' "
                               f"ORDER BY id DESC LIMIT 1000", con)
    resultado = {"modelo_version": art["fila"]["version"], "predicciones_analizadas": len(df),
                 "minimo_requerido": min_predicciones, "suficientes_datos": len(df) >= min_predicciones,
                 "variables": [], "alertas": 0}
    if len(df) < min_predicciones:
        return resultado
    for col, r in ref["numericas"].items():
        cortes = np.array(r["cortes"])
        conteo = np.histogram(np.clip(df[col], cortes[0], cortes[-1]), cortes)[0]
        resultado["variables"].append({"variable": col, "tipo": "numérica",
                                       "psi": _psi(np.array(r["proporciones"]), conteo / conteo.sum())})
    for col, r in ref["categoricas"].items():
        prop = df[col].value_counts(normalize=True)
        resultado["variables"].append({"variable": col, "tipo": "categórica",
                                       "psi": _psi(np.array(list(r.values())), np.array([prop.get(v, 0.0) for v in r]))})
    for v in resultado["variables"]:
        v["psi"] = round(v["psi"], 4)
        v["estado"] = "alto" if v["psi"] > 0.2 else "moderado" if v["psi"] > 0.1 else "estable"
    resultado["variables"].sort(key=lambda v: -v["psi"])
    resultado["alertas"] = sum(v["estado"] == "alto" for v in resultado["variables"])
    return resultado


def metricas_produccion() -> dict:
    """Qué tan bien acierta la IA en las predicciones que un humano ya validó."""
    with conexion() as con:
        f = con.execute("""SELECT COUNT(*) AS total, SUM(riesgo) AS en_riesgo,
                                  SUM(resultado_real IS NOT NULL) AS validadas
                           FROM predicciones WHERE origen = 'prediccion'""").fetchone()
        pares = con.execute("SELECT resultado_ia, resultado_real FROM predicciones "
                            "WHERE origen = 'prediccion' AND resultado_real IS NOT NULL").fetchall()
    total = f["total"] or 0
    salida = {"predicciones": total, "en_riesgo": f["en_riesgo"] or 0,
              "porcentaje_riesgo": round((f["en_riesgo"] or 0) / total, 4) if total else 0.0,
              "validadas": f["validadas"] or 0, "mae_real": None, "recall_riesgo_real": None}
    if pares:
        ia = np.array([p[0] for p in pares]); real = np.array([p[1] for p in pares])
        salida["mae_real"] = round(float(np.mean(np.abs(ia - real))), 4)
        en_riesgo = real < NOTA_RIESGO
        if en_riesgo.any():
            salida["recall_riesgo_real"] = round(float(((ia < NOTA_RIESGO) & en_riesgo).sum() / en_riesgo.sum()), 4)
    return salida


def limpiar_cache() -> None:
    with _lock:
        _cache.clear()
