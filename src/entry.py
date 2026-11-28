"""API REST · Recordatorios de mantención del taller mecánico familiar.

Recurso: /vehiculos (autos de clientes del taller, con datos ficticios).
Base de datos: Cloudflare D1 (SQLite), conectada con el nombre DB en wrangler.toml.
Límite de peticiones: binding LIMITADOR en wrangler.toml.

  GET    /                  presenta la API y lista sus rutas
  GET    /vehiculos         lista vehículos (?estado= ?tipo_cliente= ?fecha=)
  POST   /vehiculos         registra un vehículo
  GET    /vehiculos/{id}    obtiene uno, con sus cálculos (?fecha=)
  PUT    /vehiculos/{id}    reemplaza todos sus datos
  PATCH  /vehiculos/{id}    modifica algunos campos (ej. al registrar una mantención)
  DELETE /vehiculos/{id}    lo elimina
  GET    /recordatorios     a quién avisar y con qué mensaje (?fecha=)
  GET    /resumen           conteos para el dueño del taller (?fecha=)
"""
import json
import unicodedata
from datetime import date, datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

from js import Object
from pyodide.ffi import to_js
from workers import Response, WorkerEntrypoint

import reglas
from datos_ejemplo import VEHICULOS
from validacion import CAMPOS, DatoInvalido, describir_campos, leer_fecha, revisar_campo, validar

VERSION = "1.0.0"
MAX_VEHICULOS = 200      # filas que puede tener la tabla (409 al intentar pasar de ahí)
MAX_CUERPO = 1024        # bytes del JSON recibido (413 si es más grande)
COLUMNAS = list(CAMPOS)  # columnas de la tabla = campos del recurso, en el mismo orden

# Valores aceptados en ?estado= (se comparan sin tildes ni mayúsculas).
ESTADOS = {"vencida": reglas.VENCIDA, "proxima": reglas.PROXIMA, "al-dia": reglas.AL_DIA}

try:  # fecha de Chile continental; si el entorno no trae zonas horarias, se usa UTC-3
    from zoneinfo import ZoneInfo
    ZONA_CHILE = ZoneInfo("America/Santiago")
except Exception:
    ZONA_CHILE = timezone(timedelta(hours=-3))

# Cabeceras CORS: permiten que una página de otro dominio (el panel en GitHub Pages) use la API.
CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH, DELETE, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
}

# La base también valida (CHECK y UNIQUE): si algo se escapara del código, no entra.
CREAR_TABLA = """
CREATE TABLE IF NOT EXISTS vehiculos (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    patente          TEXT    NOT NULL UNIQUE CHECK (length(patente) = 6),
    modelo           TEXT    NOT NULL CHECK (length(modelo) BETWEEN 2 AND 40),
    tipo_cliente     TEXT    NOT NULL CHECK (tipo_cliente IN ('Particular', 'Flota')),
    fecha_mantencion TEXT    NOT NULL CHECK (fecha_mantencion GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    km_mantencion    INTEGER NOT NULL CHECK (km_mantencion BETWEEN 0 AND 999999),
    km_mensual       INTEGER NOT NULL CHECK (km_mensual BETWEEN 100 AND 10000),
    intervalo_km     INTEGER NOT NULL CHECK (intervalo_km BETWEEN 5000 AND 30000),
    acepta_avisos    INTEGER NOT NULL CHECK (acepta_avisos IN (0, 1))
)
"""


# ------------------------------------------------------------------ utilidades
class ErrorHTTP(Exception):
    """Error que se responde al cliente con su código (400, 404, 405, 409, 413) y un mensaje."""

    def __init__(self, estado, mensaje, cabeceras=None, **detalles):
        super().__init__(mensaje)
        self.estado = estado
        self.cuerpo = {"error": mensaje, **detalles}
        self.cabeceras = cabeceras


def responder(datos, estado=200, cabeceras=None):
    """Respuesta JSON legible en el navegador: con sangría y con tildes."""
    todas = {"Content-Type": "application/json; charset=utf-8", **CORS, **(cabeceras or {})}
    return Response(json.dumps(datos, ensure_ascii=False, indent=2), status=estado, headers=todas)


def hoy_en_chile():
    return datetime.now(ZONA_CHILE).date()


