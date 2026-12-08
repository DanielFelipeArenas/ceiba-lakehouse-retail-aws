"use client";
import Pagination from "./Pagination";
import { useState } from "react";
import { locationQuery, useDashboardQuery } from "./dashboardApi";
import styles from "./page.module.css";
import openingStyles from "./OpenStores.module.css";
const labels = {open:"Abierta",closed:"Cerrada",unknown:"Sin información"};
function StoreRows({ params }) {
  const request = useDashboardQuery("/v1/stores/open-status", params);
  const rows = request.data?.stores;
  const [page,setPage] = useState(0);
  const size=10;
  const current=Math.min(page,Math.max(0,Math.ceil((Array.isArray(rows)?rows.length:0)/size)-1));
  const valid = typeof request.data?.asOf === "string" && !Number.isNaN(Date.parse(request.data.asOf)) && typeof request.data.scheduleSnapshotDate === "string" && /^\d{4}-\d{2}-\d{2}$/.test(request.data.scheduleSnapshotDate) && request.data.isEstimated === true && Array.isArray(rows) && rows.every(row=>row && typeof row.storeId==="string" && typeof row.storeName==="string" && Object.hasOwn(labels,row.status));
  if (request.loading || request.error || !valid) return <div role="status" className={styles.panelNote}>{request.loading?"Consultando horarios…":request.error||"Respuesta de horarios no reconocida."}{!request.loading&&<p><button type="button" className={styles.departmentLink} onClick={request.retry}>Reintentar</button></p>}</div>;
  return <>
    <p className={openingStyles.summary}><strong>Tiendas estimadas abiertas: {rows.filter(row=>row.status==="open").length} de {rows.length}</strong><span>Consulta: {new Date(request.data.asOf).toLocaleString("es-CO",{timeZone:"America/Bogota"})} · {rows.filter(row=>row.status==="closed").length} cerradas · {rows.filter(row=>row.status==="unknown").length} sin información</span></p>
    <p className={styles.panelNote}>Estado estimado según horarios publicados al {request.data.scheduleSnapshotDate}; no representa monitoreo en tiempo real ni horarios especiales de festivos.</p>
    {rows.length===0?<p role="status">Sin tiendas para esta selección.</p>:<div className={styles.tableScroll}><table className={openingStyles.table} aria-labelledby="open-stores-heading"><thead><tr><th>Tienda</th><th>Horario del día</th><th>Estado</th></tr></thead><tbody>
      {rows.slice(current*size,(current+1)*size).map(row=><tr key={row.storeId}><th scope="row">{row.storeName}</th><td>{row.isOpen24Hours?"24 horas":row.opensAt&&row.closesAt?`${row.opensAt}–${row.closesAt}`:row.scheduleSource==="weekly" && row.isOpen24Hours===false && row.status==="closed" && row.opensAt===null && row.closesAt===null ? "Sin servicio" : "Sin horario registrado"}</td><td><span className={`${openingStyles.status} ${openingStyles[row.status]}`}>{labels[row.status]}</span></td></tr>)}
    </tbody></table></div>}
    <Pagination page={current} count={rows.length} size={size} onChange={setPage} />
  </>;
}
function todayColombia() {
  const parts = new Intl.DateTimeFormat("en-CA",{timeZone:"America/Bogota",year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(new Date());
  const get = type=>parts.find(part=>part.type===type).value;
  return `${get("year")}-${get("month")}-${get("day")}`;
}
export default function OpenStores({ filters }) {
  const [clock,setClock] = useState("");
  const [time,setTime] = useState("");
  const [refresh,setRefresh] = useState(0);
  const today = todayColombia();
  const params = locationQuery(filters);
  if (time) params.asOf = `${today}T${time}:00-05:00`;
  return <section className={styles.panel} aria-labelledby="open-stores-heading"><h2 id="open-stores-heading">Tiendas abiertas</h2>
    <p className={styles.panelNote}>Consulta del día actual en Colombia según el último horario publicado. No aplica el filtro de canal ni el periodo de ventas.</p>
    <div className={openingStyles.controls}><label>Fecha<input type="date" value={today} readOnly /></label><label>Hora (opcional)<input type="time" value={clock} onChange={e=>setClock(e.target.value)} /></label></div>
    <p className={styles.panelNote}><button type="button" className={styles.inlineLink} onClick={()=>{setTime(clock);setRefresh(n=>n+1);}}>Consultar hora</button>{" · "}<button type="button" className={styles.inlineLink} onClick={()=>{setClock("");setTime("");setRefresh(n=>n+1);}}>Hora actual</button></p>
    <StoreRows key={`${refresh}-${JSON.stringify(params)}`} params={params} />
  </section>;
}
