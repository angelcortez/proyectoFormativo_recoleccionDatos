from pathlib import Path
import pandas as pd
import requests


def extraer_open_meteo(config, log):
    log.info("Consultando API histórica de Open-Meteo...")
    url = "https://archive-api.open-meteo.com/v1/archive"

    params = {
        "latitude": config["estacion"]["latitud"],
        "longitude": config["estacion"]["longitud"],
        "start_date": config["periodo"]["fecha_inicio"],
        "end_date": config["periodo"]["fecha_fin"],
        "hourly": ",".join(config["variables_meteo"]),
        "timezone": "UTC"
    }

    resp = requests.get(url, params=params, timeout=45)
    log.info(f"Respuesta Open-Meteo HTTP {resp.status_code}")
    resp.raise_for_status()

    data = resp.json()
    log.info(
        f"Coordenadas enviadas: ({params['latitude']}, {params['longitude']}) | "
        f"Celda asignada por Open-Meteo: ({data.get('latitude')}, {data.get('longitude')})"
    )

    hourly = data.get("hourly", {})
    df_meteo = pd.DataFrame({
        "fecha_hora_utc": pd.to_datetime(hourly["time"], utc=True),
        "temperatura": hourly["temperature_2m"],
        "humedad": hourly["relative_humidity_2m"],
        "precipitacion": hourly["precipitation"],
        "velocidad_viento": hourly["wind_speed_10m"]
    })

    ruta_salida = Path(config["rutas"]["raw"]) / "meteo_crudo.csv"
    df_meteo.to_csv(ruta_salida, index=False, encoding="utf-8")
    log.info(f"Datos meteorológicos guardados en {ruta_salida} ({len(df_meteo)} registros).")
    return ruta_salida
