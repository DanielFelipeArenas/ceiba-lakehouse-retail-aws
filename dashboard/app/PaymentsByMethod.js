import styles from "./page.module.css";
const currency = new Intl.NumberFormat("es-CO", {style:"currency",currency:"COP",maximumFractionDigits:0});
const percent = new Intl.NumberFormat("es-CO", {style:"percent",maximumFractionDigits:1});
export default function PaymentsByMethod({ rows }) {
  const total = rows.reduce((sum, row) => sum + row.paidAmount, 0);
  return <section className={styles.panel} aria-labelledby="payment-heading">
    <h2 id="payment-heading">Medios de pago</h2>
    {rows.length === 0 ? <p className={styles.panelNote}>No hay pagos registrados para esta selección.</p> : <div className={styles.tableScroll}>
      <table className={styles.paymentTable} aria-labelledby="payment-heading"><thead><tr><th>Medio</th><th>Monto</th><th>% del total</th></tr></thead><tbody>
        {rows.map(row => <tr key={row.paymentMethodId}><td>{row.paymentMethodName}</td><td>{currency.format(row.paidAmount)}</td><td>{total > 0 ? percent.format(row.paidAmount/total) : "—"}</td></tr>)}
      </tbody></table></div>}
  </section>;
}
