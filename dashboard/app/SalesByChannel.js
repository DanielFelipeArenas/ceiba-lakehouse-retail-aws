import { getDepartmentColor } from "./departmentColors";
import styles from "./page.module.css";
const currency = new Intl.NumberFormat("es-CO", {style:"currency",currency:"COP",maximumFractionDigits:0});
const percent = new Intl.NumberFormat("es-CO", {style:"percent",maximumFractionDigits:1});
function barBackground(channel) {
  const parts = channel.byDepartment;
  if (!parts.length) return undefined;
  if (parts.length === 1 || parts.some(p => p.netSales < 0) || channel.netSales <= 0) return getDepartmentColor(parts[0].departmentId).fill;
  let running = 0;
  const stops = parts.map(part => {
    const start = running / channel.netSales * 100;
    running += part.netSales;
    return `${getDepartmentColor(part.departmentId).fill} ${start}% ${running / channel.netSales * 100}%`;
  });
  return `linear-gradient(to right, ${stops.join(", ")})`;
}
export default function SalesByChannel({ rows }) {
  const total = rows.reduce((sum, row) => sum + row.netSales, 0);
  return <section className={styles.panel} aria-labelledby="channel-heading">
    <h2 id="channel-heading">Ventas por canal</h2>
    {rows.length === 0 ? <p className={styles.panelNote}>No hay ventas por canal para esta selección.</p> : <>
      <ul className={styles.channelList}>{rows.map(channel => {
        const share = total > 0 ? channel.netSales / total : null;
        return <li key={channel.channelId}>
          <div className={styles.channelLabel}><span>{channel.channelName}</span><span>{currency.format(channel.netSales)} · {share == null ? "—" : percent.format(share)}</span></div>
          <div className={styles.channelTrack} aria-hidden="true"><div className={styles.channelBar} style={{width:`${Math.max(0, Math.min(100, (share ?? 0)*100))}%`,background:barBackground(channel)}} /></div>
        </li>;
      })}</ul>
      <details><summary>Ver desglose por departamento</summary><div className={styles.tableScroll}>
        <table className={styles.paymentTable} aria-label="Ventas por canal y departamento"><thead><tr><th>Canal</th><th>Departamento</th><th>Ventas</th></tr></thead><tbody>
        {rows.flatMap(channel => channel.byDepartment.map(part => <tr key={`${channel.channelId}-${part.departmentId ?? "unknown"}`}><td>{channel.channelName}</td><td>{part.departmentName ?? "Sin identificar"}</td><td>{currency.format(part.netSales)}</td></tr>))}
        </tbody></table></div></details>
    </>}
  </section>;
}
