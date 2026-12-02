from pathlib import Path
import numpy as np
import pandas as pd


def estaciones_objetivo(config: dict) -> list[str]:
    estaciones_sel = config.get("estaciones_seleccionadas")
    if isinstance(estaciones_sel, list) and estaciones_sel:
        return [str(e).strip().upper() for e in estaciones_sel if str(e).strip()]
    estacion_id = str(config.get("estacion", {}).get("id", "")).strip().upper()
    return [estacion_id] if estacion_id else []


def construir_rango_esperado(config: dict) -> pd.DatetimeIndex:
    tz_origen = config["zonas_horarias"]["simat_origen"]
    tz_salida = config["zonas_horarias"]["salida"]
    inicio_local = pd.Timestamp(f"{config['periodo']['fecha_inicio']} 00:00:00", tz=tz_origen)
    fin_local = pd.Timestamp(f"{config['periodo']['fecha_fin']} 23:00:00", tz=tz_origen)
    return pd.date_range(start=inicio_local, end=fin_local, freq="1h", tz=tz_origen).tz_convert(tz_salida)


def conteos_fuentes(config: dict, estaciones_obj: list[str], ruta_simat=None, ruta_meteo=None) -> dict:
    contaminantes_cfg = [str(c).strip().lower() for c in config.get("contaminantes", ["pm25", "o3"])]
    raw_dir = Path(config.get("rutas", {}).get("raw", ""))

    conteos = {
        "simat_obtenidos": "No disponible",
        "simat_procesados": "No disponible",
        "meteo_obtenidos": "No disponible",
        "meteo_procesados": "No disponible",
        "por_estacion": {},
    }

    ruta_s = Path(ruta_simat) if ruta_simat else (raw_dir / "simat_crudo.csv" if str(raw_dir) else Path(""))
    df_s = None
    if str(ruta_s) and ruta_s.exists():
        df_s = pd.read_csv(ruta_s)
        conteos["simat_obtenidos"] = len(df_s)
        df_s_filt = df_s.copy()
        if "estacion" in df_s_filt.columns and estaciones_obj:
            df_s_filt["estacion"] = df_s_filt["estacion"].astype(str).str.strip().str.upper()
            df_s_filt = df_s_filt[df_s_filt["estacion"].isin(estaciones_obj)]
        if "contaminante" in df_s_filt.columns and contaminantes_cfg:
            df_s_filt = df_s_filt[df_s_filt["contaminante"].astype(str).str.strip().str.lower().isin(contaminantes_cfg)]
        if "valor" in df_s_filt.columns:
            vals = pd.to_numeric(df_s_filt["valor"], errors="coerce").replace(-99, np.nan)
            df_s_filt = df_s_filt[vals.notna()]
        conteos["simat_procesados"] = len(df_s_filt)

    ruta_m = Path(ruta_meteo) if ruta_meteo else (raw_dir / "meteo_crudo.csv" if str(raw_dir) else Path(""))
    df_m = None
    if str(ruta_m) and ruta_m.exists():
        df_m = pd.read_csv(ruta_m)
        conteos["meteo_obtenidos"] = len(df_m)
        df_m_filt = df_m.copy()
        if "estacion" in df_m_filt.columns and estaciones_obj:
            df_m_filt["estacion"] = df_m_filt["estacion"].astype(str).str.strip().str.upper()
            df_m_filt = df_m_filt[df_m_filt["estacion"].isin(estaciones_obj)]
        conteos["meteo_procesados"] = len(df_m_filt)

    for est in estaciones_obj:
        s_raw = (
            int((df_s["estacion"].astype(str).str.strip().str.upper() == est).sum())
            if df_s is not None and "estacion" in df_s.columns
            else "N/D"
        )
        m_raw = (
            int((df_m["estacion"].astype(str).str.strip().str.upper() == est).sum())
            if df_m is not None and "estacion" in df_m.columns
            else "N/D"
        )
        conteos["por_estacion"][est] = {"simat_crudo": s_raw, "meteo_crudo": m_raw}

    return conteos


def _resolver_unidades(config: dict, cols_datos: list[str], contaminantes_cfg: list[str]) -> dict[str, str]:
    unidades_cfg = config.get("unidades_contaminantes", {}) if isinstance(config.get("unidades_contaminantes"), dict) else {}

    unidades_defecto = {
        "pm25": "µg/m³",
        "o3": "ppb",
        "temperatura": "°C",
        "humedad": "%",
        "precipitacion": "mm",
        "velocidad_viento": "km/h",
        "temperature_2m": "°C",
        "relative_humidity_2m": "%",
        "precipitation": "mm",
        "wind_speed_10m": "km/h",
    }

    resuelto = {}
    for col in cols_datos:
        clave = col.strip().lower()
        if col in unidades_cfg and clave in {"pm25", "o3"}:
            resuelto[col] = str(unidades_cfg[col])
        elif clave in unidades_defecto:
            resuelto[col] = unidades_defecto[clave]
        elif clave in contaminantes_cfg:
            resuelto[col] = "no especificada"
        else:
            resuelto[col] = "no especificada"

    return resuelto


