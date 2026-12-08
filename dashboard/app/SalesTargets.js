"use client";
import { useState } from "react";
import Pagination from "./Pagination";
import { locationQuery, useDashboardQuery } from "./dashboardApi";
import DashboardRequest from "./DashboardRequest";
import styles from "./page.module.css";
const pesos = new Intl.NumberFormat("es-CO",{style:"currency",currency:"COP",maximumFractionDigits:0});
const percent = new Intl.NumberFormat("es-CO",{style:"percent",maximumFractionDigits:1});
export default function SalesTargets({ filters }) {
  const request = useDashboardQuery("/v1/kpis/sales-targets",{month:filters.month,...locationQuery(filters)});
  const rows=request.data;
  const [page,setPage]=useState(0);
  const size=10;
  const current=Math.min(page,Math.max(0,Math.ceil((Array.isArray(rows)?rows.length:0)/size)-1));
  const eligible=Array.isArray(rows)?rows.filter(row=>row && Number.isFinite(row.salesTarget)&&row.salesTarget>0&&Number.isFinite(row.netSales)):[];
  const sales=eligible.reduce((sum,row)=>sum+row.netSales,0);
  const target=eligible.reduce((sum,row)=>sum+row.salesTarget,0);
  const achieved=target>0?sales/target:null;
  return <DashboardRequest title="Cumplimiento de metas" request={request} valid={Array.isArray(rows)&&rows.every(row=>row&&typeof row.storeId==="string"&&typeof row.storeName==="string"&&Number.isFinite(row.netSales)&&(row.salesTarget===null||Number.isFinite(row.salesTarget))&&(row.achievementPercent===null||Number.isFinite(row.achievementPercent)))}>
    <section className={styles.panel}><h2>Cumplimiento de metas</h2><p className={styles.panelNote}>{filters.month} · Todos los canales</p>
      {target>0&&<><div className={styles.targetSummary}>
        <div><span>Ventas con meta válida</span><strong>{pesos.format(sales)}</strong></div>
        <div><span>Meta mensual</span><strong>{pesos.format(target)}</strong></div>
        <div><span>Cumplimiento global</span><strong>{percent.format(achieved)}</strong></div>
        <div><span>Tiendas con meta válida</span><strong>{eligible.length} de {rows?.length}</strong></div>
      </div><p className={styles.panelNote}>El cumplimiento global compara las ventas y metas de las mismas tiendas con meta positiva.</p></>}
      {rows?.length===0?<p className={styles.panelNote}>Sin metas para esta selección.</p>:<ul className={styles.targetList}>{rows?.slice(current*size,(current+1)*size).map(row=><li key={row.storeId}>
        <div className={styles.targetHeading}><strong>{row.storeName}</strong><span>{row.achievementPercent==null?"Sin meta válida":percent.format(row.achievementPercent/100)}</span></div>
        <p className={styles.targetDetail}>Ventas {pesos.format(row.netSales)} · {row.salesTarget==null?"Sin meta":`Meta ${pesos.format(row.salesTarget)}`}</p>
        {row.achievementPercent!=null&&<div className={styles.targetTrack} aria-hidden="true"><div className={row.achievementPercent>=100?styles.targetReached:styles.targetFill} style={{width:`${Math.max(0,Math.min(100,row.achievementPercent))}%`}} /></div>}
      </li>)}</ul>}
      <Pagination page={current} count={rows?.length??0} size={size} onChange={setPage} />
    </section>
  </DashboardRequest>;
}
