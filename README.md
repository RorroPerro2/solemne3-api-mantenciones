# API REST - Recordatorios de mantención para taller mecánico

API REST escrita en **Python** para ayudar al taller mecánico de mi familia a saber a qué clientes hay que avisarles cuándo les toca su próxima mantención o su revisión técnica. Proyecto de Solemne 3 para Taller de Programación II (Universidad San Sebastián).

## Cómo acceder a la API

**URL base:** [https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev](https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev)

- **Servicio:** Cloudflare Workers (plan gratuito) con base de datos Cloudflare D1.
- **Acceso:** público en HTTPS, responde JSON directo desde cualquier navegador sin contraseña ni inicio de sesión.

URLs listas para abrir en el navegador:

| Qué muestra | URL |
|---|---|
| Presentación de la API y rutas | https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev/ |
| Listado de vehículos | https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev/vehiculos |
| Un vehículo por ID | https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev/vehiculos/1 |
| Filtro por mantención vencida | https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev/vehiculos?estado=vencida |
| Filtro por clientes de flota | https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev/vehiculos?tipo_cliente=Flota |
| Lista de clientes a avisar hoy | https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev/recordatorios |
| Resumen general del taller | https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev/resumen |
| Simular otra fecha | https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev/recordatorios?fecha=2027-01-15 |
| Panel web para probar la API (GitHub Pages) | https://rorroperro2.github.io/solemne3-api-mantenciones/ |

