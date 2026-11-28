"""Validación de los datos que llegan a /vehiculos.

Las reglas de cada campo están en la tabla CAMPOS: cambiar un límite es editar
una línea, y la ruta / de la API describe los campos a partir de esta misma tabla.
"""
import re
from datetime import date

from reglas import miles

# Patente chilena: formato actual ABCD12 o antiguo AB1234 (se guarda sin guiones).
PATENTE = re.compile(r"^([A-Z]{4}\d{2}|[A-Z]{2}\d{4})$")
FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
FECHA_MINIMA = date(2000, 1, 1)

CAMPOS = {
    "patente":          {"tipo": "patente",  "obligatorio": True},
    "modelo":           {"tipo": "texto",    "obligatorio": True,  "min": 2, "max": 40},
    "tipo_cliente":     {"tipo": "opcion",   "obligatorio": True,  "opciones": ("Particular", "Flota")},
    "fecha_mantencion": {"tipo": "fecha",    "obligatorio": True},
    "km_mantencion":    {"tipo": "entero",   "obligatorio": True,  "min": 0, "max": 999_999},
    "km_mensual":       {"tipo": "entero",   "obligatorio": True,  "min": 100, "max": 10_000},
    "intervalo_km":     {"tipo": "entero",   "obligatorio": False, "min": 5_000, "max": 30_000,
                         "defecto": 10_000},
    "acepta_avisos":    {"tipo": "booleano", "obligatorio": False, "defecto": False},
}


class DatoInvalido(Exception):
    """Dato que no cumple las reglas. Su mensaje se muestra tal cual al cliente (400)."""


def validar(datos, hoy, parcial=False):
    """Revisa el cuerpo de un POST o PUT (parcial=False) o de un PATCH (parcial=True).

    Devuelve un diccionario limpio (patente en mayúsculas, textos sin espacios
    sobrantes). Si algo no cumple, lanza DatoInvalido con un mensaje claro.
    """
    if not isinstance(datos, dict):
        raise DatoInvalido('El cuerpo debe ser un objeto JSON, por ejemplo {"km_mensual": 1500}')
    if "id" in datos:
        raise DatoInvalido("El id lo asigna la API: no se envía en el cuerpo")
    desconocidos = [campo for campo in datos if campo not in CAMPOS]
    if desconocidos:
        raise DatoInvalido(f"Campos no reconocidos: {', '.join(desconocidos)}. "
                           f"Campos válidos: {', '.join(CAMPOS)}")
    if parcial and not datos:
        raise DatoInvalido(f"Envíe al menos un campo para modificar: {', '.join(CAMPOS)}")
    if not parcial:
        faltan = [c for c, regla in CAMPOS.items() if regla["obligatorio"] and c not in datos]
        if faltan:
            raise DatoInvalido(f"Faltan campos obligatorios: {', '.join(faltan)}")

    limpio = {campo: revisar_campo(campo, valor, hoy) for campo, valor in datos.items()}
    if not parcial:
        # POST y PUT describen el vehículo completo: lo que no viene toma su valor por defecto.
        for campo, regla in CAMPOS.items():
            limpio.setdefault(campo, regla.get("defecto"))
    return limpio


def revisar_campo(campo, valor, hoy):
    regla = CAMPOS[campo]
    tipo = regla["tipo"]

    if tipo == "patente":
        texto = valor.upper() if isinstance(valor, str) else ""
        for separador in ("-", " ", ".", "·"):
            texto = texto.replace(separador, "")
        if not PATENTE.match(texto):
            raise DatoInvalido("'patente' debe tener formato chileno: 4 letras y 2 números "
                               "(ej. ABCD12) o 2 letras y 4 números (ej. AB1234)")
        return texto

    if tipo == "texto":
        if not isinstance(valor, str) or not valor.isprintable():
            raise DatoInvalido(f"'{campo}' debe ser un texto sin saltos de línea")
        texto = " ".join(valor.split())
        if not regla["min"] <= len(texto) <= regla["max"]:
            raise DatoInvalido(f"'{campo}' debe tener entre {regla['min']} y {regla['max']} caracteres")
        return texto

    if tipo == "opcion":
        for opcion in regla["opciones"]:
            if isinstance(valor, str) and valor.strip().lower() == opcion.lower():
                return opcion
        raise DatoInvalido(f"'{campo}' debe ser uno de: {', '.join(regla['opciones'])}")

    if tipo == "entero":
        if isinstance(valor, bool) or not isinstance(valor, int):
            raise DatoInvalido(f"'{campo}' debe ser un número entero, sin comillas ni decimales")
        if not regla["min"] <= valor <= regla["max"]:
            raise DatoInvalido(f"'{campo}' debe estar entre {miles(regla['min'])} y {miles(regla['max'])}")
        return valor

    if tipo == "booleano":
        if not isinstance(valor, bool):
            raise DatoInvalido(f"'{campo}' debe ser true o false")
        return valor

    if tipo == "fecha":
        fecha = leer_fecha(valor)
        if fecha is None:
            raise DatoInvalido(f"'{campo}' debe ser una fecha con formato AAAA-MM-DD")
        if not FECHA_MINIMA <= fecha <= hoy:
            raise DatoInvalido(f"'{campo}' debe estar entre 2000-01-01 y hoy ({hoy.isoformat()})")
        return fecha.isoformat()

    raise ValueError(f"Tipo de campo sin regla: {tipo}")   # error de programación -> 500


def leer_fecha(valor):
    """'2026-11-27' -> date. Devuelve None si no es una fecha válida."""
    if not isinstance(valor, str) or not FECHA.match(valor):
        return None
    try:
        return date.fromisoformat(valor)
    except ValueError:   # por ejemplo 2026-02-30
        return None


def describir_campos():
    """Reglas de cada campo en palabras, para mostrarlas en la ruta / de la API."""
    descripcion = {}
    for campo, regla in CAMPOS.items():
        tipo = regla["tipo"]
        if tipo == "patente":
            texto = "texto: patente chilena ABCD12 o AB1234 (única)"
        elif tipo == "texto":
            texto = f"texto de {regla['min']} a {regla['max']} caracteres"
        elif tipo == "opcion":
            texto = f"categoría: {' o '.join(regla['opciones'])}"
        elif tipo == "entero":
            texto = f"número entero de {miles(regla['min'])} a {miles(regla['max'])}"
        elif tipo == "fecha":
            texto = "fecha AAAA-MM-DD, no futura"
        else:
            texto = "true o false"
        if regla["obligatorio"]:
            texto += " · obligatorio"
        else:
            valor = regla["defecto"]
            valor = str(valor).lower() if isinstance(valor, bool) else miles(valor)
            texto += f" · opcional (por defecto {valor})"
        descripcion[campo] = texto
    return descripcion
