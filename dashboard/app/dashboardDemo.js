export const defaultFilters = Object.freeze({
  month: "2026-06",
  zoneId: "all",
  departmentId: "all",
  storeFormat: "all",
  channelId: "all",
});

export const zoneLabels = {
  DEMO1: "Central",
  DEMO2: "Zona de ejemplo 2",
};

const stores = [
  {
    id: 1,
    name: "Tunja",
    department: "Boyacá",
    departmentId: "15",
    zoneId: "DEMO1",
    storeFormat: "Standard",
    target: 10000000,
    latitude: 5.5353,
    longitude: -73.3678,
  },
  {
    id: 2,
    name: "Duitama",
    department: "Boyacá",
    departmentId: "15",
    zoneId: "DEMO1",
    storeFormat: "Express",
    target: 4000000,
    latitude: 5.8269,
    longitude: -73.0324,
  },
  {
    id: 3,
    name: "Bucaramanga",
    department: "Santander",
    departmentId: "68",
    zoneId: "DEMO2",
    storeFormat: "Standard",
    target: 10000000,
    latitude: 7.1193,
    longitude: -73.1227,
  },
];

// Sales in COP come from SalesByChannel.js.
// Invoice and unit splits by channel are examples for June 2026.
const june = {
  1: {
    TIE: { sales: 4000000, invoices: 80, units: 195 },
    ECO: { sales: 2000000, invoices: 35, units: 98 },
    APP: { sales: 1500000, invoices: 25, units: 73 },
    DOM: { sales: 500000, invoices: 10, units: 24 },
  },
  2: {
    TIE: { sales: 3000000, invoices: 63, units: 140 },
    ECO: { sales: 1000000, invoices: 22, units: 47 },
    APP: { sales: 600000, invoices: 16, units: 28 },
    DOM: { sales: 400000, invoices: 9, units: 19 },
  },
  3: {
    TIE: { sales: 5000000, invoices: 100, units: 240 },
    ECO: { sales: 2000000, invoices: 40, units: 96 },
    APP: { sales: 1900000, invoices: 38, units: 91 },
    DOM: { sales: 1100000, invoices: 22, units: 53 },
  },
};

// Each amounts array contains the original monthly amounts in this order:
// Tunja (store 1), Duitama (store 2), Bucaramanga (store 3).
const breakdowns = {
  payments: [
    { methodId: "BDI", amounts: [1000000, 600000, 1000000] },
    { methodId: "BON", amounts: [200000, 150000, 200000] },
    { methodId: "EFE", amounts: [3000000, 2000000, 4000000] },
    { methodId: "PTS", amounts: [100000, 50000, 100000] },
    { methodId: "TCR", amounts: [1000000, 800000, 1500000] },
    { methodId: "TDB", amounts: [2000000, 1000000, 2500000] },
    { methodId: "TRF", amounts: [700000, 400000, 700000] },
  ],
  products: [
    {
      category: "Alimentos",
      brand: "Ceiba",
      isPrivateLabel: true,
      amounts: [2400000, 2000000, 2000000],
    },
    {
      category: "Alimentos",
      brand: "Campo Claro",
      isPrivateLabel: false,
      amounts: [3600000, 1250000, 5000000],
    },
    {
      category: "Aseo",
      brand: "Brisa",
      isPrivateLabel: false,
      amounts: [2000000, 1750000, 3000000],
    },
  ],
  times: [
    {
      dayOfWeek: 1,
      hour: 10,
      dayType: "holiday",
      amounts: [1600000, 500000, 1500000],
    },
    {
      dayOfWeek: 1,
      hour: 10,
      dayType: "regular",
      amounts: [1200000, 750000, 1500000],
    },
    {
      dayOfWeek: 2,
      hour: 17,
      dayType: "regular",
      amounts: [2800000, 2250000, 2500000],
    },
    {
      dayOfWeek: 6,
      hour: 12,
      dayType: "regular",
      amounts: [2400000, 1500000, 4500000],
    },
  ],
};

export function getDashboardDemo(selection = {}) {
  const filters = { ...defaultFilters, ...selection };

  // Opening hours use these stores independently of the sales month.
  const eligibleStores = stores.filter((store) =>
    ["zoneId", "departmentId", "storeFormat"].every(
      (key) => filters[key] === "all" || filters[key] === store[key]
    )
  );

  const ranking = [];
  const channels = [];
  const details = { payments: [], products: [], times: [] };

  let netSales = 0;
  let invoiceCount = 0;
  let unitsSold = 0;

  if (filters.month === defaultFilters.month) {
    for (const store of eligibleStores) {
      const entries = Object.entries(june[store.id]);
      const monthlySales = entries.reduce(
        (sum, [, row]) => sum + row.sales,
        0
      );

      let sales = 0;
      let invoices = 0;
      let units = 0;

      for (const [channelId, row] of entries) {
        if (filters.channelId !== "all" && channelId !== filters.channelId) {
          continue;
        }

        channels.push({
          storeId: store.id,
          channelId,
          netSales: row.sales,
        });

        sales += row.sales;
        invoices += row.invoices;
        units += row.units;
      }

      if (invoices === 0) continue;

      const target = filters.channelId === "all" ? store.target : null;

      ranking.push({
        ...store,
        municipality: store.name,
        sales,
        invoiceCount: invoices,
        unitsSold: units,
        target,
        achievementPercent: target ? (100 * sales) / target : null,
      });

      netSales += sales;
      invoiceCount += invoices;
      unitsSold += units;

      // Demo assumption: each channel has its store's monthly mix.
      for (const [kind, rows] of Object.entries(breakdowns)) {
        for (const { amounts, ...labels } of rows) {
          const amount = (amounts[store.id - 1] * sales) / monthlySales;

          details[kind].push({
            storeId: store.id,
            ...labels,
            netSales: amount,
          });
        }
      }
    }
  }

  ranking.sort((first, second) => second.sales - first.sales);

  let status = "ready";
  if (!eligibleStores.length) status = "no-stores";
  else if (filters.month !== defaultFilters.month) status = "no-period-data";
  else if (!ranking.length) status = "no-sales";

  return {
    status,
    eligibleStores,
    ranking,
    channels,
    ...details,
    summary: {
      currency: "COP",
      hasData: ranking.length > 0,
      netSales,
      invoiceCount,
      averageTicket: invoiceCount ? netSales / invoiceCount : null,
      unitsPerTicket: invoiceCount ? unitsSold / invoiceCount : null,
    },
  };
}