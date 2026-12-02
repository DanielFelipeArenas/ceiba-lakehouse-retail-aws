
"use client";

import { useEffect, useState } from "react";
import styles from "./page.module.css";

const departmentIds = {
  "Boyacá": "15",
  Santander: "68",
};

const apiBaseUrl =
  process.env.NEXT_PUBLIC_API_BASE_URL
    ?.trim()
    .replace(/\/+$/, "") ||
  (process.env.NODE_ENV === "development"
    ? "/local-api"
    : "");

export default function LocalSalesSummary({
  department,
  loadingView,
  renderCards,
}) {
  const [state, setState] = useState({
    status: "loading",
  });

  const [attempt, setAttempt] = useState(0);

  const requestKey = `${department}:${attempt}`;

  useEffect(() => {
    const controller = new AbortController();

    async function loadSummary() {
      try {
        if (!apiBaseUrl) {
          throw new Error("API URL is not configured.");
        }

        const params = new URLSearchParams({
          startDate: "2026-06-01",
          endDate: "2026-06-30",
        });

        if (department !== "all") {
          const departmentId = departmentIds[department];

          if (typeof departmentId !== "string") {
            throw new Error("Invalid department.");
          }

          params.set("departmentId", departmentId);
        }

        const response = await fetch(
          `${apiBaseUrl}/v1/kpis/sales-summary?${params}`,
          {
            signal: controller.signal,
            cache: "no-store",
          }
        );

        if (response.status === 503) {
          if (!controller.signal.aborted) {
            setState({
              status: "unavailable",
              requestKey,
            });
          }

          return;
        }

        if (!response.ok) {
          throw new Error("Could not retrieve sales summary.");
        }

        const { data } = await response.json();

        if (typeof data?.hasData !== "boolean") {
          throw new Error("Invalid sales summary response.");
        }

        if (!controller.signal.aborted) {
          setState({
            status: "ready",
            data,
            requestKey,
          });
        }
      } catch {
        if (!controller.signal.aborted) {
          setState({
            status: "error",
            requestKey,
          });
        }
      }
    }

    loadSummary();

    return () => controller.abort();
  }, [department, requestKey]);

  if (
    state.requestKey !== requestKey ||
    state.status === "loading"
  ) {
    return loadingView;
  }

  if (
    state.status === "error" ||
    state.status === "unavailable"
  ) {
    return (
      <section
        className={styles.messagePanel}
        role="alert"
      >
        <p>
          {state.status === "unavailable"
            ? "Los datos de ventas no están disponibles para el periodo seleccionado."
            : "No se pudo cargar el resumen de ventas. Revisa la conexión con la API."}
        </p>

        <button
          type="button"
          onClick={() => {
            setAttempt((current) => current + 1);
          }}
        >
          Reintentar
        </button>
      </section>
    );
  }

  return (
    <>
      {!state.data.hasData && (
        <p role="status" className={styles.notice}>
          Sin ventas para el periodo y el departamento
          seleccionados.
        </p>
      )}

      {renderCards(state.data)}
    </>
  );
}
