"use client";

import { useState } from "react";
import Pagination from "./Pagination";
import { getDepartmentColor } from "./departmentColors";
import styles from "./StorePerformance.module.css";

const integerFormat = new Intl.NumberFormat("es-CO");
const decimalFormat = new Intl.NumberFormat("es-CO", {
  maximumFractionDigits: 1,
});

function pesos(value) {
  return `$${integerFormat.format(Math.round(value))}`;
}

export default function StorePerformance({ ranking, channelSelected, onDepartmentChange }) {
  const [page, setPage] = useState(0);
  const size = 10;
  const current = Math.min(page, Math.max(0, Math.ceil(ranking.length / size) - 1));
  return (
    <section className={styles.panel} aria-labelledby="ranking-heading">
      <h2 id="ranking-heading">Desempeño de tiendas</h2>
      <p className={styles.panelNote}>
        {channelSelected
          ? "Las metas mensuales se consultan en «Todos los canales»."
          : "Ranking por ventas y cumplimiento de la meta mensual"}
      </p>

      {ranking.length === 0 && <p role="status" className={styles.panelNote}>Sin ventas para esta selección.</p>}
      <div
        className={styles.tableScroll}
        tabIndex={0}
        role="region"
        aria-label="Tabla de desempeño de tiendas"
      >
        <table className={styles.rankingTable}>
          <thead>
            <tr>
              <th scope="col">Puesto</th>
              <th scope="col">Tienda</th>
              <th scope="col">Ventas</th>
              {!channelSelected && (
                <>
                  <th scope="col">Meta</th>
                  <th scope="col">Cumplimiento</th>
                </>
              )}
            </tr>
          </thead>

          <tbody>
            {ranking.slice(current * size, (current + 1) * size).map((store, index) => (
              <tr key={store.id}>
                <td>{current * size + index + 1}</td>
                <th scope="row">
                  <span className={styles.storeName}>{store.name}</span>
                  <button
                    type="button"
                    className={styles.departmentLink}
                    onClick={() => onDepartmentChange(store.departmentId)}
                    disabled={!store.departmentId}
                    aria-label={`Filtrar por ${store.department}`}
                  >
                    {store.department}
                  </button>
                </th>
                <td>{pesos(store.sales)}</td>

                {!channelSelected && (
                  <>
                    <td>
                      {store.target == null ? "Sin meta" : pesos(store.target)}
                    </td>
                    <td>
                      {store.achievementPercent == null ? (
                        "Sin meta"
                      ) : (
                        <div className={styles.goalCell}>
                          <strong>
                            {decimalFormat.format(store.achievementPercent)} %
                          </strong>
                          <div className={styles.targetTrack} aria-hidden="true">
                            <div
                              className={styles.targetFill}
                              style={{
                                width: `${Math.max(0, Math.min(100, store.achievementPercent))}%`,
                                backgroundColor: getDepartmentColor(store.departmentId).fill,
                              }}
                            />
                          </div>
                        </div>
                      )}
                    </td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pagination page={current} count={ranking.length} size={size} onChange={setPage} />
    </section>
  );
}
