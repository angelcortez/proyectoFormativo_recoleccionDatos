================================================================================
PROYECTO FORMATIVO: SISTEMA AUTOMATIZADO DE RECOLECCIÓN E INTEGRACIÓN DE DATOS
DE CALIDAD DEL AIRE (SIMAT CDMX) Y METEOROLOGÍA (OPEN-METEO)
================================================================================

1. REQUISITOS PREVIOS
   - Python 3.10 o superior
   - Conexión a internet activa para consultar SIMAT y Open-Meteo

2. INSTALACIÓN DEL ENTORNO
   Desde la carpeta raíz del proyecto (pipeline_aire_cdmx):

   python -m venv venv
   # En Windows:
   venv\Scripts\activate
   # En Linux/Mac:
   source venv/bin/activate

   pip install -r requirements.txt

3. CONFIGURACIÓN
   Edite el archivo config.json para modificar la estación (id, nombre, latitud,
   longitud), el periodo de consulta o los contaminantes sin alterar el código.

4. EJECUCIÓN DEL PIPELINE COMPLETO
   python main.py

5. SALIDAS GENERADAS AUTOMÁTICAMENTE (carpeta output/)
   - output/logs/ejecucion.log              -> Bitácora detallada de ejecución
   - output/raw/simat_crudo.csv             -> Registros crudos extraídos de SIMAT
   - output/raw/meteo_crudo.csv             -> Registros crudos de Open-Meteo
   - output/processed/dataset_final_integrado.csv -> Dataset final homologado (UTC)
   - output/reportes/resumen_validacion.txt -> Reporte automático de calidad
   - output/graficas/01_evolucion_temporal.png
   - output/graficas/02_dispersion_clima.png
