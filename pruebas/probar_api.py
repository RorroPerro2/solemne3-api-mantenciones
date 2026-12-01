# Script para probar la API publicada usando Python requests.
# Uso: python pruebas/probar_api.py

import random
import string
import sys
import time
import requests

URL_DEFECTO = "https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev"

if len(sys.argv) >= 2:
    BASE = sys.argv[1].rstrip("/")
else:
    BASE = URL_DEFECTO

PAUSA = 0.4
resultados = []


def probar(descripcion, metodo, ruta, esperado, datos=None):
    time.sleep(PAUSA)
    resp = requests.request(metodo, BASE + ruta, json=datos, timeout=15)
    ok = (resp.status_code == esperado)
    resultados.append(ok)
    estado_txt = "OK   " if ok else "ERROR"
    print(f"{estado_txt} | {metodo:6} {ruta:38} -> {resp.status_code} (esperado {esperado}) | {descripcion}")
    try:
        return resp.json()
    except ValueError:
        return None


def generar_patente():
    letras = "".join(random.choices(string.ascii_uppercase, k=2))
    numeros = f"{random.randint(0, 99):02d}"
    return "PR" + letras + numeros


# 1. Consultas GET
probar("presentacion de la API", "GET", "/", 200)
lista = probar("listado de vehiculos", "GET", "/vehiculos", 200)
if lista:
    print(f"       Total registrados: {lista['total']}")
probar("filtro por estado vencida", "GET", "/vehiculos?estado=vencida", 200)
probar("filtro por flota", "GET", "/vehiculos?tipo_cliente=Flota", 200)

# 2. Crear con POST
auto_nuevo = {
    "patente": generar_patente(),
    "modelo": "Nissan Versa 2020",
    "tipo_cliente": "Particular",
    "fecha_mantencion": "2026-10-15",
    "km_mantencion": 52000,
    "km_mensual": 1800,
    "acepta_avisos": True,
}
creado = probar("crear vehiculo", "POST", "/vehiculos", 201, datos=auto_nuevo)
id_creado = creado["id"]
probar("consultar vehiculo creado", "GET", f"/vehiculos/{id_creado}", 200)

# 3. Reemplazar con PUT y modificar con PATCH
auto_editado = dict(auto_nuevo)
auto_editado["modelo"] = "Nissan Versa Sense 2020"
auto_editado["km_mensual"] = 2200
auto_editado["intervalo_km"] = 5000
probar("reemplazar vehiculo completo", "PUT", f"/vehiculos/{id_creado}", 200, datos=auto_editado)

probar(
    "registrar mantencion nueva",
    "PATCH",
    f"/vehiculos/{id_creado}",
    200,
    datos={"fecha_mantencion": "2026-11-26", "km_mantencion": 53100},
)

# 4. Probar errores esperados
auto_malo = dict(auto_nuevo)
auto_malo["km_mensual"] = "mucho"
probar("dato invalido", "POST", "/vehiculos", 400, datos=auto_malo)
probar("patente repetida", "POST", "/vehiculos", 409, datos=auto_editado)
probar("metodo no permitido", "DELETE", "/vehiculos", 405)
probar("id inexistente", "GET", "/vehiculos/999999", 404)

# 5. Logica del taller
probar("recordatorios", "GET", "/recordatorios", 200)
probar("resumen del taller", "GET", "/resumen", 200)

# 6. Borrar el vehiculo de prueba
probar("eliminar vehiculo de prueba", "DELETE", f"/vehiculos/{id_creado}", 200)
probar("confirmar que ya no existe", "GET", f"/vehiculos/{id_creado}", 404)

print(f"\nResultado final: {sum(resultados)} de {len(resultados)} pruebas correctas.")
if not all(resultados):
    sys.exit(1)
