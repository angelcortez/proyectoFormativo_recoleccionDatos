import json
import logging
from pathlib import Path

from src.meteo_extractor import extraer_open_meteo
from src.processor import procesar_e_integrar
from src.simat_extractor import extraer_simat
from src.validator import validar_dataset
from src.visualizer import generar_graficas


def crear_carpetas(rutas: dict) -> None:
    for ruta in rutas.values():
        Path(ruta).mkdir(parents=True, exist_ok=True)


def iniciar_log(carpeta_logs: str | Path) -> logging.Logger:
    archivo_log = Path(carpeta_logs) / "ejecucion.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
        handlers=[
            logging.FileHandler(archivo_log, mode="w", encoding="utf-8"),
            logging.StreamHandler(),
        ],
        force=True,
    )
    return logging.getLogger("pipeline")


def main() -> None:
    ruta_config = Path(__file__).resolve().parent / "config.json"
    with open(ruta_config, "r", encoding="utf-8") as f:
        config = json.load(f)

    crear_carpetas(config["rutas"])
    log = iniciar_log(config["rutas"]["logs"])

    candidatas = (
        config.get("estaciones_candidatas")
        or ([config["estacion"]] if "estacion" in config else [])
    )
    ids_texto = ", ".join(str(e["id"]).strip().upper() for e in candidatas)
    log.info(f"Iniciando pipeline automatizado para estaciones candidatas: [{ids_texto}]...")

    try:
        csv_simat = extraer_simat(config, log)
        csv_meteo = extraer_open_meteo(config, log)
        csv_final = procesar_e_integrar(csv_simat, csv_meteo, config, log)
        validar_dataset(csv_final, config, log, ruta_simat=csv_simat, ruta_meteo=csv_meteo)
        generar_graficas(csv_final, config, log)

        log.info("Pipeline completado exitosamente.")
    except Exception as exc:
        log.exception(f"Se detuvo la ejecución por un error: {exc}")
        raise


if __name__ == "__main__":
    main()