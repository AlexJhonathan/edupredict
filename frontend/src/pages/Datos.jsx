import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { Aviso, Badge, Boton, Card, Cargando, Encabezado, Stat, Vacio } from "../components/ui";
import Icon from "../components/Icon";
import { fecha, n, n3 } from "../lib/format";

const TONO = { pendiente: "neutro", en_progreso: "alerta", completado: "ok", fallido: "riesgo" };
const TEXTO = { pendiente: "Pendiente", en_progreso: "En progreso", completado: "Completado", fallido: "Fallido" };
const ESTADO_MODELO = { activo: "ok", archivado: "neutro", rechazado: "riesgo" };

// Resultado de una carga: cuántas filas entraron, cuántas eran duplicadas y cuántas inválidas
function ResultadoCarga({ r }) {
  return (
    <div>
      <p className="mensaje-carga">{r.mensaje}</p>
      <div className="conteo-carga">
        <div><span className="muted">Enviadas</span><b>{n(r.filas_enviadas)}</b></div>
        <div className="ok"><span className="muted">Cargadas</span><b>{n(r.filas_cargadas)}</b></div>
        <div className="alerta"><span className="muted">Duplicadas</span><b>{n(r.filas_duplicadas)}</b></div>
        <div className="riesgo"><span className="muted">Inválidas</span><b>{n(r.filas_invalidas)}</b></div>
      </div>
      {r.detalle_invalidas.length > 0 && (
        <details>
          <summary>Ver motivo de las filas inválidas{r.filas_invalidas > r.detalle_invalidas.length
            ? ` (primeras ${r.detalle_invalidas.length})` : ""}</summary>
          <ul className="lista-invalidas">
            {r.detalle_invalidas.map((d) => <li key={d.fila}>Fila {d.fila}: {d.motivo}</li>)}
          </ul>
        </details>
      )}
    </div>
  );
}

function Subida({ primeraCarga, onSubido }) {
  const [archivo, setArchivo] = useState(null);
  const [arrastrando, setArrastrando] = useState(false);
  const [resultado, setResultado] = useState(null);
  const [error, setError] = useState(null);
  const [cargando, setCargando] = useState(false);
  const input = useRef(null);

  async function subir() {
    setCargando(true); setError(null); setResultado(null);
    try {
      setResultado(await api.cargarCsv(archivo));
      setArchivo(null);
      input.current.value = "";
      onSubido();
    } catch (e) {
      setError(e.message);
    } finally { setCargando(false); }
  }

  async function plantilla() {
    const blob = await api.plantilla();
    const url = URL.createObjectURL(blob);
    const a = Object.assign(document.createElement("a"), { href: url, download: "plantilla_carga.csv" });
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <Card titulo={primeraCarga ? "1. Cargar los datos iniciales" : "Cargar más datos"} accion={
      <button className="enlace" onClick={plantilla}><Icon nombre="bajar" size={14} /> Descargar plantilla</button>}>
      <p className="muted">
        Cada fila del CSV se valida y se guarda en la base de datos (el archivo no se guarda). Las filas
        incompletas o con valores fuera de rango se descartan, y las que ya existen en la base se cuentan como duplicadas.
      </p>
      <div className={`zona-subida ${arrastrando ? "arrastrando" : ""}`}
        onClick={() => input.current.click()}
        onDragOver={(e) => { e.preventDefault(); setArrastrando(true); }}
        onDragLeave={() => setArrastrando(false)}
        onDrop={(e) => { e.preventDefault(); setArrastrando(false); setArchivo(e.dataTransfer.files[0]); }}>
        <Icon nombre="subir" size={28} />
        <p>{archivo ? <strong>{archivo.name}</strong> : "Arrastra un CSV aquí o haz clic para elegirlo"}</p>
        <small className="muted">18 variables + Exam_Score · máximo 10 MB</small>
        <input ref={input} type="file" accept=".csv" hidden onChange={(e) => setArchivo(e.target.files[0])} />
      </div>
      <Boton icono="subir" disabled={!archivo} cargando={cargando} onClick={subir}>Validar y cargar</Boton>
      {error && <Aviso tono="error">{error}</Aviso>}
      {resultado && <ResultadoCarga r={resultado} />}
    </Card>
  );
}

