"use client";
import { locationQuery, useDashboardQuery } from "./dashboardApi";
import DashboardRequest from "./DashboardRequest";
import styles from "./page.module.css";
const pesos = new Intl.NumberFormat("es-CO",{style:"currency",currency:"COP",maximumFractionDigits:0});
const percent = new Intl.NumberFormat("es-CO",{style:"percent",maximumFractionDigits:1});
export default function SalesTargets({ filters }) {
  const request = useDashboardQuery("/v1/kpis/sales-targets",{month:filters.month,...locationQuery(filters)});
  const rows=request.data;
  return <DashboardRequest title="Cumplimiento de metas" request={request} valid={Array.isArray(rows)&&rows.every(row=>row&&typeof row.storeId==="string"&&typeof row.storeName==="string"&&Number.isFinite(row.netSales)&&(row.salesTarget===null||Number.isFinite(row.salesTarget))&&(row.achievementPercent===null||Number.isFinite(row.achievementPercent)))}>
    <section className={styles.panel}><h2>Cumplimiento de metas</h2><p className={styles.panelNote}>{filters.month} · Todos los canales</p>
      {rows?.length===0?<p className={styles.panelNote}>Sin metas para esta selección.</p>:<ul className={styles.targetList}>{rows?.map(row=><li key={row.storeId}>
        <div className={styles.targetHeading}><strong>{row.storeName}</strong><span>{row.achievementPercent==null?"Sin meta válida":percent.format(row.achievementPercent/100)}</span></div>
        <p className={styles.targetDetail}>Ventas {pesos.format(row.netSales)} · {row.salesTarget==null?"Sin meta":`Meta ${pesos.format(row.salesTarget)}`}</p>
        {row.achievementPercent!=null&&<div className={styles.targetTrack} aria-hidden="true"><div className={row.achievementPercent>=100?styles.targetReached:styles.targetFill} style={{width:`${Math.max(0,Math.min(100,row.achievementPercent))}%`}} /></div>}
      </li>)}</ul>}
    </section>
  </DashboardRequest>;
}