def auditar_estructura_anual_y_diaria(
    df: pd.DataFrame, cols_datos: list[str], estaciones_obj: list[str], log
) -> list[str]:
    esperados_anio = {2023: 8760, 2024: 8784, 2025: 8760}
    num_est = max(len(estaciones_obj), 1)
    lineas_auditoria = [
        "",
        "AUDITORÍA POR AÑO (2023/2025: 8760, 2024: 8784) Y DÍAS CON <24 HORAS VÁLIDAS",
        "----------------------------------------------------------------------",
    ]

    fechas = pd.to_datetime(df["fecha_hora_utc"], utc=True, errors="coerce").dropna()
    if fechas.empty:
        lineas_auditoria.append("  * Sin fechas válidas para auditar conteos anuales")
        return lineas_auditoria

    conteos_anio = fechas.dt.year.value_counts().sort_index()
    for anio, total_anio in conteos_anio.items():
        anio_int = int(anio)
        if anio_int in esperados_anio:
            esp_por_est = esperados_anio[anio_int]
            esp_total = esp_por_est * num_est
            diff = int(total_anio) - esp_total
            estado = "OK" if diff == 0 else f"DIFERENCIA {diff:+d}"
            lineas_auditoria.append(
                f"  * Año {anio_int}: {int(total_anio)} filas totales "
                f"({esp_por_est} por estación x {num_est} estaciones = {esp_total} esperadas) -> {estado}"
            )
        else:
            lineas_auditoria.append(f"  * Año {anio_int}: {int(total_anio)} filas totales")

    df_tmp = df.copy()
    df_tmp["_fecha_utc"] = pd.to_datetime(df_tmp["fecha_hora_utc"], utc=True, errors="coerce")
    df_tmp = df_tmp.dropna(subset=["_fecha_utc"])
    df_tmp["_dia"] = df_tmp["_fecha_utc"].dt.date

    grupos_dia = ["_dia", "estacion"] if "estacion" in df_tmp.columns else ["_dia"]

    for col in cols_datos:
        horas_por_grupo = df_tmp.groupby(grupos_dia)[col].apply(lambda s: int(s.notna().sum()))
        dias_incompletos = horas_por_grupo[horas_por_grupo < 24]
        if len(dias_incompletos) > 0:
            muestra_dias = {
                f"{k[0]} [{k[1]}]" if isinstance(k, tuple) else str(k): int(v)
                for k, v in dias_incompletos.head(10).items()
            }
            lineas_auditoria.append(
                f"  * {col:<20}: {len(dias_incompletos)} pares (día, estación) con <24h válidas. "
                f"Muestra: {muestra_dias}"
            )
            log.warning(
                f"Auditoría diaria [{col}]: {len(dias_incompletos)} pares (día, estación) con <24h válidas. "
                f"Muestra: {muestra_dias}"
            )
        else:
            lineas_auditoria.append(f"  * {col:<20}: todos los días tienen 24h válidas por estación.")

    return lineas_auditoria


