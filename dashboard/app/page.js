"use client";

import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { salesQuery, useDashboardQuery } from "./dashboardApi";
import PaymentsByMethod from "./PaymentsByMethod";
import SalesByChannel from "./SalesByChannel";
import SalesMap from "./SalesMap";
import StorePerformance from "./StorePerformance";
import DashboardRequest from "./DashboardRequest";
import SalesTargets from "./SalesTargets";
import styles from "./page.module.css";

const ProductSales = lazy(() => import("./ProductSales"));
const SalesByTime = lazy(() => import("./SalesByTime"));
const OpenStores = lazy(() => import("./OpenStores"));

const integerFormat = new Intl.NumberFormat("es-CO");
const decimalFormat = new Intl.NumberFormat("es-CO", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const defaultFilters = {month:"",zoneId:"all",departmentId:"all",storeFormat:"all",channelId:"all"};
const catalogFields = [
  ["zoneId", "Zona comercial", "zones", "Todas las zonas"],
  ["departmentId", "Departamento", "departments", "Todos"],
  ["storeFormat", "Formato de tienda", "storeFormats", "Todos los formatos"],
  ["channelId", "Canal", "channels", "Todos los canales"],
];
function catalogValid(data) {
  return data != null && catalogFields.every(([, , field]) => Array.isArray(data[field]) && data[field].every(row=>row && typeof row.id==="string" && row.id.trim() && (row.name==null || typeof row.name==="string")));
}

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

const monthLabel = new Intl.DateTimeFormat("es-CO", { month: "long", year: "numeric", timeZone: "UTC" });
function publishedMonths(coverage) {
  const start = coverage?.startDate;
  const end = coverage?.endDate;
  if (![start, end].every(value => typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value)) || start > end) return [];
  const first = new Date(`${start}T00:00:00Z`);
  const last = new Date(`${end}T00:00:00Z`);
  if (!Number.isFinite(first.getTime()) || !Number.isFinite(last.getTime()) || first.toISOString().slice(0,10) !== start || last.toISOString().slice(0,10) !== end) return [];
  if (first.getUTCDate() !== 1) first.setUTCMonth(first.getUTCMonth()+1, 1);
  const months = [];
  while (first <= last && months.length < 1200) {
    const next = new Date(first);
    next.setUTCMonth(next.getUTCMonth()+1, 1);
    if (new Date(next.getTime()-86400000) > last) break;
    months.push([first.toISOString().slice(0,7), monthLabel.format(first)]);
    first.setTime(next.getTime());
  }
  return months.reverse();
}

