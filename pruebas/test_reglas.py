"""Pruebas de las reglas del taller y de la validación (no necesitan Cloudflare).

Ejecutar desde la raíz del repositorio:  python -m pytest pruebas
"""
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import reglas  # noqa: E402
from validacion import DatoInvalido, validar  # noqa: E402

HOY = date(2026, 12, 1)


def vehiculo(**cambios):
    base = {"id": 1, "patente": "AUTO19", "modelo": "Toyota Yaris 2016", "tipo_cliente": "Particular",
            "fecha_mantencion": "2026-06-10", "km_mantencion": 58_000, "km_mensual": 1_200,
            "intervalo_km": 10_000, "acepta_avisos": True}
    base.update(cambios)
    return base


# ------------------------------------------------------------------ fechas
def test_sumar_meses_ajusta_fin_de_mes():
    assert reglas.sumar_meses(date(2024, 2, 29), 12) == date(2025, 2, 28)
    assert reglas.sumar_meses(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert reglas.sumar_meses(date(2026, 11, 15), 3) == date(2027, 2, 15)


# ------------------------------------------------------------------ mantención
def test_mantencion_por_kilometraje():
    # 10.000 km a 1.200 km/mes = 8,3 meses -> 254 días después del 10 de junio
    fecha, motivo = reglas.proxima_mantencion(vehiculo())
    assert (fecha, motivo) == (date(2027, 2, 19), "kilometraje")


def test_mantencion_por_tiempo_si_anda_poco():
    # 600 km/mes no alcanza 10.000 km en un año: manda la regla de los 12 meses
    fecha, motivo = reglas.proxima_mantencion(vehiculo(fecha_mantencion="2025-11-20", km_mensual=600))
    assert (fecha, motivo) == (date(2026, 11, 20), "tiempo (12 meses)")


def test_estados_segun_dias_restantes():
    assert reglas.estado_mantencion(-1) == reglas.VENCIDA
    assert reglas.estado_mantencion(0) == reglas.PROXIMA
    assert reglas.estado_mantencion(30) == reglas.PROXIMA
    assert reglas.estado_mantencion(31) == reglas.AL_DIA


def test_km_estimado():
    # 174 días después a 1.200 km/mes ≈ 6.859 km más
    assert reglas.km_estimado(vehiculo(), HOY) == 64_859
    # Si la fecha de referencia es anterior a la mantención, no se restan km
    assert reglas.km_estimado(vehiculo(), date(2026, 1, 1)) == 58_000


# ------------------------------------------------------------------ revisión técnica
@pytest.mark.parametrize("patente, hoy, mes, desde, en_plazo", [
    ("AUTO19", date(2026, 11, 30), "enero", "2026-12-01", False),
    ("AUTO19", date(2026, 12, 1), "enero", "2026-12-01", True),
    ("AUTO19", date(2027, 1, 31), "enero", "2026-12-01", True),
    ("CASA30", date(2027, 1, 15), "febrero", "2027-01-01", True),
    ("REPA98", date(2026, 11, 27), "noviembre", "2026-10-01", True),
    ("REPA98", date(2026, 12, 1), "noviembre", "2027-10-01", False),
    ("AB1234", date(2026, 3, 10), "julio", "2026-06-01", False),
])
def test_revision_tecnica_por_ultimo_digito(patente, hoy, mes, desde, en_plazo):
    revision = reglas.revision_tecnica(patente, hoy)
    assert revision["mes"] == mes
    assert revision["puede_hacerse_desde"] == desde
    assert revision["en_plazo"] is en_plazo


# ------------------------------------------------------------------ recordatorios
def test_sin_aviso_si_esta_al_dia_y_sin_revision():
    v = vehiculo(patente="OBRA52", fecha_mantencion="2026-10-02", km_mensual=2_500)
    assert reglas.recordatorio(v, reglas.analizar(v, HOY)) is None


def test_aviso_alta_si_esta_vencida():
    v = vehiculo(patente="FURG04", fecha_mantencion="2026-08-20", km_mensual=4_200)
    aviso = reglas.recordatorio(v, reglas.analizar(v, HOY))
    assert aviso["prioridad"] == "alta"
    assert "vencida hace 31 días" in aviso["motivos"][0]
    assert "FURG04" in aviso["mensaje"]


def test_aviso_baja_solo_por_revision_tecnica():
    v = vehiculo()   # al día, pero su revisión (enero) ya se puede hacer en diciembre
    aviso = reglas.recordatorio(v, reglas.analizar(v, HOY))
    assert aviso["prioridad"] == "baja"
    assert "enero" in aviso["mensaje"]


def test_resumen_cuenta_por_estado():
    lista = []
    for cambios in ({}, {"id": 2, "patente": "FURG04", "fecha_mantencion": "2026-08-20", "km_mensual": 4_200},
                    {"id": 3, "patente": "CASA30", "fecha_mantencion": "2025-11-20", "km_mensual": 600,
                     "acepta_avisos": False}):
        v = vehiculo(**cambios)
        v["calculado"] = reglas.analizar(v, HOY)
        lista.append(v)
    resumen = reglas.resumen(lista)
    assert resumen["mantencion"] == {"Vencida": 2, "Próxima": 0, "Al día": 1}
    assert resumen["clientes_a_contactar"] == 2
    assert resumen["sin_autorizacion_para_avisar"] == 1
    assert resumen["mas_atrasados"][0]["patente"] == "FURG04"


# ------------------------------------------------------------------ validación
CUERPO = {"patente": "ab-cd-12", "modelo": "  Kia   Rio 2019 ", "tipo_cliente": "flota",
          "fecha_mantencion": "2026-11-01", "km_mantencion": 45_000, "km_mensual": 1_500}


def test_validar_normaliza_y_completa_por_defecto():
    datos = validar(dict(CUERPO), HOY)
    assert datos["patente"] == "ABCD12"
    assert datos["modelo"] == "Kia Rio 2019"
    assert datos["tipo_cliente"] == "Flota"
    assert datos["intervalo_km"] == 10_000 and datos["acepta_avisos"] is False


@pytest.mark.parametrize("cambio, mensaje", [
    ({"patente": "ABC123"}, "formato chileno"),
    ({"km_mensual": "1500"}, "número entero"),
    ({"km_mensual": 1500.5}, "número entero"),
    ({"km_mensual": True}, "número entero"),
    ({"km_mensual": 50}, "entre 100 y 10.000"),
    ({"fecha_mantencion": "2026-02-30"}, "AAAA-MM-DD"),
    ({"fecha_mantencion": "2027-01-01"}, "y hoy"),
    ({"tipo_cliente": "Empresa"}, "Particular, Flota"),
    ({"modelo": "Kia\nRio"}, "sin saltos de línea"),
    ({"modelo": "K"}, "entre 2 y 40"),
    ({"acepta_avisos": "si"}, "true o false"),
    ({"color": "rojo"}, "no reconocidos"),
    ({"id": 5}, "lo asigna la API"),
])
def test_validar_rechaza_datos_incorrectos(cambio, mensaje):
    with pytest.raises(DatoInvalido, match=mensaje):
        validar({**CUERPO, **cambio}, HOY)


def test_validar_exige_campos_en_post_pero_no_en_patch():
    with pytest.raises(DatoInvalido, match="Faltan campos obligatorios: modelo"):
        validar({k: v for k, v in CUERPO.items() if k != "modelo"}, HOY)
    assert validar({"km_mensual": 2_000}, HOY, parcial=True) == {"km_mensual": 2_000}
    with pytest.raises(DatoInvalido, match="al menos un campo"):
        validar({}, HOY, parcial=True)