def sin_tildes(texto):
    """'Próxima' -> 'proxima', 'Al día' -> 'al-dia'. Para comparar lo que escribe el usuario."""
    texto = unicodedata.normalize("NFD", texto.strip().lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return "-".join(texto.replace("_", " ").replace("-", " ").split())


def leer_consulta(url, permitidos):
    """Lee los parámetros ?clave=valor. Devuelve (parámetros, fecha de referencia).

    ?fecha=AAAA-MM-DD permite ver cómo estarán los vehículos ese día;
    sin ella se usa la fecha de hoy en Chile."""
    consulta = parse_qs(url.query, keep_blank_values=True)
    desconocidos = [p for p in consulta if p not in permitidos]
    if desconocidos:
        raise ErrorHTTP(400, f"Parámetro no reconocido: {', '.join(desconocidos)[:60]}",
                        permitidos=list(permitidos))
    parametros = {p: valores[-1].strip() for p, valores in consulta.items() if valores[-1].strip()}
    hoy = hoy_en_chile()
    if "fecha" in parametros:
        hoy = leer_fecha(parametros["fecha"])
        if hoy is None or not date(2000, 1, 1) <= hoy <= date(2099, 12, 31):
            raise ErrorHTTP(400, "'fecha' debe tener formato AAAA-MM-DD, entre 2000 y 2099")
    return parametros, hoy


def leer_id(texto):
    if not (texto.isascii() and texto.isdigit()) or not 1 <= int(texto) <= 999_999_999:
        raise ErrorHTTP(400, "El id debe ser un número entero positivo, por ejemplo /vehiculos/1")
    return int(texto)


async def leer_json(request):
    """Lee el cuerpo de la petición como JSON, con tope de tamaño."""
    largo = request.headers.get("Content-Length")
    if largo and largo.isdigit() and int(largo) > MAX_CUERPO:
        raise ErrorHTTP(413, f"El cuerpo supera el máximo de {MAX_CUERPO} bytes")
    texto = await request.text()
    if len(texto.encode("utf-8")) > MAX_CUERPO:
        raise ErrorHTTP(413, f"El cuerpo supera el máximo de {MAX_CUERPO} bytes")
    if not texto.strip():
        raise DatoInvalido("Falta el cuerpo: envíe los datos del vehículo en formato JSON")
    try:
        return json.loads(texto, parse_constant=rechazar_constante)
    except (ValueError, RecursionError):
        raise DatoInvalido("El cuerpo no es un JSON válido") from None


def rechazar_constante(nombre):
    """json.loads acepta NaN e Infinity, que no son JSON estándar: se rechazan."""
    raise ValueError(nombre)


def a_dict(fila):
    """Fila de la base -> datos guardados del vehículo (SQLite devuelve 1/0 en vez de true/false)."""
    vehiculo = {"id": fila["id"], **{c: fila[c] for c in COLUMNAS}}
    vehiculo["acepta_avisos"] = bool(vehiculo["acepta_avisos"])
    return vehiculo


def a_vehiculo(fila, hoy):
    """Datos guardados + campos calculados a la fecha `hoy`."""
    vehiculo = a_dict(fila)
    vehiculo["calculado"] = reglas.analizar(vehiculo, hoy)
    return vehiculo


def valores_sql(datos, columnas):
    """Valores en el orden de las columnas. SQLite guarda true/false como 1/0."""
    return [int(datos[c]) if isinstance(datos[c], bool) else datos[c] for c in columnas]


def leer_resultado(resultado, campo):
    """Lee un campo de lo que devuelve Cloudflare (D1 o el limitador). Según la versión del
    runtime llega como objeto de JavaScript o ya convertido a diccionario de Python."""
    valor = resultado[campo] if isinstance(resultado, dict) else getattr(resultado, campo)
    return valor.to_py() if hasattr(valor, "to_py") else valor


# ------------------------------------------------------------------ Worker
class Default(WorkerEntrypoint):
    base_lista = False   # la tabla se revisa una sola vez por instancia del Worker

    async def fetch(self, request):
        try:
            if not await self.dentro_del_limite(request):
                return responder({"error": "Demasiadas peticiones. Espere 10 segundos y vuelva a intentar."},
                                 429, {"Retry-After": "10"})
            if request.method == "OPTIONS":   # consulta previa (CORS) que hace el navegador
                return Response(None, status=204, headers=CORS)
            return await self.atender(request)
        except ErrorHTTP as error:
            return responder(error.cuerpo, error.estado, error.cabeceras)
        except DatoInvalido as error:
            return responder({"error": str(error)}, 400)
        except Exception as error:
            # El detalle queda en el registro del Worker; al cliente no se le revela nada interno.
            print("Error interno:", repr(error))
            return responder({"error": "Error interno del servidor. Intente de nuevo más tarde."}, 500)

    async def atender(self, request):
        """Elige la acción según la ruta y el método. Si el método no corresponde: 405."""
        url = urlparse(request.url)
        partes = [p for p in url.path.split("/") if p]

        if not partes:
            rutas = {"GET": self.presentar}
        elif partes == ["vehiculos"]:
            rutas = {"GET": self.listar, "POST": self.crear}
        elif len(partes) == 2 and partes[0] == "vehiculos":
            rutas = {"GET": self.obtener, "PUT": self.reemplazar,
                     "PATCH": self.modificar, "DELETE": self.eliminar}
        elif partes == ["recordatorios"]:
            rutas = {"GET": self.recordatorios}
        elif partes == ["resumen"]:
            rutas = {"GET": self.resumen}
        else:
            raise ErrorHTTP(404, f"Ruta no encontrada: {url.path[:80]}",
                            ayuda="Abra / para ver las rutas disponibles")

        metodo = "GET" if request.method == "HEAD" else request.method   # HEAD = GET sin cuerpo
        accion = rutas.get(metodo)
        if accion is None:
            permitidos = ", ".join(rutas)
            raise ErrorHTTP(405, f"Método {request.method} no permitido en {url.path[:80]}",
                            {"Allow": permitidos}, permitidos=list(rutas))
        return await accion(request, url, partes)

    # -------------------------------------------------------------- base de datos
    async def ejecutar(self, consulta, *parametros):
        """Ejecuta SQL en D1. Los datos van siempre como parámetros (?), nunca pegados al texto."""
        sentencia = self.env.DB.prepare(consulta)
        if parametros:
            sentencia = sentencia.bind(*parametros)
        resultado = await sentencia.run()
        return leer_resultado(resultado, "results") or []

    async def sql(self, consulta, *parametros):
        if not Default.base_lista:
            await self.preparar_base()
        return await self.ejecutar(consulta, *parametros)

    async def preparar_base(self):
        """Crea la tabla la primera vez y, si está vacía, carga los vehículos de ejemplo."""
        await self.ejecutar(CREAR_TABLA)
        total = (await self.ejecutar("SELECT COUNT(*) AS n FROM vehiculos"))[0]["n"]
        if total == 0:
            marcas = "(" + ", ".join("?" * len(COLUMNAS)) + ")"
            valores = [int(v) if isinstance(v, bool) else v for fila in VEHICULOS for v in fila]
            await self.ejecutar(f"INSERT OR IGNORE INTO vehiculos ({', '.join(COLUMNAS)}) "
                                f"VALUES {', '.join([marcas] * len(VEHICULOS))}", *valores)
        Default.base_lista = True

    async def escribir(self, consulta, *parametros, patente=None):
        """INSERT/UPDATE que puede chocar con la patente única (dos peticiones al mismo tiempo)."""
        try:
            return await self.sql(consulta, *parametros)
        except Exception as error:
            if "UNIQUE" in str(error):
                raise ErrorHTTP(409, f"La patente {patente} ya está registrada") from None
            raise

    async def buscar(self, id_vehiculo):
        filas = await self.sql("SELECT * FROM vehiculos WHERE id = ?", id_vehiculo)
        if not filas:
            raise ErrorHTTP(404, f"No existe un vehículo con id {id_vehiculo}")
        return filas[0]

    async def revisar_patente(self, patente, id_propio=0):
        """409 si la patente ya pertenece a otro vehículo."""
        filas = await self.sql("SELECT id FROM vehiculos WHERE patente = ? AND id != ?",
                               patente, id_propio)
        if filas:
            raise ErrorHTTP(409, f"La patente {patente} ya está registrada en el vehículo {filas[0]['id']}")

    async def todos(self, hoy, tipo_cliente=None):
        if tipo_cliente:
            filas = await self.sql("SELECT * FROM vehiculos WHERE tipo_cliente = ? ORDER BY id LIMIT ?",
                                   tipo_cliente, MAX_VEHICULOS)
        else:
            filas = await self.sql("SELECT * FROM vehiculos ORDER BY id LIMIT ?", MAX_VEHICULOS)
        return [a_vehiculo(fila, hoy) for fila in filas]

    async def dentro_del_limite(self, request):
        """Límite de peticiones por IP (binding LIMITADOR de wrangler.toml)."""
        ip = request.headers.get("CF-Connecting-IP") or "sin-ip"
        resultado = await self.env.LIMITADOR.limit(to_js({"key": ip}, dict_converter=Object.fromEntries))
        return bool(leer_resultado(resultado, "success"))

    # -------------------------------------------------------------- rutas
    async def presentar(self, request, url, partes):
        base = f"{url.scheme}://{url.netloc}"
        return responder({
            "api": "Recordatorios de mantención · taller mecánico familiar",
            "para_que_sirve": "Calcula cuándo le toca la próxima mantención y la revisión técnica "
                              "a cada vehículo de los clientes del taller, y arma la lista de a quién avisar.",
            "version": VERSION,
            "datos": "Ficticios: las patentes y vehículos no corresponden a personas reales.",
            "fecha_de_referencia": hoy_en_chile().isoformat(),
            "recurso": "/vehiculos",
            "campos": describir_campos(),
            "rutas": [
                {"metodo": "GET", "ruta": "/vehiculos",
                 "hace": "Lista los vehículos. Filtros opcionales: ?estado=vencida|proxima|al-dia, "
                         "?tipo_cliente=Particular|Flota, ?fecha=AAAA-MM-DD"},
                {"metodo": "GET", "ruta": "/vehiculos/{id}", "hace": "Obtiene un vehículo con sus cálculos"},
                {"metodo": "POST", "ruta": "/vehiculos", "hace": "Registra un vehículo (JSON en el cuerpo)"},
                {"metodo": "PUT", "ruta": "/vehiculos/{id}", "hace": "Reemplaza todos los datos de un vehículo"},
                {"metodo": "PATCH", "ruta": "/vehiculos/{id}", "hace": "Modifica solo los campos enviados"},
                {"metodo": "DELETE", "ruta": "/vehiculos/{id}", "hace": "Elimina un vehículo"},
                {"metodo": "GET", "ruta": "/recordatorios",
                 "hace": "Clientes a contactar, con motivo, prioridad y mensaje listo para WhatsApp"},
                {"metodo": "GET", "ruta": "/resumen",
                 "hace": "Mantenciones vencidas, próximas y al día, y revisiones técnicas en plazo"},
            ],
            "pruebe_en_el_navegador": [
                f"{base}/vehiculos",
                f"{base}/vehiculos/1",
                f"{base}/vehiculos?estado=vencida",
                f"{base}/recordatorios",
                f"{base}/resumen",
            ],
        })

    async def listar(self, request, url, partes):
        parametros, hoy = leer_consulta(url, ("estado", "tipo_cliente", "fecha"))
        tipo = None
        if "tipo_cliente" in parametros:
            tipo = revisar_campo("tipo_cliente", parametros["tipo_cliente"], hoy)
        vehiculos = await self.todos(hoy, tipo)
        if "estado" in parametros:
            estado = ESTADOS.get(sin_tildes(parametros["estado"]))
            if estado is None:
                raise ErrorHTTP(400, f"'estado' debe ser uno de: {', '.join(ESTADOS)}")
            vehiculos = [v for v in vehiculos if v["calculado"]["estado"] == estado]
        return responder({
            "fecha_de_referencia": hoy.isoformat(),
            "filtros": parametros,
            "total": len(vehiculos),
            "vehiculos": vehiculos,
        })

    async def obtener(self, request, url, partes):
        id_vehiculo = leer_id(partes[1])
        _, hoy = leer_consulta(url, ("fecha",))
        return responder(a_vehiculo(await self.buscar(id_vehiculo), hoy))

    async def crear(self, request, url, partes):
        hoy = hoy_en_chile()
        datos = validar(await leer_json(request), hoy)
        total = (await self.sql("SELECT COUNT(*) AS n FROM vehiculos"))[0]["n"]
        if total >= MAX_VEHICULOS:
            raise ErrorHTTP(409, f"Se alcanzó el máximo de {MAX_VEHICULOS} vehículos. "
                                 "Elimine alguno antes de registrar otro.")
        await self.revisar_patente(datos["patente"])
        marcas = ", ".join("?" * len(COLUMNAS))
        filas = await self.escribir(
            f"INSERT INTO vehiculos ({', '.join(COLUMNAS)}) VALUES ({marcas}) RETURNING *",
            *valores_sql(datos, COLUMNAS), patente=datos["patente"])
        nuevo = a_vehiculo(filas[0], hoy)
        return responder(nuevo, 201, {"Location": f"/vehiculos/{nuevo['id']}"})

    async def reemplazar(self, request, url, partes):
        id_vehiculo = leer_id(partes[1])
        await self.buscar(id_vehiculo)
        hoy = hoy_en_chile()
        datos = validar(await leer_json(request), hoy)
        await self.revisar_patente(datos["patente"], id_vehiculo)
        asignaciones = ", ".join(f"{c} = ?" for c in COLUMNAS)
        filas = await self.escribir(
            f"UPDATE vehiculos SET {asignaciones} WHERE id = ? RETURNING *",
            *valores_sql(datos, COLUMNAS), id_vehiculo, patente=datos["patente"])
        return responder(a_vehiculo(filas[0], hoy))

    async def modificar(self, request, url, partes):
        id_vehiculo = leer_id(partes[1])
        await self.buscar(id_vehiculo)
        hoy = hoy_en_chile()
        datos = validar(await leer_json(request), hoy, parcial=True)
        if "patente" in datos:
            await self.revisar_patente(datos["patente"], id_vehiculo)
        # Solo nombres de columna conocidos (de CAMPOS): nunca texto del cliente dentro del SQL.
        columnas = [c for c in COLUMNAS if c in datos]
        asignaciones = ", ".join(f"{c} = ?" for c in columnas)
        filas = await self.escribir(
            f"UPDATE vehiculos SET {asignaciones} WHERE id = ? RETURNING *",
            *valores_sql(datos, columnas), id_vehiculo, patente=datos.get("patente"))
        return responder(a_vehiculo(filas[0], hoy))

    async def eliminar(self, request, url, partes):
        id_vehiculo = leer_id(partes[1])
        fila = await self.buscar(id_vehiculo)
        await self.sql("DELETE FROM vehiculos WHERE id = ?", id_vehiculo)
        return responder({"mensaje": f"Vehículo {id_vehiculo} ({fila['patente']}) eliminado",
                          "eliminado": a_dict(fila)})

    async def recordatorios(self, request, url, partes):
        _, hoy = leer_consulta(url, ("fecha",))
        avisar, sin_autorizacion = [], []
        for v in await self.todos(hoy):
            aviso = reglas.recordatorio(v, v["calculado"])
            if aviso is None:
                continue
            ficha = {"id": v["id"], "patente": v["patente"], "modelo": v["modelo"],
                     "tipo_cliente": v["tipo_cliente"], **aviso}
            dias = v["calculado"]["proxima_mantencion"]["dias_restantes"]
            (avisar if v["acepta_avisos"] else sin_autorizacion).append((dias, ficha))

        orden = {"alta": 0, "media": 1, "baja": 2}
        avisar.sort(key=lambda par: (orden[par[1]["prioridad"]], par[0]))
        return responder({
            "fecha_de_referencia": hoy.isoformat(),
            "total": len(avisar),
            "recordatorios": [ficha for _, ficha in avisar],
            "sin_autorizacion": {
                "total": len(sin_autorizacion),
                "nota": "Necesitan aviso, pero el cliente no autorizó mensajes: "
                        "pedir autorización en su próxima visita.",
                "vehiculos": [{"id": f["id"], "patente": f["patente"], "modelo": f["modelo"],
                               "motivos": f["motivos"]} for _, f in sin_autorizacion],
            },
        })

    async def resumen(self, request, url, partes):
        _, hoy = leer_consulta(url, ("fecha",))
        return responder({"fecha_de_referencia": hoy.isoformat(), **reglas.resumen(await self.todos(hoy))})
