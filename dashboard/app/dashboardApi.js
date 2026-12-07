"use client";

import { useEffect, useState } from "react";

const BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.trim().replace(/\/+$/, "") ||
  "";

export function salesQuery(filters) {
  const [year, month] = filters.month.split("-").map(Number);
  const lastDay = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const params = {
    startDate: `${filters.month}-01`,
    endDate: `${filters.month}-${String(lastDay).padStart(2, "0")}`,
  };
  for (const key of ["departmentId", "zoneId", "storeFormat", "channelId"]) {
    if (filters[key] && filters[key] !== "all") params[key] = filters[key];
  }
  return params;
}

export async function fetchDashboard(path, params = {}, signal) {
  if (!BASE_URL) throw new Error("La URL de la API no está configurada.");
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value != null && value !== "" && value !== "all") query.set(key, String(value));
  }
  const response = await fetch(`${BASE_URL}${path}${query.size ? `?${query}` : ""}`, {
    signal,
    cache: "no-store",
  });
  if (response.status === 503) throw new Error("Los datos aún no están disponibles.");
  if (response.status === 429) throw new Error("Demasiadas consultas. Intenta nuevamente.");
  if (response.status === 400) throw new Error("La API rechazó los filtros seleccionados.");
  if (!response.ok) throw new Error(`No fue posible consultar los indicadores (HTTP ${response.status}).`);
  const body = await response.json();
  if (body === null || typeof body !== "object" || body.error) {
    throw new Error("La API devolvió una respuesta no válida.");
  }
  if (!Object.prototype.hasOwnProperty.call(body, "data") || body.data == null) {
    throw new Error("La API devolvió una respuesta sin datos reconocibles.");
  }
  return body.data;
}

export function useDashboardQuery(path, params = {}, refreshMs = 0) {
  const queryKey = JSON.stringify(params);
  const [attempt, setAttempt] = useState(0);
  const requestKey = JSON.stringify([path, queryKey, attempt]);
  const [result, setResult] = useState(null);

  useEffect(() => {
    const controller = new AbortController();
    let timer;
    const load = () => {
    fetchDashboard(path, JSON.parse(queryKey), controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setResult({ requestKey, data, error: null });
      })
      .catch((error) => {
        if (!controller.signal.aborted) {
          setResult({
            requestKey,
            data: null,
            error: error instanceof TypeError
              ? "No fue posible conectar con la API. Verifica la red y la configuración de CORS."
              : error.message || "No fue posible consultar los indicadores.",
          });
        }
      })
      .finally(() => {
        if (!controller.signal.aborted && refreshMs > 0) timer = setTimeout(load, refreshMs);
      });
    };
    timer = setTimeout(load, 120);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [path, queryKey, requestKey, refreshMs]);

  const current = result?.requestKey === requestKey ? result : null;
  return {
    data: current?.data ?? null,
    error: current?.error ?? null,
    loading: current === null,
    retry: () => setAttempt((value) => value + 1),
  };
}

export function locationQuery(filters) {
  const params = {};
  for (const key of ["departmentId", "zoneId", "storeFormat"]) {
    if (filters[key] && filters[key] !== "all") params[key] = filters[key];
  }
  return params;
}
