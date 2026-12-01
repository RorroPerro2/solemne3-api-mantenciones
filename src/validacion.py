# Validacion de los datos que recibe la API en /vehiculos

from datetime import date

CAMPOS_VALIDOS = [
    "patente",
    "modelo",
    "tipo_cliente",
    "fecha_mantencion",
    "km_mantencion",
    "km_mensual",
    "intervalo_km",
    "acepta_avisos",
]

CAMPOS_OBLIGATORIOS = [
    "patente",
    "modelo",
    "tipo_cliente",
    "fecha_mantencion",
    "km_mantencion",
    "km_mensual",
]

TIPOS_CLIENTE = ["Particular", "Flota"]
LETRAS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
DIGITOS = "0123456789"
FECHA_MINIMA = date(2000, 1, 1)


def leer_fecha(texto):
    """Convierte 'AAAA-MM-DD' a date, o devuelve None si no es valida."""
    if not isinstance(texto, str) or len(texto) != 10:
        return None
    if texto[4] != "-" or texto[7] != "-":
        return None
    try:
        return date.fromisoformat(texto)
    except ValueError:
        return None


def limpiar_patente(valor):
    if not isinstance(valor, str):
        return None
    texto = valor.upper().replace("-", "").replace(" ", "").replace(".", "")
    if len(texto) != 6:
        return None

    # Formato actual: 4 letras y 2 numeros (ABCD12)
    formato_nuevo = (
        all(c in LETRAS for c in texto[:4]) and all(c in DIGITOS for c in texto[4:])
    )
    # Formato antiguo: 2 letras y 4 numeros (AB1234)
    formato_antiguo = (
        all(c in LETRAS for c in texto[:2]) and all(c in DIGITOS for c in texto[2:])
    )

    if formato_nuevo or formato_antiguo:
        return texto
    return None


def normalizar_tipo_cliente(valor):
    if not isinstance(valor, str):
        return None
    texto = valor.strip().lower()
    if texto == "particular":
        return "Particular"
    if texto == "flota":
        return "Flota"
    return None


def validar_entero(valor, nombre, minimo, maximo):
    if isinstance(valor, bool) or not isinstance(valor, int):
        return None, f"'{nombre}' debe ser un número entero, sin comillas ni decimales"
    if valor < minimo or valor > maximo:
        min_txt = f"{minimo:,}".replace(",", ".")
        max_txt = f"{maximo:,}".replace(",", ".")
        return None, f"'{nombre}' debe estar entre {min_txt} y {max_txt}"
    return valor, None


def validar_vehiculo(datos, hoy, parcial=False):
    """Valida el cuerpo JSON de POST/PUT (parcial=False) o PATCH (parcial=True).
    Devuelve (datos_limpios, None) o (None, mensaje_error).
    """
    if not isinstance(datos, dict):
        return None, 'El cuerpo debe ser un objeto JSON, por ejemplo {"km_mensual": 1500}'

    if "id" in datos:
        return None, "El id lo asigna la API, no se envía en el cuerpo"

    desconocidos = []
    for clave in datos:
        if clave not in CAMPOS_VALIDOS:
            desconocidos.append(clave)
    if len(desconocidos) > 0:
        return None, (
            f"Campos no reconocidos: {', '.join(desconocidos)}. "
            f"Campos válidos: {', '.join(CAMPOS_VALIDOS)}"
        )

    if parcial and len(datos) == 0:
        return None, f"Envía al menos un campo para modificar: {', '.join(CAMPOS_VALIDOS)}"

    if not parcial:
        faltan = []
        for campo in CAMPOS_OBLIGATORIOS:
            if campo not in datos:
                faltan.append(campo)
        if len(faltan) > 0:
            return None, f"Faltan campos obligatorios: {', '.join(faltan)}"

    limpio = {}

    if "patente" in datos:
        pat = limpiar_patente(datos["patente"])
        if pat is None:
            return None, "'patente' debe tener formato chileno: ABCD12 o AB1234"
        limpio["patente"] = pat

    if "modelo" in datos:
        val = datos["modelo"]
        if not isinstance(val, str) or "\n" in val or "\r" in val:
            return None, "'modelo' debe ser un texto sin saltos de línea"
        modelo = " ".join(val.split())
        if len(modelo) < 2 or len(modelo) > 40:
            return None, "'modelo' debe tener entre 2 y 40 caracteres"
        limpio["modelo"] = modelo

    if "tipo_cliente" in datos:
        tipo = normalizar_tipo_cliente(datos["tipo_cliente"])
        if tipo is None:
            return None, "'tipo_cliente' debe ser Particular o Flota"
        limpio["tipo_cliente"] = tipo

    if "fecha_mantencion" in datos:
        fecha = leer_fecha(datos["fecha_mantencion"])
        if fecha is None:
            return None, "'fecha_mantencion' debe tener formato AAAA-MM-DD"
        if fecha < FECHA_MINIMA or fecha > hoy:
            return None, f"'fecha_mantencion' debe estar entre 2000-01-01 y hoy ({hoy.isoformat()})"
        limpio["fecha_mantencion"] = fecha.isoformat()

    if "km_mantencion" in datos:
        num, err = validar_entero(datos["km_mantencion"], "km_mantencion", 0, 999999)
        if err:
            return None, err
        limpio["km_mantencion"] = num

    if "km_mensual" in datos:
        num, err = validar_entero(datos["km_mensual"], "km_mensual", 100, 10000)
        if err:
            return None, err
        limpio["km_mensual"] = num

    if "intervalo_km" in datos:
        num, err = validar_entero(datos["intervalo_km"], "intervalo_km", 5000, 30000)
        if err:
            return None, err
        limpio["intervalo_km"] = num
    elif not parcial:
        limpio["intervalo_km"] = 10000

    if "acepta_avisos" in datos:
        if not isinstance(datos["acepta_avisos"], bool):
            return None, "'acepta_avisos' debe ser true o false"
        limpio["acepta_avisos"] = datos["acepta_avisos"]
    elif not parcial:
        limpio["acepta_avisos"] = False

    return limpio, None
