# Backend de BETA CLINIC

API inicial construida con Flask. La configuración de PostgreSQL se lee de la
variable de entorno `DATABASE_URL`; la base de datos local prevista se llama
`beta_clinic_dev`.

## Requisitos

- Windows con PowerShell.
- Python 3.14.
- PostgreSQL local, con la base de datos `beta_clinic_dev` creada.

SQLAlchemy se limita a la serie 2.0: se excluye la serie 2.1 por compatibilidad
con Flask-SQLAlchemy 3.1 y porque Smart App Control de Windows 11 puede bloquear
sus extensiones compiladas e impedir importar la librería. Esto no afecta al
despliegue en Linux.

## Preparar el entorno

Desde la carpeta `backend`:

```powershell
py -3.14 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Si PowerShell no permite activar el entorno, se puede invocar directamente
`.\venv\Scripts\python.exe` en los comandos siguientes.

## Configurar y arrancar

La aplicación carga automáticamente `backend\.env` al arrancar. Para crear el
archivo local a partir de la plantilla, desde la carpeta `backend`:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edita `.env` en tu equipo para configurar la variable `DATABASE_URL`. El archivo
`.env` está excluido del control de versiones; no compartas ni subas sus valores.
Una variable `DATABASE_URL` definida previamente en el entorno tiene prioridad
sobre la del archivo.

La verificación de email está desactivada por defecto. Para activarla, configura
`EMAIL_BACKEND` como `consola` (solo con `FLASK_DEBUG=1`, para desarrollo) o
`memoria` (solo en pruebas), una `EMAIL_VERIFICATION_HMAC_KEY` aleatoria de al
menos 32 bytes y `FRONTEND_URL` con el origen del frontend. La clave no debe
guardarse en el repositorio. `memoria` permite inspeccionar los mensajes con
`mensajes_enviados()` desde `app.services.correo`; no entrega correos reales.
No se integra ningún proveedor externo. Con `EMAIL_BACKEND=desactivado`, las
rutas nuevas de verificación y reserva pública responden 503 genérico.

Arranca la aplicación desde la carpeta `backend`:

```powershell
python run.py
```

## Preparar el esquema y cargar datos ficticios

Antes de cargar el profesional de prueba, crea o actualiza las tablas aplicando
las migraciones desde la carpeta `backend`:

```powershell
python -m flask --app run db upgrade
python -m scripts.cargar_datos_prueba
```

El script utiliza la base configurada para la aplicación y solo carga datos
ficticios.

## Ejecutar las pruebas

Las pruebas exigen una base PostgreSQL aparte configurada mediante
`TEST_DATABASE_URL`. Puedes definirla en `backend/.env` (a partir de
`.env.example`) o en la terminal. Si está definida en ambos sitios, prevalece
la variable de entorno. La base debe existir y permitir instalar la extensión
`btree_gist`, necesaria para probar la migración.

Desde PowerShell, puedes guardar una URL ficticia de ejemplo en `.env` y editarla
localmente:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

O definirla en el entorno de la terminal, que tendrá prioridad sobre `.env`:

```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://usuario:clave@localhost:5432/beta_clinic_test"
```

En ambos casos, la URL debe apuntar a una base cuyo nombre termine en `_test`
y sea distinta de la base de desarrollo configurada por `DATABASE_URL`. Si
`TEST_DATABASE_URL` no está definida, las pruebas abortan; nunca se utiliza
`DATABASE_URL` como sustituto. Con el entorno virtual activado, ejecuta:

```powershell
python -m pytest
```

Para ejecutar solo las pruebas relacionadas con verificación y reservas:

```powershell
python -m pytest tests/test_verificaciones.py tests/test_rutas_publicas.py tests/test_reservas.py
```

La suite aplica las migraciones a la base indicada por `TEST_DATABASE_URL`
antes de ejecutar los casos. No configures esa variable para apuntar a la base
de desarrollo.

## Comprobar la API y PostgreSQL

Con la aplicación arrancada, en otra sesión de PowerShell:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/salud
```

Si PostgreSQL responde y las credenciales son válidas, la ruta devuelve
`{"estado":"ok","base_de_datos":"conectada"}`. Si no se puede conectar,
devuelve el formato JSON de error común con estado HTTP 503. La comprobación
ejecuta `SELECT 1` y no crea ni modifica tablas.

## Endpoints públicos

La API ofrece estos endpoints de solo lectura y gestión:

| Método | Ruta | Entrada / respuesta |
|---|---|---|
| `GET` | `/api/profesionales` | Profesionales activos: `id`, `nombre` y `especialidad`. |
| `GET` | `/api/tipos-sesion` | Tipos activos: `id`, `nombre` y `duracion_minutos`. |
| `GET` | `/api/huecos` | Query: `profesional_id`, `tipo_sesion_id` y `fecha` (`AAAA-MM-DD`). Los inicios y finales se devuelven en ISO 8601 con zona horaria de Madrid. |
| `POST` | `/api/verificaciones` | JSON: `{"email":"paciente@example.invalid"}`. Responde 202 con un mensaje neutro, sin revelar si ya existe un paciente. |
| `POST` | `/api/verificaciones/confirmar` | JSON: `{"email":"paciente@example.invalid","codigo":"123456"}`. Devuelve un token de reserva de un solo uso si el código es válido. |
| `POST` | `/api/citas` | JSON con `token_reserva`, `nombre`, `telefono`, `tipo_sesion_id`, `profesional_id` e `inicio` ISO 8601 con zona horaria. Devuelve los datos públicos de la cita y el código de gestión. |
| `POST` | `/api/citas/consulta` | JSON: `{"codigo_gestion":"codigo-ficticio"}`. Responde solo `fecha`, `hora`, `tipo`, `modalidad` y `estado`. |
| `POST` | `/api/citas/cancelacion` | El mismo JSON; cancela según las reglas del servicio y responde esos cinco campos. |

