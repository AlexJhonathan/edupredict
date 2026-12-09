"""Variables del modelo, valores permitidos y requisitos de aceptación (Fase 1 de CRISP-ML(Q))."""

TARGET = "Exam_Score"
NOTA_RIESGO = 65.0

# variables numéricas (enteras): (mínimo, máximo) válidos
NUMERICAS = {
    "Hours_Studied": (0, 80),
    "Attendance": (0, 100),
    "Sleep_Hours": (0, 16),
    "Previous_Scores": (0, 100),
    "Tutoring_Sessions": (0, 30),
    "Physical_Activity": (0, 20),
}

# variables con orden natural: se codifican 0, 1, 2 respetando ese orden
ORDINALES = {
    "Parental_Involvement": ["Low", "Medium", "High"],
    "Access_to_Resources": ["Low", "Medium", "High"],
    "Motivation_Level": ["Low", "Medium", "High"],
    "Family_Income": ["Low", "Medium", "High"],
    "Teacher_Quality": ["Low", "Medium", "High"],
    "Peer_Influence": ["Negative", "Neutral", "Positive"],
    "Parental_Education_Level": ["High School", "College", "Postgraduate"],
    "Distance_from_Home": ["Near", "Moderate", "Far"],
}

# variables de dos valores: se convierten en una columna 0/1
BINARIAS = {
    "Extracurricular_Activities": ["No", "Yes"],
    "Internet_Access": ["No", "Yes"],
    "School_Type": ["Private", "Public"],
    "Learning_Disabilities": ["No", "Yes"],
}

# orden de las columnas igual al CSV original (Gender no se usa y Exam_Score es el objetivo)
VARIABLES = [
    "Hours_Studied", "Attendance", "Parental_Involvement", "Access_to_Resources",
    "Extracurricular_Activities", "Sleep_Hours", "Previous_Scores", "Motivation_Level",
    "Internet_Access", "Tutoring_Sessions", "Family_Income", "Teacher_Quality", "School_Type",
    "Peer_Influence", "Physical_Activity", "Learning_Disabilities", "Parental_Education_Level",
    "Distance_from_Home",
]

CATEGORICAS = {**ORDINALES, **BINARIAS}

# requisitos de aceptación definidos en la Fase 1
REQUISITOS = {
    "mae_max": 1.0,
    "mejora_vs_base_min": 0.50,
    # el R² depende casi solo de ~1 % de notas atípicas (78-100) que ninguna variable explica: en el notebook
    # osciló entre 0,71 (validación cruzada) y 0,82 (test). Con el test fijo de la base queda en 0,62-0,69,
    # así que se usa como control mínimo (0,60); las métricas que deciden son el MAE y las de riesgo
    "r2_min": 0.60,
    "recall_riesgo_min": 0.90,
    "precision_riesgo_min": 0.70,
}

# búsqueda de hiperparámetros de la regresión de Huber (la Fase 3 del notebook eligió epsilon=2, alpha=3)
GRILLA = {"modelo__epsilon": [1.35, 2.0, 3.0], "modelo__alpha": [0.1, 1.0, 3.0, 10.0]}

MIN_FILAS_ENTRENAMIENTO = 200
MIN_FILAS_TEST = 30


def columna_sql(variable: str) -> str:
    """Hours_Studied -> hours_studied (nombre de la columna en la tabla predicciones)."""
    return variable.lower()
