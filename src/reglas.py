"""Reglas del taller: cuándo le toca la mantención y la revisión técnica a cada vehículo.

Este archivo no depende de Cloudflare ni de la base de datos: recibe los datos de
un vehículo y una fecha de referencia, y devuelve los cálculos. Por eso se puede
probar en cualquier computador con `python -m pytest pruebas`.
"""
from datetime import date, timedelta

# ------------------------------------------------------------ parámetros del taller
DIAS_POR_MES = 30.44   # promedio de días de un mes (365,25 / 12)
MESES_MAXIMOS = 12     # aunque el auto ande poco, la mantención se hace al menos una vez al año
DIAS_DE_AVISO = 30     # se avisa al cliente cuando faltan 30 días o menos

VENCIDA, PROXIMA, AL_DIA = "Vencida", "Próxima", "Al día"

# Calendario de revisión técnica (vehículos livianos) según el último dígito de la patente.
# Marzo y diciembre no tienen dígito asignado. Se puede adelantar al mes anterior.
MES_REVISION = {9: 1, 0: 2, 1: 4, 2: 5, 3: 6, 4: 7, 5: 8, 6: 9, 7: 10, 8: 11}

MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre")


# ------------------------------------------------------------ utilidades de fechas
def ultimo_dia(anio, mes):
    """Último día del mes (28, 29, 30 o 31)."""
    siguiente = date(anio + 1, 1, 1) if mes == 12 else date(anio, mes + 1, 1)
    return (siguiente - timedelta(days=1)).day


def sumar_meses(fecha, meses):
    """Suma meses a una fecha. Si el día no existe en el mes final (31 de abril),
    usa el último día de ese mes."""
    total = fecha.month - 1 + meses
    anio, mes = fecha.year + total // 12, total % 12 + 1
    return date(anio, mes, min(fecha.day, ultimo_dia(anio, mes)))


def miles(numero):
    """68000 -> '68.000' (formato chileno)."""
    return f"{numero:,}".replace(",", ".")


def fecha_larga(texto_iso):
    """'2027-02-19' -> '19 de febrero'."""
    fecha = date.fromisoformat(texto_iso)
    return f"{fecha.day} de {MESES[fecha.month - 1]}"


# ------------------------------------------------------------ mantención
def proxima_mantencion(vehiculo):
    """Fecha de la próxima mantención: lo que ocurra primero entre recorrer
    `intervalo_km` (según los km que el auto anda al mes) y cumplir 12 meses."""
    ultima = date.fromisoformat(vehiculo["fecha_mantencion"])
    dias_por_km = round(vehiculo["intervalo_km"] / vehiculo["km_mensual"] * DIAS_POR_MES)
    por_km = ultima + timedelta(days=dias_por_km)
    por_tiempo = sumar_meses(ultima, MESES_MAXIMOS)
    if por_km <= por_tiempo:
        return por_km, "kilometraje"
    return por_tiempo, "tiempo (12 meses)"


def km_estimado(vehiculo, hoy):
    """Kilometraje aproximado a la fecha `hoy`."""
    ultima = date.fromisoformat(vehiculo["fecha_mantencion"])
    dias = max((hoy - ultima).days, 0)
    return vehiculo["km_mantencion"] + round(vehiculo["km_mensual"] * dias / DIAS_POR_MES)


def estado_mantencion(dias_restantes):
    if dias_restantes < 0:
        return VENCIDA
    if dias_restantes <= DIAS_DE_AVISO:
        return PROXIMA
    return AL_DIA


# ------------------------------------------------------------ revisión técnica
def revision_tecnica(patente, hoy):
    """Mes de la revisión técnica según el último dígito de la patente, y si a la
    fecha `hoy` ya se puede hacer (mes anterior + mes asignado)."""
    mes = MES_REVISION[int(patente[-1])]
    anio = hoy.year if hoy.month <= mes else hoy.year + 1
    desde = date(anio - 1, 12, 1) if mes == 1 else date(anio, mes - 1, 1)
    hasta = date(anio, mes, ultimo_dia(anio, mes))
    return {
        "mes": MESES[mes - 1],
        "puede_hacerse_desde": desde.isoformat(),
        "plazo_hasta": hasta.isoformat(),
        "en_plazo": desde <= hoy <= hasta,
    }