function Entrenar({ resumen, hayModelo, onTerminado }) {
  const [trabajo, setTrabajo] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!trabajo || ["completado", "fallido"].includes(trabajo.estado)) return;
    const t = setTimeout(async () => {
      const actualizado = await api.entrenamiento(trabajo.id);
      setTrabajo(actualizado);
      if (["completado", "fallido"].includes(actualizado.estado)) onTerminado();
    }, 1200);
    return () => clearTimeout(t);
  }, [trabajo, onTerminado]);

  async function iniciar() {
    setError(null);
    try {
      setTrabajo(await api.entrenar());
      onTerminado();
    } catch (e) { setError(e.message); }
  }

  const enCurso = trabajo && !["completado", "fallido"].includes(trabajo.estado);
  const sinDatos = resumen.filas_para_entrenar < 200;
  return (
    <Card titulo={hayModelo ? "Reentrenar el modelo" : "2. Entrenar el primer modelo"}>
      <p className="muted">
        El entrenamiento usa solo filas con resultado real: las <b>{n(resumen.filas_cargadas)}</b> filas cargadas y
        las <b>{n(resumen.predicciones_validadas)}</b> predicciones que una persona validó
        (<Link to="/validacion">Validar resultados</Link>). Sin contar repetidas, son <b>{n(resumen.filas_para_entrenar)}</b> filas.
      </p>
      <p className="muted">
        {hayModelo
          ? "El modelo nuevo se compara con el activo en el mismo conjunto de test y solo lo reemplaza si cumple los requisitos y su error es igual o menor."
          : "El primer modelo se activa directamente para empezar a predecir."}
      </p>
      <Boton icono="refrescar" cargando={enCurso} disabled={sinDatos} onClick={iniciar}>
        {enCurso ? "Entrenando…" : hayModelo ? "Reentrenar" : "Entrenar modelo"}
      </Boton>
      {sinDatos && <Aviso tono="alerta">Se necesitan al menos 200 filas con resultado real. Primero carga los datos.</Aviso>}
      {error && <Aviso tono="error">{error}</Aviso>}
      {trabajo && (
        <Aviso tono={trabajo.estado === "fallido" ? "error" : trabajo.estado === "completado" ? "ok" : "info"}
          titulo={`Entrenamiento #${trabajo.id}: ${TEXTO[trabajo.estado]}`}>
          {trabajo.mensaje || "El modelo se está entrenando en segundo plano…"}
        </Aviso>
      )}
    </Card>
  );
}

