import styles from "./page.module.css";
const pesos = new Intl.NumberFormat("es-CO", {style:"currency",currency:"COP",maximumFractionDigits:0});
const percent = new Intl.NumberFormat("es-CO", {style:"percent",minimumFractionDigits:2,maximumFractionDigits:2});
function ProductRanking({ title, columnLabel, rows }) {
  return <div className={styles.tableScroll}><h3>{title}</h3>
    {rows.length === 0 ? <p className={styles.panelNote}>Sin datos.</p> : <table className={styles.rankingTable} aria-label={title}><thead><tr><th>{columnLabel}</th><th>Ventas netas</th></tr></thead><tbody>
      {rows.map(row => <tr key={row.name ?? "unknown"}><th scope="row">{row.name ?? "Sin identificar"}</th><td>{pesos.format(row.netSales)}</td></tr>)}
    </tbody></table>}
  </div>;
}
export default function ProductSales({ data }) {
  return <section className={styles.panel} aria-labelledby="products-heading"><h2 id="products-heading">Productos</h2>
    <p className={styles.panelNote}>Participación de marca propia: <strong>{data.privateLabelSharePercent == null ? "Sin dato" : percent.format(data.privateLabelSharePercent/100)}</strong></p>
    <div className={styles.salesMixGrid}><ProductRanking title="Categorías por ventas" columnLabel="Categoría" rows={data.topCategories} /><ProductRanking title="Marcas por ventas" columnLabel="Marca" rows={data.topBrands} /></div>
  </section>;
}
