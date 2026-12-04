# Plantilla del proyecto: Seguridad en Software

Punto de partida común para los dos casos del curso: **HealthSync** y **AI Agent Marketplace**. Trae la infraestructura base definida en Docker Compose (web, backend, base de datos, robot en C++, correo de pruebas y simulador de la API externa) y ejemplos de uso de cada pieza del stack. Los módulos de negocio de cada caso los construye el grupo.

Sobre esa base, este repositorio ya implementa el caso **HealthSync**: registro con verificación de correo, perfil con tarjeta y referidos, directorio de profesionales con disponibilidad, consultas con consentimiento de métricas, wearables con importación desde la API externa, alertas configurables, créditos con transferencias y un módulo de auditoría con trazabilidad en base de datos.

- Enunciado y punto de partida del caso: [`casos/healthsync`](casos/healthsync/README.md).
- Si usted es el **grupo auditor** y recibió el ZIP de otro grupo: lea [`GUIA_AUDITOR.md`](GUIA_AUDITOR.md).

**Todas las piezas del stack deben conservarse en su proyecto**: frontend Vue servido por nginx, backend Flask, MySQL, robot en C++, correo y consumo de la API externa. Puede modificar, reemplazar o extender los ejemplos, pero no eliminar una pieza.

## Arquitectura

```
Navegador ──► localhost:8080 ── web (nginx + SPA Vue) ──/api──► backend (Flask + gunicorn)
                                                                  │      │       │
                                                                 db   mailpit  mock-api
                                                              (MySQL)  (correo) (API externa simulada)
                                                                  ▲
                                               worker (robot C++) ┘ vía /api/internal
```

| Servicio | Tecnología | Función |
|---|---|---|
| `web` | nginx 1.30 + Vue 3 + Bootstrap 5 | Sirve la SPA y redirige `/api` al backend. |
| `backend` | Python 3.13, Flask 3.1, gunicorn | API REST con la lógica de negocio. |
| `seed` | (misma imagen del backend) | Se ejecuta una vez al arrancar y crea el administrador y las cuentas de prueba. |
| `db` | MySQL 8.4 LTS | Base de datos. |
| `worker` | C++17 + libcurl | Robot periódico. Consulta `/api/internal/*` del backend y escribe su log en `/var/log/robot` (tmpfs privado, `WORKER_LOG_PATH`). |
| `mailpit` | Mailpit | Captura todos los correos que envía la aplicación. No envía nada a Internet. |
| `mock-api` | Flask | Simula OpenRouter (marketplace) y datos de wearables tipo Open mHealth (HealthSync). No forma parte de su aplicación: representa un servicio de terceros. |

## Ejemplos incluidos

| Pieza | Ejemplo | Dónde |
|---|---|---|
| Autenticación | Registro, ingreso, salida, verificación de correo y sesión con versión | `backend/app/rutas_auth.py` |
| Perfil | Consulta y edición del perfil, tarjeta profesional, referidos y canje de premium | `backend/app/rutas_perfil.py` |
| Directorio | Búsqueda de profesionales y consulta de su disponibilidad | `backend/app/rutas_directorio.py` |
| Consultas | Disponibilidad, reserva, consentimiento de métricas, atención y finalización | `backend/app/rutas_consultas.py` |
| Wearables | Vinculación de dispositivos e importación de métricas desde la API externa | `backend/app/rutas_wearables.py`, `api_externa.py` |
| Alertas | Alertas por métrica con umbral, autorización y revocación del profesional | `backend/app/rutas_alertas.py` |
| Créditos | Saldo, transferencias con confirmación por correo y cancelación | `backend/app/rutas_creditos.py` |
| Administración | Solicitudes de profesionales, aprobación con tarjeta, rechazo y resumen | `backend/app/rutas_admin.py` |
| Auditoría | Registro de eventos, lecturas clínicas y cambios, con consulta desde administración | `backend/app/auditoria.py`, `database/init/03-auditoria.sql` |
| Correo | Confirmación de registro, verificación y transferencias | `backend/app/correo.py` |
| C++ | Robot que aprueba solicitudes y evalúa alertas, con intervalos configurables | `worker/src/robot.cpp`, `backend/app/rutas_internas.py` |
| Vue | Navegación, formularios y las 14 vistas del caso | `frontend/src/views/` |

## Requisitos

- Docker Desktop (Windows o macOS) o Docker Engine con el complemento Compose v2 (Linux).
- Unos 4 GB libres en disco (se descargan imágenes base y librerías).
- Python 3 en la máquina, para `scripts/generar_secretos.py` y `scripts/empaquetar.py`. Si no lo tiene, vea la sección "Sin Python" al final.

