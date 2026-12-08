"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import "leaflet/dist/leaflet.css";
import { getDepartmentColor } from "./departmentColors";
import styles from "./page.module.css";
import mapStyles from "./SalesMap.module.css";

const currency = new Intl.NumberFormat("es-CO", {
  style: "currency",
  currency: "COP",
  maximumFractionDigits: 0,
});

function markerRadius(sales) {
  return Math.max(5, Math.min(22, Math.sqrt(Math.max(0, sales) / 10000000) * 5));
}

export default function SalesMap({ items, unmappedNetSales }) {
  const containerRef = useRef(null);
  const [engine, setEngine] = useState(null);
  const [failed, setFailed] = useState(false);
  const points = useMemo(() => items.map(item => ({
    key: item.geographyId,
    name: item.geographyName,
    department: item.departmentName ?? "Departamento sin identificar",
    departmentId: item.departmentId,
    latitude: item.latitude,
    longitude: item.longitude,
    sales: item.netSales,
  })), [items]);

  const visibleDepartments = useMemo(() => {
    const departments = new Map();

    for (const point of points) {
      departments.set(point.department, point.departmentId);
    }

    return [...departments.entries()].sort(([first], [second]) =>
      first.localeCompare(second, "es-CO")
    );
  }, [points]);

  useEffect(() => {
    let active = true;
    let map;
    let resizeObserver;

    async function initialize() {
      try {
        const module = await import("leaflet");
        const L = module.default ?? module;

        if (!active || !containerRef.current) return;

        map = L.map(containerRef.current, {
          scrollWheelZoom: false,
        }).setView([4.6, -74.1], 5);

        L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
          maxZoom: 19,
          attribution:
            '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
        }).addTo(map);

        const markers = L.layerGroup().addTo(map);

        if ("ResizeObserver" in window) {
          resizeObserver = new ResizeObserver(() => map.invalidateSize());
          resizeObserver.observe(containerRef.current);
        }

        setEngine({ L, map, markers });
      } catch {
        if (active) setFailed(true);
      }
    }

    initialize();

    return () => {
      active = false;
      resizeObserver?.disconnect();
      map?.remove();
    };
  }, []);

  useEffect(() => {
    if (!engine) return;

    const { L, map, markers } = engine;
    markers.clearLayers();

    const coordinates = [];

    for (const point of points) {
      if (!Number.isFinite(point.latitude) || !Number.isFinite(point.longitude) || Math.abs(point.latitude) > 90 || Math.abs(point.longitude) > 180) continue;

      const position = [point.latitude, point.longitude];
      const color = getDepartmentColor(point.departmentId);
      coordinates.push(position);

      const popup = document.createElement("span");
      popup.textContent =
        `${point.name}, ${point.department} · ${currency.format(point.sales)}`;

      L.circleMarker(position, {
        radius: markerRadius(point.sales),
        color: color.border,
        fillColor: color.fill,
        fillOpacity: 0.55,
        weight: 2,
      })
        .bindPopup(popup)
        .addTo(markers);
    }

    if (coordinates.length === 1) {
      map.setView(coordinates[0], 10, { animate: false });
    } else if (coordinates.length > 1) {
      map.fitBounds(coordinates, {
        padding: [32, 32],
        maxZoom: 10,
        animate: false,
      });
    } else {
      map.setView([4.6, -74.1], 5, { animate: false });
    }
  }, [engine, points]);

  return (
    <section className={styles.panel} aria-labelledby="map-heading">
      <h2 id="map-heading">Ventas por municipio</h2>

      <div className={mapStyles.mapKey}>
        <p>A mayor tamaño del círculo, mayores ventas.</p>

        <details className={mapStyles.legend} open={visibleDepartments.length <= 5 ? true : undefined}><summary>Colores por departamento ({visibleDepartments.length})</summary><ul aria-label="Colores por departamento">
          {visibleDepartments.map(([name, id]) => {
            const color = getDepartmentColor(id);

            return (
              <li key={name}>
                <span
                  className={mapStyles.swatch}
                  aria-hidden="true"
                  style={{
                    backgroundColor: color.fill,
                    borderColor: color.border,
                  }}
                />
                {name}
              </li>
            );
          })}
        </ul></details>
      </div>

      {failed ? (
        <p role="status">
          No se pudo abrir el mapa. Consulta los importes debajo.
        </p>
      ) : (
        <div
          ref={containerRef}
          className={styles.mapCanvas}
          role="region"
          aria-label="Mapa de ventas por municipio en Colombia"
        />
      )}

      <details open={points.length <= 5 ? true : undefined}><summary>Ver ventas por municipio ({points.length})</summary><ul className={styles.mapValues} aria-label="Ventas por municipio">
        {points.map((point) => (
          <li key={point.key}>
            <span>
              {point.name}
              {point.latitude == null ? " · Sin ubicación" : ""}
            </span>
            <strong>{currency.format(point.sales)}</strong>
          </li>
        ))}
      </ul></details>
      {points.length === 0 && <p className={styles.panelNote}>Sin ventas por municipio para esta selección.</p>}
      {unmappedNetSales !== 0 && <p className={styles.panelNote}>Ventas sin municipio identificado: {currency.format(unmappedNetSales)}</p>}
      <p className={styles.panelNote}>Ubicaciones representativas de tiendas, no centroides municipales.</p>
    </section>
  );
}