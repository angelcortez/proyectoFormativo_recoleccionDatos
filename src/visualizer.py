from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from src.processor import normalizar_contaminantes


def generar_graficas(ruta_dataset, config, log) -> None:
    log.info("Generando gráficas de resultados por estación...")
    df = pd.read_csv(ruta_dataset)
    df["fecha_hora_utc"] = pd.to_datetime(df["fecha_hora_utc"], utc=True, errors="coerce")
    df = df.dropna(subset=["fecha_hora_utc"])

    carpeta_graficas = Path(config["rutas"]["graficas"])
    carpeta_graficas.mkdir(parents=True, exist_ok=True)

    contaminantes = normalizar_contaminantes(config.get("contaminantes", ["PM25", "O3"]))
    cont1 = contaminantes[0]
    cont2 = contaminantes[1] if len(contaminantes) > 1 else contaminantes[0]

    unidades_cfg = config.get("unidades", {})
    u1 = unidades_cfg.get(cont1, "")
    u2 = unidades_cfg.get(cont2, "")
    u_temp = unidades_cfg.get("temperatura", "°C")

    estaciones = (
        sorted(df["estacion"].astype(str).str.strip().str.upper().unique().tolist())
        if "estacion" in df.columns
        else ["ESTACION"]
    )

    for est in estaciones:
        df_est = df[df["estacion"].astype(str).str.strip().str.upper() == est] if "estacion" in df.columns else df

        # Gráfica 1: Evolución temporal (promedio diario)
        if cont1 in df_est.columns:
            serie_diaria = df_est.set_index("fecha_hora_utc")[cont1].resample("D").mean().dropna()
            plt.figure(figsize=(11, 5))
            plt.plot(serie_diaria.index, serie_diaria.values, color="#1f5a8a", linewidth=1.1)
            plt.title(f"Evolución temporal diaria de {cont1.upper()} — Estación {est}")
            plt.xlabel("Fecha (UTC)")
            plt.ylabel(f"Concentración promedio diaria de {cont1.upper()} ({u1})")
            plt.grid(True, linestyle="--", alpha=0.4)
            plt.tight_layout()
            g1 = carpeta_graficas / f"01_evolucion_temporal_{est}.png"
            plt.savefig(g1, dpi=300)
            plt.close()
            log.info(f"Gráfica guardada: {g1}")

        # Gráfica 2: Dispersión entre variable meteorológica y contaminante
        if "temperatura" in df_est.columns and cont2 in df_est.columns:
            pares = df_est[["temperatura", cont2]].dropna()
            plt.figure(figsize=(8, 5.5))
            plt.scatter(pares["temperatura"], pares[cont2], alpha=0.25, s=10, color="#c85200")
            plt.title(f"Temperatura vs. {cont2.upper()} — Estación {est}")
            plt.xlabel(f"Temperatura del aire a 2 m ({u_temp})")
            plt.ylabel(f"Concentración horaria de {cont2.upper()} ({u2})")
            plt.grid(True, linestyle="--", alpha=0.4)
            plt.tight_layout()
            g2 = carpeta_graficas / f"02_dispersion_clima_{est}.png"
            plt.savefig(g2, dpi=300)
            plt.close()
            log.info(f"Gráfica guardada: {g2}")