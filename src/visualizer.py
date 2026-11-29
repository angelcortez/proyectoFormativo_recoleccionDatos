from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt


def generar_graficas(ruta_dataset, config, log):
    log.info("Generando gráficas de resultados...")
    df = pd.read_csv(ruta_dataset)
    df["fecha_hora_utc"] = pd.to_datetime(df["fecha_hora_utc"], utc=True)

    estacion = config["estacion"]["nombre"]
    carpeta_graficas = Path(config["rutas"]["graficas"])

    cols_cont = [c.lower().replace(".", "") for c in config["contaminantes"]]
    cont1 = cols_cont[0]
    cont2 = cols_cont[1] if len(cols_cont) > 1 else cont1

    # Gráfica 1: Serie de tiempo con promedio diario para visualizar mejor los 3 años
    serie_diaria = df.set_index("fecha_hora_utc")[cont1].resample("D").mean()

    plt.figure(figsize=(11, 5))
    plt.plot(serie_diaria.index, serie_diaria.values, color="#2b5c8f", linewidth=1.1)
    plt.title(f"Promedio diario de {cont1.upper()} en estación {estacion}")
    plt.xlabel("Fecha (UTC)")
    plt.ylabel(f"Concentración {cont1.upper()}")
    plt.grid(True, linestyle="--", alpha=0.4)
    plt.tight_layout()
    g1 = carpeta_graficas / "01_evolucion_temporal.png"
    plt.savefig(g1, dpi=300)
    plt.close()

    # Gráfica 2: Dispersión entre temperatura y el segundo contaminante
    plt.figure(figsize=(8, 5.5))
    plt.scatter(df["temperatura"], df[cont2], alpha=0.25, s=10, color="#c85200")
    plt.title(f"Temperatura vs {cont2.upper()} en estación {estacion}")
    plt.xlabel("Temperatura a 2 m (°C)")
    plt.ylabel(f"Concentración horaria {cont2.upper()}")
    plt.grid(True, linestyle="--", alpha=0.4)
    plt.tight_layout()
    g2 = carpeta_graficas / "02_dispersion_clima.png"
    plt.savefig(g2, dpi=300)
    plt.close()

    log.info(f"Gráficas guardadas en {g1} y {g2}")
