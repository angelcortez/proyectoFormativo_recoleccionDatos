import json
import logging
from pathlib import Path

from src.simat_extractor import extraer_simat
from src.meteo_extractor import extraer_open_meteo
from src.processor import procesar_e_integrar
from src.validator import validar_dataset
from src.visualizer import generar_graficas


def preparar_directorios(rutas: dict) -> None:
    for ruta in rutas.values():
        Path(ruta).mkdir(parents=True, exist_ok=True)


def configurar_logger(ruta_logs: str) -> logging.Logger:
    log_file = Path(ruta_logs) / "ejecucion.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
        handlers=[
            logging.FileHandler(log_file, mode="w", encoding="utf-8"),
            logging.StreamHandler()
        ]
    )
    return logging.getLogger("PipelinePrincipal")


def main():
    with open("config.json", "r", encoding="utf-8") as f:
        config = json.load(f)

    preparar_directorios(config["rutas"])
    logger = configurar_logger(config["rutas"]["logs"])

    logger.info("=== INICIANDO PIPELINE AUTOMATIZADO DE CALIDAD DEL AIRE Y METEOROLOGÍA ===")
    logger.info(f"Estación configurada: {config['estacion']['nombre']} ({config['estacion']['id']})")

    try:
        # Etapa 1 y 2: Adquisición automatizada (Rol 1)
        ruta_simat = extraer_simat(config, logger)
        ruta_meteo = extraer_open_meteo(config, logger)

        # Etapa 3, 4 y 5: Procesamiento, homologación UTC e integración (Rol 2)
        ruta_dataset_final = procesar_e_integrar(ruta_simat, ruta_meteo, config, logger)

        # Etapa 6: Validación automática (Rol 2)
        validar_dataset(ruta_dataset_final, config, logger)

        # Etapa 7: Visualización de resultados (Rol 3)
        generar_graficas(ruta_dataset_final, config, logger)

        logger.info("=== PIPELINE FINALIZADO EXITOSAMENTE ===")
    except Exception as e:
        logger.exception(f"Error crítico durante la ejecución del pipeline: {e}")
        raise


if __name__ == "__main__":
    main()