Las imágenes se construyen en la máquina de cada persona, así que deberían funcionar tanto en procesadores Intel/AMD como ARM (Apple Silicon).

## Inicio rápido

```bash
# 1. Crear el archivo .env (elija su caso editando CASO)
cp .env.example .env              # Windows PowerShell: Copy-Item .env.example .env

# 2. Generar los secretos obligatorios (no imprime los valores)
python scripts/generar_secretos.py

# 3. Construir y levantar todo
docker compose up --build

# 4. Abrir
#    Aplicación:   http://localhost:8080
#    Correos:      http://localhost:8025
```

El paso 2 es obligatorio. Docker Compose se niega a levantar si faltan `MYSQL_ROOT_PASSWORD`, `MYSQL_PASSWORD` o `WORKER_TOKEN`; el backend valida al arrancar `SECRET_KEY`, `WORKER_TOKEN`, `DB_USER` y `DB_PASSWORD` (rechaza vacíos, longitudes por debajo del mínimo, valores de ejemplo conocidos y `DB_USER=root`); y `seed` valida `ADMIN_PASSWORD` y `SEED_PASSWORD`. `EXTERNAL_API_KEY` también se genera ahí, y el simulador de la API externa la exige: sin ella la importación de métricas responde 502.

La cuenta de administrador y la contraseña de las cuentas de prueba están en `.env`. Los correos de las cuentas de prueba de cada caso están en `casos/<caso>/README.md`.

Comandos útiles:

| Para | Comando |
|---|---|
| Ver los logs de un servicio | `docker compose logs -f backend` |
| Reconstruir después de cambiar código | `docker compose up --build` |
| Borrar los datos y empezar de cero | `docker compose down -v` y luego `docker compose up --build` |
| Abrir una consola de MySQL | `docker compose exec db sh -c 'mysql -u root -p"$MYSQL_ROOT_PASSWORD" app'` |
| Rotar un secreto concreto | `python scripts/generar_secretos.py --solo EXTERNAL_API_KEY` |

## Estructura

```
.env.example            Variables de entorno
docker-compose.yml      Definición de todos los servicios
ENTREGA.md              Ficha que el grupo diligencia antes de entregar
GUIA_AUDITOR.md         Instrucciones para el grupo que recibe el ZIP
RECUPERACION_SECRETOS_DOCKER.md  Qué hacer si .env y los volúmenes quedan desincronizados
backend/app/
  __init__.py           Fábrica de la app, blueprints y manejo de errores
  config.py             Configuración desde variables de entorno y validación de secretos
  db.py                 Conexión, consultas y bloques de transacción
  seguridad.py          login_requerido, rol_requerido, usuario_actual
  auditoria.py          Registro de eventos, lecturas clínicas y cambios
  limitador.py          Rate limiting por ruta
  utiles.py             Validaciones y conversiones compartidas
  correo.py             Envío de correo (a Mailpit)
  api_externa.py        Cliente HTTP de la API externa
  imagenes.py           Validación y almacenamiento de tarjetas profesionales
  referidos.py          Puntos por referidos y retención
  rutas_auth.py         Registro, ingreso, salida, verificación de correo
  rutas_perfil.py       Perfil, tarjeta, referidos, canje de premium
  rutas_generales.py    Salud, configuración y ejemplo de API externa
  rutas_directorio.py   Directorio de profesionales y su disponibilidad
  rutas_consultas.py    Disponibilidad, consultas, consentimiento y atención
  rutas_wearables.py    Dispositivos e importación de métricas
  rutas_alertas.py      Alertas, autorización y eventos disparados
  rutas_creditos.py     Saldo y transferencias
  rutas_admin.py        Solicitudes de profesionales y consulta de auditoría
  rutas_internas.py     Endpoints para el robot (token compartido)
  seed.py               Datos semilla
casos/<caso>/           caso.json (roles, cuentas de prueba, API), ENUNCIADO.md, README.md
database/init/          Scripts SQL que se ejecutan en orden alfabético al crear la base
  01-esquema-base.sql   cuentas y tablas base
  02-modulos.sql        tablas de los módulos de negocio
  02b-usuario-app.sql   usuario dedicado de la aplicación (sin root)
  03-auditoria.sql      tabla auditoria, triggers y procedimientos
  04-usuario-app-auditoria.sql  permisos del usuario de la app sobre auditoria
frontend/               SPA Vue 3 + configuración de nginx
frontend/src/views/     Una vista por módulo (14 en total)
worker/                 Robot en C++ (Dockerfile, Makefile, src/robot.cpp)
mock-api/               Simulador de la API externa
scripts/                generar_secretos.py y empaquetar.py
entregas/               ZIP entregados y su huella SHA-256
```

## Cómo extender la plantilla

