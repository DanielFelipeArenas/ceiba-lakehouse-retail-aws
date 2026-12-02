"""Count checkpoints for local Silver runs."""

import logging
from pathlib import Path
from typing import Any


logger = logging.getLogger(__name__)


def contar(df: Any, etiqueta: str, registro: list[tuple[str, int]]) -> int:
    filas = df.count()
    registro.append((etiqueta, filas))
    logger.info(f"[conteo] {etiqueta}: {filas}")
    return filas


def guardar_markdown(
    registro: list[tuple[str, int]], destino: str, parquet_path: str = "data/silver_local"
) -> None:
    path = Path(destino)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Conteos Silver v0",
        "",
        "Resultados de la última ejecución local del job `to_silver.py`.",
        "",
        "| Paso | Filas |",
        "|---|---:|",
    ]
    lines.extend(f"| {etiqueta} | {filas:,} |" for etiqueta, filas in registro)
    lines.extend(["", f"Parquet: `{parquet_path}/`. Las rutas locales están ignoradas por Git.", ""])
    path.write_text("\n".join(lines), encoding="utf-8")
