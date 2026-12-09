"""Pipeline, entrenamiento y evaluación del modelo (Fases 2, 3 y 4 de CRISP-ML(Q)).

Reproduce el preprocesamiento y el modelo elegidos en el notebook de ciencia de datos.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import HuberRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GridSearchCV, KFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

from .esquema import (BINARIAS, CATEGORICAS, GRILLA, MIN_FILAS_ENTRENAMIENTO, MIN_FILAS_TEST, NOTA_RIESGO,
                      NUMERICAS, ORDINALES, REQUISITOS, TARGET, VARIABLES)


# ---------------------------------------------------------------- pipeline (Fase 2)
def construir_pipeline(epsilon: float = 2.0, alpha: float = 3.0) -> Pipeline:
    """Numéricas -> estandarizadas; ordinales -> 0, 1, 2 en su orden; binarias -> 0/1; modelo Huber."""
    prep = ColumnTransformer([
        ("num", StandardScaler(), list(NUMERICAS)),
        ("ord", OrdinalEncoder(categories=list(ORDINALES.values())), list(ORDINALES)),
        ("bin", OneHotEncoder(categories=list(BINARIAS.values()), drop="first"), list(BINARIAS)),
    ])
    return Pipeline([("prep", prep), ("modelo", HuberRegressor(epsilon=epsilon, alpha=alpha, max_iter=2000))])


# ---------------------------------------------------------------- evaluación (Fase 4)
def evaluar(pipeline: Pipeline, X: pd.DataFrame, y: pd.Series, mae_base: float) -> dict:
    pred = np.clip(pipeline.predict(X), 0, 100)
    real_riesgo, marcado = y.values < NOTA_RIESGO, pred < NOTA_RIESGO
    tp = int((real_riesgo & marcado).sum())
    return {
        "mae": float(mean_absolute_error(y, pred)),
        "rmse": float(mean_squared_error(y, pred) ** 0.5),
        "r2": float(r2_score(y, pred)),
        "recall_riesgo": tp / real_riesgo.sum() if real_riesgo.sum() else 0.0,
        "precision_riesgo": tp / marcado.sum() if marcado.sum() else 0.0,
        "mae_base": float(mae_base),
    }


def verificar_requisitos(m: dict) -> list[dict]:
    mejora = 1 - m["mae"] / m["mae_base"] if m["mae_base"] else 0.0
    filas = [
        ("MAE (puntos)", m["mae"], f"<= {REQUISITOS['mae_max']}", m["mae"] <= REQUISITOS["mae_max"]),
        ("Mejora frente al modelo base", mejora, f">= {REQUISITOS['mejora_vs_base_min']:.0%}",
         mejora >= REQUISITOS["mejora_vs_base_min"]),
        ("R²", m["r2"], f">= {REQUISITOS['r2_min']}", m["r2"] >= REQUISITOS["r2_min"]),
        ("Recall de riesgo", m["recall_riesgo"], f">= {REQUISITOS['recall_riesgo_min']}",
         m["recall_riesgo"] >= REQUISITOS["recall_riesgo_min"]),
        ("Precisión de riesgo", m["precision_riesgo"], f">= {REQUISITOS['precision_riesgo_min']}",
         m["precision_riesgo"] >= REQUISITOS["precision_riesgo_min"]),
    ]
    return [{"metrica": n, "valor": round(float(v), 4), "umbral": u, "cumple": bool(c)} for n, v, u, c in filas]


# ---------------------------------------------------------------- referencia para monitoreo (Fase 6)
def distribucion_referencia(X: pd.DataFrame) -> dict:
    ref = {"numericas": {}, "categoricas": {}}
    for col in NUMERICAS:
        cortes = np.unique(np.quantile(X[col], np.linspace(0, 1, 11)))
        conteo = np.histogram(X[col], cortes)[0]
        ref["numericas"][col] = {"cortes": cortes.tolist(), "proporciones": (conteo / conteo.sum()).tolist(),
                                 "min": float(X[col].min()), "max": float(X[col].max())}
    for col, valores in CATEGORICAS.items():
        prop = X[col].value_counts(normalize=True)
        ref["categoricas"][col] = {v: float(prop.get(v, 0.0)) for v in valores}
    return ref


# ---------------------------------------------------------------- entrenamiento (Fase 3)
@dataclass
class Resultado:
    pipeline: Pipeline
    parametros: dict
    metricas: dict
    X_test: pd.DataFrame
    y_test: pd.Series
    filas_train: int
    referencia: dict
    media_transformada: list


def entrenar(df: pd.DataFrame, seed: int = 42) -> Resultado:
    """Entrena con las filas de la partición 'train' y evalúa con las de 'test'.

    df: filas reales de la base de datos con las 18 variables, Exam_Score y la columna 'particion'.
    """
    train, test = df[df["particion"] == "train"], df[df["particion"] == "test"]
    if len(df) < MIN_FILAS_ENTRENAMIENTO or len(test) < MIN_FILAS_TEST:
        raise ValueError(f"Se necesitan al menos {MIN_FILAS_ENTRENAMIENTO} filas reales "
                         f"(hay {len(df)}, {len(test)} de test). Carga más datos.")
    X_train, y_train = train[VARIABLES], train[TARGET].astype(float)
    X_test, y_test = test[VARIABLES], test[TARGET].astype(float)

    # búsqueda de hiperparámetros con validación cruzada de 5 particiones, minimizando el MAE
    busqueda = GridSearchCV(construir_pipeline(), GRILLA, scoring="neg_mean_absolute_error",
                            cv=KFold(5, shuffle=True, random_state=seed), n_jobs=-1).fit(X_train, y_train)
    pipeline = busqueda.best_estimator_
    parametros = {k.replace("modelo__", ""): float(v) for k, v in busqueda.best_params_.items()}

    # modelo base: predecir siempre el promedio de entrenamiento
    mae_base = mean_absolute_error(y_test, np.full(len(y_test), y_train.mean()))
    media = np.asarray(pipeline.named_steps["prep"].transform(X_train)).mean(axis=0)
    return Resultado(pipeline=pipeline, parametros=parametros, metricas=evaluar(pipeline, X_test, y_test, mae_base),
                     X_test=X_test, y_test=y_test, filas_train=len(X_train),
                     referencia=distribucion_referencia(X_train), media_transformada=media.ravel().tolist())
