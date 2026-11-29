from pathlib import Path
import pandas as pd


def validar_dataset(ruta_dataset, config, log):
    log.info("Ejecutando validación de calidad sobre el dataset final...")
    df = pd.read_csv(ruta_dataset)
    df["fecha_hora_utc"] = pd.to_datetime(df["fecha_hora_utc"], utc=True)

    total = len(df)
    duplicados = df.duplicated(subset=["fecha_hora_utc"]).sum()
    f_min = df["fecha_hora_utc"].min()
    f_max = df["fecha_hora_utc"].max()

    lineas = [
        "REPORTE DE VALIDACIÓN DEL DATASET INTEGRADO",
        "------------------------------------------------------------",
        f"Estación: {config['estacion']['nombre']} ({config['estacion']['id']})",
        f"Periodo: {f_min} a {f_max}",
        f"Total de filas: {total}",
        f"Fechas duplicadas: {duplicados}",
        "",
        "Cobertura por variable (referencia mínima: 75%):"
    ]

    cols_datos = [c for c in df.columns if c not in ["fecha_hora_utc", "estacion"]]
    for col in cols_datos:
        validos = df[col].notna().sum()
        nulos = df[col].isna().sum()
        pct = (validos / total) * 100 if total > 0 else 0
        estado = "CUMPLE" if pct >= 75.0 else "BAJA COBERTURA"
        lineas.append(f"  * {col:<18}: {validos:>6} válidos | {nulos:>6} nulos | {pct:6.2f}% ({estado})")

    lineas.append("")
    lineas.append("Revisión de valores fuera de rango físico:")

    rangos = {
        "pm25": (0, 1000),
        "o3": (0, 600),
        "pm10": (0, 1500),
        "no2": (0, 500),
        "temperatura": (-10, 45),
        "humedad": (0, 100),
        "precipitacion": (0, 300),
        "velocidad_viento": (0, 150)
    }

    for col, (vmin, vmax) in rangos.items():
        if col in df.columns:
            fuera = df[(df[col] < vmin) | (df[col] > vmax)][col].count()
            lineas.append(f"  * {col:<18}: {fuera} registros fuera de [{vmin}, {vmax}]")

    lineas.append("")
    lineas.append("Tipos de datos detectados:")
    for col, dtype in df.dtypes.items():
        lineas.append(f"  * {col:<18}: {dtype}")

    resumen = "\n".join(lineas)
    ruta_reporte = Path(config["rutas"]["reportes"]) / "resumen_validacion.txt"
    with open(ruta_reporte, "w", encoding="utf-8") as f:
        f.write(resumen)

    log.info(f"Validación guardada en {ruta_reporte}\n" + resumen)
    return ruta_reporte
