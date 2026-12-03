Proyecto formativo: Sistema automatizado de recolección e integración de datos de
calidad del aire y meteorología

Requisitos:
- Python 3.10 o superior
- Conexión a internet para descargar registros del SIMAT y consultar Open-Meteo

Instalación:
1. Abrir la terminal en la carpeta raíz del proyecto.
2. Crear y activar el entorno virtual:
   python -m venv venv
   venv\Scripts\activate      (en Windows)
   source venv/bin/activate   (en Linux/Mac)
3. Instalar dependencias:
   pip install -r requirements.txt

Configuración:
Edite config.json para ajustar:
- estaciones_candidatas (id, nombre, latitud, longitud)
- criterios_seleccion (min_estaciones, min_contaminantes, umbral_cobertura_pct)
- periodo (fecha_inicio, fecha_fin, anios)
- contaminantes y variables_meteo
- unidades y zonas_horarias (salida en UTC)

Ejecución desde cero (reproducible sin descargas manuales):
python main.py

Archivos generados automáticamente en output/:
- output/logs/ejecucion.log
- output/raw/simat_crudo.csv
- output/raw/meteo_crudo.csv
- output/processed/dataset_final_integrado.csv
- output/reportes/evaluacion_estaciones.csv
- output/reportes/resumen_validacion.txt
- output/graficas/01_evolucion_temporal_<ESTACION>.png
- output/graficas/02_dispersion_clima_<ESTACION>.png