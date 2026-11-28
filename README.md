# API REST · Recordatorios de mantención del taller familiar

API REST escrita en **Python** que le dice al taller mecánico de la familia de uno de nosotros **a qué clientes avisar y por qué**: cuándo le toca la próxima mantención a cada auto y cuándo su revisión técnica. Solemne 3 · Taller de Programación II · Universidad San Sebastián.

## Cómo acceder a la API

### URL base: [https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev](https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev)

- **Servicio:** Cloudflare Workers (plan gratuito), con base de datos Cloudflare D1.
- **Acceso:** público, sin instalar nada ni iniciar sesión. Responde JSON en cualquier navegador.

URL listas para pegar en la barra de direcciones:

| Qué muestra | URL |
|---|---|
| La API y sus rutas | https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev/ |
| Listado de vehículos | https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev/vehiculos |
| Un vehículo | https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev/vehiculos/1 |
| Filtro: mantención vencida | https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev/vehiculos?estado=vencida |
| Filtro: clientes con flota | https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev/vehiculos?tipo_cliente=Flota |
| A quién avisar hoy | https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev/recordatorios |
| Resumen para el dueño | https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev/resumen |
| Ver cómo estará en otra fecha | https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev/recordatorios?fecha=2027-01-15 |

