"""Conversion of the three approved Ceiba reference workbooks."""
import csv
import io
import logging
from collections import Counter
from datetime import date, datetime

from openpyxl import load_workbook

logger = logging.getLogger(__name__)
MONTHS = "ene feb mar abr may jun jul ago sep oct nov dic".split()
CATALOGOS = {
    "divipola_geografia.xlsx": {
        "sheet": "DIVIPOLA", "header": 4, "expected": 62,
        "columns": [
            "Código Departamento", "Nombre Departamento", "Código Municipio",
            "Nombre Municipio", "Región", "Latitud", "Longitud",
        ],
    },
    "festivos_colombia.xlsx": {
        "sheet": "Festivos", "header": 1, "expected": 72,
        "columns": ["Fecha", "Nombre del festivo", "Tipo"],
    },
    "metas_venta.xlsx": {
        "sheet": "Metas 2025-2026", "header": 3, "expected": 151,
        "columns": ["Código tienda", "Tienda"] + [
            f"{month}-{year}" for year in (25, 26) for month in MONTHS
        ],
    },
}


def dane_code(value, width):
    text = str(value).strip()
    if not text.isascii() or not text.isdigit() or len(text) > width:
        raise ValueError("Código DANE inválido")
    return text.zfill(width)


def audit_metas(headers, records):
    stores = Counter(row[0] for row in records)
    if any(not isinstance(store, str) or not store.strip() for store in stores):
        raise ValueError("Código tienda vacío o inválido en metas")
    if any(count > 1 for count in stores.values()):
        raise ValueError("Código tienda repetido en metas")
    monthly = sum(
        value not in (None, "") for row in records for value in row[2:]
    )
    logger.info("metas_audit tiendas=%s metas_tienda_mes=%s", len(stores), monthly)


def convert_xlsx(name, source):
    """Return validated UTF-8 CSV bytes and a summary; source is XLSX bytes."""
    if name not in CATALOGOS:
        raise ValueError("Catálogo no permitido")
    config = CATALOGOS[name]
    workbook = load_workbook(io.BytesIO(source), read_only=True, data_only=True)
    try:
        if config["sheet"] not in workbook.sheetnames:
            raise ValueError("Hoja esperada no encontrada")
        sheet = workbook[config["sheet"]]
        rows = sheet.iter_rows(min_row=config["header"], values_only=True)
        headers = list(next(rows, ()))
        if headers != config["columns"]:
            raise ValueError("Encabezado incorrecto")
        records = []
        for raw in rows:
            if all(value in (None, "") for value in raw):
                continue
            row = list(raw)
            if len(row) != len(headers):
                raise ValueError("Número de columnas incorrecto")
            if name == "divipola_geografia.xlsx":
                row[0] = dane_code(row[0], 2)
                row[2] = dane_code(row[2], 5)
                if row[2][:2] != row[0]:
                    raise ValueError("Código de municipio inconsistente")
            elif name == "festivos_colombia.xlsx":
                if isinstance(row[0], datetime):
                    row[0] = row[0].date()
                if not isinstance(row[0], date):
                    raise ValueError("Fecha de festivo inválida")
                row[0] = row[0].isoformat()
            records.append(row)
            if len(records) > config["expected"]:
                raise ValueError("Conteo superior al esperado")
        if len(records) != config["expected"]:
            raise ValueError("Conteo inesperado")
        if name == "divipola_geografia.xlsx":
            codes = Counter(row[2] for row in records)
            if any(count > 1 for count in codes.values()):
                raise ValueError("Códigos DANE repetidos")
        elif name == "metas_venta.xlsx":
            audit_metas(headers, records)
        out = io.StringIO(newline="")
        writer = csv.writer(out)
        writer.writerow(headers)
        writer.writerows(records)
        content = out.getvalue().encode("utf-8")
        logger.info("conversion_validada catalogo=%s registros=%s columnas=%s",
                    name, len(records), len(headers))
        return content, {"records": len(records), "columns": len(headers)}
    finally:
        workbook.close()
