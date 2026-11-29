import json
import logging
from pathlib import Path

from src.simat_extractor import extraer_simat
from src.meteo_extractor import extraer_open_meteo
from src.processor import procesar_e_integrar
from src.validator import validar_dataset
from src.visualizer import generar_graficas


def crear_carpetas(rutas):
    for ruta in rutas.values():
        Path(ruta).mkdir(parents=True, exist_ok=True)


def iniciar_log(carpeta_logs):
    archivo_log = Path(carpeta_logs) / "ejecucion.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
        handlers=[
            logging.FileHandler(archivo_log, mode="w", encoding="utf-8"),
            logging.StreamHandler()
        ]
    )
    return logging.getLogger("pipeline")


def main():
    with open("config.json", "r", encoding="utf-8") as f:
        config = json.load(f)

    crear_carpetas(config["rutas"])
    log = iniciar_log(config["rutas"]["logs"])

    estacion = config["estacion"]
    log.info(f"Iniciando pipeline para la estación {estacion['nombre']} ({estacion['id']})...")

    try:
        csv_simat = extraer_simat(config, log)
        csv_meteo = extraer_open_meteo(config, log)

        csv_final = procesar_e_integrar(csv_simat, csv_meteo, config, log)
        validar_dataset(csv_final, config, log)
        generar_graficas(csv_final, config, log)

        log.info("Listo, el pipeline terminó sin errores.")
    except Exception as e:
        log.exception(f"Se detuvo la ejecución por un error: {e}")
        raise


if __name__ == "__main__":
    main()
