-- =============================================================
--  EduPredict - Esquema de la base de datos (SQLite)
--  Se ejecuta automáticamente al iniciar la API (app/database.py)
--  o manualmente con:  python scripts/init_db.py
--  o con la consola de SQLite:  sqlite3 storage/edupredict.db < db/schema.sql
--
--  Todo vive en la base de datos: los registros cargados desde CSV, las
--  predicciones y el propio modelo entrenado (BLOB). No se guardan archivos.
-- =============================================================

PRAGMA foreign_keys = ON;

-- Usuarios que consumen la API (docentes y administradores)
CREATE TABLE IF NOT EXISTS usuarios (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario         TEXT    NOT NULL UNIQUE,
    nombre          TEXT    NOT NULL,
    password_hash   TEXT    NOT NULL,
    rol             TEXT    NOT NULL CHECK (rol IN ('admin', 'docente')),
    activo          INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
    creado_en       TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Cada archivo CSV cargado desde la interfaz y el resultado de su validación fila por fila
CREATE TABLE IF NOT EXISTS cargas (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre_archivo      TEXT    NOT NULL,
    filas_enviadas      INTEGER NOT NULL,
    filas_cargadas      INTEGER NOT NULL,
    filas_duplicadas    INTEGER NOT NULL,
    filas_invalidas     INTEGER NOT NULL,
    detalle_invalidas   TEXT    NOT NULL DEFAULT '[]',   -- JSON: primeras filas inválidas y su motivo
    cargado_por         INTEGER NOT NULL REFERENCES usuarios(id),
    creado_en           TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Versiones del modelo: el modelo entrenado se guarda dentro de la base (BLOB) junto a sus métricas
CREATE TABLE IF NOT EXISTS modelos (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    version             TEXT    NOT NULL UNIQUE,
    algoritmo           TEXT    NOT NULL,
    hiperparametros     TEXT    NOT NULL,              -- JSON
    artefacto           BLOB    NOT NULL,              -- pipeline entrenado (joblib)
    filas_entrenamiento INTEGER NOT NULL,
    filas_test          INTEGER NOT NULL,
    mae                 REAL    NOT NULL,
    rmse                REAL    NOT NULL,
    r2                  REAL    NOT NULL,
    recall_riesgo       REAL    NOT NULL,
    precision_riesgo    REAL    NOT NULL,
    mae_base            REAL    NOT NULL,
    cumple_requisitos   INTEGER NOT NULL CHECK (cumple_requisitos IN (0, 1)),
    estado              TEXT    NOT NULL CHECK (estado IN ('activo', 'archivado', 'rechazado')),
    referencia          TEXT    NOT NULL,              -- JSON: distribución de entrenamiento para monitorear drift
    creado_en           TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Solicitudes de entrenamiento / reentrenamiento y su resultado
CREATE TABLE IF NOT EXISTS entrenamientos (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    solicitado_por      INTEGER NOT NULL REFERENCES usuarios(id),
    estado              TEXT    NOT NULL CHECK (estado IN ('pendiente', 'en_progreso', 'completado', 'fallido')),
    filas_cargadas      INTEGER NOT NULL DEFAULT 0,    -- filas reales que vinieron de los CSV
    filas_validadas     INTEGER NOT NULL DEFAULT 0,    -- predicciones con resultado real validado por un humano
    modelo_id           INTEGER REFERENCES modelos(id),
    mensaje             TEXT,
    iniciado_en         TEXT    NOT NULL DEFAULT (datetime('now')),
    finalizado_en       TEXT
);

-- Tabla central: cada fila es un estudiante.
--   origen = 'carga'      -> fila real cargada desde un CSV: resultado_real lleno, resultado_ia vacío
--   origen = 'prediccion' -> fila enviada al modelo: resultado_ia lleno; resultado_real lo llena un humano
-- Para entrenar solo se usan filas con resultado_real (cargadas + predicciones validadas).
CREATE TABLE IF NOT EXISTS predicciones (
    id                          INTEGER PRIMARY KEY AUTOINCREMENT,
    origen                      TEXT    NOT NULL CHECK (origen IN ('carga', 'prediccion')),
    carga_id                    INTEGER REFERENCES cargas(id),
    modelo_id                   INTEGER REFERENCES modelos(id),
    usuario_id                  INTEGER NOT NULL REFERENCES usuarios(id),
    codigo_estudiante           TEXT,
    hours_studied               INTEGER NOT NULL,
    attendance                  INTEGER NOT NULL,
    parental_involvement        TEXT    NOT NULL,
    access_to_resources         TEXT    NOT NULL,
    extracurricular_activities  TEXT    NOT NULL,
    sleep_hours                 INTEGER NOT NULL,
    previous_scores             INTEGER NOT NULL,
    motivation_level            TEXT    NOT NULL,
    internet_access             TEXT    NOT NULL,
    tutoring_sessions           INTEGER NOT NULL,
    family_income               TEXT    NOT NULL,
    teacher_quality             TEXT    NOT NULL,
    school_type                 TEXT    NOT NULL,
    peer_influence              TEXT    NOT NULL,
    physical_activity           INTEGER NOT NULL,
    learning_disabilities       TEXT    NOT NULL,
    parental_education_level    TEXT    NOT NULL,
    distance_from_home          TEXT    NOT NULL,
    resultado_ia                REAL CHECK (resultado_ia IS NULL OR (resultado_ia >= 0 AND resultado_ia <= 100)),
    riesgo                      INTEGER CHECK (riesgo IS NULL OR riesgo IN (0, 1)),
    resultado_real              REAL CHECK (resultado_real IS NULL OR (resultado_real >= 0 AND resultado_real <= 100)),
    validado_por                INTEGER REFERENCES usuarios(id),
    validado_en                 TEXT,
    huella                      TEXT,       -- SHA-256 de las 18 variables + resultado real: detecta duplicados
    particion                   TEXT CHECK (particion IS NULL OR particion IN ('train', 'test')),
    creado_en                   TEXT    NOT NULL DEFAULT (datetime('now')),
    CHECK ((origen = 'carga' AND resultado_real IS NOT NULL AND resultado_ia IS NULL)
        OR (origen = 'prediccion' AND resultado_ia IS NOT NULL))
);

CREATE INDEX IF NOT EXISTS idx_predicciones_huella  ON predicciones (huella);
CREATE INDEX IF NOT EXISTS idx_predicciones_origen  ON predicciones (origen);
CREATE INDEX IF NOT EXISTS idx_predicciones_fecha   ON predicciones (creado_en);
CREATE INDEX IF NOT EXISTS idx_predicciones_real    ON predicciones (resultado_real);
CREATE INDEX IF NOT EXISTS idx_modelos_estado       ON modelos (estado);
