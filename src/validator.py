from pathlib import Path

import numpy as np
import pandas as pd

from src.processor import construir_rango_utc, normalizar_contaminantes


def obtener_estaciones_validadas(df: pd.DataFrame, config: dict) -> list[str]:
    if "estacion" in df.columns and not df["estacion"].dropna().empty:
        return sorted(df["estacion"].astype(str).str.strip().str.upper().unique().tolist())
    candidatas = config.get("estaciones_candidatas", [])
    return [str(e["id"]).strip().upper() for e in candidatas]


def conteos_fuentes(
    estaciones_obj: list[str],
    contaminantes_cfg: list[str],
    ruta_simat=None,
    ruta_meteo=None,
) -> dict:
    conteos = {
        "simat_obtenidos": "No disponible",
        "simat_procesados": "No disponible",
        "meteo_obtenidos": "No disponible",
        "meteo_procesados": "No disponible",
        "por_estacion": {},
    }

    df_s = None
    if ruta_simat and Path(ruta_simat).exists():
        df_s = pd.read_csv(ruta_simat)
        conteos["simat_obtenidos"] = len(df_s)
        df_s_filt = df_s.copy()
        if "estacion" in df_s_filt.columns and estaciones_obj:
            df_s_filt["estacion"] = df_s_filt["estacion"].astype(str).str.strip().str.upper()
            df_s_filt = df_s_filt[df_s_filt["estacion"].isin(estaciones_obj)]
        if "contaminante" in df_s_filt.columns and contaminantes_cfg:
            df_s_filt = df_s_filt[
                df_s_filt["contaminante"].astype(str).str.strip().str.lower().isin(contaminantes_cfg)
            ]
        if "valor" in df_s_filt.columns:
            vals = pd.to_numeric(df_s_filt["valor"], errors="coerce").replace(-99, np.nan)
            df_s_filt = df_s_filt[vals.notna()]
        conteos["simat_procesados"] = len(df_s_filt)

    df_m = None
    if ruta_meteo and Path(ruta_meteo).exists():
        df_m = pd.read_csv(ruta_meteo)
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


