import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { Aviso, BadgeRiesgo, Boton, Card, Cargando, Encabezado, Segmentado, Vacio } from "../components/ui";
import Icon from "../components/Icon";
import { fecha, n } from "../lib/format";
import { Detalle } from "./Historial";

const TAMANO = 15;

// Fila de la tabla: si aún no tiene resultado real, muestra un campo para registrarlo
function FilaValidacion({ item, onGuardado, onVer }) {
  const [valor, setValor] = useState(item.resultado_real ?? "");
  const [editando, setEditando] = useState(item.resultado_real === null);
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState(null);

  async function guardar(e) {
    e.preventDefault();
    setGuardando(true);
    setError(null);
    try {
      const nuevo = await api.validarResultado(item.id, Number(valor));
      setEditando(false);
      onGuardado(nuevo);
    } catch (err) {
      setError(err.message);
    } finally {
      setGuardando(false);
    }
  }

  const dif = item.resultado_real !== null ? item.resultado_ia - item.resultado_real : null;
  return (
    <tr>
      <td className="muted">{item.id}</td>
      <td>{fecha(item.creado_en)}</td>
      <td>{item.codigo_estudiante || "—"}</td>
      <td className="num fuerte">{n(item.resultado_ia)}</td>
      <td><BadgeRiesgo riesgo={item.riesgo} /></td>
      <td>
        {editando ? (
          <form className="nota-real" onSubmit={guardar}>
            <input type="number" min="0" max="100" step="0.5" placeholder="0-100" value={valor}
              onChange={(e) => setValor(e.target.value)} required aria-label="Resultado real" />
            <button className="btn-icono" disabled={guardando} title="Guardar resultado real"><Icon nombre="check" size={16} /></button>
            {error && <small className="texto-alerta">{error}</small>}
          </form>
        ) : (
          <span>
            {n(item.resultado_real)}{" "}
            <small className="muted">(IA {dif >= 0 ? "+" : ""}{n(dif)})</small>{" "}
            <button className="btn-enlace" onClick={() => setEditando(true)}>corregir</button>
          </span>
        )}
      </td>
      <td>{item.validado_por || "—"}</td>
      <td>{item.modelo_version}</td>
      <td><button className="btn-icono" title="Ver detalle" onClick={() => onVer(item.id)}><Icon nombre="ojo" size={16} /></button></td>
    </tr>
  );
}

export default function Validacion() {
  const [validado, setValidado] = useState(false);
  const [pagina, setPagina] = useState(1);
  const [datos, setDatos] = useState(null);
  const [resumen, setResumen] = useState(null);
  const [error, setError] = useState(null);
  const [detalle, setDetalle] = useState(null);

  const cargar = useCallback(() => {
    api.historial({ origen: "prediccion", validado, pagina, tamano: TAMANO }).then(setDatos).catch((e) => setError(e.message));
    api.resumenDatos().then(setResumen).catch(() => {});
  }, [validado, pagina]);

  useEffect(() => { cargar(); }, [cargar]);

  const actualizar = (nuevo) => {
    setDatos((d) => ({ ...d, items: d.items.map((i) => (i.id === nuevo.id ? nuevo : i)) }));
    api.resumenDatos().then(setResumen).catch(() => {});
  };
  const paginas = datos ? Math.max(1, Math.ceil(datos.total / TAMANO)) : 1;

  return (
    <>
      <Encabezado titulo="Validar resultados"
        subtitulo="Cada predicción guarda el resultado de la IA. Cuando se conozca la nota real del estudiante, regístrala aquí: es opcional, pero solo las predicciones validadas por una persona entran al reentrenamiento." />

      {resumen && (
        <Aviso tono="info">
          {n(resumen.predicciones_validadas)} predicciones validadas y {n(resumen.predicciones_pendientes)} pendientes.
          El próximo entrenamiento usará {n(resumen.filas_para_entrenar)} filas
          ({n(resumen.filas_cargadas)} cargadas + las validadas).
        </Aviso>
      )}

      <Card>
        <div className="filtros">
          <Segmentado nombre="Estado de validación" valor={validado} onChange={(v) => { setPagina(1); setValidado(v); }}
            opciones={[[false, "Pendientes"], [true, "Validadas"], [null, "Todas"]]} />
        </div>
        {error && <Aviso tono="error">{error}</Aviso>}
        {!datos ? <Cargando /> : datos.total === 0 ? (
          <Vacio>{validado === false ? "No hay predicciones pendientes de validar." : "No hay predicciones."}</Vacio>
        ) : (
          <>
            <div className="tabla-scroll">
              <table className="tabla">
                <thead>
                  <tr>
                    <th>#</th><th>Fecha</th><th>Código</th><th className="num">Resultado IA</th><th>Estado</th>
                    <th>Resultado real</th><th>Validado por</th><th>Modelo</th><th />
                  </tr>
                </thead>
                <tbody>
                  {datos.items.map((i) => (
                    <FilaValidacion key={i.id} item={i} onGuardado={actualizar} onVer={setDetalle} />
                  ))}
                </tbody>
              </table>
            </div>
            <div className="paginacion">
              <span className="muted">{n(datos.total)} predicciones</span>
              <div>
                <Boton variante="fantasma" disabled={pagina <= 1} onClick={() => setPagina(pagina - 1)}>Anterior</Boton>
                <span>Página {pagina} de {paginas}</span>
                <Boton variante="fantasma" disabled={pagina >= paginas} onClick={() => setPagina(pagina + 1)}>Siguiente</Boton>
              </div>
            </div>
          </>
        )}
      </Card>
      {detalle && <Detalle id={detalle} onCerrar={() => setDetalle(null)} />}
    </>
  );
}
