from pathlib import Path

import pandas as pd
import requests


def obtener_estaciones_config(config: dict) -> list[dict]:
    candidatas = config.get("estaciones_candidatas")
    if isinstance(candidatas, list) and candidatas:
        return candidatas
    estacion = config.get("estacion")
    if isinstance(estacion, dict) and estacion:
        return [estacion]
    raise ValueError("No se encontraron estaciones en 'estaciones_candidatas' ni 'estacion'.")


def extraer_open_meteo(config: dict, log) -> Path:
    log.info("Consultando API histórica de Open-Meteo por estación...")
    url = "https://archive-api.open-meteo.com/v1/archive"
    estaciones = obtener_estaciones_config(config)
    tz_consulta = config.get("zonas_horarias", {}).get("salida", "UTC")

    frames = []
    for est in estaciones:
        est_id = str(est["id"]).strip().upper()
        lat = est["latitud"]
        lon = est["longitud"]

        params = {
            "latitude": lat,
            "longitude": lon,
            "start_date": config["periodo"]["fecha_inicio"],
            "end_date": config["periodo"]["fecha_fin"],
            "hourly": ",".join(config["variables_meteo"]),
            "timezone": tz_consulta,
        }

        try:
            resp = requests.get(url, params=params, timeout=45)
            log.info(f"Estación {est_id} | Respuesta Open-Meteo HTTP {resp.status_code}")
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            log.error(f"Error al consultar Open-Meteo para {est_id} ({lat}, {lon}): {exc}")
            raise

        log.info(
            f"Estación {est_id} | Coordenadas consultadas: ({lat}, {lon}) | "
            f"Celda reanálisis Open-Meteo: ({data.get('latitude')}, {data.get('longitude')})"
        )

        hourly = data.get("hourly", {})
        df_est = pd.DataFrame(
            {
                "fecha_hora_utc": pd.to_datetime(hourly["time"], utc=True),
                "estacion": est_id,
                "temperatura": hourly.get("temperature_2m"),
                "humedad": hourly.get("relative_humidity_2m"),
                "precipitacion": hourly.get("precipitation"),
                "velocidad_viento": hourly.get("wind_speed_10m"),
            }
        )
        frames.append(df_est)

    df_meteo = pd.concat(frames, ignore_index=True)
    ruta_salida = Path(config["rutas"]["raw"]) / "meteo_crudo.csv"
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    df_meteo.to_csv(ruta_salida, index=False, encoding="utf-8")
    log.info(f"Datos meteorológicos guardados en {ruta_salida} ({len(df_meteo)} registros).")
    return ruta_salida