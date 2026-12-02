"use client";

import { useEffect, useState } from "react";
import styles from "./page.module.css";

const departmentIds = {
  Boyacá: "15",
  Santander: "68",
};

export default function LocalSalesSummary({
  department,
  loadingView,
  renderCards,
}) {
  const [state, setState] = useState({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    async function loadSummary() {
      const params = new URLSearchParams({
        startDate: "2026-06-01",
        endDate: "2026-06-30",
      });

      if (department !== "all") {
        params.set("departmentId", departmentIds[department]);
      }

      try {
        const response = await fetch(
          `/local-api/v1/kpis/sales-summary?${params}`,
          {
            signal: controller.signal,
            cache: "no-store",
          }
        );

        if (!response.ok) throw new Error("No se pudo consultar el resumen.");

        const { data } = await response.json();

        if (typeof data?.hasData !== "boolean") {
          throw new Error("Respuesta de resumen inválida.");
        }

        if (!controller.signal.aborted) {
          setState({ status: "ready", data });
        }
      } catch {
        if (!controller.signal.aborted) {
          setState({ status: "error" });
        }
      }
    }

    loadSummary();
    return () => controller.abort();
  }, [department, attempt]);

  if (state.status === "loading") return loadingView;

  if (state.status === "error") {
    return (
      <section className={styles.messagePanel} role="alert">
        <p>No se pudo cargar el resumen de ventas. Revisa la conexión con la API local.</p>
        <button
          type="button"
          onClick={() => {
            setState({ status: "loading" });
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
          Sin ventas para el periodo y el departamento seleccionados.
        </p>
      )}
      {renderCards(state.data)}
    </>
  );
}