# Logica del taller: calculo de proxima mantencion, revision tecnica, avisos y resumen.

from datetime import date, timedelta

DIAS_POR_MES = 30.44
MESES_MAXIMOS = 12
DIAS_AVISO = 30

ESTADO_VENCIDA = "Vencida"
ESTADO_PROXIMA = "Próxima"
ESTADO_AL_DIA = "Al día"

# Calendario chileno de revision tecnica segun el ultimo digito de la patente
MES_REVISION = {
    9: 1,
    0: 2,
    1: 4,
    2: 5,
    3: 6,
    4: 7,
    5: 8,
    6: 9,
    7: 10,
    8: 11,
}

NOMBRES_MESES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]


def ultimo_dia_mes(anio, mes):
    if mes == 12:
        siguiente = date(anio + 1, 1, 1)
    else:
        siguiente = date(anio, mes + 1, 1)
    return (siguiente - timedelta(days=1)).day


def sumar_meses(fecha, cantidad):
    total_meses = fecha.month - 1 + cantidad
    anio = fecha.year + total_meses // 12
    mes = total_meses % 12 + 1
    dia = min(fecha.day, ultimo_dia_mes(anio, mes))
    return date(anio, mes, dia)


def formato_miles(numero):
    return f"{numero:,}".replace(",", ".")


def formato_fecha_larga(texto_iso):
    f = date.fromisoformat(texto_iso)
    return f"{f.day} de {NOMBRES_MESES[f.month - 1]}"


def calcular_proxima_mantencion(vehiculo):
    """Calcula la proxima mantencion: lo que ocurra primero entre km y 12 meses."""
    ultima = date.fromisoformat(vehiculo["fecha_mantencion"])
    dias_km = round(vehiculo["intervalo_km"] / vehiculo["km_mensual"] * DIAS_POR_MES)
    fecha_km = ultima + timedelta(days=dias_km)
    fecha_tiempo = sumar_meses(ultima, MESES_MAXIMOS)

    if fecha_km <= fecha_tiempo:
        return fecha_km, "kilometraje"
    return fecha_tiempo, "tiempo (12 meses)"


def calcular_km_estimado(vehiculo, hoy):
    ultima = date.fromisoformat(vehiculo["fecha_mantencion"])
    dias = (hoy - ultima).days
    if dias < 0:
        dias = 0
    return vehiculo["km_mantencion"] + round(vehiculo["km_mensual"] * dias / DIAS_POR_MES)


def clasificar_estado(dias_restantes):
    if dias_restantes < 0:
        return ESTADO_VENCIDA
    if dias_restantes <= DIAS_AVISO:
        return ESTADO_PROXIMA
    return ESTADO_AL_DIA


def calcular_revision_tecnica(patente, hoy):
    ultimo_digito = int(patente[-1])
    mes = MES_REVISION[ultimo_digito]

    if hoy.month <= mes:
        anio = hoy.year
    else:
        anio = hoy.year + 1

    # En Chile se puede adelantar al mes anterior
    if mes == 1:
        desde = date(anio - 1, 12, 1)
    else:
        desde = date(anio, mes - 1, 1)

    hasta = date(anio, mes, ultimo_dia_mes(anio, mes))
    en_plazo = (desde <= hoy <= hasta)

    return {
        "mes": NOMBRES_MESES[mes - 1],
        "puede_hacerse_desde": desde.isoformat(),
        "plazo_hasta": hasta.isoformat(),
        "en_plazo": en_plazo,
    }


def analizar_vehiculo(vehiculo, hoy):
    fecha_prox, motivo = calcular_proxima_mantencion(vehiculo)
    dias_restantes = (fecha_prox - hoy).days
    estado = clasificar_estado(dias_restantes)

    return {
        "km_estimado_hoy": calcular_km_estimado(vehiculo, hoy),
        "proxima_mantencion": {
            "fecha": fecha_prox.isoformat(),
            "km": vehiculo["km_mantencion"] + vehiculo["intervalo_km"],
            "por": motivo,
            "dias_restantes": dias_restantes,
        },
        "estado": estado,
        "revision_tecnica": calcular_revision_tecnica(vehiculo["patente"], hoy),
    }


