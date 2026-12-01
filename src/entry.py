"""API REST de recordatorios de mantencion del taller mecanico.

Recurso principal: /vehiculos (datos ficticios).
Base de datos: Cloudflare D1 (binding DB en wrangler.toml).
Limite de peticiones: binding LIMITADOR en wrangler.toml.
"""

import json
from datetime import date, datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

from js import Object
from pyodide.ffi import to_js
from workers import Response, WorkerEntrypoint

import reglas
from datos_ejemplo import VEHICULOS_EJEMPLO
from validacion import leer_fecha, normalizar_tipo_cliente, validar_vehiculo

VERSION = "1.0.0"
MAX_VEHICULOS = 200
MAX_CUERPO = 1024

ESTADOS_FILTRO = {
    "vencida": reglas.ESTADO_VENCIDA,
    "proxima": reglas.ESTADO_PROXIMA,
    "próxima": reglas.ESTADO_PROXIMA,
    "al-dia": reglas.ESTADO_AL_DIA,
    "al dia": reglas.ESTADO_AL_DIA,
    "al día": reglas.ESTADO_AL_DIA,
}

# Cabeceras CORS para permitir peticiones desde el panel web en GitHub Pages
CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH, DELETE, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
}

CREAR_TABLA = """
CREATE TABLE IF NOT EXISTS vehiculos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patente TEXT NOT NULL UNIQUE,
    modelo TEXT NOT NULL,
    tipo_cliente TEXT NOT NULL,
    fecha_mantencion TEXT NOT NULL,
    km_mantencion INTEGER NOT NULL,
    km_mensual INTEGER NOT NULL,
    intervalo_km INTEGER NOT NULL,
    acepta_avisos INTEGER NOT NULL
)
"""

DESCRIPCION_CAMPOS = {
    "patente": "texto, patente chilena ABCD12 o AB1234 (obligatorio, unica)",
    "modelo": "texto de 2 a 40 caracteres (obligatorio)",
    "tipo_cliente": "Particular o Flota (obligatorio)",
    "fecha_mantencion": "fecha AAAA-MM-DD, entre 2000-01-01 y hoy (obligatorio)",
    "km_mantencion": "entero entre 0 y 999.999 (obligatorio)",
    "km_mensual": "entero entre 100 y 10.000 (obligatorio)",
    "intervalo_km": "entero entre 5.000 y 30.000 (opcional, por defecto 10.000)",
    "acepta_avisos": "true o false (opcional, por defecto false)",
}


def responder(datos, estado=200, extra=None):
    """Convierte un diccionario a respuesta JSON con sangria y cabeceras CORS."""
    cabeceras = {"Content-Type": "application/json; charset=utf-8"}
    cabeceras.update(CORS)
    if extra:
        cabeceras.update(extra)
    cuerpo = json.dumps(datos, ensure_ascii=False, indent=2)
    return Response(cuerpo, status=estado, headers=cabeceras)


def hoy_chile():
    # Hora de Chile continental (UTC-3 en verano)
    zona = timezone(timedelta(hours=-3))
    return datetime.now(zona).date()


def rechazar_constante(nombre):
    # Rechaza NaN e Infinity en json.loads
    raise ValueError(nombre)


def sacar_campo(objeto, nombre):
    if isinstance(objeto, dict):
        valor = objeto[nombre]
    else:
        valor = getattr(objeto, nombre)
    if hasattr(valor, "to_py"):
        return valor.to_py()
    return valor


def fila_a_dict(fila):
    return {
        "id": fila["id"],
        "patente": fila["patente"],
        "modelo": fila["modelo"],
        "tipo_cliente": fila["tipo_cliente"],
        "fecha_mantencion": fila["fecha_mantencion"],
        "km_mantencion": fila["km_mantencion"],
        "km_mensual": fila["km_mensual"],
        "intervalo_km": fila["intervalo_km"],
        "acepta_avisos": bool(fila["acepta_avisos"]),
    }


def vehiculo_con_calculos(fila, hoy):
    datos = fila_a_dict(fila)
    datos["calculado"] = reglas.analizar_vehiculo(datos, hoy)
    return datos


