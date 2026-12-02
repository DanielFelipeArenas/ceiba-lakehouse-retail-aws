import { getDashboardDemo } from "./dashboardDemo";
import styles from "./page.module.css";

const juneProductRows = getDashboardDemo().products;

const pesos = new Intl.NumberFormat("es-CO", {
  style: "currency",
  currency: "COP",
  maximumFractionDigits: 0,
});

const percent = new Intl.NumberFormat("es-CO", {
  style: "percent",
  maximumFractionDigits: 1,
});

function rankBySales(rows, field) {
  const totals = new Map();

  for (const row of rows) {
    const name = row[field];
    const previousSales = totals.get(name) ?? 0;
    totals.set(name, previousSales + row.netSales);
  }

  return Array.from(totals, ([name, netSales]) => ({
    name,
    netSales,
  })).sort(
    (first, second) =>
      second.netSales - first.netSales ||
      first.name.localeCompare(second.name, "es-CO")
  );
}

function ProductRanking({ title, columnLabel, rows }) {
  return (
    <div className={styles.tableScroll}>
      <h3>{title}</h3>

      <table className={styles.rankingTable} aria-label={title}>
        <thead>
          <tr>
            <th scope="col">{columnLabel}</th>
            <th scope="col">Ventas netas</th>
          </tr>
        </thead>

        <tbody>
          {rows.map(({ name, netSales }) => (
            <tr key={name}>
              <th scope="row">{name}</th>
              <td>{pesos.format(netSales)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function ProductSales({ stores = [], rows }) {
  const storeIds = new Set(stores.map((store) => store.id));
  const selectedRows =
    rows ?? juneProductRows.filter((row) => storeIds.has(row.storeId));

  const topCategories = rankBySales(selectedRows, "category");
  const topBrands = rankBySales(selectedRows, "brand");

  let totalSales = 0;
  let privateLabelSales = 0;

  for (const row of selectedRows) {
    totalSales += row.netSales;

    if (row.isPrivateLabel) {
      privateLabelSales += row.netSales;
    }
  }

  return (
    <section className={styles.panel} aria-labelledby="products-heading">
      <h2 id="products-heading">Productos</h2>

      {selectedRows.length === 0 ? (
        <p className={styles.panelNote}>
          Sin datos de productos para esta selección.
        </p>
      ) : (
        <>
          <p className={styles.panelNote}>
            Participación de marca propia:{" "}
            <strong>
              {totalSales === 0
                ? "Sin dato"
                : percent.format(privateLabelSales / totalSales)}
            </strong>
          </p>

          <div className={styles.salesMixGrid}>
            <ProductRanking
              title="Categorías por ventas"
              columnLabel="Categoría"
              rows={topCategories}
            />

            <ProductRanking
              title="Marcas por ventas"
              columnLabel="Marca"
              rows={topBrands}
            />
          </div>
        </>
      )}
    </section>
  );
}