def armar_mensaje(vehiculo, calculo):
    auto = f"{vehiculo['modelo']} (patente {vehiculo['patente']})"
    prox = calculo["proxima_mantencion"]
    rev = calculo["revision_tecnica"]
    estado = calculo["estado"]

    partes = ["Hola, le escribimos del taller."]

    if estado == ESTADO_VENCIDA:
        partes.append(
            f"Según nuestros registros, su {auto} ya debió hacer la mantención de los "
            f"{formato_miles(prox['km'])} km."
        )
    elif estado == ESTADO_PROXIMA:
        partes.append(
            f"A su {auto} le corresponde la mantención de los {formato_miles(prox['km'])} km "
            f"cerca del {formato_fecha_larga(prox['fecha'])}."
        )

    if rev["en_plazo"]:
        if estado == ESTADO_AL_DIA:
            partes.append(
                f"Le recordamos que la revisión técnica de su {auto} corresponde en {rev['mes']}."
            )
        else:
            partes.append(f"Además, su revisión técnica corresponde en {rev['mes']}.")
        partes.append("Podemos hacerle una pre-revisión para que llegue sin sorpresas.")

    partes.append("¿Le reservamos una hora?")
    return " ".join(partes)


def generar_recordatorio(vehiculo, calculo):
    prox = calculo["proxima_mantencion"]
    dias = prox["dias_restantes"]
    rev = calculo["revision_tecnica"]
    estado = calculo["estado"]

    motivos = []

    if estado == ESTADO_VENCIDA:
        km_hoy = formato_miles(calculo["km_estimado_hoy"])
        motivos.append(f"Mantención vencida hace {-dias} días (hoy anda cerca de los {km_hoy} km)")
    elif estado == ESTADO_PROXIMA:
        km_prox = formato_miles(prox["km"])
        motivos.append(
            f"Mantención de los {km_prox} km en {dias} días ({formato_fecha_larga(prox['fecha'])})"
        )

    if rev["en_plazo"]:
        motivos.append(
            f"Revisión técnica de {rev['mes']}: plazo hasta el {formato_fecha_larga(rev['plazo_hasta'])}"
        )

    if len(motivos) == 0:
        return None

    if estado == ESTADO_VENCIDA:
        prioridad = "alta"
    elif estado == ESTADO_PROXIMA:
        prioridad = "media"
    else:
        prioridad = "baja"

    return {
        "prioridad": prioridad,
        "motivos": motivos,
        "mensaje": armar_mensaje(vehiculo, calculo),
    }


def generar_resumen(vehiculos):
    por_estado = {
        ESTADO_VENCIDA: 0,
        ESTADO_PROXIMA: 0,
        ESTADO_AL_DIA: 0,
    }
    por_tipo = {}
    en_plazo = 0
    a_contactar = 0
    sin_autorizacion = 0
    vencidos = []
    suma_km = 0

    for v in vehiculos:
        calc = v["calculado"]
        estado = calc["estado"]
        por_estado[estado] = por_estado[estado] + 1

        tipo = v["tipo_cliente"]
        por_tipo[tipo] = por_tipo.get(tipo, 0) + 1

        if calc["revision_tecnica"]["en_plazo"]:
            en_plazo += 1

        if generar_recordatorio(v, calc) is not None:
            if v["acepta_avisos"]:
                a_contactar += 1
            else:
                sin_autorizacion += 1

        if estado == ESTADO_VENCIDA:
            vencidos.append(v)

        suma_km += v["km_mensual"]

    # Ordenar los vencidos desde el mas atrasado al menos atrasado
    vencidos.sort(key=lambda item: item["calculado"]["proxima_mantencion"]["dias_restantes"])

    mas_atrasados = []
    for v in vencidos[:3]:
        mas_atrasados.append({
            "id": v["id"],
            "patente": v["patente"],
            "modelo": v["modelo"],
            "dias_de_atraso": -v["calculado"]["proxima_mantencion"]["dias_restantes"],
        })

    if len(vehiculos) > 0:
        km_promedio = round(suma_km / len(vehiculos))
    else:
        km_promedio = 0

    return {
        "total_vehiculos": len(vehiculos),
        "mantencion": por_estado,
        "por_tipo_cliente": por_tipo,
        "revision_tecnica_en_plazo": en_plazo,
        "clientes_a_contactar": a_contactar,
        "sin_autorizacion_para_avisar": sin_autorizacion,
        "km_mensual_promedio": km_promedio,
        "mas_atrasados": mas_atrasados,
    }
