from pathlib import Path
import pandas as pd
import numpy as np


def procesar_e_integrar(ruta_simat, ruta_meteo, config, log):
    log.info("Procesando y uniendo tablas de calidad del aire y meteorología...")
    estacion_id = config["estacion"]["id"].strip().upper()

    df_simat = pd.read_csv(ruta_simat)
    df_simat["valor"] = pd.to_numeric(df_simat["valor"], errors="coerce").replace(-99, np.nan)
    df_simat["fecha_hora_local"] = pd.to_datetime(df_simat["fecha_hora_local"])

    # La CDMX tiene horario estándar UTC-6 todo el año desde 2023; pasamos a UTC para cruzar con Open-Meteo
    df_simat["fecha_hora_utc"] = (
        df_simat["fecha_hora_local"]
        .dt.tz_localize("Etc/GMT+6")
        .dt.tz_convert("UTC")
    )

    duplicados = df_simat.duplicated(subset=["fecha_hora_utc", "contaminante"]).sum()
    if duplicados > 0:
        log.warning(f"Se encontraron {duplicados} filas duplicadas en SIMAT; conservando el primer registro.")
        df_simat = df_simat.drop_duplicates(subset=["fecha_hora_utc", "contaminante"], keep="first")

    df_simat["col_nombre"] = df_simat["contaminante"].str.lower().str.replace(".", "", regex=False)
    df_pivot = df_simat.pivot(index="fecha_hora_utc", columns="col_nombre", values="valor").reset_index()

    df_meteo = pd.read_csv(ruta_meteo)
    df_meteo["fecha_hora_utc"] = pd.to_datetime(df_meteo["fecha_hora_utc"], utc=True)
    df_meteo = df_meteo.drop_duplicates(subset=["fecha_hora_utc"], keep="first")

    # Generamos el calendario horario completo del periodo para no perder horas faltantes
    inicio_utc = pd.to_datetime(config["periodo"]["fecha_inicio"], utc=True)
    fin_utc = pd.to_datetime(config["periodo"]["fecha_fin"], utc=True) + pd.Timedelta(hours=23)
    calendario = pd.DataFrame({
        "fecha_hora_utc": pd.date_range(start=inicio_utc, end=fin_utc, freq="1h", tz="UTC")
    })

    df_final = (
        calendario
        .merge(df_pivot, on="fecha_hora_utc", how="left")
        .merge(df_meteo, on="fecha_hora_utc", how="left")
    )
    df_final.insert(1, "estacion", estacion_id)
    df_final = df_final.sort_values("fecha_hora_utc").reset_index(drop=True)

    ruta_salida = Path(config["rutas"]["processed"]) / "dataset_final_integrado.csv"
    df_final.to_csv(ruta_salida, index=False, encoding="utf-8")
    log.info(f"Dataset integrado listo en {ruta_salida} ({len(df_final)} filas).")
    return ruta_salida
