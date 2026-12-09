"""Divide el dataset REAL en tres archivos para demostrar la carga incremental desde la interfaz.

- carga_1_inicial.csv  : 60 % de los estudiantes (primer entrenamiento)
- carga_2.csv          : 30 % nuevo + 120 filas que ya estaban en la carga 1
- carga_3.csv          : 10 % nuevo + 40 filas de la carga 1 y 20 de la carga 2

Todas las filas son reales (del dataset de Kaggle). Las filas repetidas sirven para comprobar que el
sistema detecta duplicados, y las filas con valores vacíos o fuera de rango que ya trae el dataset
original (unas 230) se reportan como inválidas.

Uso (desde la carpeta ciencia-datos):  python scripts/generar_datos_demo.py
"""
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parent.parent
df = pd.read_csv(BASE / "data" / "StudentPerformanceFactors.csv").sample(frac=1, random_state=2026)
n = len(df)
c1, c2, c3 = df.iloc[: int(n * 0.6)], df.iloc[int(n * 0.6): int(n * 0.9)], df.iloc[int(n * 0.9):]

c2 = pd.concat([c2, c1.sample(120, random_state=1)]).sample(frac=1, random_state=2)
c3 = pd.concat([c3, c1.sample(40, random_state=3), c2.sample(20, random_state=4)]).sample(frac=1, random_state=5)

salida = BASE / "data" / "cargas"
salida.mkdir(parents=True, exist_ok=True)
for nombre, parte in [("carga_1_inicial.csv", c1), ("carga_2.csv", c2), ("carga_3.csv", c3)]:
    parte.to_csv(salida / nombre, index=False)
    print(f"{nombre}: {len(parte)} filas")
