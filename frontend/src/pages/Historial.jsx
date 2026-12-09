import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { Aviso, Badge, BadgeRiesgo, Boton, Card, Cargando, Encabezado, Modal, Segmentado, Vacio } from "../components/ui";
import Icon from "../components/Icon";
import { fecha, n } from "../lib/format";
import { GRUPOS, etiqueta, valorLegible } from "../lib/variables";

const TAMANO = 15;

export function Origen({ origen }) {
  return origen === "carga" ? <Badge tono="neutro">Carga CSV</Badge> : <Badge tono="info">Predicción</Badge>;
}

export function Detalle({ id, onCerrar }) {
  const [p, setP] = useState(null);
  useEffect(() => { api.detalle(id).then(setP); }, [id]);
  return (
    <Modal titulo={`Registro #${id}`} onCerrar={onCerrar}>
      {!p ? <Cargando /> : (
        <>
          <div className="detalle-resumen">
            <div><span className="muted">Resultado IA</span><strong>{p.resultado_ia === null ? "—" : n(p.resultado_ia)}</strong></div>
            <div><span className="muted">Resultado real</span><strong>{p.resultado_real === null ? "—" : n(p.resultado_real)}</strong></div>
            <div><span className="muted">Origen</span><Origen origen={p.origen} /></div>
            <div><span className="muted">Modelo</span><strong>{p.modelo_version || "—"}</strong></div>
          </div>
          <p className="muted">
            {fecha(p.creado_en)} · {p.origen === "carga" ? `carga #${p.carga_id} subida` : "registrado"} por {p.usuario}
            {p.codigo_estudiante ? ` · ${p.codigo_estudiante}` : ""}
            {p.validado_por ? ` · validado por ${p.validado_por} el ${fecha(p.validado_en)}` : ""}
          </p>
          <div className="detalle-grupos">
            {GRUPOS.map((g) => (
              <div key={g.titulo}>
                <h4>{g.titulo}</h4>
                <dl>{g.campos.map((c) => (
                  <div key={c}><dt>{etiqueta(c)}</dt><dd>{valorLegible(c, p.entrada[c])}</dd></div>
                ))}</dl>
              </div>
            ))}
          </div>
        </>
      )}
    </Modal>
  );
}

export default function Historial() {
  const [filtros, setFiltros] = useState({ origen: null, riesgo: null, codigo: "", desde: "", hasta: "" });
  const [pagina, setPagina] = useState(1);
  const [datos, setDatos] = useState(null);
  const [error, setError] = useState(null);
  const [detalle, setDetalle] = useState(null);

  const cargar = useCallback(() => {
    api.historial({ ...filtros, pagina, tamano: TAMANO }).then(setDatos).catch((e) => setError(e.message));
  }, [filtros, pagina]);

  useEffect(() => { cargar(); }, [cargar]);

  const cambiarFiltro = (campo, valor) => { setPagina(1); setFiltros((f) => ({ ...f, [campo]: valor })); };
  const paginas = datos ? Math.max(1, Math.ceil(datos.total / TAMANO)) : 1;

  return (
    <>
      <Encabezado titulo="Historial"
        subtitulo="Todas las filas de la tabla de predicciones: las que llegaron en una carga CSV (solo resultado real) y las que generó la IA (resultado IA y, si alguien la validó, resultado real)." />

      <Card>
        <div className="filtros">
          <Segmentado nombre="Origen" valor={filtros.origen} onChange={(v) => cambiarFiltro("origen", v)}
            opciones={[[null, "Todas"], ["carga", "Cargadas"], ["prediccion", "Predicciones IA"]]} />
          <Segmentado nombre="Estado" valor={filtros.riesgo} onChange={(v) => cambiarFiltro("riesgo", v)}
            opciones={[[null, "Todos"], [true, "En riesgo"], [false, "Sin riesgo"]]} />
          <input placeholder="Buscar código" value={filtros.codigo} onChange={(e) => cambiarFiltro("codigo", e.target.value)} />
          <label>Desde <input type="date" value={filtros.desde} onChange={(e) => cambiarFiltro("desde", e.target.value)} /></label>
          <label>Hasta <input type="date" value={filtros.hasta} onChange={(e) => cambiarFiltro("hasta", e.target.value)} /></label>
        </div>

        {error && <Aviso tono="error">{error}</Aviso>}
        {!datos ? <Cargando /> : datos.total === 0 ? <Vacio>No hay filas con esos filtros.</Vacio> : (
          <>
            <div className="tabla-scroll">
              <table className="tabla">
                <thead>
                  <tr>
                    <th>#</th><th>Fecha</th><th>Origen</th><th>Código</th><th className="num">Resultado IA</th>
                    <th className="num">Resultado real</th><th>Estado</th><th>Asistencia</th><th>Estudio</th>
                    <th>Modelo</th><th>Usuario</th><th />
                  </tr>
                </thead>
                <tbody>
                  {datos.items.map((i) => (
                    <tr key={i.id}>
                      <td className="muted">{i.id}</td>
                      <td>{fecha(i.creado_en)}</td>
                      <td><Origen origen={i.origen} /></td>
                      <td>{i.codigo_estudiante || "—"}</td>
                      <td className="num fuerte">{i.resultado_ia === null ? "—" : n(i.resultado_ia)}</td>
                      <td className="num">{i.resultado_real === null ? <span className="muted">pendiente</span> : n(i.resultado_real)}</td>
                      <td>{i.riesgo === null ? "—" : <BadgeRiesgo riesgo={i.riesgo} />}</td>
                      <td>{i.entrada.Attendance}%</td>
                      <td>{i.entrada.Hours_Studied} h</td>
                      <td>{i.modelo_version || "—"}</td>
                      <td>{i.usuario}</td>
                      <td><button className="btn-icono" title="Ver detalle" onClick={() => setDetalle(i.id)}><Icon nombre="ojo" size={16} /></button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="paginacion">
              <span className="muted">{n(datos.total)} filas</span>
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
