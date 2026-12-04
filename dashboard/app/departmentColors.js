export const departmentColors = {
  "05": { name: "Antioquia", border: "#71421F", fill: "#C47A3A" },
  "08": { name: "Atlántico", border: "#87435A", fill: "#D47693" },
  "11": { name: "Bogotá, D. C.", border: "#4C476C", fill: "#8079A8" },
  "13": { name: "Bolívar", border: "#79571B", fill: "#D7A437" },
  "15": { name: "Boyacá", border: "#185844", fill: "#399a72" },
  "17": { name: "Caldas", border: "#704D3C", fill: "#B6866B" },
  "18": { name: "Caquetá", border: "#365F30", fill: "#77A858" },
  "19": { name: "Cauca", border: "#754182", fill: "#AD74BB" },
  "20": { name: "Cesar", border: "#883D2F", fill: "#D66E56" },
  "23": { name: "Córdoba", border: "#5B641F", fill: "#A6B440" },
  "25": { name: "Cundinamarca", border: "#315877", fill: "#72A6C4" },
  "27": { name: "Chocó", border: "#1D625F", fill: "#31A39A" },
  "41": { name: "Huila", border: "#8B4220", fill: "#E48B4A" },
  "44": { name: "La Guajira", border: "#885E38", fill: "#D9AC7A" },
  "47": { name: "Magdalena", border: "#883E49", fill: "#CB626F" },
  "50": { name: "Meta", border: "#546B36", fill: "#94AF71" },
  "52": { name: "Nariño", border: "#60457A", fill: "#9574B2" },
  "54": { name: "Norte de Santander", border: "#813451", fill: "#B84E79" },
  "63": { name: "Quindío", border: "#41622C", fill: "#659349" },
  "66": { name: "Risaralda", border: "#315B50", fill: "#70A68F" },
  "68": { name: "Santander", border: "#214f83", fill: "#518bd0" },
  "70": { name: "Sucre", border: "#786B25", fill: "#C2B04F" },
  "73": { name: "Tolima", border: "#864D35", fill: "#C88769" },
  "76": { name: "Valle del Cauca", border: "#61436D", fill: "#9F729F" },
  "81": { name: "Arauca", border: "#82492B", fill: "#AA6237" },
  "85": { name: "Casanare", border: "#6B643D", fill: "#AEA474" },
  "86": { name: "Putumayo", border: "#275F46", fill: "#5BA879" },
  "88": {
    name: "Archipiélago de San Andrés, Providencia y Santa Catalina",
    border: "#246782",
    fill: "#42ADCF",
  },
  "91": { name: "Amazonas", border: "#205039", fill: "#28794E" },
  "94": { name: "Guainía", border: "#424C83", fill: "#717FC1" },
  "95": { name: "Guaviare", border: "#48615D", fill: "#80A7A0" },
  "97": { name: "Vaupés", border: "#6D4564", fill: "#AB82A0" },
  "99": { name: "Vichada", border: "#755339", fill: "#B79758" },
};

const unknownDepartmentColor = {
  name: "Departamento sin identificar",
  border: "#495866",
  fill: "#8596A5",
};

export function getDepartmentColor(departmentId) {
  const code = String(departmentId ?? "").trim();

  if (!/^\d{1,2}$/.test(code)) {
    return unknownDepartmentColor;
  }

  return departmentColors[code.padStart(2, "0")] ?? unknownDepartmentColor;
}