export default function Datos() {
  const { esAdmin } = useAuth();
  const [resumen, setResumen] = useState(null);
  const [cargas, setCargas] = useState(null);
  const [entrenamientos, setEntrenamientos] = useState(null);
  const [versiones, setVersiones] = useState([]);
  const [error, setError] = useState(null);

  const cargar = useCallback(() => {
    Promise.all([api.resumenDatos(), api.cargas(), api.entrenamientos(), api.versiones()])
      .then(([r, c, e, v]) => { setResumen(r); setCargas(c); setEntrenamientos(e); setVersiones(v); })
      .catch((e) => setError(e.message));
  }, []);
  useEffect(() => { cargar(); }, [cargar]);

  if (!resumen) return error ? <Aviso tono="error">{error}</Aviso> : <Cargando />;
  const hayModelo = versiones.some((v) => v.estado === "activo");

  return (
    <>
      <Encabezado titulo="Datos y entrenamiento"
        subtitulo="Carga los datos en la base, entrena el modelo y reentrénalo cuando lleguen datos nuevos." />

      <div className="grid-stats">
        <Stat etiqueta="Filas en la base" valor={n(resumen.total_filas)} detalle={`${n(resumen.cargas)} cargas`} />
        <Stat etiqueta="Filas cargadas (CSV)" valor={n(resumen.filas_cargadas)} />
        <Stat etiqueta="Predicciones de la IA" valor={n(resumen.predicciones)}
          detalle={`${n(resumen.predicciones_validadas)} validadas · ${n(resumen.predicciones_pendientes)} pendientes`} />
        <Stat etiqueta="Filas para entrenar" valor={n(resumen.filas_para_entrenar)} detalle="cargadas + validadas" />
      </div>

      {!esAdmin && (
        <Aviso tono="info" titulo="Solo lectura">Cargar datos y entrenar requiere el rol de administrador.</Aviso>
      )}
      {esAdmin && (
        <div className="grid-2">
          <Subida primeraCarga={resumen.total_filas === 0} onSubido={cargar} />
          <Entrenar resumen={resumen} hayModelo={hayModelo} onTerminado={cargar} />
        </div>
      )}

      <Card titulo="Versiones del modelo" accion={<Link className="enlace" to="/modelo">Ver métricas completas</Link>}>
        {versiones.length === 0 ? <Vacio>Todavía no se entrenó ningún modelo.</Vacio> : (
          <div className="tabla-scroll">
            <table className="tabla">
              <thead><tr><th>Versión</th><th>Estado</th><th className="num">Filas train</th><th className="num">Filas test</th>
                <th className="num">MAE</th><th className="num">RMSE</th><th className="num">R²</th><th className="num">Recall riesgo</th><th>Fecha</th></tr></thead>
              <tbody>
                {versiones.map((v) => (
                  <tr key={v.id}>
                    <td className="fuerte">{v.version}</td>
                    <td><Badge tono={ESTADO_MODELO[v.estado]}>{v.estado}</Badge></td>
                    <td className="num">{n(v.filas_entrenamiento)}</td><td className="num">{n(v.filas_test)}</td>
                    <td className="num">{n3(v.mae)}</td><td className="num">{n3(v.rmse)}</td>
                    <td className="num">{n3(v.r2)}</td><td className="num">{n3(v.recall_riesgo)}</td>
                    <td>{fecha(v.creado_en)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card titulo="Historial de cargas">
        {cargas.length === 0 ? <Vacio>Todavía no se cargaron datos. La base está vacía.</Vacio> : (
          <div className="tabla-scroll">
            <table className="tabla">
              <thead><tr><th>#</th><th>Archivo</th><th className="num">Enviadas</th><th className="num">Cargadas</th>
                <th className="num">Duplicadas</th><th className="num">Inválidas</th><th>Cargado por</th><th>Fecha</th></tr></thead>
              <tbody>
                {cargas.map((c) => (
                  <tr key={c.id}>
                    <td className="muted">{c.id}</td><td className="fuerte">{c.nombre_archivo}</td>
                    <td className="num">{n(c.filas_enviadas)}</td><td className="num">{n(c.filas_cargadas)}</td>
                    <td className="num">{n(c.filas_duplicadas)}</td><td className="num">{n(c.filas_invalidas)}</td>
                    <td>{c.cargado_por}</td><td>{fecha(c.creado_en)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card titulo="Historial de entrenamientos">
        {entrenamientos.length === 0 ? <Vacio>Sin entrenamientos.</Vacio> : (
          <div className="tabla-scroll">
            <table className="tabla">
              <thead><tr><th>#</th><th>Estado</th><th className="num">Filas cargadas</th><th className="num">Validadas</th>
                <th>Resultado</th><th>Solicitado por</th><th>Inicio</th><th>Fin</th></tr></thead>
              <tbody>
                {entrenamientos.map((e) => (
                  <tr key={e.id}>
                    <td className="muted">{e.id}</td>
                    <td><Badge tono={TONO[e.estado]}>{TEXTO[e.estado]}</Badge></td>
                    <td className="num">{n(e.filas_cargadas)}</td>
                    <td className="num">{n(e.filas_validadas)}</td>
                    <td className="ancho">{e.mensaje || "—"}</td>
                    <td>{e.solicitado_por}</td>
                    <td>{fecha(e.iniciado_en)}</td>
                    <td>{fecha(e.finalizado_en)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}
