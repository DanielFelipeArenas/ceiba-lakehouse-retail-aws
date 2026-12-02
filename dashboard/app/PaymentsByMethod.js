import { getDashboardDemo } from "./dashboardDemo";
import styles from "./page.module.css";

const paymentMethodNames = {
  BDI: "Billetera digital",
  BON: "Bono de regalo",
  EFE: "Efectivo",
  PTS: "Puntos de fidelización",
  TCR: "Tarjeta crédito",
  TDB: "Tarjeta débito",
  TRF: "Transferencia bancaria",
};

const currencyFormatter = new Intl.NumberFormat("es-CO", {
  style: "currency",
  currency: "COP",
  maximumFractionDigits: 0,
});

const percentFormatter = new Intl.NumberFormat("es-CO", {
  style: "percent",
  maximumFractionDigits: 1,
});

const junePayments = getDashboardDemo().payments;

export default function PaymentsByMethod({ stores = [], rows }) {
  // The current page supplies stores. Filtered rows take priority when provided.
  const storeIds = new Set(stores.map((store) => store.id));
  const selectedRows =
    rows ?? junePayments.filter((row) => storeIds.has(row.storeId));

  const totalsByMethod = new Map();
  let totalPaid = 0;

  for (const { methodId, netSales } of selectedRows) {
    const previousAmount = totalsByMethod.get(methodId) ?? 0;
    totalsByMethod.set(methodId, previousAmount + netSales);
    totalPaid += netSales;
  }

  const rankedPayments = Array.from(
    totalsByMethod,
    ([methodId, amount]) => ({
      id: methodId,
      name: paymentMethodNames[methodId] ?? methodId,
      amount,
    })
  ).sort(
    (first, second) =>
      second.amount - first.amount ||
      first.name.localeCompare(second.name, "es-CO")
  );

  return (
    <section className={styles.panel} aria-labelledby="payment-heading">
      <h2 id="payment-heading">Medios de pago</h2>

      {rankedPayments.length === 0 ? (
        <p className={styles.panelNote}>
          No hay pagos registrados para esta selección.
        </p>
      ) : (
        <div className={styles.tableScroll}>
          <table
            className={styles.paymentTable}
            aria-labelledby="payment-heading"
          >
            <thead>
              <tr>
                <th scope="col">Medio</th>
                <th scope="col">Monto</th>
                <th scope="col">% del total</th>
              </tr>
            </thead>

            <tbody>
              {rankedPayments.map(({ id, name, amount }) => (
                <tr key={id}>
                  <td>{name}</td>
                  <td>{currencyFormatter.format(amount)}</td>
                  <td>
                    {totalPaid > 0
                      ? percentFormatter.format(amount / totalPaid)
                      : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}