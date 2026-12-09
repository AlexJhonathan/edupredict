# Ciencia de datos · Fases 1 a 4 de CRISP-ML(Q)

Entrenamiento y validación del modelo que luego expone el servicio de IA.

- [`Proyecto_Final_CRISP_MLQ.ipynb`](Proyecto_Final_CRISP_MLQ.ipynb): notebook ejecutado con las fases
  1 (negocio y datos), 2 (ingeniería de datos), 3 (ingeniería del modelo) y 4 (evaluación y QA).
- `data/StudentPerformanceFactors.csv`: dataset de [Kaggle](https://www.kaggle.com/datasets/lainguyn123/student-performance-factors).
- `artefactos/`: figuras, datos versionados con su hash, modelo v1, metadatos, Model Card y contrato de entrada de la API.
- `data/cargas/`: el dataset real dividido 60 / 30 / 10 para demostrar las cargas desde la interfaz
  (se generan con `python scripts/generar_datos_demo.py`; no hay datos inventados):

  | Archivo | Filas | Contenido |
  |---|---|---|
  | `carga_1_inicial.csv` | 3.964 | 60 % del dataset (primera carga y primer entrenamiento) |
  | `carga_2.csv` | 2.102 | 30 % del dataset + 120 filas repetidas de la carga 1 |
  | `carga_3.csv` | 721 | 10 % del dataset + 40 filas de la carga 1 y 20 de la carga 2 |

  Las filas inválidas son las que ya trae el dataset original (valores vacíos en `Teacher_Quality`,
  `Parental_Education_Level` o `Distance_from_Home`, y una nota de 101): la API las rechaza y las cuenta.
  Las filas repetidas se detectan como duplicadas (una repetida que además es inválida se cuenta como inválida).

## Ejecutar el notebook

```bash
pip install -r requirements.txt
jupyter notebook Proyecto_Final_CRISP_MLQ.ipynb
```

## Resumen

| Decisión | Detalle |
|---|---|
| Objetivo | Estimar la nota del examen y marcar en riesgo a quien tenga menos de 65 |
| Métrica principal | MAE (en puntos de nota), más RMSE, R², recall y precisión de riesgo |
| Limpieza | Se elimina 1 nota de 101; faltantes imputados con la moda; `Gender` fuera del modelo |
| Modelo | Regresión de Huber (`epsilon = 2`, `alpha = 3`), mejor que lineal, árboles y boosting |
| Test | MAE 0,376 · R² 0,819 · recall de riesgo 1,00 · precisión de riesgo 0,81 |

**Diferencia con el servicio (versión 2.0).** En el notebook los faltantes se imputan porque se trabaja con un
dataset cerrado. En el servicio, los datos llegan por cargas y la regla es más estricta: una fila incompleta se
**rechaza** (no se inventa un valor). Además, el servicio vuelve a buscar los hiperparámetros con validación
cruzada en cada entrenamiento y usa una partición de test fija por fila, por eso sus métricas no son
idénticas a las del notebook.
