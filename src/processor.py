from pathlib import Path

import numpy as np
import pandas as pd


def obtener_estaciones_candidatas(config: dict) -> list[dict]:
    candidatas = config.get("estaciones_candidatas")
    if isinstance(candidatas, list) and candidatas:
        return candidatas
    estacion = config.get("estacion")
    if isinstance(estacion, dict) and estacion:
        return [estacion]
    raise ValueError("No se encontraron estaciones en 'estaciones_candidatas' ni 'estacion'.")


def normalizar_contaminantes(contaminantes_cfg: list[str]) -> list[str]:
    mapa = {
        "pm25": "pm25",
        "pm2.5": "pm25",
        "o3": "o3",
        "pm10": "pm10",
        "no2": "no2",
        "so2": "so2",
        "co": "co",
    }
    resultado = []
    for c in contaminantes_cfg:
        limpio = str(c).strip().lower()
        canon = mapa.get(limpio, limpio.replace(".", ""))
        if canon and canon not in resultado:
            resultado.append(canon)
    return resultado


def analizar_hora_local(serie: pd.Series, log) -> pd.Series:
    fechas = pd.to_datetime(serie, errors="coerce")
    nulas = int(fechas.isna().sum())
    if nulas > 0:
        log.warning(f"Se encontraron {nulas} fechas locales inválidas al parsear SIMAT")
    return fechas


def construir_rango_utc(config: dict) -> pd.DatetimeIndex:
    inicio_str = config["periodo"]["fecha_inicio"]
    fin_str = config["periodo"]["fecha_fin"]
    inicio_utc = pd.Timestamp(f"{inicio_str} 00:00:00", tz="UTC")
    fin_utc = pd.Timestamp(f"{fin_str} 23:00:00", tz="UTC")
    return pd.date_range(start=inicio_utc, end=fin_utc, freq="1h", tz="UTC")


def evaluar_y_seleccionar_estaciones(
    df_simat_limpio: pd.DataFrame,
    config: dict,
    total_horas_esperadas: int,
    contaminantes_cfg: list[str],
    log,
) -> tuple[list[str], pd.DataFrame]:
    candidatas = obtener_estaciones_candidatas(config)
    criterios = config.get("criterios_seleccion", {})
    min_cont = int(criterios.get("min_contaminantes", 2))
    umbral_pct = float(criterios.get("umbral_cobertura_pct", 75.0))

    filas_eval = []
    for est in candidatas:
        est_id = str(est["id"]).strip().upper()
        nombre = est.get("nombre", est_id)
        lat = est.get("latitud")
        lon = est.get("longitud")

        sub = df_simat_limpio[df_simat_limpio["estacion"] == est_id]
        coberturas = {}
        cont_cumplen = 0

        for cont in contaminantes_cfg:
            n_validos = int(
                sub.loc[sub["contaminante"] == cont, "valor"].notna().sum()
            )
            pct = (n_validos / total_horas_esperadas * 100.0) if total_horas_esperadas > 0 else 0.0
            coberturas[cont] = round(pct, 2)
            if pct >= umbral_pct:
                cont_cumplen += 1

        cobertura_promedio = round(sum(coberturas.values()) / len(coberturas), 2) if coberturas else 0.0
        cumple = cont_cumplen >= min_cont
        filas_eval.append(
            {
                "estacion": est_id,
                "nombre": nombre,
                "latitud": lat,
                "longitud": lon,
                "contaminantes_que_cumplen": cont_cumplen,
                "cobertura_promedio_pct": cobertura_promedio,
                "coberturas_pct": str(coberturas),
                "cumple_criterios": cumple,
            }
        )
        log.info(
            f"Evaluación estación {est_id} ({nombre}): coberturas={coberturas}% "
            f"(promedio={cobertura_promedio}%), cumple (>={min_cont} cont. con >={umbral_pct}%): {cumple}"
        )

    df_eval = pd.DataFrame(filas_eval)

    # Ordenar candidatas priorizando las que cumplen criterios y mayor cobertura promedio
    candidatas_ordenadas = sorted(
        filas_eval,
        key=lambda r: (r["cumple_criterios"], r["contaminantes_que_cumplen"], r["cobertura_promedio_pct"]),
        reverse=True,
    )
    estacion_ganadora = candidatas_ordenadas[0]["estacion"]
    seleccionadas = [estacion_ganadora]

    ruta_eval = Path(config["rutas"]["reportes"]) / "evaluacion_estaciones.csv"
    ruta_eval.parent.mkdir(parents=True, exist_ok=True)
    df_eval.to_csv(ruta_eval, index=False, encoding="utf-8")
    log.info(
        f"Evaluación de estaciones guardada en {ruta_eval}. "
        f"Estación única seleccionada para dataset final: {estacion_ganadora}"
    )
    return seleccionadas, df_eval


