import { createServer } from "node:http";

const port = 4000;
const salesSummaryPath = "/v1/kpis/sales-summary";

// Local sample. Each row contains a separate group of invoices.
const sampleSales = [
  {
    storeName: "Tunja",
    date: "2026-06-15",
    departmentId: "15",
    zoneId: "DEMO1",
    storeFormat: "DEMO",
    channelId: "TIE",
    netSales: 8000000,
    invoiceCount: 150,
    unitsSold: 390,
  },
  {
    storeName: "Duitama",
    date: "2026-06-15",
    departmentId: "15",
    zoneId: "DEMO1",
    storeFormat: "DEMO",
    channelId: "APP",
    netSales: 5000000,
    invoiceCount: 110,
    unitsSold: 234,
  },
  {
    storeName: "Bucaramanga",
    date: "2026-06-15",
    departmentId: "68",
    zoneId: "DEMO2",
    storeFormat: "DEMO",
    channelId: "TIE",
    netSales: 10000000,
    invoiceCount: 200,
    unitsSold: 480,
  },
];

const optionalFilters = [
  "departmentId",
  "zoneId",
  "storeFormat",
  "channelId",
];

const allowedParameters = new Set([
  "startDate",
  "endDate",
  ...optionalFilters,
]);

function isValidDate(value) {
  if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    return false;
  }

  const date = new Date(`${value}T00:00:00Z`);

  return (
    Number.isFinite(date.getTime()) &&
    date.toISOString().slice(0, 10) === value
  );
}

function validateQuery(params) {
  for (const [name, value] of params) {
    if (!allowedParameters.has(name)) {
      return `El filtro "${name}" no está disponible para esta consulta.`;
    }

    if (value.trim() === "" || params.getAll(name).length > 1) {
      return `El parámetro "${name}" está vacío o repetido.`;
    }
  }

  const startDate = params.get("startDate");
  const endDate = params.get("endDate");

  if (!isValidDate(startDate) || !isValidDate(endDate)) {
    return "Indica startDate y endDate con fechas válidas en formato YYYY-MM-DD.";
  }

  if (startDate > endDate) {
    return "La fecha inicial debe ser anterior o igual a la fecha final.";
  }

  const departmentId = params.get("departmentId");

  if (departmentId !== null && !/^\d{2}$/.test(departmentId)) {
    return "El código del departamento debe tener dos dígitos.";
  }

  return null;
}

function getSalesSummary(params) {
  const startDate = params.get("startDate");
  const endDate = params.get("endDate");

  const selectedRows = sampleSales.filter((row) => {
    const isInPeriod = row.date >= startDate && row.date <= endDate;

    const matchesFilters = optionalFilters.every((name) => {
      return !params.has(name) || row[name] === params.get(name);
    });

    return isInPeriod && matchesFilters;
  });

  let netSales = 0;
  let invoiceCount = 0;
  let unitsSold = 0;

  for (const row of selectedRows) {
    netSales += row.netSales;
    invoiceCount += row.invoiceCount;
    unitsSold += row.unitsSold;
  }

  return {
    currency: "COP",
    hasData: selectedRows.length > 0,
    netSales,
    invoiceCount,
    averageTicket: invoiceCount > 0 ? netSales / invoiceCount : null,
    unitsPerTicket: invoiceCount > 0 ? unitsSold / invoiceCount : null,
  };
}

function sendJson(response, statusCode, body) {
  response.writeHead(statusCode, {
    "Content-Type": "application/json; charset=utf-8",
  });

  response.end(JSON.stringify(body, null, 2));
}

const server = createServer((request, response) => {
  const url = new URL(request.url, `http://127.0.0.1:${port}`);

  if (url.pathname !== salesSummaryPath) {
    return sendJson(response, 404, {
      error: { code: "NOT_FOUND", message: "La ruta solicitada no existe." },
    });
  }

  if (request.method !== "GET") {
    response.setHeader("Allow", "GET");

    return sendJson(response, 405, {
      error: { code: "METHOD_NOT_ALLOWED", message: "Usa el método GET." },
    });
  }

  const errorMessage = validateQuery(url.searchParams);

  if (errorMessage) {
    return sendJson(response, 400, {
      error: { code: "INVALID_QUERY", message: errorMessage },
    });
  }

  const summary = getSalesSummary(url.searchParams);
  return sendJson(response, 200, { data: summary });
});

server.listen(port, "127.0.0.1", () => {
  console.log(`API local de Ceiba lista en http://127.0.0.1:${port}`);
});