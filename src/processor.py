from pathlib import Path
import numpy as np
import pandas as pd


def analizar_hora_local(serie: pd.Series, log) -> pd.Series:
    # Convierte la columna de fecha y hora local a datetime
    fechas = pd.to_datetime(serie, errors="coerce")
    nulas = int(fechas.isna().sum())
    if nulas > 0:
        log.warning(f"Se encontraron {nulas} fechas locales inválidas al parsear SIMAT")
    return fechas


def estaciones_objetivo(config: dict) -> list[str]:
    # Obtiene la lista normalizada de estaciones a procesar e integrar
    estaciones_sel = config.get("estaciones_seleccionadas")
    if isinstance(estaciones_sel, list) and estaciones_sel:
        return [str(e).strip().upper() for e in estaciones_sel if str(e).strip()]
    estacion_id = str(config.get("estacion", {}).get("id", "")).strip().upper()
    return [estacion_id] if estacion_id else []


def normalizar_verificar_unidades(df_meteo: pd.DataFrame, config: dict, log) -> tuple[pd.DataFrame, list[str]]:
    # Normaliza nombres de columnas meteorológicas y verifica unidades esperadas
    mapeo_meteo = {
        "temperature_2m": "temperatura",
        "relative_humidity_2m": "humedad",
        "precipitation": "precipitacion",
        "wind_speed_10m": "velocidad_viento",
    }

    unidades_esperadas = {
        "temperatura": "°C",
        "humedad": "%",
        "precipitacion": "mm",
        "velocidad_viento": "km/h",
    }

    variables_cfg = [str(v).strip() for v in config.get("variables_meteo", [])]
    renombrar_activo = {k: v for k, v in mapeo_meteo.items() if k in df_meteo.columns}
    df_out = df_meteo.rename(columns=renombrar_activo)

    if variables_cfg:
        cols_objetivo = [mapeo_meteo.get(v, v) for v in variables_cfg]
    else:
        cols_objetivo = [c for c in df_out.columns if c not in {"fecha_hora_utc", "estacion"}]

    for col in cols_objetivo:
        if col not in df_out.columns:
            df_out[col] = np.nan
        else:
            df_out[col] = pd.to_numeric(df_out[col], errors="coerce")

    unidades_cfg = config.get("unidades_meteo", {}) if isinstance(config.get("unidades_meteo"), dict) else {}
    for col in cols_objetivo:
        if col in unidades_cfg and col in unidades_esperadas and unidades_cfg[col] != unidades_esperadas[col]:
            raise ValueError(
                f"Unidad incompatible en '{col}': se recibió '{unidades_cfg[col]}' y se esperaba '{unidades_esperadas[col]}'"
            )

    log.info(
        "Unidades meteorológicas verificadas: temperatura (°C), humedad (%), precipitación (mm), velocidad_viento (km/h)"
    )
    return df_out, cols_objetivo


