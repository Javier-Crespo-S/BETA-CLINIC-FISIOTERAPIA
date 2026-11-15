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
| `POST` | `/api/citas/consulta` | JSON: `{"codigo_gestion":"codigo-ficticio"}`. Responde solo `fecha`, `hora`, `tipo`, `modalidad` y `estado`. |
| `POST` | `/api/citas/cancelacion` | El mismo JSON; cancela según las reglas del servicio y responde esos cinco campos. |

El código de gestión solo se envía en el cuerpo JSON de las dos acciones POST:
nunca se incluye en rutas ni parámetros de consulta. No se envían ni guardan
datos de contacto en estos endpoints. Las validaciones rechazan campos
desconocidos, acotan las entradas y no incluyen valores enviados en los errores.
Un código mal formado y uno inexistente reciben la misma respuesta. El cuerpo
máximo permitido es de 16 KiB.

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

La aplicación no registra cuerpos, códigos de gestión, emails, nombres ni
teléfonos. Los códigos van en el cuerpo JSON, no en la ruta o query. El log de
acceso HTTP estándar no incluye el cuerpo, pero puede incluir la ruta y el query
string; por eso ningún dato personal ni código debe enviarse allí. Los endpoints
no aceptan esos datos en query. La prueba
`test_valores_personales_no_aparecen_en_logs_ni_en_respuesta` usa valores
ficticios para comprobar que la aplicación no los escribe en logs ni los
devuelve. `hide_parameters=True` evita que SQLAlchemy incluya parámetros en sus
errores. Configura los logs del proveedor/proxy para omitir query strings y
cuerpos de petición como defensa adicional.
