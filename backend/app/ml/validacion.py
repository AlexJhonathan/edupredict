"""Validación fila por fila de los CSV, huella para detectar duplicados y partición train/test.

Una fila es válida solo si tiene las 18 variables y Exam_Score, cada valor con el tipo,
el rango o la categoría permitidos. Las filas incompletas no se imputan: se rechazan y se cuentan.
"""
import hashlib

from .esquema import CATEGORICAS, NUMERICAS, TARGET, VARIABLES

COLUMNAS_REQUERIDAS = VARIABLES + [TARGET]


def _entero(texto: str):
    """'12' o '12.0' -> 12. Devuelve None si no es un número entero."""
    try:
        valor = float(texto)
    except (TypeError, ValueError):
        return None
    return int(valor) if valor.is_integer() else None


def validar_fila(fila: dict, exigir_objetivo: bool = True) -> tuple[dict | None, str | None]:
    """Devuelve (fila_normalizada, None) si es válida, o (None, motivo) si no lo es."""
    limpia = {}
    for col in VARIABLES:
        texto = str(fila.get(col, "") or "").strip()
        if texto == "":
            return None, f"{col} está vacío"
        if col in NUMERICAS:
            valor = _entero(texto)
            lo, hi = NUMERICAS[col]
            if valor is None:
                return None, f"{col} = '{texto}' no es un número entero"
            if not lo <= valor <= hi:
                return None, f"{col} = {valor} está fuera del rango {lo}-{hi}"
            limpia[col] = valor
        else:
            if texto not in CATEGORICAS[col]:
                return None, f"{col} = '{texto}' no es un valor permitido"
            limpia[col] = texto
    if exigir_objetivo:
        texto = str(fila.get(TARGET, "") or "").strip()
        try:
            nota = float(texto)
        except ValueError:
            return None, f"{TARGET} = '{texto}' no es un número" if texto else f"{TARGET} está vacío"
        if not 0 <= nota <= 100:
            return None, f"{TARGET} = {nota:g} está fuera del rango 0-100"
        limpia[TARGET] = nota
    return limpia, None


def huella(fila: dict, resultado_real: float) -> str:
    """Identificador de una fila real: las 18 variables más la nota. Dos filas iguales tienen la misma huella."""
    partes = [str(fila[v]) for v in VARIABLES] + [f"{float(resultado_real):.2f}"]
    return hashlib.sha256("|".join(partes).encode()).hexdigest()


def particion(huella_fila: str) -> str:
    """Asigna cada fila real, para siempre, a entrenamiento (80 %) o test (20 %).

    Como depende solo de la huella, una fila nunca cambia de grupo: ningún modelo entrena
    con las filas de test y todas las versiones se pueden comparar en el mismo test.
    """
    return "test" if int(huella_fila[:8], 16) % 5 == 0 else "train"