POST, PUT, PATCH y DELETE se prueban con los [ejemplos de uso](#ejemplos-de-uso). Todos los datos son **ficticios**: las patentes y los vehículos no corresponden a personas reales.

## Integrantes

| Nombre completo | Sección |
|---|---|
| Germán Mateo Gutiérrez Cariboni | 27084 |
| NOMBRE COMPLETO DEL COMPAÑERO/A | SECCIÓN |

## El problema

**1. ¿Cuál es el problema?** La familia de Germán tiene un taller mecánico con varias sucursales (mantenciones, frenos, embrague, suspensión). Cuando un auto sale del taller, nadie le hace seguimiento: que vuelva a su próxima mantención depende de que el cliente se acuerde. Esto pasa todas las semanas:

- llegan autos con la mantención pasada por miles de kilómetros, cuando ya hay una falla. Por ejemplo, pastillas de freno gastadas hasta el metal que dañan el disco: una reparación mucho más cara que la mantención a tiempo;
- clientes que venían seguido dejan de aparecer y no se sabe si se fueron a otro taller;
- muchos llegan con apuro el mismo mes de su revisión técnica (o después de que se la rechazaron), cuando una pre-revisión el mes anterior les habría evitado el problema.

Los vehículos de empresas (furgones de reparto, camionetas) recorren 3.000 a 5.000 km al mes, así que su mantención se vence en pocas semanas. Hoy ese control se hace de memoria. **Consecuencias:** el cliente paga reparaciones más caras y anda con el auto en peor estado, y el taller pierde clientes recurrentes y no puede planificar el trabajo.

**2. ¿A quién afecta?** Al taller mecánico de la familia de Germán: a los dueños y a la recepción, que tendrían que hacer el seguimiento, y a sus clientes, tanto particulares como empresas con flotas.

**3. ¿Qué datos hay que guardar o consultar?** Por cada vehículo: patente (de su último dígito sale el mes de la revisión técnica), modelo, tipo de cliente, fecha y kilometraje de la última mantención, cuántos km recorre al mes (se le pregunta al cliente en recepción), cada cuántos km le corresponde mantención y si el cliente autorizó recibir avisos. Con eso la API calcula la fecha de la próxima mantención, el kilometraje estimado de hoy, si está vencida o próxima, el mes de la revisión técnica y el mensaje para el cliente. A propósito **no guarda nombres, teléfonos ni RUT**: el taller une la patente con el contacto en su propio sistema.

**4. ¿Por qué una API?** Porque el mismo cálculo lo necesitan varios programas, y así la regla se programa una sola vez:

- el **panel de recepción** (carpeta `docs/`), que cada mañana muestra a quién avisar y permite registrar una mantención hecha;
- la **automatización del taller**: un flujo que corre cada mañana (el taller ya contempla n8n en su sistema) llama a `GET /recordatorios` y envía por WhatsApp el campo `mensaje`, solo a quienes autorizaron;
- el **sistema interno del taller** (ERP en desarrollo), que puede mostrar `GET /resumen` en su tablero.

## Recurso y campos

Recurso: **`/vehiculos`**. Cada vehículo es un auto de un cliente del taller.

| Campo | Tipo | Obligatorio | Reglas de validación |
|---|---|---|---|
| `id` | entero | — | Lo asigna la base de datos. No se envía. |
| `patente` | texto | sí | Formato chileno `ABCD12` o `AB1234`. Se guarda en mayúsculas y sin guiones (`ab-cd-12` → `ABCD12`). Única: si ya existe, 409. |
| `modelo` | texto | sí | 2 a 40 caracteres, sin saltos de línea. |
| `tipo_cliente` | categoría | sí | `Particular` o `Flota` (acepta mayúsculas o minúsculas). |
| `fecha_mantencion` | fecha | sí | `AAAA-MM-DD`, fecha real entre 2000-01-01 y hoy (no futura). |
| `km_mantencion` | entero | sí | 0 a 999.999. Kilometraje en esa mantención. |
| `km_mensual` | entero | sí | 100 a 10.000. Km que recorre al mes. |
| `intervalo_km` | entero | no (10.000) | 5.000 a 30.000. Cada cuántos km le corresponde mantención. |
| `acepta_avisos` | booleano | no (`false`) | `true` o `false`. Sin autorización no se le envían mensajes. |

Los números deben ir sin comillas ni decimales; los campos desconocidos se rechazan. Además, la API agrega a cada vehículo un objeto **`calculado`**, que no se guarda porque cambia cada día:

| Campo calculado | Qué es |
|---|---|
| `km_estimado_hoy` | Kilometraje aproximado a la fecha de consulta (`km_mantencion` + `km_mensual` × meses transcurridos). |
| `proxima_mantencion` | `fecha`, `km`, `por` (`kilometraje` o `tiempo (12 meses)`) y `dias_restantes` (negativo si ya pasó). |
| `estado` | `Vencida` (ya pasó), `Próxima` (30 días o menos) o `Al día`. |
| `revision_tecnica` | `mes` según el último dígito de la patente, `puede_hacerse_desde` y `plazo_hasta` (del mes anterior al fin del mes asignado) y `en_plazo` (si a la fecha ya se puede hacer). |

**Reglas del taller que aplica la API (`src/reglas.py`)**

1. **Próxima mantención: lo que ocurra primero** entre recorrer `intervalo_km` y cumplir 12 meses. Un auto que anda 600 km al mes no llega a 10.000 km en un año, así que le toca por tiempo.
2. **Revisión técnica según el último dígito de la patente** (vehículos livianos): 9 → enero, 0 → febrero, 1 → abril, 2 → mayo, 3 → junio, 4 → julio, 5 → agosto, 6 → septiembre, 7 → octubre, 8 → noviembre. Se puede adelantar al mes anterior, por eso el aviso empieza ese mes.
3. **Avisos con prioridad**: alta si la mantención está vencida, media si faltan 30 días o menos, baja si solo corresponde la revisión técnica. Quien no autorizó avisos aparece aparte, para pedirle autorización en su próxima visita.

## Endpoints

| Método | Ruta | Qué hace | Respuesta correcta | Errores posibles |
|---|---|---|---|---|
| GET | `/` | Presenta la API: rutas, campos y reglas | 200 | — |
| GET | `/vehiculos` | Lista los vehículos. Filtros opcionales: `?estado=vencida\|proxima\|al-dia`, `?tipo_cliente=Particular\|Flota`, `?fecha=AAAA-MM-DD` | 200 | 400 |
| GET | `/vehiculos/{id}` | Obtiene un vehículo con sus cálculos (`?fecha=` opcional) | 200 | 400, 404 |
| POST | `/vehiculos` | Registra un vehículo (JSON en el cuerpo). Devuelve la cabecera `Location` | 201 | 400, 409, 413 |
| PUT | `/vehiculos/{id}` | Reemplaza todos los datos (los opcionales que no se envían vuelven a su valor por defecto) | 200 | 400, 404, 409, 413 |
| PATCH | `/vehiculos/{id}` | Modifica solo los campos enviados (por ejemplo, al registrar una mantención) | 200 | 400, 404, 409, 413 |
| DELETE | `/vehiculos/{id}` | Elimina un vehículo | 200 | 400, 404 |
| GET | `/recordatorios` | A quién avisar, con motivos, prioridad y mensaje listo para WhatsApp (`?fecha=` opcional) | 200 | 400 |
| GET | `/resumen` | Conteo de vencidas, próximas y al día, revisiones en plazo y los más atrasados (`?fecha=` opcional) | 200 | 400 |

| Código | Cuándo |
|---|---|
| 400 | Datos incompletos, de tipo incorrecto o fuera de rango; JSON inválido; id o parámetro no válido |
| 404 | El vehículo o la ruta no existen |
| 405 | Método no permitido en esa ruta (por ejemplo `DELETE /vehiculos`). La cabecera `Allow` indica los permitidos |
| 409 | Patente repetida, o la tabla llegó al máximo de 200 vehículos |
| 413 | Cuerpo de más de 1 KB |
| 429 | Más de 20 peticiones en 10 segundos desde la misma IP |
| 500 | Error interno. Solo dice «Error interno del servidor», sin detalles |

**Decisiones de diseño.** El recurso es el vehículo, no el cliente, porque los avisos dependen de cada auto (una empresa puede tener varios). `recordatorios` y `resumen` son vistas calculadas de los mismos datos: solo admiten GET y no se guardan, porque cambian cada día. Registrar una mantención es un `PATCH` de `fecha_mantencion` y `km_mantencion`: el resto del vehículo no cambia.

## Ejemplos de uso

Los ejemplos usan **PowerShell** (Windows). Primero, guarde la URL de la API en una variable:

```powershell
$api = "https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev"
```

Los GET usan `?fecha=2026-12-01` para que la respuesta coincida con la que se muestra; sin ese parámetro, los cálculos usan la fecha de hoy.

### GET · obtener un vehículo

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

### GET · listar con filtro

```powershell
Invoke-RestMethod "$api/vehiculos?estado=vencida&fecha=2026-12-01" | ConvertTo-Json -Depth 6
```

Respuesta `200` (recortada al primero de los 3 vehículos: `FURG04`, `CASA30` y `LUNA61`):

```jsonc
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
    // … CASA30 y LUNA61
  ]
}
```

### POST · registrar un vehículo

```powershell
$nuevo = @{
    patente          = "KIAR10"
    modelo           = "Kia Rio 2019"
    tipo_cliente     = "Particular"
    fecha_mantencion = "2026-11-20"
    km_mantencion    = 45000
    km_mensual       = 1500
    acepta_avisos    = $true
} | ConvertTo-Json
$creado = Invoke-RestMethod "$api/vehiculos" -Method Post -Body $nuevo -ContentType "application/json"
$creado | ConvertTo-Json -Depth 5
$id = $creado.id   # se usa en los ejemplos siguientes
```

Respuesta `201` (con la cabecera `Location: /vehiculos/9`; obtenida el 27-11-2026, los campos de `calculado` cambian con la fecha):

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
    "km_estimado_hoy": 45345,
    "proxima_mantencion": {
      "fecha": "2027-06-11",
      "km": 55000,
      "por": "kilometraje",
      "dias_restantes": 196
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

### PUT · reemplazar todos los datos

El cliente pasó el auto a su empresa de reparto: ahora es de flota y anda 3.200 km al mes.

```powershell
$completo = @{
    patente          = "KIAR10"
    modelo           = "Kia Rio 5 2019"
    tipo_cliente     = "Flota"
    fecha_mantencion = "2026-11-20"
    km_mantencion    = 45000
    km_mensual       = 3200
    intervalo_km     = 10000
    acepta_avisos    = $true
} | ConvertTo-Json
Invoke-RestMethod "$api/vehiculos/$id" -Method Put -Body $completo -ContentType "application/json" | ConvertTo-Json -Depth 5
```

Respuesta `200`: los mismos campos con los valores nuevos. Como ahora anda más, la mantención se adelanta: `"fecha": "2027-02-23"`, `"dias_restantes": 88`.

### PATCH · modificar un campo

```powershell
Invoke-RestMethod "$api/vehiculos/$id" -Method Patch -Body '{"km_mensual": 4500}' -ContentType "application/json" | ConvertTo-Json -Depth 5
```

Respuesta `200`: solo cambia `km_mensual` y la API recalcula `"proxima_mantencion": {"fecha": "2027-01-27", "km": 55000, "por": "kilometraje", "dias_restantes": 61}`.

### DELETE · eliminar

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

### Lógica del taller: a quién avisar y resumen

```powershell
Invoke-RestMethod "$api/recordatorios?fecha=2026-12-01" | ConvertTo-Json -Depth 5
Invoke-RestMethod "$api/resumen?fecha=2026-12-01" | ConvertTo-Json -Depth 5
```

Respuesta de `/recordatorios` `200` (recortada al primero de los 5 avisos):

```jsonc
{
  "fecha_de_referencia": "2026-12-01",
  "total": 5,
  "recordatorios": [
    {
      "id": 6,
      "patente": "LUNA61",
      "modelo": "Kia Morning 2015",
      "tipo_cliente": "Particular",
      "prioridad": "alta",
      "motivos": [
        "Mantención vencida hace 78 días (hoy anda cerca de los 114.334 km)"
      ],
      "mensaje": "Hola, le escribimos del taller. Según nuestros registros, su Kia Morning 2015 (patente LUNA61) ya debió hacer la mantención de los 110.500 km. ¿Le reservamos una hora?"
    }
    // … FURG04 (alta), RUTA27 y REPA93 (media), AUTO19 (baja: revisión técnica de enero)
  ],
  "sin_autorizacion": {
    "total": 1,
    "nota": "Necesitan aviso, pero el cliente no autorizó mensajes: pedir autorización en su próxima visita.",
    "vehiculos": [
      {
        "id": 4,
        "patente": "CASA30",
        "modelo": "Suzuki Swift 2020",
        "motivos": [
          "Mantención vencida hace 11 días (hoy anda cerca de los 32.411 km)"
        ]
      }
    ]
  }
}
```

Respuesta de `/resumen` `200`:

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

### Errores (400, 404, 405, 409)

PowerShell muestra los errores como excepción. Esta función imprime el código y el mensaje de la API:

```powershell
function Probar($url, $metodo = "Get", $cuerpo = $null) {
    try { Invoke-RestMethod $url -Method $metodo -Body $cuerpo -ContentType "application/json" }
    catch { "$($_.Exception.Response.StatusCode.value__) $($_.ErrorDetails.Message)" }
}
Probar "$api/vehiculos" "Post" '{"patente": "KIAR10"}'
Probar "$api/vehiculos" "Post" '{"patente":"AUTO19","modelo":"Otro auto","tipo_cliente":"Particular","fecha_mantencion":"2026-11-20","km_mantencion":1000,"km_mensual":1500}'
Probar "$api/vehiculos/999"
Probar "$api/vehiculos" "Delete"
```

| Petición | Código | Respuesta |
|---|---|---|
| POST con campos faltantes | 400 | `{"error": "Faltan campos obligatorios: modelo, tipo_cliente, fecha_mantencion, km_mantencion, km_mensual"}` |
| POST con `"km_mensual": "1500"` (texto) | 400 | `{"error": "'km_mensual' debe ser un número entero, sin comillas ni decimales"}` |
| POST con una patente que ya existe | 409 | `{"error": "La patente AUTO19 ya está registrada en el vehículo 1"}` |
| GET `/vehiculos/999` | 404 | `{"error": "No existe un vehículo con id 999"}` |
| GET `/vehiculos?estado=rota` | 400 | `{"error": "'estado' debe ser uno de: vencida, proxima, al-dia"}` |
| DELETE `/vehiculos` | 405 | `{"error": "Método DELETE no permitido en /vehiculos", "permitidos": ["GET", "POST"]}` y cabecera `Allow: GET, POST` |

### Con curl o con Python

<details>
<summary>Los mismos ejemplos con curl (Git Bash, macOS o Linux)</summary>

```bash
API=https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev
curl "$API/vehiculos?estado=vencida"
curl -X POST "$API/vehiculos" -H "Content-Type: application/json" \
     -d '{"patente":"KIAR10","modelo":"Kia Rio 2019","tipo_cliente":"Particular","fecha_mantencion":"2026-11-20","km_mantencion":45000,"km_mensual":1500,"acepta_avisos":true}'
curl -X PUT "$API/vehiculos/9" -H "Content-Type: application/json" \
     -d '{"patente":"KIAR10","modelo":"Kia Rio 5 2019","tipo_cliente":"Flota","fecha_mantencion":"2026-11-20","km_mantencion":45000,"km_mensual":3200,"intervalo_km":10000,"acepta_avisos":true}'
curl -X PATCH "$API/vehiculos/9" -H "Content-Type: application/json" -d '{"km_mensual":4500}'
curl -X DELETE "$API/vehiculos/9"
curl -i "$API/vehiculos/999"     # -i muestra el código de estado (404)
```

Reemplace `9` por el `id` que devolvió el POST.
</details>

Con **Python `requests`**, el script [`pruebas/probar_api.py`](pruebas/probar_api.py) recorre los cinco métodos, los errores y la lógica, y al final borra lo que creó:

```text
python pruebas/probar_api.py https://solemne3-api-mantenciones.germanmateo2004-3.workers.dev

OK    GET    /                         -> 200 (esperado 200)  presentación de la API
OK    POST   /vehiculos                -> 201 (esperado 201)  crea un vehículo
OK    PUT    /vehiculos/9              -> 200 (esperado 200)  reemplaza el vehículo completo
OK    PATCH  /vehiculos/9              -> 200 (esperado 200)  registra una mantención nueva
OK    POST   /vehiculos                -> 400 (esperado 400)  dato inválido
OK    DELETE /vehiculos                -> 405 (esperado 405)  método no permitido
OK    DELETE /vehiculos/9              -> 200 (esperado 200)  elimina el vehículo de prueba
...
16 de 16 pruebas correctas
```

## Seguridad

La API es pública, así que cualquiera puede llamarla. Estas son las protecciones:

- **Límite de peticiones:** 20 cada 10 segundos por IP (binding `[[ratelimits]]` en `wrangler.toml`). Si se supera, responde `429` con la cabecera `Retry-After: 10`. **Por qué:** las cuotas gratuitas de Cloudflare (100.000 peticiones diarias a Workers y 100.000 filas escritas en D1) son de toda la cuenta; un abuso dejaría la API sin servicio hasta el día siguiente.
- **Topes de datos:** máximo 200 vehículos (`409` al intentar el 201), modelo de hasta 40 caracteres, rangos para cada número, cuerpo JSON de hasta 1 KB (`413`) y lecturas con `LIMIT`. **Por qué:** aunque alguien abuse, la base no puede crecer sin control.
- **Validación estricta:** se rechazan campos desconocidos, tipos incorrectos (`"1500"` no es un número), valores fuera de rango, fechas imposibles o futuras, `NaN` e `Infinity`, y patentes sin formato chileno. Los mensajes dicen exactamente qué corregir.
- **Doble control en la base:** la tabla tiene restricciones `CHECK` y `UNIQUE`. Si un dato inválido se escapara del código, la base igual lo rechaza.
- **SQL con parámetros:** todas las consultas usan `?` y `.bind()`. Los nombres de columna salen de una lista fija del código, nunca de lo que envía el cliente. Esto evita la inyección SQL.
- **Errores sin detalles internos:** un `500` solo dice «Error interno del servidor»; el detalle técnico queda en el registro del Worker.
- **Sin secretos en el repositorio:** no hay contraseñas ni tokens. El `database_id` de `wrangler.toml` solo identifica la base; para usarla se necesita la sesión de Cloudflare.
- **Privacidad:** no se guardan nombres, teléfonos ni RUT, y los datos de ejemplo son ficticios. `acepta_avisos` es `false` por defecto: nadie recibe mensajes sin haberlo autorizado.
- **CORS abierto** (`Access-Control-Allow-Origin: *`) para que el panel en GitHub Pages pueda usar la API. Para el uso real del taller, el siguiente paso sería exigir una clave guardada como *Secret* en Cloudflare para POST, PUT, PATCH y DELETE.

## Cómo ejecutarla

### Publicarla en Cloudflare (así está publicada)

1. En Cloudflare, **Almacenamiento y bases de datos → D1 → Crear base de datos** con el nombre `mantenciones-db`, y copiar su ID.
2. Pegar ese ID en `database_id` dentro de `wrangler.toml` y hacer commit.
3. En **Cómputo → Workers y Pages → Crear aplicación → Connect GitHub**, elegir este repositorio. El nombre del proyecto debe ser `solemne3-api-mantenciones` (igual a `name` en `wrangler.toml`). El comando de compilación queda vacío y el de implementación es `npx wrangler deploy`.
4. Desde entonces, **cada commit en `main` vuelve a publicar la API** (✔ verde junto al commit). La tabla se crea sola en la primera petición, con 8 vehículos de ejemplo si está vacía.

### Correrla en un computador

Requiere Node.js 22 o superior (para `wrangler`) y Python 3.10 o superior.

```bash
npx wrangler dev                      # API en http://localhost:8787 con una base D1 local
pip install pytest requests
python -m pytest pruebas              # pruebas de las reglas y la validación (no necesitan Cloudflare)
python pruebas/probar_api.py http://localhost:8787
```

### Panel web (opcional)

`docs/index.html` es una página estática que usa la API con `fetch`. Se publica en **Settings → Pages**, con la rama `main` y la carpeta `/docs`. La URL de la API se cambia en la constante `URL_POR_DEFECTO`, o se escribe en el mismo panel.

### Estructura del repositorio

```text
src/entry.py             rutas y métodos HTTP, base de datos D1 y límite de peticiones
src/reglas.py            lógica del taller: próxima mantención, revisión técnica, avisos y resumen
src/validacion.py        reglas de cada campo y mensajes de error (400)
src/datos_ejemplo.py     8 vehículos ficticios que se cargan si la tabla está vacía
wrangler.toml            configuración de Cloudflare: nombre, base D1 y límite de peticiones
docs/index.html          panel de recepción que consume la API (GitHub Pages)
pruebas/test_reglas.py   pruebas automáticas de las reglas y la validación (pytest)
pruebas/probar_api.py    prueba la API publicada con Python requests
README.md                esta documentación
```
