import { getDashboardDemo } from "./dashboardDemo";
import { getDepartmentColor } from "./departmentColors";
import styles from "./page.module.css";

const channelNames = {
  TIE: "Tienda física",
  ECO: "Comercio electrónico (web)",
  APP: "Aplicación móvil",
  DOM: "Domicilios por teléfono",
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

const juneDemo = getDashboardDemo();

const demoStoresById = new Map(
  juneDemo.eligibleStores.map((store) => [store.id, store])
);

function getChannelTotals(rows, storesById) {
  const channels = new Map();
  let totalSales = 0;

  for (const row of rows) {
    const { channelId, storeId, netSales } = row;
    const store = storesById.get(storeId);

    const departmentId = row.departmentId ?? store?.departmentId;
    const color = getDepartmentColor(departmentId);
    const departmentName = row.department ?? store?.department ?? color.name;

    let channel = channels.get(channelId);
    if (!channel) {
      channel = {
        id: channelId,
        name: channelNames[channelId] ?? channelId,
        netSales: 0,
        departments: new Map(),
      };
      channels.set(channelId, channel);
    }

    let department = channel.departments.get(departmentName);
    if (!department) {
      department = { name: departmentName, fill: color.fill, netSales: 0 };
      channel.departments.set(departmentName, department);
    }

    department.netSales += netSales;
    channel.netSales += netSales;
    totalSales += netSales;
  }

  const channelTotals = Array.from(channels.values(), (channel) => ({
    ...channel,
    departments: Array.from(channel.departments.values()).sort(
      (first, second) => first.name.localeCompare(second.name, "es-CO")
    ),
  }));

  return { channelTotals, totalSales };
}

function getBarBackground(channel) {
  if (channel.departments.length === 1 || channel.netSales <= 0) {
    return channel.departments[0]?.fill;
  }

  let accumulatedSales = 0;
  const stops = channel.departments.map((department) => {
    const start = (accumulatedSales / channel.netSales) * 100;
    accumulatedSales += department.netSales;
    const end = (accumulatedSales / channel.netSales) * 100;

    return `${department.fill} ${start}% ${end}%`;
  });

  return `linear-gradient(to right, ${stops.join(", ")})`;
}

export default function SalesByChannel({ stores, rows }) {
  const storesById = stores
    ? new Map(stores.map((store) => [store.id, store]))
    : demoStoresById;

  const selectedRows =
    rows ?? juneDemo.channels.filter((row) => storesById.has(row.storeId));

  const { channelTotals, totalSales } = getChannelTotals(
    selectedRows,
    storesById
  );

  return (
    <section className={styles.panel} aria-labelledby="channel-heading">
      <h2 id="channel-heading">Ventas por canal</h2>

      {channelTotals.length === 0 ? (
        <p className={styles.panelNote}>
          No hay ventas por canal para esta selección.
        </p>
      ) : (
        <>
          <ul className={styles.channelList}>
            {channelTotals.map((channel) => {
              const share = totalSales > 0 ? channel.netSales / totalSales : 0;

              return (
                <li key={channel.id}>
                  <div className={styles.channelLabel}>
                    <span>{channel.name}</span>
                    <span>
                      {currencyFormatter.format(channel.netSales)}
                      {" · "}
                      {percentFormatter.format(share)}
                    </span>
                  </div>

                  <div className={styles.channelTrack} aria-hidden="true">
                    <div
                      className={styles.channelBar}
                      style={{
                        width: `${share * 100}%`,
                        background: getBarBackground(channel),
                      }}
                    />
                  </div>
                </li>
              );
            })}
          </ul>

          <details>
            <summary>Ver desglose por departamento</summary>

            <div className={styles.tableScroll}>
              <table
                className={styles.paymentTable}
                aria-label="Ventas por canal y departamento"
              >
                <thead>
                  <tr>
                    <th scope="col">Canal</th>
                    <th scope="col">Departamento</th>
                    <th scope="col">Ventas</th>
                  </tr>
                </thead>
                <tbody>
                  {channelTotals.map((channel) =>
                    channel.departments.map((department) => (
                      <tr key={`${channel.id}-${department.name}`}>
                        <td>{channel.name}</td>
                        <td>{department.name}</td>
                        <td>{currencyFormatter.format(department.netSales)}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </details>
        </>
      )}
    </section>
  );
}