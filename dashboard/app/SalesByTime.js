"use client";
import { useState } from "react";
import styles from "./page.module.css";
import timeStyles from "./SalesByTime.module.css";
const weekDays = ["Lunes","Martes","Miércoles","Jueves","Viernes","Sábado","Domingo"];
const compactPesos = new Intl.NumberFormat("es-CO", {style:"currency",currency:"COP",notation:"compact",maximumFractionDigits:1});
const pesos = new Intl.NumberFormat("es-CO", {style:"currency",currency:"COP",maximumFractionDigits:0});
function getCellClass(amount, peak) {
  if (amount === undefined) return timeStyles.emptyCell;
  if (amount === peak) return timeStyles.peakCell;
  return amount >= peak/2 ? timeStyles.mediumCell : timeStyles.lowCell;
}
export default function SalesByTime({ rows, month }) {
  const [store, setStore] = useState("all");
  const [dayType, setDayType] = useState("all");
  const stores = [...new Map(rows.map(row => [String(row.storeId), row.storeName])).entries()];
  const selected = stores.some(([id]) => id === store) ? store : "all";
  const filtered = rows.filter(row => (selected === "all" || String(row.storeId) === selected) && (dayType === "all" || row.dayType === dayType));
  const hours = [...new Set(filtered.map(row => row.hour))].sort((a,b)=>a-b);
  const cells = new Map();
  for (const row of filtered) {
    const key = `${row.dayOfWeek}-${row.hour}`;
    cells.set(key, (cells.get(key) ?? 0) + row.netSales);
  }
  const peak = cells.size ? [...cells.values()].reduce((a,b)=>Math.max(a,b),-Infinity) : null;
  const periods = [...cells].filter(([,value])=>value===peak).map(([key])=>{const [day,hour]=key.split("-").map(Number);return `${weekDays[day-1]} a las ${hour}:00`;});
  return <section className={styles.panel} aria-labelledby="sales-time-heading"><h2 id="sales-time-heading">Ventas por día y hora</h2><p className={styles.panelNote}>{month} · Hora de Colombia</p>
    <div className={timeStyles.controls}>
      <label>Tienda<select value={selected} onChange={e=>setStore(e.target.value)}><option value="all">Todas</option>{stores.map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label>
      <label>Tipo de día<select value={dayType} onChange={e=>setDayType(e.target.value)}><option value="all">Todos</option><option value="regular">No festivo</option><option value="holiday">Festivo</option></select></label>
    </div>
    {peak === null ? <p role="status">Sin datos para esta selección.</p> : <>
      <p className={timeStyles.peakSummary} aria-live="polite"><strong>Mayor venta acumulada</strong><span>{periods.join(" y ")} · {pesos.format(peak)}{periods.length>1?" por franja":""}</span></p>
      <div className={styles.tableScroll}><table className={timeStyles.matrix}><caption>Ventas acumuladas por días del mes. El azul más oscuro indica el valor máximo y el guion una franja sin datos. Valores abreviados; sitúa el cursor sobre una celda para ver el importe exacto.</caption>
      <thead><tr><th>Día</th>{hours.map(hour=><th key={hour}>{hour}:00</th>)}</tr></thead><tbody>
      {weekDays.map((day,index)=><tr key={day}><th scope="row">{day}</th>{hours.map(hour=>{const amount=cells.get(`${index+1}-${hour}`);return <td key={hour} className={getCellClass(amount,peak)} title={amount===undefined?"Sin datos":pesos.format(amount)} aria-label={amount===undefined?"Sin datos":pesos.format(amount)}>{amount===undefined?"—":compactPesos.format(amount)}</td>;})}</tr>)}
      </tbody></table></div>
    </>}
  </section>;
}
