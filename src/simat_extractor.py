import io
import zipfile
from pathlib import Path
import pandas as pd
import numpy as np
import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


def crear_sesion():
    sesion = requests.Session()
    reintentos = Retry(total=4, backoff_factor=1.5, status_forcelist=[429, 500, 502, 503, 504])
    sesion.mount("http://", HTTPAdapter(max_retries=reintentos))
    sesion.mount("https://", HTTPAdapter(max_retries=reintentos))
    sesion.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    return sesion


def extraer_simat(config, log):
    log.info("Descargando datos históricos de calidad del aire (SIMAT)...")
    estacion_id = config["estacion"]["id"].strip().upper()
    anios = config["periodo"]["anios"]
    contaminantes = [c.strip().upper() for c in config["contaminantes"]]
    ruta_salida = Path(config["rutas"]["raw"]) / "simat_crudo.csv"

    sesion = crear_sesion()
    url_portal = "http://www.aire.cdmx.gob.mx/default.php?opc=%27aKBhnmI=%27"

    prefijos = {
        "PM2.5": "pm25",
        "PM10": "pm10",
        "O3": "o3",
        "NO2": "no2",
        "SO2": "so2",
        "CO": "co"
    }

    # Revisamos si el portal responde y listamos los enlaces disponibles
    try:
        resp = sesion.get(url_portal, timeout=30)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        enlaces = [a.get("href", "") for a in soup.find_all("a", href=True)]
        log.info(f"Portal SIMAT accesible ({len(enlaces)} enlaces encontrados).")
    except Exception as e:
        log.warning(f"No se pudo leer el índice HTML del portal ({e}), probando rutas directas de descarga.")

    lista_dfs = []

    for anio in anios:
        for cont in contaminantes:
            pref = prefijos.get(cont, cont.lower().replace(".", ""))
            urls_prueba = [
                f"http://www.aire.cdmx.gob.mx/descargas/datos/horarios/{pref}_{anio}.xls",
                f"http://www.aire.cdmx.gob.mx/descargas/datos/horarios/{pref}_{anio}.xlsx",
                f"http://www.aire.cdmx.gob.mx/descargas/datos/horarios/{anio}{pref.upper()}.zip",
                f"http://www.aire.cdmx.gob.mx/estadisticas-consultas/concentraciones/respuesta.php?qtipo=HORARIOS&parametro={pref}&anio={anio}&qtipo2=1"
            ]

            df_anio = None
            for url in urls_prueba:
                try:
                    log.info(f"Buscando {cont} {anio} en {url}")
                    r = sesion.get(url, timeout=40)
                    if r.status_code == 200 and len(r.content) > 1024:
                        if url.endswith(".zip"):
                            with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
                                archivo_xls = [n for n in zf.namelist() if n.endswith((".xls", ".xlsx"))][0]
                                df_anio = pd.read_excel(zf.open(archivo_xls))
                        else:
                            df_anio = pd.read_excel(io.BytesIO(r.content))
                        log.info(f"Descarga exitosa: {cont} ({anio})")
                        break
                except Exception:
                    continue

            if df_anio is None:
                log.error(f"No se pudo obtener el archivo de {cont} para {anio}.")
                continue

            df_anio.columns = [str(c).strip().upper() for c in df_anio.columns]
            if estacion_id not in df_anio.columns:
                log.warning(f"La estación {estacion_id} no viene en la tabla de {cont} {anio}.")
                continue

            col_fecha = next((c for c in df_anio.columns if "FECHA" in c), None)
            col_hora = next((c for c in df_anio.columns if "HORA" in c), None)

            if col_fecha and col_hora:
                temp = df_anio[[col_fecha, col_hora, estacion_id]].copy()
                temp.columns = ["fecha", "hora", "valor"]
                # SIMAT maneja horas del 1 al 24 (la hora 24 pasa a ser las 00:00 del día siguiente)
                temp["fecha"] = pd.to_datetime(temp["fecha"])
                temp["hora_num"] = pd.to_numeric(temp["hora"], errors="coerce")
                temp["fecha_hora_local"] = temp["fecha"] + pd.to_timedelta(temp["hora_num"], unit="h")
                temp["estacion"] = estacion_id
                temp["contaminante"] = cont
                # En SIMAT los datos nulos o inválidos se marcan como -99
                temp["valor"] = pd.to_numeric(temp["valor"], errors="coerce").replace(-99, np.nan)
                lista_dfs.append(temp[["fecha_hora_local", "estacion", "contaminante", "valor"]])

    if not lista_dfs:
        raise RuntimeError("No se descargó ningún registro válido del SIMAT.")

    df_final = pd.concat(lista_dfs, ignore_index=True)
    df_final.to_csv(ruta_salida, index=False, encoding="utf-8")
    log.info(f"Datos crudos de SIMAT guardados en {ruta_salida} ({len(df_final)} registros).")
    return ruta_salida
