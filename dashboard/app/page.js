"use client";

import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import LocalSalesSummary from "./LocalSalesSummary";
import PaymentsByMethod from "./PaymentsByMethod";
import SalesByChannel from "./SalesByChannel";
import SalesMap from "./SalesMap";
import StorePerformance from "./StorePerformance";
import { defaultFilters, getDashboardDemo, zoneLabels } from "./dashboardDemo";
import styles from "./page.module.css";

const ProductSales = lazy(() => import("./ProductSales"));
const SalesByTime = lazy(() => import("./SalesByTime"));
const OpenStores = lazy(() => import("./OpenStores"));

const integerFormat = new Intl.NumberFormat("es-CO");
const decimalFormat = new Intl.NumberFormat("es-CO", {
  maximumFractionDigits: 1,
});

const demoStores = getDashboardDemo().eligibleStores;

const departmentNames = Object.fromEntries(
  demoStores.map((store) => [store.departmentId, store.department])
);

const storeFormats = [...new Set(demoStores.map((store) => store.storeFormat))];

const filterFields = [
  {
    key: "month",
    label: "Periodo",
    options: [
      ["2026-06", "Junio de 2026"],
      ["2026-07", "Julio de 2026"],
    ],
  },
  {
    key: "zoneId",
    label: "Zona comercial",
    options: [["all", "Todas las zonas"], ...Object.entries(zoneLabels)],
  },
  {
    key: "departmentId",
    label: "Departamento",
    options: [["all", "Todos"], ...Object.entries(departmentNames)],
  },
  {
    key: "storeFormat",
    label: "Formato de tienda",
    options: [
      ["all", "Todos los formatos"],
      ...storeFormats.map((format) => [format, format]),
    ],
  },
  {
    key: "channelId",
    label: "Canal",
    options: [
      ["all", "Todos los canales"],
      ["TIE", "Tienda física"],
      ["ECO", "Comercio electrónico (web)"],
      ["APP", "Aplicación móvil"],
      ["DOM", "Domicilios por teléfono"],
    ],
  },
];

const emptyMessages = {
  "no-stores":
    "Ninguna tienda coincide con la zona, el departamento y el formato seleccionados.",
  "no-period-data": "No hay ventas de ejemplo para este periodo.",
  "no-sales": "No hay ventas para esta combinación de filtros.",
};

function pesos(value) {
  return `$${integerFormat.format(Math.round(value))}`;
}

function CeibaBrand() {
  return (
    <div className={styles.brand}>
      <svg
        className={styles.brandTree}
        viewBox="0 0 72 56"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <path d="M7 29c-4-1-4-6 0-8-1-4 3-7 7-6 1-5 5-7 10-6 2-5 7-7 12-4 4-3 10-2 13 2 5-1 10 2 11 7 5-1 9 3 8 7 4 3 2 8-3 8-5 1-10-1-15-1-6 0-10 3-14 7-5-4-10-6-15-6-5 0-10 2-14 0Z" />
        <path d="M15 52c10-1 17-5 18-14l1-6m4 0 1 6c1 9 7 13 18 14M24 52c6-1 10-3 12-7 2 4 6 6 12 7" />
        <path d="M34 33 23 21l-9-2m10 3-1-9m12 18-3-14-6-7m11 21 7-15 7-4m-6 6 9 2m-15 12 13-9 9 1M32 19l4-8" />
      </svg>
      <span className={styles.brandName}>Ceiba</span>
    </div>
  );
}

function DashboardFilters({ filters, onChange, onReset }) {
  const changed = filterFields.some(
    ({ key }) => filters[key] !== defaultFilters[key]
  );

  const selectionLabel = filterFields
    .filter(({ key }) => filters[key] !== "all")
    .map(({ key, options }) => options.find(([id]) => id === filters[key])?.[1])
    .join(" · ");

  return (
    <div>
      <div
        className={styles.filterBar}
        role="group"
        aria-label="Filtros de ventas"
      >
        {filterFields.map(({ key, label, options }) => (
          <label key={key} className={styles.filterField}>
            <span>{label}</span>
            <select
              value={filters[key]}
              onChange={(event) => onChange(key, event.target.value)}
            >
              {options.map(([value, text]) => (
                <option key={value} value={value}>
                  {text}
                </option>
              ))}
            </select>
          </label>
        ))}
      </div>

      {changed && (
        <div
          className={styles.panelNote}
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "baseline",
            gap: "0.25rem 0.75rem",
            margin: "0.3rem 0 0",
          }}
        >
          <span>{selectionLabel}</span>
          <button
            type="button"
            className={styles.departmentLink}
            onClick={onReset}
          >
            Restablecer filtros
          </button>
        </div>
      )}
    </div>
  );
}

function SalesCards({ summary, loading = false }) {
  const metrics = [
    ["Ventas netas", summary?.netSales, pesos],
    ["Facturas", summary?.invoiceCount, (n) => integerFormat.format(n)],
    ["Ticket promedio", summary?.averageTicket, pesos],
    [
      "Unidades por ticket",
      summary?.unitsPerTicket,
      (n) => decimalFormat.format(n),
    ],
  ];

  return (
    <section
      className={styles.kpiGrid}
      aria-label="Indicadores de ventas"
      aria-busy={loading}
    >
      {metrics.map(([label, value, format], index) => (
        <dl
          key={label}
          className={`${styles.kpiCard} ${index === 0 ? styles.primaryKpi : ""}`}
        >
          <dt>{label}</dt>
          <dd>
            {loading ? (
              <span className={styles.metricSkeleton} aria-hidden="true" />
            ) : value == null ? (
              "Sin datos"
            ) : (
              format(value)
            )}
          </dd>
        </dl>
      ))}
    </section>
  );
}

