Proyecto formativo: Sistema automatizado de recolección e integración de datos de 
calidad del aire y meteorología

Requisitos:
- Python 3.10 o superior
- Conexión a internet para descargar los registros del SIMAT y consultar Open-Meteo

Instalación:
1. Abrir la terminal en la carpeta raíz del proyecto (pipeline_aire_cdmx)
2. Crear y activar el entorno virtual:
   python -m venv venv
   venv\Scripts\activate      (en Windows)
   source venv/bin/activate   (en Linux/Mac)
3. Instalar dependencias:
   pip install -r requirements.txt

Configuración:
Si se desea cambiar la estación (clave, nombre, latitud, longitud), los años o 
los contaminantes, basta con editar el archivo config.json sin modificar el código 
en Python.

Ejecución:
python main.py

Archivos que genera el programa (dentro de output/):
- output/logs/ejecucion.log
- output/raw/simat_crudo.csv
- output/raw/meteo_crudo.csv
- output/processed/dataset_final_integrado.csv
- output/reportes/resumen_validacion.txt
- output/graficas/01_evolucion_temporal.png
- output/graficas/02_dispersion_clima.png