function DashboardFilters({ filters, onChange, onReset, request, months }) {
  const valid = catalogValid(request.data);
  const fields = [{key:"month",label:"Periodo",options:months}, ...catalogFields.map(([key,label,field,allLabel])=>({key,label,options:[["all",allLabel],...(valid?request.data[field].map(row=>[row.id,row.name || row.id]):[])]}))];
  for (const field of fields) {
    if (!field.options.some(([id]) => id === filters[field.key])) field.options.push([filters[field.key], filters[field.key]]);
  }
  const changed = fields.some(({key})=>filters[key]!== (key === "month" ? months[0][0] : defaultFilters[key]));
  return <div>
    <div className={styles.filterBar} role="group" aria-label="Filtros de ventas">
      {fields.map(({key,label,options})=><label key={key} className={styles.filterField}><span>{label}</span><select value={filters[key]} disabled={key!=="month"&&!valid} onChange={e=>onChange(key,e.target.value)}>{options.map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label>)}
    </div>
    {!valid&&<p role="status" className={styles.panelNote}>{request.loading?"Cargando catálogo de filtros…":request.error||"Catálogo no disponible."}{!request.loading&&<> {" "}<button type="button" className={styles.departmentLink} onClick={request.retry}>Reintentar catálogo</button></>}</p>}
    {changed&&<button type="button" className={styles.departmentLink} onClick={onReset}>Restablecer filtros</button>}
  </div>;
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

const isMoney = value => typeof value === "number" && Number.isFinite(value);
const optionalMoney = value => value === null || isMoney(value);
const isText = value => typeof value === "string" && value.length > 0;
const validProductRows = rows => Array.isArray(rows) && rows.every(row=>row && (row.name===null||isText(row.name))&&isMoney(row.netSales));
function RankingPanel({ filters, onDepartmentChange }) {
  const request = useDashboardQuery("/v1/kpis/store-ranking", salesQuery(filters));
  const rows = request.data;
  const valid = Array.isArray(rows) && rows.every(row=>row && isText(row.storeId) && isText(row.storeName) && isMoney(row.netSales) && optionalMoney(row.salesTarget) && optionalMoney(row.achievementPercent));
  const ranking = valid ? rows.map(row=>({id:row.storeId,name:row.storeName,departmentId:row.departmentId,department:row.departmentName??"Sin identificar",sales:row.netSales,target:row.salesTarget,achievementPercent:row.achievementPercent})) : [];
  return <DashboardRequest title="Desempeño de tiendas" request={request} valid={valid}><StorePerformance ranking={ranking} channelSelected={filters.channelId!=="all"} onDepartmentChange={onDepartmentChange} /></DashboardRequest>;
}
function MixPanels({ filters }) {
  const request = useDashboardQuery("/v1/kpis/sales-mix",salesQuery(filters));
  const data = request.data;
  const validChannels = Array.isArray(data?.byChannel) && data.byChannel.every(row=>row && isText(row.channelId) && isText(row.channelName) && isMoney(row.netSales) && Array.isArray(row.byDepartment) && row.byDepartment.every(part=>part && isMoney(part.netSales)));
  return <>
    <DashboardRequest title="Ventas por canal" request={request} valid={validChannels}><SalesByChannel rows={data?.byChannel} /></DashboardRequest>
    <DashboardRequest title="Medios de pago" request={request} valid={data?.paymentDataStatus==="available"&&Array.isArray(data?.byPaymentMethod)&&data.byPaymentMethod.every(row=>row && isText(row.paymentMethodId) && isText(row.paymentMethodName) && isMoney(row.paidAmount))}><PaymentsByMethod rows={data?.byPaymentMethod} /></DashboardRequest>
  </>;
}
function MapPanel({ filters }) {
  const request = useDashboardQuery("/v1/kpis/sales-map",{...salesQuery(filters),groupBy:"municipality"});
  return <DashboardRequest title="Ventas por municipio" request={request} valid={Array.isArray(request.data?.items)&&isMoney(request.data.unmappedNetSales)&&request.data.items.every(row=>row && isText(row.geographyId)&&isText(row.geographyName)&&isMoney(row.netSales)&&optionalMoney(row.latitude)&&optionalMoney(row.longitude))}><SalesMap items={request.data?.items} unmappedNetSales={request.data?.unmappedNetSales} /></DashboardRequest>;
}
function ProductsPanel({ filters }) {
  const request = useDashboardQuery("/v1/kpis/products",{...salesQuery(filters),limit:5});
  return <DashboardRequest title="Productos" request={request} valid={validProductRows(request.data?.topCategories)&&validProductRows(request.data?.topBrands)&&optionalMoney(request.data?.privateLabelSharePercent)&&request.data?.brandDataStatus==="available"&&request.data?.privateLabelDataStatus==="available"}><ProductSales data={request.data} /></DashboardRequest>;
}
function TimePanel({ filters }) {
  const request = useDashboardQuery("/v1/kpis/sales-by-time",salesQuery(filters));
  const valid = Array.isArray(request.data)&&request.data.every(row=>row&&isText(row.storeId)&&isText(row.storeName)&&isMoney(row.netSales)&&["regular","holiday"].includes(row.dayType)&&Number.isInteger(row.hour)&&row.hour>=0&&row.hour<=23&&Number.isInteger(row.dayOfWeek)&&row.dayOfWeek>=1&&row.dayOfWeek<=7);
  return <DashboardRequest title="Ventas por día y hora" request={request} valid={valid}><SalesByTime rows={request.data} month={filters.month} /></DashboardRequest>;
}
export default function SalesDashboardPage() {
  const catalog = useDashboardQuery("/v1/kpis/filter-options", {}, 60000);
  const months = publishedMonths(catalog.data?.salesCoverage);
  if (!catalogValid(catalog.data) || !months.length) {
    return <div className={styles.page}><main className={styles.dashboard}>
      <header className={styles.header}><CeibaBrand /><h1>Tablero de ventas</h1></header>
      <section className={styles.panel} aria-busy={catalog.loading}>
        <h2>Periodos publicados</h2>
        <p role="status">{catalog.loading ? "Cargando periodos disponibles…" : catalog.error || "No hay meses completos de ventas publicados o la API aún no informa su cobertura."}</p>
        {!catalog.loading && <button type="button" className={styles.inlineLink} onClick={catalog.retry}>Actualizar periodos</button>}
      </section>
    </main></div>;
  }
  return <DashboardContent catalog={catalog} months={months} />;
}

function DashboardContent({ catalog, months }) {
  const [selection,setFilters] = useState(defaultFilters);
  const filters = {...selection, month: months.some(([id]) => id === selection.month) ? selection.month : months[0][0]};
  const [showTargets,setShowTargets] = useState(false);
  const summaryRequest = useDashboardQuery("/v1/kpis/sales-summary",salesQuery(filters));
  const summary = summaryRequest.data;
  const summaryValid = summary !== null && typeof summary === "object" && !Array.isArray(summary) && ["netSales","invoiceCount","averageTicket","unitsPerTicket"].every(key=>Object.hasOwn(summary,key)&&(summary[key]===null||Number.isFinite(summary[key])));
  function changeFilter(key,value) {
    if (key === "channelId" && value !== "all") setShowTargets(false);
    setFilters(current=>({...current,[key]:key === "month" && value === months[0][0] ? "" : value}));
  }
  return (<div className={styles.page}><main className={styles.dashboard}>
    <header className={styles.header}><CeibaBrand /><h1>Tablero de ventas</h1></header>
    <DashboardFilters filters={filters} onChange={changeFilter} onReset={()=>{setFilters(defaultFilters);}} request={catalog} months={months} />
    <p className={styles.panelNote}>Cobertura publicada: {catalog.data.salesCoverage.startDate} a {catalog.data.salesCoverage.endDate} · <button type="button" className={styles.inlineLink} onClick={catalog.retry}>Actualizar periodos</button></p>
    <SalesCards summary={summaryValid?summary:null} loading={summaryRequest.loading} />
    {(summaryRequest.error||(!summaryRequest.loading&&!summaryValid))&&<div role="status" className={styles.notice}><p>{summaryRequest.error||"La API devolvió un formato de indicadores no reconocido."}</p><button type="button" className={styles.departmentLink} onClick={summaryRequest.retry}>Reintentar</button></div>}
    <div className={`${styles.overviewGrid} report-layout`}>
      <div className="report-column">
        <div className="ranking-block"><RankingPanel filters={filters} onDepartmentChange={id=>changeFilter("departmentId",id)} />
          {filters.channelId==="all"&&<details className={styles.targetsDisclosure} onToggle={e=>setShowTargets(e.currentTarget.open)}><summary>Ver cumplimiento de metas mensuales</summary>{showTargets&&<SalesTargets key={JSON.stringify([filters.month,filters.zoneId,filters.departmentId,filters.storeFormat])} filters={filters} />}</details>}
        </div>
        <div className="channels-block"><MixPanels filters={filters} /></div>
        <div className="time-block"><DeferredPanel title="Ventas por día y hora"><TimePanel filters={filters} /></DeferredPanel></div>
      </div>
      <div className="report-column">
        <div className="map-block"><MapPanel filters={filters} /></div>
        <div className="products-block"><DeferredPanel title="Productos"><ProductsPanel filters={filters} /></DeferredPanel></div>
        <div className="hours-block"><DeferredPanel title="Tiendas abiertas"><OpenStores filters={filters} /></DeferredPanel></div>
      </div>
    </div>
    <footer className={styles.footer}>Ceiba · Indicadores de la API</footer>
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

        .channels-block {
          display: grid;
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