function PanelPlaceholder({ title }) {
  return (
    <section className={`${styles.panel} ${styles.placeholder}`} aria-busy="true">
      <h2>{title}</h2>
      <div className={styles.skeletonLine} aria-hidden="true" />
      <div className={styles.skeletonLine} aria-hidden="true" />
      <div className={styles.skeletonLine} aria-hidden="true" />
    </section>
  );
}

function DeferredPanel({ title, children }) {
  const containerRef = useRef(null);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const element = containerRef.current;
    if (!element) return;

    if (!("IntersectionObserver" in window)) {
      setVisible(true);
      return;
    }

    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { rootMargin: "100px 0px" }
    );

    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const placeholder = <PanelPlaceholder title={title} />;

  return (
    <div ref={containerRef} className={styles.deferredPanel}>
      {visible ? (
        <Suspense fallback={placeholder}>{children}</Suspense>
      ) : (
        placeholder
      )}
    </div>
  );
}

export default function SalesDashboardPage() {
  const [filters, setFilters] = useState(defaultFilters);
  const data = useMemo(() => getDashboardDemo(filters), [filters]);

  function changeFilter(key, value) {
    setFilters((current) => ({ ...current, [key]: value }));
  }

  const hasSales = data.status === "ready";
  const channelSelected = filters.channelId !== "all";
  const departmentName = departmentNames[filters.departmentId] ?? "all";
  const storeSelectionKey = data.ranking.map((store) => store.id).join("-");

  const useLocalSummary =
    process.env.NODE_ENV === "development" &&
    filters.month === defaultFilters.month &&
    filters.zoneId === "all" &&
    filters.storeFormat === "all" &&
    !channelSelected;

  return (
    <div className={styles.page}>
      <main className={styles.dashboard}>
        <header className={styles.header}>
          <CeibaBrand />
          <h1>Tablero de ventas</h1>
        </header>

        <DashboardFilters
          filters={filters}
          onChange={changeFilter}
          onReset={() => setFilters(defaultFilters)}
        />

        {hasSales ? (
          useLocalSummary ? (
            <LocalSalesSummary
              key={departmentName}
              department={departmentName}
              loadingView={<SalesCards loading />}
              renderCards={(summary) => <SalesCards summary={summary} />}
            />
          ) : (
            <SalesCards summary={data.summary} />
          )
        ) : (
          <p role="status" className={styles.notice}>
            {emptyMessages[data.status]}
          </p>
        )}

        <div className={`${styles.overviewGrid} report-layout`}>
          {hasSales && (
            <div className="report-column">
              <div className="ranking-block">
                <StorePerformance
                  ranking={data.ranking}
                  channelSelected={channelSelected}
                  onDepartmentChange={(id) => changeFilter("departmentId", id)}
                />
              </div>

              <div className="channels-block">
                <SalesByChannel rows={data.channels} />
                {channelSelected && (
                  <p className={styles.panelNote}>
                    Porcentaje sobre las ventas de la selección actual.
                  </p>
                )}
              </div>

              <div className="payments-block">
                <PaymentsByMethod rows={data.payments} />
                {channelSelected && (
                  <p className={styles.panelNote}>
                    Pagos estimados según la participación del canal en las
                    ventas de cada tienda.
                  </p>
                )}
              </div>

              <div className="time-block">
                <DeferredPanel title="Ventas por día y hora">
                  <SalesByTime
                    key={storeSelectionKey}
                    stores={data.ranking}
                    rows={data.times}
                  />
                </DeferredPanel>
                {channelSelected && (
                  <p className={styles.panelNote}>
                    Ventas por día y hora estimadas según la participación
                    del canal en cada tienda.
                  </p>
                )}
              </div>
            </div>
          )}

          <div className="report-column">
            {hasSales && (
              <div className="map-block">
                <SalesMap stores={data.ranking} />
              </div>
            )}

            {hasSales && (
              <div className="products-block">
                <DeferredPanel title="Productos">
                  <ProductSales rows={data.products} />
                </DeferredPanel>
                {channelSelected && (
                  <p className={styles.panelNote}>
                    Distribución de productos estimada por canal.
                  </p>
                )}
              </div>
            )}

            <div className="hours-block">
              <DeferredPanel title="Tiendas abiertas">
                <OpenStores stores={data.eligibleStores} />
              </DeferredPanel>
            </div>
          </div>
        </div>

        <footer className={styles.footer}>Cifras de ejemplo · Ceiba</footer>
      </main>

      <style jsx>{`
        .report-layout {
          grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr);
        }

        .report-column {
          display: grid;
          min-width: 0;
          align-content: start;
          gap: var(--gap);
        }

        .report-column > div {
          min-width: 0;
        }

        @media (max-width: 950px) {
          .report-layout {
            grid-template-columns: minmax(0, 1fr);
          }

          .report-column {
            display: contents;
          }

          .ranking-block { order: 1; }
          .map-block { order: 2; }
          .channels-block { order: 3; }
          .payments-block { order: 4; }
          .products-block { order: 5; }
          .time-block { order: 6; }
          .hours-block { order: 7; }
        }
      `}</style>
    </div>
  );
}