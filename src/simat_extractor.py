import io
import zipfile
from pathlib import Path
import pandas as pd
import numpy as np
import requests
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
    base_url = "http://www.aire.cdmx.gob.mx/descargas/Opendata/Bases_publicas/RAMA"

    prefijos = {
        "PM2.5": "PM25",
        "PM10": "PM10",
        "O3": "O3",
        "NO2": "NO2",
        "SO2": "SO2",
        "CO": "CO",
        "NOX": "NOX",
        "NO": "NO"
    }

    lista_dfs = []

    for anio in anios:
        anio_corto = str(anio)[-2:]
        url_zip = f"{base_url}/{anio_corto}RAMA.zip"

        try:
            log.info(f"Descargando paquete anual {anio} desde {url_zip}")
            r = sesion.get(url_zip, timeout=60)
            r.raise_for_status()
        except Exception as e:
            log.error(f"No se pudo descargar {url_zip}: {e}")
            continue

        with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
            archivos_en_zip = zf.namelist()

            for cont in contaminantes:
                pref = prefijos.get(cont, cont.replace(".", ""))
                nombre_esperado = f"{anio}{pref}.xls"
                archivo_xls = next(
                    (n for n in archivos_en_zip if n.upper().endswith(nombre_esperado.upper())),
                    None
                )

                if not archivo_xls:
                    log.error(f"No se encontró {nombre_esperado} dentro de {anio_corto}RAMA.zip.")
                    continue

                try:
                    df_anio = pd.read_excel(zf.open(archivo_xls))
                    log.info(f"Archivo leído correctamente: {archivo_xls}")
                except Exception as e:
                    log.error(f"Error al leer {archivo_xls}: {e}")
                    continue

                df_anio.columns = [str(c).strip().upper() for c in df_anio.columns]
                if estacion_id not in df_anio.columns:
                    log.warning(f"La estación {estacion_id} no viene en {archivo_xls}.")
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