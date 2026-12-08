import styles from "./page.module.css";
const currency = new Intl.NumberFormat("es-CO", {style:"currency",currency:"COP",maximumFractionDigits:0});
const percent = new Intl.NumberFormat("es-CO", {style:"percent",maximumFractionDigits:1});
export default function PaymentsByMethod({ rows }) {
  const total = rows.reduce((sum, row) => sum + row.paidAmount, 0);
  const colors = ["#234e70", "#4586a5", "#568c76", "#947ba5", "#ba985b", "#b66c78", "#8697a7"];
  const showChart = total > 0 && rows.every(row => row.paidAmount >= 0);
  let offset = 0;
  const gradient = showChart ? rows.map((row,index) => {
    const start = offset;
    offset += row.paidAmount / total * 100;
    return `${colors[index % colors.length]} ${start}% ${offset}%`;
  }).join(", ") : "";
  return <section className={styles.panel} aria-labelledby="payment-heading">
    <h2 id="payment-heading">Medios de pago</h2>
    {rows.length === 0 ? <p className={styles.panelNote}>No hay pagos registrados para esta selección.</p> : <><div className={styles.paymentOverview}>{showChart && <div className={styles.paymentDonut} aria-hidden="true" style={{background:`conic-gradient(${gradient})`}}><div><span>Total pagos</span><strong>{currency.format(total)}</strong></div></div>}<div className={styles.tableScroll}>
      <table className={styles.paymentTable} aria-labelledby="payment-heading"><thead><tr><th>Medio</th><th>Monto</th><th>% del total</th></tr></thead><tbody>
        {rows.map(row => <tr key={row.paymentMethodId}><td>{showChart&&<span className={styles.paymentSwatch} aria-hidden="true" style={{backgroundColor:colors[rows.indexOf(row)%colors.length]}} />}{row.paymentMethodName}</td><td>{currency.format(row.paidAmount)}</td><td>{total > 0 ? percent.format(row.paidAmount/total) : "—"}</td></tr>)}
      </tbody></table></div></div></>}
  </section>;
}
