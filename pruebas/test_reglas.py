# Pruebas basicas para revisar las reglas del taller y las validaciones.
# Se puede correr con: python pruebas/test_reglas.py

import os
import sys
from datetime import date

ruta_src = os.path.join(os.path.dirname(__file__), "..", "src")
sys.path.append(ruta_src)

import reglas
from validacion import validar_vehiculo

HOY = date(2026, 12, 1)


def auto_base():
    return {
        "id": 1,
        "patente": "AUTO19",
        "modelo": "Toyota Yaris 2016",
        "tipo_cliente": "Particular",
        "fecha_mantencion": "2026-06-10",
        "km_mantencion": 58000,
        "km_mensual": 1200,
        "intervalo_km": 10000,
        "acepta_avisos": True,
    }


def test_sumar_meses():
    assert reglas.sumar_meses(date(2024, 2, 29), 12) == date(2025, 2, 28)
    assert reglas.sumar_meses(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert reglas.sumar_meses(date(2026, 11, 15), 3) == date(2027, 2, 15)


def test_mantencion_por_km():
    fecha, motivo = reglas.calcular_proxima_mantencion(auto_base())
    assert fecha == date(2027, 2, 19)
    assert motivo == "kilometraje"


def test_mantencion_por_tiempo():
    v = auto_base()
    v["fecha_mantencion"] = "2025-11-20"
    v["km_mensual"] = 600
    fecha, motivo = reglas.calcular_proxima_mantencion(v)
    assert fecha == date(2026, 11, 20)
    assert motivo == "tiempo (12 meses)"


def test_estados():
    assert reglas.clasificar_estado(-1) == reglas.ESTADO_VENCIDA
    assert reglas.clasificar_estado(0) == reglas.ESTADO_PROXIMA
    assert reglas.clasificar_estado(30) == reglas.ESTADO_PROXIMA
    assert reglas.clasificar_estado(31) == reglas.ESTADO_AL_DIA


def test_km_estimado():
    assert reglas.calcular_km_estimado(auto_base(), HOY) == 64859
    assert reglas.calcular_km_estimado(auto_base(), date(2026, 1, 1)) == 58000


def test_revision_tecnica():
    r1 = reglas.calcular_revision_tecnica("AUTO19", date(2026, 11, 30))
    assert r1["mes"] == "enero"
    assert r1["en_plazo"] is False

    r2 = reglas.calcular_revision_tecnica("AUTO19", date(2026, 12, 1))
    assert r2["mes"] == "enero"
    assert r2["puede_hacerse_desde"] == "2026-12-01"
    assert r2["en_plazo"] is True

    r3 = reglas.calcular_revision_tecnica("CASA30", date(2027, 1, 15))
    assert r3["mes"] == "febrero"
    assert r3["en_plazo"] is True

    r4 = reglas.calcular_revision_tecnica("REPA98", date(2026, 12, 1))
    assert r4["mes"] == "noviembre"
    assert r4["en_plazo"] is False

    r5 = reglas.calcular_revision_tecnica("AB1234", date(2026, 3, 10))
    assert r5["mes"] == "julio"
    assert r5["en_plazo"] is False


def test_recordatorios_y_resumen():
    # Auto al dia y sin revision en plazo -> no genera aviso
    v_ok = auto_base()
    v_ok["patente"] = "OBRA52"
    v_ok["fecha_mantencion"] = "2026-10-02"
    v_ok["km_mensual"] = 2500
    assert reglas.generar_recordatorio(v_ok, reglas.analizar_vehiculo(v_ok, HOY)) is None

    # Auto vencido -> prioridad alta
    v_venc = auto_base()
    v_venc["id"] = 2
    v_venc["patente"] = "FURG04"
    v_venc["fecha_mantencion"] = "2026-08-20"
    v_venc["km_mensual"] = 4200
    aviso = reglas.generar_recordatorio(v_venc, reglas.analizar_vehiculo(v_venc, HOY))
    assert aviso["prioridad"] == "alta"
    assert "FURG04" in aviso["mensaje"]

    # Solo revision tecnica -> prioridad baja
    v_rt = auto_base()
    aviso_rt = reglas.generar_recordatorio(v_rt, reglas.analizar_vehiculo(v_rt, HOY))
    assert aviso_rt["prioridad"] == "baja"
    assert "enero" in aviso_rt["mensaje"]

    # Resumen
    v_sin_auto = auto_base()
    v_sin_auto["id"] = 3
    v_sin_auto["patente"] = "CASA30"
    v_sin_auto["fecha_mantencion"] = "2025-11-20"
    v_sin_auto["km_mensual"] = 600
    v_sin_auto["acepta_avisos"] = False

    lista = [v_rt, v_venc, v_sin_auto]
    for item in lista:
        item["calculado"] = reglas.analizar_vehiculo(item, HOY)

    res = reglas.generar_resumen(lista)
    assert res["mantencion"]["Vencida"] == 2
    assert res["mantencion"]["Al día"] == 1
    assert res["clientes_a_contactar"] == 2
    assert res["sin_autorizacion_para_avisar"] == 1
    assert res["mas_atrasados"][0]["patente"] == "FURG04"


def test_validacion():
    cuerpo = {
        "patente": "ab-cd-12",
        "modelo": "  Kia   Rio 2019 ",
        "tipo_cliente": "flota",
        "fecha_mantencion": "2026-11-01",
        "km_mantencion": 45000,
        "km_mensual": 1500,
    }

    datos, err = validar_vehiculo(cuerpo, HOY)
    assert err is None
    assert datos["patente"] == "ABCD12"
    assert datos["modelo"] == "Kia Rio 2019"
    assert datos["tipo_cliente"] == "Flota"
    assert datos["intervalo_km"] == 10000
    assert datos["acepta_avisos"] is False

    # Casos invalidos
    casos_malos = [
        {"patente": "ABC123"},
        {"km_mensual": "1500"},
        {"km_mensual": 1500.5},
        {"km_mensual": True},
        {"km_mensual": 50},
        {"fecha_mantencion": "2026-02-30"},
        {"fecha_mantencion": "2027-01-01"},
        {"tipo_cliente": "Empresa"},
        {"modelo": "Kia\nRio"},
        {"modelo": "K"},
        {"acepta_avisos": "si"},
        {"color": "rojo"},
        {"id": 5},
    ]

    for cambio in casos_malos:
        prueba = dict(cuerpo)
        prueba.update(cambio)
        res, err = validar_vehiculo(prueba, HOY)
        assert res is None and err is not None

    # PATCH parcial valido e invalido
    res_patch, err_patch = validar_vehiculo({"km_mensual": 2000}, HOY, parcial=True)
    assert err_patch is None
    assert res_patch == {"km_mensual": 2000}

    res_vacio, err_vacio = validar_vehiculo({}, HOY, parcial=True)
    assert res_vacio is None and err_vacio is not None


if __name__ == "__main__":
    test_sumar_meses()
    test_mantencion_por_km()
    test_mantencion_por_tiempo()
    test_estados()
    test_km_estimado()
    test_revision_tecnica()
    test_recordatorios_y_resumen()
    test_validacion()
    print("Todas las pruebas de reglas y validacion pasaron bien.")