def validar_dataset(
    ruta_dataset,
    config,
    log,
    metricas_pipeline: dict | None = None,
    ruta_simat=None,
    ruta_meteo=None,
) -> Path:
    # Audita integridad temporal, duplicados, unidades, faltantes, rangos y tipos sin alterar datos
    log.info("Iniciando validación automática de calidad del dataset integrado...")

    ruta = Path(ruta_dataset)
    if not ruta.exists():
        log.error(f"No se encontró el archivo integrado en: {ruta}")
        raise FileNotFoundError(f"No existe el archivo integrado: {ruta}")

    df = pd.read_csv(ruta)
    tz_salida = config["zonas_horarias"]["salida"]
    estaciones_obj = estaciones_objetivo(config)
    contaminantes_cfg = [str(c).strip().lower() for c in config.get("contaminantes", ["pm25", "o3"])]

    fechas_parseadas = pd.to_datetime(df["fecha_hora_utc"], utc=True, errors="coerce")
    if tz_salida and tz_salida.upper() != "UTC":
        fechas_parseadas = fechas_parseadas.dt.tz_convert(tz_salida)
    df["fecha_hora_utc"] = fechas_parseadas

    rango_esperado = construir_rango_esperado(config)
    horas_esperadas_por_est = len(rango_esperado)
    num_est = max(len(estaciones_obj), 1)
    horas_esperadas = horas_esperadas_por_est * num_est

    fechas_validas = df["fecha_hora_utc"].dropna()
    total_almacenados = len(df)
    fechas_invalidas = int(df["fecha_hora_utc"].isna().sum())

    llaves_duplicado = ["fecha_hora_utc", "estacion"] if "estacion" in df.columns else ["fecha_hora_utc"]
    duplicados_fecha = int(df.duplicated(subset=llaves_duplicado).sum())

    set_esperado_horas = set(rango_esperado)
    fuera_periodo = sorted({f for f in fechas_validas if f not in set_esperado_horas})

    faltantes_por_estacion = {}
    if "estacion" in df.columns and estaciones_obj:
        for est in estaciones_obj:
            obs_est = set(
                df.loc[df["estacion"].astype(str).str.strip().str.upper() == est, "fecha_hora_utc"].dropna()
            )
            faltantes_por_estacion[est] = len(set_esperado_horas - obs_est)
        total_horas_faltantes = sum(faltantes_por_estacion.values())
    else:
        obs_total = set(fechas_validas)
        total_horas_faltantes = len(set_esperado_horas - obs_total)

    esta_ordenada = bool(fechas_validas.is_monotonic_increasing) if len(fechas_validas) > 1 else True

    integracion_temporal_ok = (
        fechas_invalidas == 0
        and duplicados_fecha == 0
        and len(fuera_periodo) == 0
        and total_horas_faltantes == 0
        and total_almacenados == horas_esperadas
        and esta_ordenada
    )

    f_min = fechas_validas.min() if not fechas_validas.empty else None
    f_max = fechas_validas.max() if not fechas_validas.empty else None

    conteos = conteos_fuentes(config, estaciones_obj, ruta_simat=ruta_simat, ruta_meteo=ruta_meteo)
    if metricas_pipeline:
        conteos.update({k: v for k, v in metricas_pipeline.items() if v is not None})

    cols_datos = [c for c in df.columns if c not in ["fecha_hora_utc", "estacion"]]
    unidades_var = _resolver_unidades(config, cols_datos, contaminantes_cfg)

    sin_unidad = [c for c, u in unidades_var.items() if u == "no especificada"]
    if sin_unidad:
        log.warning(f"Validación de unidades: variables sin unidad declarada -> {sin_unidad}")
    else:
        log.info(f"Validación de unidades documentadas: {unidades_var}")

    rangos_fisicos = {
        "pm25": (0.0, 1000.0),
        "o3": (0.0, 600.0),
        "temperatura": (-15.0, 50.0),
        "humedad": (0.0, 100.0),
        "precipitacion": (0.0, 300.0),
        "velocidad_viento": (0.0, 150.0),
        "temperature_2m": (-15.0, 50.0),
        "relative_humidity_2m": (0.0, 100.0),
        "precipitation": (0.0, 300.0),
        "wind_speed_10m": (0.0, 150.0),
    }

    estacion_etiqueta = ", ".join(estaciones_obj) if estaciones_obj else str(config["estacion"]["id"])

    lineas = [
        "REPORTE DE VALIDACIÓN DEL DATASET INTEGRADO",
        "======================================================================",
        f"Estaciones           : {estacion_etiqueta}",
        f"Periodo configurado  : {config['periodo']['fecha_inicio']} a {config['periodo']['fecha_fin']} ({tz_salida})",
        f"Rango observado      : {f_min} a {f_max}",
        f"Integración temporal : {'CORRECTA' if integracion_temporal_ok else 'CON OBSERVACIONES'}",
        f"Orden cronológico    : {'SÍ' if esta_ordenada else 'NO'}",
        "",
        "CONTEO DE REGISTROS (OBTENIDOS, PROCESADOS Y ALMACENADOS)",
        "----------------------------------------------------------------------",
        f"  - SIMAT obtenidos (crudos)      : {conteos['simat_obtenidos']}",
        f"  - SIMAT procesados válidos      : {conteos['simat_procesados']}",
        f"  - Meteo obtenidos (crudos)      : {conteos['meteo_obtenidos']}",
        f"  - Meteo procesados válidos      : {conteos['meteo_procesados']}",
        f"  - Dataset final almacenados     : {total_almacenados} (esperados: {horas_esperadas})",
    ]

    for est, info_est in conteos.get("por_estacion", {}).items():
        lineas.append(
            f"    - Estación {est:<4} crudos       : SIMAT={info_est['simat_crudo']} | Meteo={info_est['meteo_crudo']}"
        )

    lineas.extend([
        "",
        "VERIFICACIÓN TEMPORAL, DUPLICADOS Y PERIODO",
        "----------------------------------------------------------------------",
        f"  - Fechas/horas inválidas        : {fechas_invalidas}",
        f"  - Duplicados ({', '.join(llaves_duplicado)}) : {duplicados_fecha}",
        f"  - Registros fuera de periodo    : {len(fuera_periodo)}",
        f"  - Horas faltantes en rejilla 1h : {total_horas_faltantes}",
    ])

    for est, falt in faltantes_por_estacion.items():
        lineas.append(f"    - Faltantes estación {est:<4}    : {falt}")

    lineas.extend([
        "",
        "UNIDADES DE MEDICIÓN DOCUMENTADAS",
        "----------------------------------------------------------------------",
    ])

    for col in cols_datos:
        lineas.append(f"  * {col:<20}: {unidades_var[col]}")

    lineas.extend([
        "",
        "DISPONIBILIDAD Y REGISTROS FALTANTES",
        "   Nota: Los faltantes permanecen como NaN; no se imputan ceros ni se borran filas.",
        "----------------------------------------------------------------------",
    ])

    for col in cols_datos:
        disponibles = int(df[col].notna().sum())
        faltantes = int(df[col].isna().sum())
        pct_disp = (disponibles / total_almacenados) * 100 if total_almacenados > 0 else 0.0
        estado = "CUMPLE (>=75%)" if pct_disp >= 75.0 else "BAJA DISPONIBILIDAD (<75%)"
        lineas.append(
            f"  * {col:<20}: {disponibles:>6} disponibles | {faltantes:>6} faltantes | "
            f"{pct_disp:6.2f}% ({estado})"
        )

    if "estacion" in df.columns and estaciones_obj:
        lineas.append("   Desglose de disponibilidad por estación:")
        for est in estaciones_obj:
            df_e = df[df["estacion"].astype(str).str.strip().str.upper() == est]
            n_e = len(df_e)
            for col in cols_datos:
                disp_e = int(df_e[col].notna().sum())
                falt_e = int(df_e[col].isna().sum())
                pct_e = (disp_e / n_e) * 100 if n_e > 0 else 0.0
                lineas.append(
                    f"    - [{est}] {col:<18}: {disp_e:>6} disp | {falt_e:>6} falt | {pct_e:6.2f}%"
                )

    lineas.append("")
    lineas.append("VALORES FÍSICAMENTE IMPOSIBLES O INCONSISTENTES")
    lineas.append("----------------------------------------------------------------------")

    for col in cols_datos:
        serie_num = pd.to_numeric(df[col], errors="coerce")
        inconsistentes_tipo = int(df[col].notna().sum() - serie_num.notna().sum())
        clave = col.strip().lower()

        if clave in rangos_fisicos:
            vmin, vmax = rangos_fisicos[clave]
            fuera_rango = int(((serie_num < vmin) | (serie_num > vmax)).sum())
            lineas.append(
                f"  * {col:<20}: {fuera_rango} fuera de [{vmin}, {vmax}] ({unidades_var[col]}) | "
                f"{inconsistentes_tipo} no numéricos"
            )
        elif clave in contaminantes_cfg:
            fuera_rango = int((serie_num < 0).sum())
            lineas.append(
                f"  * {col:<20}: {fuera_rango} menores que 0 ({unidades_var[col]}) | "
                f"{inconsistentes_tipo} no numéricos"
            )
        else:
            lineas.append(
                f"  * {col:<20}: sin cota física específica ({unidades_var[col]}) | "
                f"{inconsistentes_tipo} no numéricos"
            )

    lineas.append("")
    lineas.append("TIPOS DE DATOS EN EL DATASET ALMACENADO")
    lineas.append("----------------------------------------------------------------------")
    for col, dtype in df.dtypes.items():
        lineas.append(f"  * {col:<20}: {dtype}")

    lineas.extend(auditar_estructura_anual_y_diaria(df, cols_datos, estaciones_obj, log))

    resumen = "\n".join(lineas)
    ruta_reporte = Path(config["rutas"]["reportes"]) / "resumen_validacion.txt"
    ruta_reporte.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta_reporte, "w", encoding="utf-8") as f:
        f.write(resumen)

    if not integracion_temporal_ok:
        log.warning("Validación completada con observaciones en la integración temporal; revise el reporte")
    log.info(f"Resumen de validación guardado en {ruta_reporte}\n{resumen}")
    return ruta_reporte