def validar_dataset(
    ruta_dataset,
    config,
    log,
    ruta_simat=None,
    ruta_meteo=None,
) -> Path:
    log.info("Iniciando validación automática de calidad del dataset integrado...")
    ruta = Path(ruta_dataset)
    if not ruta.exists():
        raise FileNotFoundError(f"No existe el archivo integrado: {ruta}")

    df = pd.read_csv(ruta)
    df["fecha_hora_utc"] = pd.to_datetime(df["fecha_hora_utc"], utc=True, errors="coerce")

    estaciones_obj = obtener_estaciones_validadas(df, config)
    contaminantes_cfg = normalizar_contaminantes(config.get("contaminantes", ["PM25", "O3"]))
    unidades_cfg = config.get("unidades", {})
    umbral_pct = float(config.get("criterios_seleccion", {}).get("umbral_cobertura_pct", 75.0))

    rango_esperado = construir_rango_utc(config)
    horas_por_est = len(rango_esperado)
    total_esperado = horas_por_est * max(len(estaciones_obj), 1)

    fechas_validas = df["fecha_hora_utc"].dropna()
    total_almacenados = len(df)
    fechas_invalidas = int(df["fecha_hora_utc"].isna().sum())

    llaves_dup = ["fecha_hora_utc", "estacion"] if "estacion" in df.columns else ["fecha_hora_utc"]
    duplicados = int(df.duplicated(subset=llaves_dup).sum())

    set_esperado = set(rango_esperado)
    fuera_periodo = [f for f in fechas_validas if f not in set_esperado]

    faltantes_por_est = {}
    if "estacion" in df.columns:
        for est in estaciones_obj:
            obs = set(
                df.loc[df["estacion"].astype(str).str.strip().str.upper() == est, "fecha_hora_utc"].dropna()
            )
            faltantes_por_est[est] = len(set_esperado - obs)
        total_faltantes_horas = sum(faltantes_por_est.values())
    else:
        total_faltantes_horas = len(set_esperado - set(fechas_validas))

    orden_ok = bool(fechas_validas.is_monotonic_increasing) if len(fechas_validas) > 1 else True
    integracion_ok = (
        fechas_invalidas == 0
        and duplicados == 0
        and len(fuera_periodo) == 0
        and total_faltantes_horas == 0
        and total_almacenados == total_esperado
        and orden_ok
    )

    cols_datos = [c for c in df.columns if c not in ["fecha_hora_utc", "estacion"]]
    rangos_fisicos = {
        "pm25": (0.0, 1000.0),
        "o3": (0.0, 600.0),
        "pm10": (0.0, 1500.0),
        "no2": (0.0, 1000.0),
        "temperatura": (-15.0, 50.0),
        "humedad": (0.0, 100.0),
        "precipitacion": (0.0, 300.0),
        "velocidad_viento": (0.0, 150.0),
    }

    conteos = conteos_fuentes(estaciones_obj, contaminantes_cfg, ruta_simat=ruta_simat, ruta_meteo=ruta_meteo)

    lineas = [
        "REPORTE DE VALIDACIÓN DEL DATASET INTEGRADO",
        "======================================================================",
        f"Estaciones integradas : {', '.join(estaciones_obj)}",
        f"Periodo (UTC)         : {rango_esperado.min()} a {rango_esperado.max()}",
        f"Integración temporal  : {'CORRECTA' if integracion_ok else 'CON OBSERVACIONES'}",
        f"Orden cronológico     : {'SÍ' if orden_ok else 'NO'}",
        "",
        "CONTEO DE REGISTROS",
        "----------------------------------------------------------------------",
        f"  - SIMAT crudos obtenidos  : {conteos['simat_obtenidos']}",
        f"  - SIMAT válidos filtrados : {conteos['simat_procesados']}",
        f"  - Meteo crudos obtenidos  : {conteos['meteo_obtenidos']}",
        f"  - Meteo válidos filtrados : {conteos['meteo_procesados']}",
        f"  - Filas finales guardadas : {total_almacenados} (esperadas: {total_esperado})",
    ]

    for est, info in conteos["por_estacion"].items():
        lineas.append(
            f"    - [{est}] SIMAT crudos={info['simat_crudo']} | Meteo crudos={info['meteo_crudo']}"
        )

    lineas.extend([
        "",
        "INTEGRIDAD TEMPORAL Y DUPLICADOS",
        "----------------------------------------------------------------------",
        f"  - Fechas inválidas        : {fechas_invalidas}",
        f"  - Duplicados ({', '.join(llaves_dup)}) : {duplicados}",
        f"  - Fuera de periodo      : {len(fuera_periodo)}",
        f"  - Horas faltantes rejilla : {total_faltantes_horas}",
        "",
        "DISPONIBILIDAD Y UNIDADES POR VARIABLE",
        "  (Los faltantes permanecen como NaN; no se imputan ceros ni se borran filas)",
        "----------------------------------------------------------------------",
    ])

    for col in cols_datos:
        unidad = unidades_cfg.get(col, "no especificada")
        disp = int(df[col].notna().sum())
        falt = int(df[col].isna().sum())
        pct = (disp / total_almacenados * 100.0) if total_almacenados > 0 else 0.0
        estado = f">={umbral_pct}%" if pct >= umbral_pct else f"<{umbral_pct}%"
        lineas.append(
            f"  * {col:<18} [{unidad:<8}]: {disp:>6} disp | {falt:>6} falt | {pct:6.2f}% ({estado})"
        )

    if "estacion" in df.columns:
        lineas.append("  Desglose por estación:")
        for est in estaciones_obj:
            sub = df[df["estacion"].astype(str).str.strip().str.upper() == est]
            n_sub = len(sub)
            for col in cols_datos:
                disp = int(sub[col].notna().sum())
                pct = (disp / n_sub * 100.0) if n_sub > 0 else 0.0
                lineas.append(f"    - [{est}] {col:<16}: {disp:>6}/{n_sub} ({pct:6.2f}%)")

    lineas.extend([
        "",
        "RANGOS FÍSICOS Y TIPOS DE DATOS",
        "----------------------------------------------------------------------",
    ])
    for col in cols_datos:
        serie_num = pd.to_numeric(df[col], errors="coerce")
        no_num = int(df[col].notna().sum() - serie_num.notna().sum())
        if col in rangos_fisicos:
            vmin, vmax = rangos_fisicos[col]
            fuera_r = int(((serie_num < vmin) | (serie_num > vmax)).sum())
            lineas.append(
                f"  * {col:<18} ({df[col].dtype}): {fuera_r} fuera de [{vmin}, {vmax}] | {no_num} no numéricos"
            )
        else:
            lineas.append(f"  * {col:<18} ({df[col].dtype}): {no_num} no numéricos")

    resumen = "\n".join(lineas)
    ruta_reporte = Path(config["rutas"]["reportes"]) / "resumen_validacion.txt"
    ruta_reporte.parent.mkdir(parents=True, exist_ok=True)
    ruta_reporte.write_text(resumen, encoding="utf-8")

    log.info(f"Resumen de validación guardado en {ruta_reporte}\n{resumen}")
    return ruta_reporte