def leer_parametros(url, permitidos):
    """Lee parametros ?clave=valor y devuelve (parametros, fecha_ref, error)."""
    consulta = parse_qs(url.query, keep_blank_values=True)
    for clave in consulta:
        if clave not in permitidos:
            return None, None, f"Parámetro no reconocido: '{clave}'. Permitidos: {', '.join(permitidos)}"

    parametros = {}
    for clave, valores in consulta.items():
        texto = valores[-1].strip()
        if texto:
            parametros[clave] = texto

    hoy = hoy_chile()
    if "fecha" in parametros:
        fecha_param = leer_fecha(parametros["fecha"])
        if fecha_param is None or fecha_param < date(2000, 1, 1) or fecha_param > date(2099, 12, 31):
            return None, None, "'fecha' debe tener formato AAAA-MM-DD entre 2000 y 2099"
        hoy = fecha_param

    return parametros, hoy, None


def leer_id(texto):
    if not texto.isdigit():
        return None
    numero = int(texto)
    if numero < 1 or numero > 999999999:
        return None
    return numero


class Default(WorkerEntrypoint):
    tabla_lista = False

    async def consultar(self, sql, *parametros):
        consulta = self.env.DB.prepare(sql)
        if parametros:
            consulta = consulta.bind(*parametros)
        resultado = await consulta.run()
        filas = sacar_campo(resultado, "results")
        return filas or []

    async def preparar_tabla(self):
        if Default.tabla_lista:
            return
        await self.consultar(CREAR_TABLA)
        conteo = await self.consultar("SELECT COUNT(*) AS n FROM vehiculos")
        if conteo[0]["n"] == 0:
            for v in VEHICULOS_EJEMPLO:
                await self.consultar(
                    "INSERT OR IGNORE INTO vehiculos "
                    "(patente, modelo, tipo_cliente, fecha_mantencion, km_mantencion, "
                    "km_mensual, intervalo_km, acepta_avisos) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    v[0], v[1], v[2], v[3], v[4], v[5], v[6], int(v[7]),
                )
        Default.tabla_lista = True

    async def buscar(self, id_vehiculo):
        filas = await self.consultar("SELECT * FROM vehiculos WHERE id = ?", id_vehiculo)
        if len(filas) == 0:
            return None
        return filas[0]

    async def buscar_patente_repetida(self, patente, excluir_id=0):
        filas = await self.consultar(
            "SELECT id FROM vehiculos WHERE patente = ? AND id != ?",
            patente, excluir_id,
        )
        if len(filas) > 0:
            return filas[0]["id"]
        return None

    async def listar_todos(self, hoy, tipo_cliente=None):
        if tipo_cliente:
            filas = await self.consultar(
                "SELECT * FROM vehiculos WHERE tipo_cliente = ? ORDER BY id LIMIT ?",
                tipo_cliente, MAX_VEHICULOS,
            )
        else:
            filas = await self.consultar(
                "SELECT * FROM vehiculos ORDER BY id LIMIT ?",
                MAX_VEHICULOS,
            )
        resultado = []
        for fila in filas:
            resultado.append(vehiculo_con_calculos(fila, hoy))
        return resultado

    async def leer_json(self, request):
        """Lee el JSON del cuerpo y valida el tamano maximo. Devuelve (datos, error, codigo)."""
        largo = request.headers.get("Content-Length")
        if largo and largo.isdigit() and int(largo) > MAX_CUERPO:
            return None, f"El cuerpo supera el máximo de {MAX_CUERPO} bytes", 413

        texto = await request.text()
        if len(texto.encode("utf-8")) > MAX_CUERPO:
            return None, f"El cuerpo supera el máximo de {MAX_CUERPO} bytes", 413

        if not texto.strip():
            return None, "Falta el cuerpo JSON con los datos del vehículo", 400

        try:
            datos = json.loads(texto, parse_constant=rechazar_constante)
            return datos, None, 200
        except Exception:
            return None, "El cuerpo no es un JSON válido", 400

    async def permitido(self, request):
        ip = request.headers.get("CF-Connecting-IP") or "desconocida"
        resultado = await self.env.LIMITADOR.limit(
            to_js({"key": ip}, dict_converter=Object.fromEntries)
        )
        return bool(sacar_campo(resultado, "success"))

    async def fetch(self, request):
        metodo = request.method

        try:
            # Limite de velocidad por IP
            if not await self.permitido(request):
                return responder(
                    {"error": "Demasiadas peticiones. Espera 10 segundos e intenta de nuevo."},
                    429,
                    {"Retry-After": "10"},
                )

            # Preflight CORS
            if metodo == "OPTIONS":
                return Response(None, status=204, headers=CORS)

            url = urlparse(request.url)
            partes = [p for p in url.path.split("/") if p]

            # Ruta raiz: /
            if len(partes) == 0:
                if metodo != "GET":
                    return responder(
                        {"error": f"Método {metodo} no permitido en /", "permitidos": ["GET"]},
                        405,
                        {"Allow": "GET"},
                    )
                base = f"{url.scheme}://{url.netloc}"
                return responder({
                    "api": "Recordatorios de mantención - taller mecánico familiar",
                    "descripcion": "Calcula cuándo toca la próxima mantención y revisión técnica de cada vehículo del taller.",
                    "version": VERSION,
                    "datos": "Datos ficticios para pruebas (no corresponden a clientes reales).",
                    "fecha_de_referencia": hoy_chile().isoformat(),
                    "recurso": "/vehiculos",
                    "campos": DESCRIPCION_CAMPOS,
                    "rutas": [
                        {"metodo": "GET", "ruta": "/vehiculos", "hace": "Lista los vehículos (filtros: ?estado=, ?tipo_cliente=, ?fecha=)"},
                        {"metodo": "GET", "ruta": "/vehiculos/{id}", "hace": "Muestra un vehículo con sus cálculos"},
                        {"metodo": "POST", "ruta": "/vehiculos", "hace": "Registra un vehículo nuevo"},
                        {"metodo": "PUT", "ruta": "/vehiculos/{id}", "hace": "Reemplaza todos los datos de un vehículo"},
                        {"metodo": "PATCH", "ruta": "/vehiculos/{id}", "hace": "Modifica algunos campos (ej. al registrar mantención)"},
                        {"metodo": "DELETE", "ruta": "/vehiculos/{id}", "hace": "Elimina un vehículo"},
                        {"metodo": "GET", "ruta": "/recordatorios", "hace": "Lista de clientes a avisar, con prioridad y mensaje"},
                        {"metodo": "GET", "ruta": "/resumen", "hace": "Resumen general de estados para el taller"},
                    ],
                    "ejemplos_navegador": [
                        f"{base}/vehiculos",
                        f"{base}/vehiculos/1",
                        f"{base}/vehiculos?estado=vencida",
                        f"{base}/recordatorios",
                        f"{base}/resumen",
                    ],
                })

            await self.preparar_tabla()

            # Ruta /vehiculos (coleccion)
            if partes == ["vehiculos"]:
                if metodo == "GET":
                    params, hoy, err = leer_parametros(url, ["estado", "tipo_cliente", "fecha"])
                    if err:
                        return responder({"error": err}, 400)

                    tipo = None
                    if "tipo_cliente" in params:
                        tipo = normalizar_tipo_cliente(params["tipo_cliente"])
                        if tipo is None:
                            return responder({"error": "'tipo_cliente' debe ser Particular o Flota"}, 400)

                    vehiculos = await self.listar_todos(hoy, tipo)

                    if "estado" in params:
                        clave_estado = params["estado"].lower().replace("_", " ")
                        estado_buscado = ESTADOS_FILTRO.get(clave_estado)
                        if estado_buscado is None:
                            return responder({"error": "'estado' debe ser: vencida, proxima o al-dia"}, 400)
                        filtrados = []
                        for v in vehiculos:
                            if v["calculado"]["estado"] == estado_buscado:
                                filtrados.append(v)
                        vehiculos = filtrados

                    return responder({
                        "fecha_de_referencia": hoy.isoformat(),
                        "filtros": params,
                        "total": len(vehiculos),
                        "vehiculos": vehiculos,
                    })

                if metodo == "POST":
                    cuerpo, err, codigo = await self.leer_json(request)
                    if err:
                        return responder({"error": err}, codigo)

                    hoy = hoy_chile()
                    datos, err = validar_vehiculo(cuerpo, hoy, parcial=False)
                    if err:
                        return responder({"error": err}, 400)

                    total = (await self.consultar("SELECT COUNT(*) AS n FROM vehiculos"))[0]["n"]
                    if total >= MAX_VEHICULOS:
                        return responder(
                            {"error": f"Se alcanzó el máximo de {MAX_VEHICULOS} vehículos. Elimina alguno antes de crear otro."},
                            409,
                        )

                    id_existente = await self.buscar_patente_repetida(datos["patente"])
                    if id_existente is not None:
                        return responder(
                            {"error": f"La patente {datos['patente']} ya está registrada en el vehículo {id_existente}"},
                            409,
                        )

                    filas = await self.consultar(
                        "INSERT INTO vehiculos "
                        "(patente, modelo, tipo_cliente, fecha_mantencion, km_mantencion, "
                        "km_mensual, intervalo_km, acepta_avisos) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?) RETURNING *",
                        datos["patente"],
                        datos["modelo"],
                        datos["tipo_cliente"],
                        datos["fecha_mantencion"],
                        datos["km_mantencion"],
                        datos["km_mensual"],
                        datos["intervalo_km"],
                        int(datos["acepta_avisos"]),
                    )
                    nuevo = vehiculo_con_calculos(filas[0], hoy)
                    return responder(nuevo, 201, {"Location": f"/vehiculos/{nuevo['id']}"})

                return responder(
                    {"error": f"Método {metodo} no permitido en /vehiculos", "permitidos": ["GET", "POST"]},
                    405,
                    {"Allow": "GET, POST"},
                )

            # Ruta /vehiculos/{id}
            if len(partes) == 2 and partes[0] == "vehiculos":
                if metodo not in ("GET", "PUT", "PATCH", "DELETE"):
                    return responder(
                        {"error": f"Método {metodo} no permitido en {url.path[:80]}",
                         "permitidos": ["GET", "PUT", "PATCH", "DELETE"]},
                        405,
                        {"Allow": "GET, PUT, PATCH, DELETE"},
                    )

                id_vehiculo = leer_id(partes[1])
                if id_vehiculo is None:
                    return responder(
                        {"error": "El id debe ser un número entero positivo, por ejemplo /vehiculos/1"},
                        400,
                    )

                fila_actual = await self.buscar(id_vehiculo)
                if fila_actual is None:
                    return responder({"error": f"No existe un vehículo con id {id_vehiculo}"}, 404)

                if metodo == "GET":
                    _, hoy, err = leer_parametros(url, ["fecha"])
                    if err:
                        return responder({"error": err}, 400)
                    return responder(vehiculo_con_calculos(fila_actual, hoy))

                if metodo in ("PUT", "PATCH"):
                    cuerpo, err, codigo = await self.leer_json(request)
                    if err:
                        return responder({"error": err}, codigo)

                    hoy = hoy_chile()
                    es_parcial = (metodo == "PATCH")
                    datos, err = validar_vehiculo(cuerpo, hoy, parcial=es_parcial)
                    if err:
                        return responder({"error": err}, 400)

                    actual = fila_a_dict(fila_actual)
                    if es_parcial:
                        nuevo = dict(actual)
                        nuevo.update(datos)
                    else:
                        nuevo = datos

                    id_existente = await self.buscar_patente_repetida(nuevo["patente"], excluir_id=id_vehiculo)
                    if id_existente is not None:
                        return responder(
                            {"error": f"La patente {nuevo['patente']} ya está registrada en el vehículo {id_existente}"},
                            409,
                        )

                    filas = await self.consultar(
                        "UPDATE vehiculos SET patente = ?, modelo = ?, tipo_cliente = ?, "
                        "fecha_mantencion = ?, km_mantencion = ?, km_mensual = ?, "
                        "intervalo_km = ?, acepta_avisos = ? WHERE id = ? RETURNING *",
                        nuevo["patente"],
                        nuevo["modelo"],
                        nuevo["tipo_cliente"],
                        nuevo["fecha_mantencion"],
                        nuevo["km_mantencion"],
                        nuevo["km_mensual"],
                        nuevo["intervalo_km"],
                        int(nuevo["acepta_avisos"]),
                        id_vehiculo,
                    )
                    return responder(vehiculo_con_calculos(filas[0], hoy))

                if metodo == "DELETE":
                    await self.consultar("DELETE FROM vehiculos WHERE id = ?", id_vehiculo)
                    return responder({
                        "mensaje": f"Vehículo {id_vehiculo} ({fila_actual['patente']}) eliminado",
                        "eliminado": fila_a_dict(fila_actual),
                    })

            # Ruta /recordatorios
            if partes == ["recordatorios"]:
                if metodo != "GET":
                    return responder(
                        {"error": f"Método {metodo} no permitido en /recordatorios", "permitidos": ["GET"]},
                        405,
                        {"Allow": "GET"},
                    )
                _, hoy, err = leer_parametros(url, ["fecha"])
                if err:
                    return responder({"error": err}, 400)

                vehiculos = await self.listar_todos(hoy)
                avisar = []
                sin_autorizacion = []

                for v in vehiculos:
                    aviso = reglas.generar_recordatorio(v, v["calculado"])
                    if aviso is None:
                        continue
                    ficha = {
                        "id": v["id"],
                        "patente": v["patente"],
                        "modelo": v["modelo"],
                        "tipo_cliente": v["tipo_cliente"],
                        "prioridad": aviso["prioridad"],
                        "motivos": aviso["motivos"],
                        "mensaje": aviso["mensaje"],
                    }
                    dias = v["calculado"]["proxima_mantencion"]["dias_restantes"]
                    if v["acepta_avisos"]:
                        avisar.append((dias, ficha))
                    else:
                        sin_autorizacion.append(ficha)

                orden_prioridad = {"alta": 0, "media": 1, "baja": 2}
                avisar.sort(key=lambda item: (orden_prioridad[item[1]["prioridad"]], item[0]))

                lista_recordatorios = []
                for _, ficha in avisar:
                    lista_recordatorios.append(ficha)

                lista_sin_auto = []
                for ficha in sin_autorizacion:
                    lista_sin_auto.append({
                        "id": ficha["id"],
                        "patente": ficha["patente"],
                        "modelo": ficha["modelo"],
                        "motivos": ficha["motivos"],
                    })

                return responder({
                    "fecha_de_referencia": hoy.isoformat(),
                    "total": len(lista_recordatorios),
                    "recordatorios": lista_recordatorios,
                    "sin_autorizacion": {
                        "total": len(lista_sin_auto),
                        "nota": "Necesitan aviso pero el cliente no autorizó mensajes; pedir autorización en la próxima visita.",
                        "vehiculos": lista_sin_auto,
                    },
                })

            # Ruta /resumen
            if partes == ["resumen"]:
                if metodo != "GET":
                    return responder(
                        {"error": f"Método {metodo} no permitido en /resumen", "permitidos": ["GET"]},
                        405,
                        {"Allow": "GET"},
                    )
                _, hoy, err = leer_parametros(url, ["fecha"])
                if err:
                    return responder({"error": err}, 400)

                vehiculos = await self.listar_todos(hoy)
                datos_resumen = reglas.generar_resumen(vehiculos)
                respuesta = {"fecha_de_referencia": hoy.isoformat()}
                respuesta.update(datos_resumen)
                return responder(respuesta)

            # Cualquier otra ruta -> 404
            return responder(
                {"error": f"Ruta no encontrada: {url.path[:80]}", "ayuda": "Abre / para ver las rutas disponibles"},
                404,
            )

        except Exception as e:
            print("Error interno:", repr(e))
            return responder({"error": "Error interno del servidor"}, 500)
