import io
import zipfile
from pathlib import Path
import numpy as np
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


def crear_sesion() -> requests.Session:
    sesion = requests.Session()
    reintentos = Retry(
        total=4,
        backoff_factor=1.5,
        status_forcelist=[429, 500, 502, 503, 504],
    )
    sesion.mount("http://", HTTPAdapter(max_retries=reintentos))
    sesion.mount("https://", HTTPAdapter(max_retries=reintentos))
    sesion.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    return sesion


def obtener_estaciones_config(config: dict) -> list[dict]:
    candidatas = config.get("estaciones_candidatas")
    if isinstance(candidatas, list) and candidatas:
        return candidatas
    estacion = config.get("estacion")
    if isinstance(estacion, dict) and estacion:
        return [estacion]
    raise ValueError("No se encontraron estaciones en 'estaciones_candidatas' ni 'estacion'.")


def extraer_simat(config: dict, log) -> Path:
    log.info("Descargando datos históricos de calidad del aire (SIMAT)...")
    estaciones = obtener_estaciones_config(config)
    ids_estaciones = [str(e["id"]).strip().upper() for e in estaciones]
    anios = config["periodo"]["anios"]
    contaminantes_cfg = [str(c).strip().upper() for c in config["contaminantes"]]

    ruta_salida = Path(config["rutas"]["raw"]) / "simat_crudo.csv"
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)

    sesion = crear_sesion()
    base_url = "http://www.aire.cdmx.gob.mx/descargas/Opendata/Bases_publicas/RAMA"

    prefijos = {
        "PM25": "PM25",
        "PM2.5": "PM25",
        "PM10": "PM10",
        "O3": "O3",
        "NO2": "NO2",
        "SO2": "SO2",
        "CO": "CO",
        "NOX": "NOX",
        "NO": "NO",
    }
    canon_cont = {
        "PM25": "pm25",
        "PM2.5": "pm25",
        "PM10": "pm10",
        "O3": "o3",
        "NO2": "no2",
        "SO2": "so2",
        "CO": "co",
        "NOX": "nox",
        "NO": "no",
    }

    lista_dfs = []

    for anio in anios:
        anio_corto = str(anio)[-2:]
        url_zip = f"{base_url}/{anio_corto}RAMA.zip"

        try:
            log.info(f"Descargando paquete anual {anio} desde {url_zip}")
            resp = sesion.get(url_zip, timeout=60)
            resp.raise_for_status()
        except Exception as exc:
            log.error(f"No se pudo descargar {url_zip}: {exc}")
            continue

        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            archivos_en_zip = zf.namelist()

            for cont in contaminantes_cfg:
                pref = prefijos.get(cont, cont.replace(".", ""))
                nombre_esperado = f"{anio}{pref}.xls"
                archivo_xls = next(
                    (n for n in archivos_en_zip if n.upper().endswith(nombre_esperado.upper())),
                    None,
                )

                if not archivo_xls:
                    log.warning(f"No se encontró {nombre_esperado} dentro de {anio_corto}RAMA.zip.")
                    continue

                try:
                    df_anio = pd.read_excel(zf.open(archivo_xls))
                    log.info(f"Archivo leído correctamente: {archivo_xls}")
                except Exception as exc:
                    log.error(f"Error al leer {archivo_xls}: {exc}")
                    continue

                df_anio.columns = [str(c).strip().upper() for c in df_anio.columns]
                col_fecha = next((c for c in df_anio.columns if "FECHA" in c), None)
                col_hora = next((c for c in df_anio.columns if "HORA" in c), None)

                if not col_fecha or not col_hora:
                    log.warning(f"Columnas FECHA/HORA no encontradas en {archivo_xls}.")
                    continue

                estaciones_presentes = [est_id for est_id in ids_estaciones if est_id in df_anio.columns]
                if not estaciones_presentes:
                    log.warning(f"Ninguna estación de {ids_estaciones} aparece en {archivo_xls}.")
                    continue

                base_fechas = pd.to_datetime(df_anio[col_fecha], errors="coerce")
                horas_num = pd.to_numeric(df_anio[col_hora], errors="coerce")
                # En SIMAT las horas suelen codificarse de 1 a 24
                fechas_locales = base_fechas + pd.to_timedelta(horas_num, unit="h")

                for est_id in estaciones_presentes:
                    valores = pd.to_numeric(df_anio[est_id], errors="coerce").replace(-99, np.nan)
                    temp = pd.DataFrame(
                        {
                            "fecha_hora_local": fechas_locales,
                            "estacion": est_id,
                            "contaminante": canon_cont.get(cont, cont.lower()),
                            "valor": valores,
                        }
                    )
                    lista_dfs.append(temp)

    if not lista_dfs:
        raise RuntimeError("No se extrajo ningún registro válido del SIMAT.")

    df_final = pd.concat(lista_dfs, ignore_index=True)
    df_final.to_csv(ruta_salida, index=False, encoding="utf-8")
    log.info(f"Datos crudos de SIMAT guardados en {ruta_salida} ({len(df_final)} registros).")
    return ruta_salida