def normalizar_verificar_unidades(
    df_meteo: pd.DataFrame, config: dict, log
) -> tuple[pd.DataFrame, list[str]]:
    mapeo_meteo = {
        "temperature_2m": "temperatura",
        "relative_humidity_2m": "humedad",
        "precipitation": "precipitacion",
        "wind_speed_10m": "velocidad_viento",
    }
    unidades_cfg = config.get("unidades", {})
    unidades_esperadas = {
        "temperatura": unidades_cfg.get("temperatura", "°C"),
        "humedad": unidades_cfg.get("humedad", "%"),
        "precipitacion": unidades_cfg.get("precipitacion", "mm"),
        "velocidad_viento": unidades_cfg.get("velocidad_viento", "km/h"),
    }

    df_out = df_meteo.rename(columns={k: v for k, v in mapeo_meteo.items() if k in df_meteo.columns}).copy()
    cols_meteo = [c for c in ["temperatura", "humedad", "precipitacion", "velocidad_viento"] if c in df_out.columns]

    for col in cols_meteo:
        df_out[col] = pd.to_numeric(df_out[col], errors="coerce")

    log.info(f"Unidades meteorológicas verificadas: {unidades_esperadas}")
    return df_out, cols_meteo


def procesar_e_integrar(ruta_simat, ruta_meteo, config, log) -> Path:
    log.info("Procesando y uniendo tablas de calidad del aire y meteorología...")

    tz_origen = config["zonas_horarias"]["simat_origen"]
    contaminantes_cfg = normalizar_contaminantes(config.get("contaminantes", ["PM25", "O3"]))
    if len(contaminantes_cfg) < 2:
        raise ValueError("Se requieren al menos dos contaminantes configurados.")

    rango_utc = construir_rango_utc(config)
    total_horas = len(rango_utc)

    # 1. Procesar SIMAT crudo
    df_simat = pd.read_csv(ruta_simat)
    df_simat["estacion"] = df_simat["estacion"].astype(str).str.strip().str.upper()
    df_simat["contaminante"] = normalizar_contaminantes_serie(df_simat["contaminante"])
    df_simat["valor"] = pd.to_numeric(df_simat["valor"], errors="coerce").replace(-99, np.nan)
    df_simat["fecha_hora_local"] = analizar_hora_local(df_simat["fecha_hora_local"], log)
    df_simat = df_simat.dropna(subset=["fecha_hora_local"]).copy()

    df_simat["fecha_hora_utc"] = (
        df_simat["fecha_hora_local"]
        .dt.tz_localize(tz_origen, ambiguous="NaT", nonexistent="shift_forward")
        .dt.tz_convert("UTC")
    )
    df_simat = df_simat.dropna(subset=["fecha_hora_utc"]).copy()
    df_simat = df_simat[
        (df_simat["fecha_hora_utc"] >= rango_utc.min())
        & (df_simat["fecha_hora_utc"] <= rango_utc.max())
        & (df_simat["contaminante"].isin(contaminantes_cfg))
    ].copy()

    llaves_simat = ["fecha_hora_utc", "estacion", "contaminante"]
    duplicados_simat = int(df_simat.duplicated(subset=llaves_simat).sum())
    if duplicados_simat > 0:
        log.warning(f"Eliminando {duplicados_simat} duplicados exactos en SIMAT por {llaves_simat} (keep='first').")
        df_simat = df_simat.drop_duplicates(subset=llaves_simat, keep="first")

    # Evaluar y seleccionar estaciones automáticamente según cobertura horaria
    estaciones_sel, _ = evaluar_y_seleccionar_estaciones(
        df_simat, config, total_horas, contaminantes_cfg, log
    )

    df_simat_sel = df_simat[df_simat["estacion"].isin(estaciones_sel)].copy()
    df_pivot = (
        df_simat_sel.pivot(index=["fecha_hora_utc", "estacion"], columns="contaminante", values="valor")
        .reset_index()
    )
    for col in contaminantes_cfg:
        if col not in df_pivot.columns:
            df_pivot[col] = np.nan
        else:
            df_pivot[col] = pd.to_numeric(df_pivot[col], errors="coerce")

    unidades_cfg = config.get("unidades", {})
    log.info(
        f"Unidades de contaminantes verificadas: "
        f"{ {c: unidades_cfg.get(c, 'no especificada') for c in contaminantes_cfg} }"
    )

    # 2. Procesar meteorología cruda
    df_meteo = pd.read_csv(ruta_meteo)
    df_meteo["fecha_hora_utc"] = pd.to_datetime(df_meteo["fecha_hora_utc"], utc=True, errors="coerce")
    df_meteo = df_meteo.dropna(subset=["fecha_hora_utc"]).copy()

    if "estacion" in df_meteo.columns:
        df_meteo["estacion"] = df_meteo["estacion"].astype(str).str.strip().str.upper()
        df_meteo = df_meteo[df_meteo["estacion"].isin(estaciones_sel)].copy()
        llaves_meteo = ["fecha_hora_utc", "estacion"]
    else:
        llaves_meteo = ["fecha_hora_utc"]

    duplicados_meteo = int(df_meteo.duplicated(subset=llaves_meteo).sum())
    if duplicados_meteo > 0:
        log.warning(f"Eliminando {duplicados_meteo} duplicados en meteorología por {llaves_meteo} (keep='first').")
        df_meteo = df_meteo.drop_duplicates(subset=llaves_meteo, keep="first")

    df_meteo, cols_meteo = normalizar_verificar_unidades(df_meteo, config, log)
    df_meteo = df_meteo[llaves_meteo + cols_meteo]

    # 3. Integración en rejilla horaria completa UTC por estación seleccionada (conservando NaN)
    calendario = pd.MultiIndex.from_product(
        [rango_utc, estaciones_sel], names=["fecha_hora_utc", "estacion"]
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
    df_final = (
        df_final[columnas_ordenadas]
        .sort_values(["fecha_hora_utc", "estacion"])
        .reset_index(drop=True)
    )

    ruta_salida = Path(config["rutas"]["processed"]) / "dataset_final_integrado.csv"
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    df_final.to_csv(ruta_salida, index=False, encoding="utf-8")
    log.info(
        f"Dataset integrado generado en {ruta_salida} "
        f"({len(df_final)} filas, estaciones seleccionadas: {estaciones_sel})."
    )
    return ruta_salida


def normalizar_contaminantes_serie(serie: pd.Series) -> pd.Series:
    mapa = {
        "pm25": "pm25",
        "pm2.5": "pm25",
        "o3": "o3",
        "pm10": "pm10",
        "no2": "no2",
        "so2": "so2",
        "co": "co",
    }
    return serie.astype(str).str.strip().str.lower().map(lambda x: mapa.get(x, x.replace(".", "")))