Los códigos de verificación duran 10 minutos, permiten como máximo cinco
intentos y se guardan únicamente como HMAC-SHA-256. Una nueva solicitud
permitida invalida el código anterior; se limita a una solicitud por email cada
60 segundos. La confirmación emite un token aleatorio de reserva que dura
15 minutos y solo se conserva como hash. El consumo del token y la creación de
la cita se realizan en una misma transacción; las reservas simultáneas con el
mismo token no pueden crear dos citas. La confirmación por correo incluye un
enlace neutro de la forma `FRONTEND_URL/cita#codigo_gestion`.

En la consulta y cancelación de citas, el código de gestión solo se envía en el
cuerpo JSON: nunca se incluye en rutas ni parámetros de consulta. Esos dos
endpoints no reciben ni devuelven datos de contacto. Las validaciones rechazan
campos desconocidos, acotan las entradas y no incluyen valores enviados en los
errores. Un código mal formado y uno inexistente reciben la misma respuesta.
El cuerpo máximo permitido es de 16 KiB.

Los endpoints de verificación y reserva pública validan el cuerpo con campos
estrictos, rechazan propiedades adicionales y no aceptan un parámetro `ahora`.
Los códigos inválidos reciben siempre el mismo error genérico; los tokens
inexistentes, caducados o ya consumidos también comparten una respuesta genérica.
El cuerpo de la reserva no acepta un email: el paciente se asocia al correo
verificado ligado al token. El enlace de gestión se devuelve una sola vez en la
respuesta de creación y se envía también en el email neutro de confirmación,
sin mencionar el tipo de sesión.

Los errores usan una envoltura uniforme, por ejemplo:

```json
{
  "error": {
    "codigo": "peticion_invalida",
    "mensaje": "Los datos de la petición no son válidos."
  }
}
```

## Limitación de peticiones y dirección IP

Flask-Limiter aplica por dirección IP los límites configurables por entorno:

- `API_CODIGO_GESTION_LIMIT`: 10 peticiones por minuto, compartidas entre
  consulta y cancelación de citas.
- `API_VERIFICACIONES_SOLICITAR_LIMIT`: 5 solicitudes de código por minuto e IP.
- `API_VERIFICACIONES_CONFIRMAR_LIMIT`: 10 confirmaciones por minuto e IP.
- `API_CITAS_PUBLICA_LIMIT`: 10 reservas públicas por minuto e IP.
- `API_HUECOS_LIMIT`: 60 por minuto.
- `API_DEFAULT_LIMIT`: 120 por minuto para el resto de la API.

Las solicitudes `OPTIONS` de preflight no consumen cuota. Al superar un límite,
la API responde con el formato común y estado 429.

El almacenamiento inicial es `memory://`, mediante `RATELIMIT_STORAGE_URI`.
La memoria se comparte solo dentro de un proceso: no coordina varios procesos o
instancias y se reinicia al reiniciar el proceso. La configuración permite
seleccionar más adelante un almacenamiento compartido como Redis sin cambiar
la lógica de las rutas; ese despliegue necesitará el servicio y el soporte de
cliente correspondientes.

Detrás de un proxy (por ejemplo, Render), hay que configurar la lectura de la
IP real para que los límites sean por visitante y no por proxy. `ProxyFix` solo
se activa si `TRUSTED_PROXY_COUNT` indica el número exacto de proxies de
confianza; por defecto es `0` y no se confía en `X-Forwarded-For`. Confirma la
cadena real de proxies del hosting antes de configurar ese número. No se deben
confiar cabeceras reenviadas arbitrarias: un cliente podría falsificarlas.

## CORS

`CORS_ALLOWED_ORIGINS` es una lista separada por comas de orígenes completos,
exactos y sin barra final. Está vacía por defecto; `*`, `null`, rutas y valores
sin esquema o dominio impiden que la aplicación arranque. No se habilitan
credenciales. La respuesta a preflight usa 204, permite `GET`, `POST`,
`OPTIONS` y `Content-Type`, con caché de preflight de 600 segundos.

Añade el origen de desarrollo únicamente a tu `backend/.env` local. En
producción configura solo el dominio exacto de Vercel, sin comodines. Las URL
de vista previa no se permiten salvo que se enumeren individualmente en la
variable de entorno; no se admiten patrones como `*.vercel.app`. No escribas
dominios reales en el repositorio; `.env.example` contiene únicamente un
ejemplo ficticio comentado.

También se consideró servir frontend y API bajo un mismo origen mediante proxy,
lo que evitaría CORS. No se elige para el despliegue actual porque frontend y
backend se publican por separado en Vercel y Render; la lista explícita permite
mantener esa separación con una política de origen limitada.

## Registro de peticiones

La aplicación no registra cuerpos, códigos de gestión, códigos de verificación,
tokens, emails, nombres ni teléfonos en sus logs. El backend `consola`, exclusivo
de desarrollo, muestra el mensaje de prueba en la terminal para poder leer el
código; no debe habilitarse fuera del entorno local. Los códigos van en el
cuerpo JSON, no en la ruta o query. El log de acceso HTTP estándar no incluye el
cuerpo, pero puede incluir la ruta y el query string; por eso ningún dato
personal ni código debe enviarse allí. Los endpoints no aceptan esos datos en
query. Las pruebas de privacidad usan valores ficticios para comprobar que la
aplicación no incluye datos personales, códigos ni tokens en logs o errores.
`hide_parameters=True` evita que SQLAlchemy incluya parámetros en sus errores.
Configura los logs del proveedor/proxy para omitir query strings y cuerpos de
petición como defensa adicional.