# ------------------------------------------------------------ cálculos por vehículo
def analizar(vehiculo, hoy):
    """Campos calculados que la API agrega a cada vehículo (no se guardan en la base)."""
    fecha, motivo = proxima_mantencion(vehiculo)
    dias = (fecha - hoy).days
    return {
        "km_estimado_hoy": km_estimado(vehiculo, hoy),
        "proxima_mantencion": {
            "fecha": fecha.isoformat(),
            "km": vehiculo["km_mantencion"] + vehiculo["intervalo_km"],
            "por": motivo,
            "dias_restantes": dias,
        },
        "estado": estado_mantencion(dias),
        "revision_tecnica": revision_tecnica(vehiculo["patente"], hoy),
    }


def recordatorio(vehiculo, calculo):
    """Si hay que contactar al cliente, devuelve la prioridad, los motivos y un
    mensaje listo para WhatsApp. Si no hay nada que avisar, devuelve None."""
    mantencion = calculo["proxima_mantencion"]
    dias = mantencion["dias_restantes"]
    revision = calculo["revision_tecnica"]
    motivos = []

    if calculo["estado"] == VENCIDA:
        motivos.append(f"Mantención vencida hace {-dias} días "
                       f"(hoy anda cerca de los {miles(calculo['km_estimado_hoy'])} km)")
    elif calculo["estado"] == PROXIMA:
        motivos.append(f"Mantención de los {miles(mantencion['km'])} km en {dias} días "
                       f"({fecha_larga(mantencion['fecha'])})")
    if revision["en_plazo"]:
        motivos.append(f"Revisión técnica de {revision['mes']}: "
                       f"plazo hasta el {fecha_larga(revision['plazo_hasta'])}")
    if not motivos:
        return None

    prioridad = {VENCIDA: "alta", PROXIMA: "media"}.get(calculo["estado"], "baja")
    return {"prioridad": prioridad, "motivos": motivos,
            "mensaje": mensaje_whatsapp(vehiculo, calculo)}


def mensaje_whatsapp(vehiculo, calculo):
    """Texto que la recepción copia y envía. No usa nombres: la API no los guarda."""
    auto = f"{vehiculo['modelo']} (patente {vehiculo['patente']})"
    mantencion = calculo["proxima_mantencion"]
    revision = calculo["revision_tecnica"]
    partes = ["Hola, le escribimos del taller."]

    if calculo["estado"] == VENCIDA:
        partes.append(f"Según nuestros registros, su {auto} ya debió hacer "
                      f"la mantención de los {miles(mantencion['km'])} km.")
    elif calculo["estado"] == PROXIMA:
        partes.append(f"A su {auto} le corresponde la mantención de los "
                      f"{miles(mantencion['km'])} km cerca del {fecha_larga(mantencion['fecha'])}.")
    if revision["en_plazo"]:
        if calculo["estado"] == AL_DIA:
            partes.append(f"Le recordamos que la revisión técnica de su {auto} "
                          f"corresponde en {revision['mes']}.")
        else:
            partes.append(f"Además, su revisión técnica corresponde en {revision['mes']}.")
        partes.append("Podemos hacerle una pre-revisión para que llegue sin sorpresas.")
    partes.append("¿Le reservamos una hora?")
    return " ".join(partes)


def resumen(vehiculos):
    """Resumen para el dueño del taller. `vehiculos` ya trae la clave 'calculado'."""
    por_estado = {VENCIDA: 0, PROXIMA: 0, AL_DIA: 0}
    por_tipo = {}
    en_plazo = a_contactar = sin_autorizacion = 0

    for v in vehiculos:
        calculo = v["calculado"]
        por_estado[calculo["estado"]] += 1
        por_tipo[v["tipo_cliente"]] = por_tipo.get(v["tipo_cliente"], 0) + 1
        if calculo["revision_tecnica"]["en_plazo"]:
            en_plazo += 1
        if recordatorio(v, calculo):
            if v["acepta_avisos"]:
                a_contactar += 1
            else:
                sin_autorizacion += 1

    vencidos = [v for v in vehiculos if v["calculado"]["estado"] == VENCIDA]
    vencidos.sort(key=lambda v: v["calculado"]["proxima_mantencion"]["dias_restantes"])
    km_promedio = round(sum(v["km_mensual"] for v in vehiculos) / len(vehiculos)) if vehiculos else 0

    return {
        "total_vehiculos": len(vehiculos),
        "mantencion": por_estado,
        "por_tipo_cliente": por_tipo,
        "revision_tecnica_en_plazo": en_plazo,
        "clientes_a_contactar": a_contactar,
        "sin_autorizacion_para_avisar": sin_autorizacion,
        "km_mensual_promedio": km_promedio,
        "mas_atrasados": [
            {"id": v["id"], "patente": v["patente"], "modelo": v["modelo"],
             "dias_de_atraso": -v["calculado"]["proxima_mantencion"]["dias_restantes"]}
            for v in vencidos[:3]
        ],
    }