Para probar `POST`, `PUT`, `PATCH` y `DELETE` se pueden usar los [ejemplos de uso](#ejemplos-de-uso) de más abajo. Todos los registros cargados son **ficticios** y no corresponden a personas ni autos reales.

## Integrante

| Nombre completo | Sección |
|---|---|
| Germán Mateo Gutiérrez Cariboni | 27084 |

## El problema

**1. ¿Cuál es el problema?**  
Mi familia tiene un taller mecánico donde se hacen mantenciones preventivas, frenos, embrague y suspensión. Hoy, cuando un auto termina su servicio y sale del taller, nadie hace seguimiento de cuándo le toca volver. Todo queda en manos de que el cliente se acuerde, y en la práctica pasan tres cosas todas las semanas:

- Llegan vehículos pasados por miles de kilómetros cuando ya falló algo (por ejemplo, pastillas gastadas que terminan rayando el disco de freno, saliendo mucho más caro que una mantención normal).
- Clientes habituales dejan de venir y nadie nota si se atrasaron o si cambiaron de taller.
- Mucha gente llega apurada el mismo mes de su revisión técnica, o después de que se la rechazan, cuando con una pre-revisión el mes anterior se habrían evitado el rechazo.

En el caso de empresas con furgones o camionetas de trabajo, recorren entre 3.000 y 5.000 km al mes, por lo que su mantención se cumple en pocas semanas y llevar eso de memoria no funciona. Como consecuencia, el cliente termina gastando más en arreglos evitables y el taller pierde trabajo recurrente y orden en su agenda.

**2. ¿A quién afecta?**  
Al taller mecánico de mi familia (dueños y persona a cargo de recepción) y a sus clientes, tanto particulares como empresas con flotas.

**3. ¿Qué datos hay que guardar o consultar?**  
De cada vehículo se guarda: patente (del último dígito sale el mes de revisión técnica en Chile), modelo, tipo de cliente (`Particular` o `Flota`), fecha y kilometraje de la última mantención, kilometraje mensual aproximado (se le pregunta al cliente en recepción), cada cuántos km le corresponde mantención y si el cliente autorizó recibir avisos. Con eso la API calcula el kilometraje estimado a la fecha, cuándo toca la próxima mantención, el estado (`Vencida`, `Próxima` o `Al día`), la ventana de revisión técnica y un mensaje listo para enviar. No se guardan nombres, teléfonos ni RUT por privacidad; esos datos quedan solo en el registro privado del taller asociados a la patente.

**4. ¿Por qué una API?**  
Porque esos mismos cálculos se necesitan desde distintos lados sin repetir la lógica:

- Un panel web simple para recepción (`docs/index.html`) que muestra cada día a quién avisar y deja actualizar el kilometraje cuando el auto vuelve.
- Un flujo automático a futuro (por ejemplo con n8n) que consulte `GET /recordatorios` en la mañana y envíe mensajes de WhatsApp solo a quienes aceptaron avisos.
- El sistema interno del taller que estamos armando, que puede leer `GET /resumen` para ver cuántos autos están vencidos o próximos a vencer.

## Recurso y campos

El recurso principal es **`/vehiculos`**.

| Campo | Tipo | Obligatorio | Reglas de validación |
|---|---|---|---|
| `id` | entero | No (lo asigna la BD) | Autoincremental. Si se envía en el JSON se rechaza con 400. |
| `patente` | texto | Sí | Formato chileno `ABCD12` o `AB1234`. Se guarda en mayúsculas y sin guiones. Debe ser única (409 si ya existe). |
| `modelo` | texto | Sí | Entre 2 y 40 caracteres, sin saltos de línea. |
| `tipo_cliente` | categoría | Sí | `Particular` o `Flota`. |
| `fecha_mantencion` | fecha | Sí | Formato `AAAA-MM-DD`, fecha real entre `2000-01-01` y la fecha actual (no futura). |
| `km_mantencion` | entero | Sí | Entre `0` y `999.999`. |
| `km_mensual` | entero | Sí | Entre `100` y `10.000`. |
| `intervalo_km` | entero | No (defecto `10000`) | Entre `5.000` y `30.000`. |
| `acepta_avisos` | booleano | No (defecto `false`) | `true` o `false`. Sin autorización no entra en la lista de envíos. |

Además, cada vez que se consulta un vehículo la API agrega un bloque `calculado` (no se guarda en la base porque depende del día):

| Campo calculado | Descripción |
|---|---|
| `km_estimado_hoy` | Kilometraje estimado a la fecha de consulta según `km_mantencion`, `km_mensual` y los días transcurridos. |
| `proxima_mantencion` | Fecha estimada, kilometraje objetivo, criterio (`kilometraje` o `tiempo (12 meses)`) y `dias_restantes`. |
| `estado` | `Vencida` (menos de 0 días), `Próxima` (entre 0 y 30 días) o `Al día` (más de 30 días). |
| `revision_tecnica` | Mes asignado según último dígito de la patente, rango de fechas (`puede_hacerse_desde` y `plazo_hasta`) y si está `en_plazo`. |

**Reglas implementadas en `src/reglas.py`:**

1. **Próxima mantención:** se toma lo que ocurra primero entre completar `intervalo_km` o pasar 12 meses desde la última mantención.
2. **Calendario de revisión técnica en Chile (vehículos livianos):** dígito 9 en enero, 0 en febrero, 1 en abril, 2 en mayo, 3 en junio, 4 en julio, 5 en agosto, 6 en septiembre, 7 en octubre y 8 en noviembre. Como se puede adelantar al mes anterior, la ventana `en_plazo` abre desde el día 1 del mes previo.
3. **Prioridad de recordatorios:** `alta` si la mantención está vencida, `media` si falta 30 días o menos y `baja` si solo corresponde revisión técnica. Si `acepta_avisos` es `false`, aparece en `sin_autorizacion` para pedir permiso en la próxima visita.

## Endpoints

| Método | Ruta | Qué hace | Código OK | Errores posibles |
|---|---|---|---|---|
| `GET` | `/` | Presentación de la API, campos y lista de rutas | 200 | 405 |
| `GET` | `/vehiculos` | Lista vehículos. Filtros opcionales: `?estado=`, `?tipo_cliente=`, `?fecha=` | 200 | 400 |
| `GET` | `/vehiculos/{id}` | Obtiene un vehículo con sus cálculos (`?fecha=` opcional) | 200 | 400, 404 |
| `POST` | `/vehiculos` | Registra un vehículo nuevo (devuelve cabecera `Location`) | 201 | 400, 409, 413 |
| `PUT` | `/vehiculos/{id}` | Reemplaza todos los datos del vehículo | 200 | 400, 404, 409, 413 |
| `PATCH` | `/vehiculos/{id}` | Actualiza solo los campos enviados | 200 | 400, 404, 409, 413 |
| `DELETE` | `/vehiculos/{id}` | Elimina un vehículo por ID | 200 | 400, 404 |
| `GET` | `/recordatorios` | Lista priorizada de clientes a avisar y mensaje sugerido (`?fecha=` opcional) | 200 | 400 |
| `GET` | `/resumen` | Conteo por estado, tipo de cliente y los 3 autos más atrasados (`?fecha=` opcional) | 200 | 400 |

Códigos de error manejados:
- `400`: faltan campos obligatorios, tipo incorrecto, fuera de rango, parámetro no válido o JSON mal formado.
- `404`: ruta o ID de vehículo no encontrado.
- `405`: método HTTP no permitido en esa ruta (incluye cabecera `Allow`).
- `409`: patente repetida o límite máximo de 200 vehículos alcanzado.
- `413`: cuerpo JSON mayor a 1 KB (1024 bytes).
- `429`: se superó el límite de 20 peticiones cada 10 segundos desde la misma IP.
- `500`: error interno genérico, sin exponer trazas ni detalles internos.

## Ejemplos de uso

Los ejemplos están probados en **PowerShell** (Windows). Primero definimos la URL base:

```powershell
$api = "https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev"
```

En los `GET` usamos `?fecha=2026-12-01` para que los números coincidan exactamente con las salidas mostradas (sin ese parámetro usa la fecha actual de Chile).

### GET - Obtener un vehículo

```powershell
Invoke-RestMethod "$api/vehiculos/1?fecha=2026-12-01" | ConvertTo-Json -Depth 5
```

Respuesta `200`:

```json
{
  "id": 1,
  "patente": "AUTO19",
  "modelo": "Toyota Yaris 2016",
  "tipo_cliente": "Particular",
  "fecha_mantencion": "2026-06-10",
  "km_mantencion": 58000,
  "km_mensual": 1200,
  "intervalo_km": 10000,
  "acepta_avisos": true,
  "calculado": {
    "km_estimado_hoy": 64859,
    "proxima_mantencion": {
      "fecha": "2027-02-19",
      "km": 68000,
      "por": "kilometraje",
      "dias_restantes": 80
    },
    "estado": "Al día",
    "revision_tecnica": {
      "mes": "enero",
      "puede_hacerse_desde": "2026-12-01",
      "plazo_hasta": "2027-01-31",
      "en_plazo": true
    }
  }
}
```

### GET - Listar con filtro

```powershell
Invoke-RestMethod "$api/vehiculos?estado=vencida&fecha=2026-12-01" | ConvertTo-Json -Depth 6
```

Respuesta `200` (ejemplo del primer resultado; en total devuelve 3 vehículos: `FURG04`, `CASA30` y `LUNA61`):

```json
{
  "fecha_de_referencia": "2026-12-01",
  "filtros": {
    "estado": "vencida",
    "fecha": "2026-12-01"
  },
  "total": 3,
  "vehiculos": [
    {
      "id": 2,
      "patente": "FURG04",
      "modelo": "Hyundai H-1 2019",
      "tipo_cliente": "Flota",
      "fecha_mantencion": "2026-08-20",
      "km_mantencion": 141500,
      "km_mensual": 4200,
      "intervalo_km": 10000,
      "acepta_avisos": true,
      "calculado": {
        "km_estimado_hoy": 155712,
        "proxima_mantencion": {
          "fecha": "2026-10-31",
          "km": 151500,
          "por": "kilometraje",
          "dias_restantes": -31
        },
        "estado": "Vencida",
        "revision_tecnica": {
          "mes": "julio",
          "puede_hacerse_desde": "2027-06-01",
          "plazo_hasta": "2027-07-31",
          "en_plazo": false
        }
      }
    }
  ]
}
```

### POST - Registrar un vehículo

```powershell
$nuevo = @{
    patente = "KIAR10"
    modelo = "Kia Rio 2019"
    tipo_cliente = "Particular"
    fecha_mantencion = "2026-11-20"
    km_mantencion = 45000
    km_mensual = 1500
    acepta_avisos = $true
} | ConvertTo-Json

$creado = Invoke-RestMethod "$api/vehiculos" -Method Post -Body $nuevo -ContentType "application/json"
$creado | ConvertTo-Json -Depth 5
$id = $creado.id
```

Respuesta `201` (incluye cabecera `Location: /vehiculos/9`; el número de `id` puede variar según los registros creados antes):

```json
{
  "id": 9,
  "patente": "KIAR10",
  "modelo": "Kia Rio 2019",
  "tipo_cliente": "Particular",
  "fecha_mantencion": "2026-11-20",
  "km_mantencion": 45000,
  "km_mensual": 1500,
  "intervalo_km": 10000,
  "acepta_avisos": true,
  "calculado": {
    "km_estimado_hoy": 45542,
    "proxima_mantencion": {
      "fecha": "2027-06-11",
      "km": 55000,
      "por": "kilometraje",
      "dias_restantes": 192
    },
    "estado": "Al día",
    "revision_tecnica": {
      "mes": "febrero",
      "puede_hacerse_desde": "2027-01-01",
      "plazo_hasta": "2027-02-28",
      "en_plazo": false
    }
  }
}
```

### PUT - Reemplazar todos los datos

```powershell
$completo = @{
    patente = "KIAR10"
    modelo = "Kia Rio 5 2019"
    tipo_cliente = "Flota"
    fecha_mantencion = "2026-11-20"
    km_mantencion = 45000
    km_mensual = 3200
    intervalo_km = 10000
    acepta_avisos = $true
} | ConvertTo-Json

Invoke-RestMethod "$api/vehiculos/$id" -Method Put -Body $completo -ContentType "application/json" | ConvertTo-Json -Depth 5
```

Respuesta `200`: devuelve el vehículo actualizado y recalcula la próxima mantención para `2027-02-23`.

```json
{
  "id": 9,
  "patente": "KIAR10",
  "modelo": "Kia Rio 5 2019",
  "tipo_cliente": "Flota",
  "fecha_mantencion": "2026-11-20",
  "km_mantencion": 45000,
  "km_mensual": 3200,
  "intervalo_km": 10000,
  "acepta_avisos": true,
  "calculado": {
    "km_estimado_hoy": 46156,
    "proxima_mantencion": {
      "fecha": "2027-02-23",
      "km": 55000,
      "por": "kilometraje",
      "dias_restantes": 84
    },
    "estado": "Al día",
    "revision_tecnica": {
      "mes": "febrero",
      "puede_hacerse_desde": "2027-01-01",
      "plazo_hasta": "2027-02-28",
      "en_plazo": false
    }
  }
}
```

### PATCH - Modificar solo algunos campos

```powershell
Invoke-RestMethod "$api/vehiculos/$id" -Method Patch -Body '{"km_mensual": 4500}' -ContentType "application/json" | ConvertTo-Json -Depth 5
```

Respuesta `200`: mantiene el resto de los campos intactos, cambia `km_mensual` a `4500` y recalcula la fecha de mantención a `2027-01-27`.

```json
{
  "id": 9,
  "patente": "KIAR10",
  "modelo": "Kia Rio 5 2019",
  "tipo_cliente": "Flota",
  "fecha_mantencion": "2026-11-20",
  "km_mantencion": 45000,
  "km_mensual": 4500,
  "intervalo_km": 10000,
  "acepta_avisos": true,
  "calculado": {
    "km_estimado_hoy": 46626,
    "proxima_mantencion": {
      "fecha": "2027-01-27",
      "km": 55000,
      "por": "kilometraje",
      "dias_restantes": 57
    },
    "estado": "Al día",
    "revision_tecnica": {
      "mes": "febrero",
      "puede_hacerse_desde": "2027-01-01",
      "plazo_hasta": "2027-02-28",
      "en_plazo": false
    }
  }
}
```

### DELETE - Eliminar un vehículo

```powershell
Invoke-RestMethod "$api/vehiculos/$id" -Method Delete | ConvertTo-Json -Depth 5
```

Respuesta `200`:

```json
{
  "mensaje": "Vehículo 9 (KIAR10) eliminado",
  "eliminado": {
    "id": 9,
    "patente": "KIAR10",
    "modelo": "Kia Rio 5 2019",
    "tipo_cliente": "Flota",
    "fecha_mantencion": "2026-11-20",
    "km_mantencion": 45000,
    "km_mensual": 4500,
    "intervalo_km": 10000,
    "acepta_avisos": true
  }
}
```

### Consultas de lógica del taller (`/recordatorios` y `/resumen`)

```powershell
Invoke-RestMethod "$api/recordatorios?fecha=2026-12-01" | ConvertTo-Json -Depth 5
Invoke-RestMethod "$api/resumen?fecha=2026-12-01" | ConvertTo-Json -Depth 5
```

Respuesta de `/resumen` (`200`):

```json
{
  "fecha_de_referencia": "2026-12-01",
  "total_vehiculos": 8,
  "mantencion": {
    "Vencida": 3,
    "Próxima": 2,
    "Al día": 3
  },
  "por_tipo_cliente": {
    "Particular": 5,
    "Flota": 3
  },
  "revision_tecnica_en_plazo": 1,
  "clientes_a_contactar": 5,
  "sin_autorizacion_para_avisar": 1,
  "km_mensual_promedio": 2188,
  "mas_atrasados": [
    { "id": 6, "patente": "LUNA61", "modelo": "Kia Morning 2015", "dias_de_atraso": 78 },
    { "id": 2, "patente": "FURG04", "modelo": "Hyundai H-1 2019", "dias_de_atraso": 31 },
    { "id": 4, "patente": "CASA30", "modelo": "Suzuki Swift 2020", "dias_de_atraso": 11 }
  ]
}
```

### Ejemplos de errores

| Petición | Código | Respuesta |
|---|---|---|
| `POST /vehiculos` con campos faltantes | 400 | `{"error": "Faltan campos obligatorios: modelo, tipo_cliente, fecha_mantencion, km_mantencion, km_mensual"}` |
| `POST /vehiculos` con `"km_mensual": "1500"` | 400 | `{"error": "'km_mensual' debe ser un número entero, sin comillas ni decimales"}` |
| `POST /vehiculos` con patente repetida (`AUTO19`) | 409 | `{"error": "La patente AUTO19 ya está registrada en el vehículo 1"}` |
| `GET /vehiculos/999` | 404 | `{"error": "No existe un vehículo con id 999"}` |
| `GET /vehiculos?estado=otra` | 400 | `{"error": "'estado' debe ser: vencida, proxima o al-dia"}` |
| `DELETE /vehiculos` | 405 | `{"error": "Método DELETE no permitido en /vehiculos", "permitidos": ["GET", "POST"]}` |

### Ejemplos con curl y Python `requests`

Con `curl` (Git Bash, macOS o Linux):

```bash
API="https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev"
curl "$API/vehiculos?estado=vencida"
curl -X POST "$API/vehiculos" -H "Content-Type: application/json" -d '{"patente":"KIAR10","modelo":"Kia Rio 2019","tipo_cliente":"Particular","fecha_mantencion":"2026-11-20","km_mantencion":45000,"km_mensual":1500,"acepta_avisos":true}'
ID=9   # reemplazar por el id que devolvió el POST
curl -X PATCH "$API/vehiculos/$ID" -H "Content-Type: application/json" -d '{"km_mensual":4500}'
curl -X DELETE "$API/vehiculos/$ID"
curl -i "$API/vehiculos/999"
```

También hay un script en Python con `requests` en `pruebas/probar_api.py` que prueba todos los métodos y limpia el registro temporal al terminar:

```bash
pip install requests
python pruebas/probar_api.py
```

## Seguridad

Como la API queda pública en internet, se aplicaron las siguientes medidas:

- **Límite de peticiones (429):** configurado en `wrangler.toml` con `[[ratelimits]]` (`LIMITADOR`) a 20 peticiones cada 10 segundos por IP, respondiendo `429` con cabecera `Retry-After: 10`. Esto evita que alguien sature las cuotas gratuitas de la cuenta de Cloudflare.
- **Topes de datos:** máximo 200 vehículos en la base (`409` al intentar superar el tope), modelo de máximo 40 caracteres, rangos numéricos en todos los campos, tamaño máximo del cuerpo JSON de 1 KB (`413`) y consultas con `LIMIT`.
- **Validación de entrada:** se rechazan campos desconocidos, tipos equivocados, fechas inválidas o futuras, `NaN`/`Infinity` y patentes que no cumplan formato chileno.
- **Consultas parametrizadas:** todas las consultas SQL a D1 usan `?` y `.bind()` para evitar inyección SQL.
- **Errores sin información interna:** ante un fallo inesperado (`500`) solo responde `{"error": "Error interno del servidor"}` y el detalle queda solo en los logs del Worker.
- **Sin secretos ni datos personales:** el repositorio no contiene contraseñas ni tokens (`database_id` solo identifica la base dentro de la cuenta de Cloudflare). Tampoco se guardan nombres, teléfonos ni RUT.
- **CORS habilitado:** incluye `Access-Control-Allow-Origin: *` para que el cliente web en GitHub Pages pueda consultar la API.

## Cómo ejecutarla

### Publicación en Cloudflare Workers

1. Crear una base D1 en Cloudflare llamada `mantenciones-db` y copiar su `database_id` en `wrangler.toml`.
2. Conectar este repositorio desde **Workers y Pages -> Crear aplicación -> Connect GitHub** con el nombre `solemne3-api-mantenciones`, comando de compilación vacío y comando de implementación `npx wrangler deploy`.
3. Cada commit en `main` vuelve a desplegar la API automáticamente. La tabla `vehiculos` se crea sola en la primera consulta y carga 8 autos ficticios si está vacía.

### Ejecución y pruebas locales

```bash
# Levantar Worker y D1 en local (requiere Node.js 22+)
npx wrangler dev

# Correr pruebas de las reglas y validaciones (solo Python)
python pruebas/test_reglas.py

# Probar la API publicada de punta a punta
python pruebas/probar_api.py
```

### Cliente web (GitHub Pages)

El archivo `docs/index.html` es un cliente web estático que consume la API con `fetch`. Está publicado con GitHub Pages (**Settings -> Pages**, rama `main`, carpeta `/docs`) en https://rorroperro2.github.io/solemne3-api-mantenciones/

### Estructura del repositorio

```text
src/entry.py             Worker principal: rutas HTTP, consultas a D1 y limite de peticiones
src/reglas.py            Calculos del taller: mantencion, revision tecnica, avisos y resumen
src/validacion.py        Validacion de campos y mensajes de error 400
src/datos_ejemplo.py     8 vehiculos ficticios iniciales
wrangler.toml            Configuracion del Worker, base D1 y rate limit en Cloudflare
docs/index.html          Panel web simple para probar la API con fetch()
pruebas/test_reglas.py   Pruebas unitarias de reglas y validaciones
pruebas/probar_api.py    Script con Python requests para probar la API publicada
README.md                Documentacion del proyecto
```

## Herramientas de apoyo

La base de la API en Python sigue la estructura de la guía del curso adaptada al caso del taller familiar. Se utilizó asistencia de IA principalmente para armar el panel web opcional en HTML/JavaScript (`docs/index.html`) y como apoyo para revisar validaciones y sintaxis.
