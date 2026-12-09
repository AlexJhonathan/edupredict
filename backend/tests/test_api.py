"""Las pruebas siguen el flujo del examen, en orden: base vacía -> carga -> entrenamiento ->
predicción -> validación humana -> nueva carga con duplicados e inválidas -> reentrenamiento."""
import io

import pandas as pd

from .conftest import CARGAS


def _subir(client, headers, nombre, contenido: bytes):
    return client.post("/api/cargas", files={"archivo": (nombre, contenido, "text/csv")}, headers=headers)


def test_01_base_vacia(client, docente, estudiante):
    assert client.get("/api/salud").json()["modelo_activo"] is None
    assert client.get("/api/modelo/metricas", headers=docente).status_code == 404
    assert client.post("/api/predicciones", json=estudiante, headers=docente).status_code == 409
    r = client.get("/api/cargas/resumen", headers=docente).json()
    assert r["total_filas"] == 0


def test_02_seguridad_y_cors(client, estudiante, docente):
    assert client.post("/api/auth/login", data={"username": "admin", "password": "mal"}).status_code == 401
    assert client.post("/api/predicciones", json=estudiante).status_code == 401
    r = client.options("/api/predicciones", headers={"Origin": "http://localhost:5173",
                                                      "Access-Control-Request-Method": "POST"})
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert client.post("/api/modelo/reentrenar", headers=docente).status_code == 403


def test_03_no_se_entrena_sin_datos(client, admin):
    assert client.post("/api/modelo/reentrenar", headers=admin).status_code == 409


def test_04_archivo_sin_columnas(client, admin):
    r = _subir(client, admin, "malo.csv", b"Hours_Studied,Attendance\n1,2\n")
    assert r.status_code == 422 and "faltan columnas" in r.json()["detail"]


def test_05_primera_carga(client, admin):
    contenido = (CARGAS / "carga_1_inicial.csv").read_bytes()
    df = pd.read_csv(io.BytesIO(contenido))
    invalidas = int((df.isna().any(axis=1) | (df["Exam_Score"] > 100)).sum())
    r = _subir(client, admin, "carga_1_inicial.csv", contenido).json()
    assert r["filas_enviadas"] == len(df)
    assert r["filas_invalidas"] == invalidas
    assert r["filas_duplicadas"] == 0
    assert r["filas_cargadas"] == len(df) - invalidas
    assert r["detalle_invalidas"] and "fila" in r["detalle_invalidas"][0]
    resumen = client.get("/api/cargas/resumen", headers=admin).json()
    assert resumen["filas_cargadas"] == r["filas_cargadas"]


def test_06_mismo_archivo_todo_duplicado(client, admin):
    r = _subir(client, admin, "carga_1_otra_vez.csv", (CARGAS / "carga_1_inicial.csv").read_bytes()).json()
    assert r["filas_cargadas"] == 0
    assert r["filas_duplicadas"] == r["filas_enviadas"] - r["filas_invalidas"]


def test_07_primer_entrenamiento(client, admin):
    r = client.post("/api/modelo/reentrenar", headers=admin)
    assert r.status_code == 202
    e = client.get(f"/api/modelo/entrenamientos/{r.json()['id']}", headers=admin).json()
    assert e["estado"] == "completado", e
    assert e["modelo_version"] == "v1"
    m = client.get("/api/modelo/metricas", headers=admin).json()
    assert all(req["cumple"] for req in m["requisitos"]), m["requisitos"]


def test_08_prediccion_y_validacion(client, docente, estudiante):
    r = client.post("/api/predicciones", json=estudiante, headers=docente)
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["riesgo"] == (p["resultado_ia"] < 65)
    fila = client.get(f"/api/predicciones/{p['id']}", headers=docente).json()
    assert fila["origen"] == "prediccion" and fila["resultado_real"] is None

    pendientes = client.get("/api/predicciones", params={"validado": False}, headers=docente).json()
    assert pendientes["total"] >= 1
    r = client.put(f"/api/predicciones/{p['id']}/resultado-real", json={"resultado_real": 61}, headers=docente)
    assert r.json()["resultado_real"] == 61 and r.json()["validado_por"] == "docente"


def test_09_fila_cargada_no_se_valida(client, docente):
    carga = client.get("/api/predicciones", params={"origen": "carga", "tamano": 1}, headers=docente).json()
    fila = carga["items"][0]
    assert fila["resultado_ia"] is None and fila["resultado_real"] is not None
    r = client.put(f"/api/predicciones/{fila['id']}/resultado-real", json={"resultado_real": 50}, headers=docente)
    assert r.status_code == 409


def test_10_prediccion_invalida(client, docente, estudiante):
    estudiante["Motivation_Level"] = "Altísima"
    assert client.post("/api/predicciones", json=estudiante, headers=docente).status_code == 422


def test_11_segunda_carga_con_duplicados(client, admin):
    contenido = (CARGAS / "carga_2.csv").read_bytes()
    antes = client.get("/api/cargas/resumen", headers=admin).json()["filas_cargadas"]
    r = _subir(client, admin, "carga_2.csv", contenido).json()
    assert r["filas_duplicadas"] > 0 and r["filas_invalidas"] > 0
    assert r["filas_enviadas"] == r["filas_cargadas"] + r["filas_duplicadas"] + r["filas_invalidas"]
    despues = client.get("/api/cargas/resumen", headers=admin).json()["filas_cargadas"]
    assert despues == antes + r["filas_cargadas"]
    assert "se cargaron exitosamente" in r["mensaje"]


def test_12_reentrenamiento(client, admin):
    r = client.post("/api/modelo/reentrenar", headers=admin)
    e = client.get(f"/api/modelo/entrenamientos/{r.json()['id']}", headers=admin).json()
    assert e["estado"] == "completado", e
    assert e["filas_validadas"] == 1
    versiones = client.get("/api/modelo/versiones", headers=admin).json()
    assert len(versiones) == 2
    assert sum(v["estado"] == "activo" for v in versiones) == 1


def test_13_activar_version_y_monitoreo(client, admin, docente, estudiante):
    v1 = [v for v in client.get("/api/modelo/versiones", headers=admin).json() if v["version"] == "v1"][0]
    assert client.post(f"/api/modelo/versiones/{v1['id']}/activar", headers=admin).status_code == 200
    assert client.get("/api/salud").json()["modelo_activo"] == "v1"
    for i in range(30):
        estudiante["Hours_Studied"] = 10 + i
        client.post("/api/predicciones", json=estudiante, headers=docente)
    m = client.get("/api/modelo/monitoreo", headers=docente).json()
    assert m["suficientes_datos"] and m["variables"]


def test_14_plantilla_y_contrato(client, docente):
    r = client.get("/api/cargas/plantilla", headers=docente)
    assert r.status_code == 200 and "Exam_Score" in r.text
    assert len(client.get("/api/modelo/contrato", headers=docente).json()["campos"]) == 18