**Tablas nuevas.** Cree un script en `database/init/` con prefijo numérico (se ejecutan en orden alfabético). Esos scripts solo corren cuando el volumen de la base de datos se crea, así que después de cambiarlos ejecute `docker compose down -v`.

**Endpoints nuevos.** Cree un archivo `backend/app/rutas_<modulo>.py` con un `Blueprint` y regístrelo en `__init__.py`.

**Robots.** Agregue endpoints en `rutas_internas.py` y llámelos desde `main()` en `worker/src/robot.cpp`, que corre dos ciclos con intervalos independientes: aprobaciones (`APPROVAL_INTERVAL_SECONDS`) y monitoreo de alertas (`MONITOR_INTERVAL_SECONDS`). Si necesita otro robot con intervalo distinto, duplique el servicio `worker` en `docker-compose.yml`.

**Vistas.** Agregue componentes en `frontend/src/views/` y rutas en `frontend/src/router/index.js`. Para desarrollar el frontend con recarga en caliente, levante el resto con Docker y ejecute `npm install` y `npm run dev` dentro de `frontend/` (abre en `http://127.0.0.1:5173`).

**Datos semilla.** Agregue en `backend/app/seed.py` los datos que el grupo auditor necesita para probar sus módulos: saldos, agentes, métricas, citas.

## Auditoría

`database/init/03-auditoria.sql` crea la tabla `auditoria` y la deja inmutable: dos triggers `BEFORE UPDATE` y `BEFORE DELETE` lanzan `SIGNAL SQLSTATE '45000'`, de modo que ningún `UPDATE` ni `DELETE` sobre ella prospera. Los triggers de las tablas de negocio (`cuentas`, `consultas`, `alertas`, `solicitudes_profesional`) registran cada `INSERT`, `UPDATE` y `DELETE`.

Para no repetir la misma sentencia en cada trigger, el script concentra el formato en un procedimiento y una función por tabla:

- `sp_auditoria_registrar(accion, recurso_tipo, recurso_id, valor_anterior, valor_posterior)` arma e inserta la fila, tomando actor, IP y `request_id` de las variables de sesión `@audit_*`.
- `fn_auditoria_consulta`, `fn_auditoria_alerta`, `fn_auditoria_solicitud` y `fn_auditoria_cuenta` devuelven el `JSON_OBJECT` con los campos auditables de cada tabla. `fn_auditoria_cuenta` excluye `password_hash` a propósito.

El script es idempotente: puede ejecutarse varias veces sobre la misma base. `04-usuario-app-auditoria.sql` concede al usuario `app` solo `SELECT` e `INSERT` sobre `auditoria`.

Desde la aplicación, `backend/app/auditoria.py` registra eventos con `registrar_evento`, `registrar_lectura_clinica`, `registrar_descarga` y `registrar_cambio`. El administrador los consulta en `GET /api/admin/auditoria`.

## Secretos y variables de entorno

`scripts/generar_secretos.py` escribe `.env` sin imprimir los valores y le aplica permisos `600`:

| Comando | Efecto |
|---|---|
| `python scripts/generar_secretos.py` | Crea o completa `.env`; conserva los valores ya definidos |
| `python scripts/generar_secretos.py --force` | Rota todos los secretos |
| `python scripts/generar_secretos.py --solo EXTERNAL_API_KEY` | Rota solo las variables indicadas |

`config.py` rechaza en el arranque los valores vacíos, los más cortos que el mínimo y los que aparecen en su lista de valores de ejemplo conocidos. `DB_USER` no puede ser `root`.

Si `.env` y los volúmenes de Docker quedan desincronizados (por ejemplo, contraseñas de MySQL distintas a las del volumen ya creado), siga `RECUPERACION_SECRETOS_DOCKER.md`.

## Entrega (fase 1)

1. Diligencie `ENTREGA.md`.
2. Verifique que la aplicación arranca desde cero: `docker compose down -v && docker compose up --build`.
3. Genere el ZIP: `python scripts/empaquetar.py --grupo grupo03`.
4. Suba a la plataforma el ZIP (`entregas/*.zip`) y registre la huella SHA-256 que imprime el script.

El script excluye `.env`, `node_modules`, `dist`, `.git`, `__pycache__`, los compilados (`worker/robot`, `*.o`, `*.pyc`), los ZIP y los logs. `.env.example` sí se incluye.

## Sin Python en la máquina

Puede usar el Python de Docker. En Linux, macOS o PowerShell, desde la raíz del proyecto:

```bash
# Generar los secretos
docker run --rm -v "${PWD}:/p" -w /p python:3.13-slim python scripts/generar_secretos.py

# Empaquetar la entrega
docker run --rm -v "${PWD}:/p" -w /p python:3.13-slim python scripts/empaquetar.py --grupo grupo03
```