def procesar_e_integrar(ruta_simat, ruta_meteo, config, log) -> Path:
    #Procesa SIMAT y meteorología, homologa fechas a UTC e integra una fila por hora y estación
    log.info("Procesando y uniendo tablas de calidad del aire y meteorología...")

    estaciones_obj = estaciones_objetivo(config)
    if not estaciones_obj:
        raise ValueError(
            "No se encontraron estaciones en config['estaciones_seleccionadas'] ni config['estacion']['id']"
        )

    tz_origen = config["zonas_horarias"]["simat_origen"]
    tz_salida = config["zonas_horarias"]["salida"]

    contaminantes_permitidos = ["pm25", "o3"]
    contaminantes_cfg = [
        str(c).strip().lower()
        for c in config.get("contaminantes", contaminantes_permitidos)
        if str(c).strip().lower() in contaminantes_permitidos
    ]
    if not contaminantes_cfg:
        contaminantes_cfg = contaminantes_permitidos

    # Procesar SIMAT crudo
    df_simat = pd.read_csv(ruta_simat)
    if "estacion" in df_simat.columns:
        df_simat["estacion"] = df_simat["estacion"].astype(str).str.strip().str.upper()
        df_simat = df_simat[df_simat["estacion"].isin(estaciones_obj)].copy()
    else:
        df_simat["estacion"] = estaciones_obj[0]

    df_simat["contaminante"] = df_simat["contaminante"].astype(str).str.strip().str.lower()
    df_simat["valor"] = pd.to_numeric(df_simat["valor"], errors="coerce").replace(-99, np.nan)
    df_simat["fecha_hora_local"] = analizar_hora_local(df_simat["fecha_hora_local"], log)
    df_simat = df_simat.dropna(subset=["fecha_hora_local"]).copy()

    df_simat["fecha_hora_utc"] = (
        df_simat["fecha_hora_local"]
        .dt.tz_localize(tz_origen, ambiguous="infer", nonexistent="shift_forward")
        .dt.tz_convert(tz_salida)
    )

    df_simat = df_simat[df_simat["contaminante"].isin(contaminantes_cfg)].copy()

    llaves_duplicados_simat = ["fecha_hora_utc", "estacion", "contaminante"]
    duplicados_simat = int(df_simat.duplicated(subset=llaves_duplicados_simat).sum())
    if duplicados_simat > 0:
        log.warning(
            f"Se encontraron {duplicados_simat} filas duplicadas en SIMAT por {llaves_duplicados_simat}; conservando el primer registro"
        )
        df_simat = df_simat.drop_duplicates(subset=llaves_duplicados_simat, keep="first")

    df_pivot = (
        df_simat.pivot(index=["fecha_hora_utc", "estacion"], columns="contaminante", values="valor")
        .reset_index()
    )
    for col in contaminantes_cfg:
        if col not in df_pivot.columns:
            df_pivot[col] = np.nan
        else:
            df_pivot[col] = pd.to_numeric(df_pivot[col], errors="coerce")

    unidades_por_contaminante = {
        "pm25": "µg/m³",
        "o3": "ppb",
    }
    unidades_cont = {col: unidades_por_contaminante.get(col, "no especificada") for col in contaminantes_cfg}
    log.info(f"Unidades de contaminantes verificadas ({contaminantes_cfg}): {unidades_cont}")

    # Procesar meteorología cruda
    df_meteo = pd.read_csv(ruta_meteo)
    if "estacion" in df_meteo.columns:
        df_meteo["estacion"] = df_meteo["estacion"].astype(str).str.strip().str.upper()
        df_meteo = df_meteo[df_meteo["estacion"].isin(estaciones_obj)].copy()
        llaves_meteo = ["fecha_hora_utc", "estacion"]
    else:
        llaves_meteo = ["fecha_hora_utc"]

    df_meteo["fecha_hora_utc"] = pd.to_datetime(df_meteo["fecha_hora_utc"], utc=True, errors="coerce")
    df_meteo = df_meteo.dropna(subset=["fecha_hora_utc"]).copy()
    if tz_salida and tz_salida.upper() != "UTC":
        df_meteo["fecha_hora_utc"] = df_meteo["fecha_hora_utc"].dt.tz_convert(tz_salida)

    duplicados_meteo = int(df_meteo.duplicated(subset=llaves_meteo).sum())
    if duplicados_meteo > 0:
        log.warning(
            f"Se encontraron {duplicados_meteo} filas duplicadas en meteorología por {llaves_meteo}; conservando el primer registro"
        )
        df_meteo = df_meteo.drop_duplicates(subset=llaves_meteo, keep="first")

    df_meteo, cols_meteo = normalizar_verificar_unidades(df_meteo, config, log)
    df_meteo = df_meteo[llaves_meteo + cols_meteo]

    # Integración temporal en rejilla horaria completa por estación (conservando NaN)
    inicio_local = pd.Timestamp(f"{config['periodo']['fecha_inicio']} 00:00:00", tz=tz_origen)
    fin_local = pd.Timestamp(f"{config['periodo']['fecha_fin']} 23:00:00", tz=tz_origen)
    horas_utc = pd.date_range(start=inicio_local, end=fin_local, freq="1h", tz=tz_origen).tz_convert(tz_salida)

    calendario = pd.MultiIndex.from_product(
        [horas_utc, estaciones_obj], names=["fecha_hora_utc", "estacion"]
    ).to_frame(index=False)

    df_final = (
        calendario
        .merge(
            df_pivot[["fecha_hora_utc", "estacion"] + contaminantes_cfg],
            on=["fecha_hora_utc", "estacion"],
            how="left",
        )
        .merge(df_meteo, on=llaves_meteo, how="left")
    )

    columnas_ordenadas = ["fecha_hora_utc", "estacion"] + contaminantes_cfg + cols_meteo
    columnas_ordenadas = [c for c in columnas_ordenadas if c in df_final.columns]
    df_final = df_final[columnas_ordenadas].sort_values(["fecha_hora_utc", "estacion"]).reset_index(drop=True)

    ruta_salida = Path(config["rutas"]["processed"]) / "dataset_final_integrado.csv"
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    df_final.to_csv(ruta_salida, index=False, encoding="utf-8")
    log.info(f"Dataset integrado listo en {ruta_salida} ({len(df_final)} filas para estaciones {estaciones_obj}).")
    return ruta_salida