# Solución de incidencias: secretos de `.env` desincronizados con Docker

## Descripción de la incidencia

Al levantar los contenedores del proyecto mediante Docker Compose, puede presentarse el siguiente error:

```text
✘ Container seguridad-software-seed-1
  service "seed" didn't complete successfully: exit 1
```

Al consultar los logs del servicio `seed`, pueden aparecer errores como:

```text
[seed] Base de datos no disponible (intento 1):
1045 (28000): Access denied for user 'app'@'172.18.0.5'
(using password: YES)
```

También pueden presentarse errores de autenticación al intentar conectarse a MySQL desde DBeaver o desde otros servicios:

```text
ERROR 1045 (28000): Access denied for user 'root'@'localhost'
(using password: YES)
```

## Causas frecuentes

1. **El volumen se creó con otra contraseña.** MySQL solo aplica `MYSQL_PASSWORD` y `MYSQL_ROOT_PASSWORD` al inicializar `/var/lib/mysql`. Si el volumen ya existe, cambiar `.env` no modifica las contraseñas almacenadas y los scripts de `database/init` no se vuelven a ejecutar.
2. **Variables exportadas en la terminal.** Un `export DB_PASSWORD=...` o `export MYSQL_PASSWORD=...` en la sesión del auditor tiene prioridad sobre `.env` y desincroniza los servicios entre sí.
3. **`.env` editado después del primer arranque.** El backend y el seed toman el valor nuevo, pero la base conserva el anterior.
4. **Contraseñas rotadas solo en un lado.** Cambiar `ADMIN_PASSWORD` en `.env` no actualiza el hash guardado en la tabla `cuentas`.

## Diagnóstico (sin imprimir secretos)

```bash
# 1. Verificar que Compose resuelve el archivo sin errores de interpolación
docker compose config --quiet && echo "config OK"

# 2. Ver qué variables están exportadas en la terminal (solo nombres, nunca valores)
env | cut -d= -f1 | grep -E '^(SECRET_KEY|WORKER_TOKEN|DB_|MYSQL_|ADMIN_PASSWORD|SEED_PASSWORD)$' \
  || echo "sin variables exportadas"

# 3. Revisar el error real del seed
docker compose logs seed | tail -20

# 4. Comprobar si el volumen ya estaba inicializado
docker compose exec -T db sh -c \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -u root -N -e "SELECT COUNT(*) FROM information_schema.SCHEMATA WHERE SCHEMA_NAME=DATABASE();"'
```

Si el paso 2 lista variables, ejecute `unset NOMBRE` para cada una antes de continuar.

## Recuperación no destructiva (intentar primero)

Conserva los datos. Sirve cuando el volumen ya existe y solo hay que realinear credenciales.

```bash
# 1. Limpiar variables exportadas en la terminal
unset WORKER_TOKEN SECRET_KEY DB_PASSWORD MYSQL_PASSWORD MYSQL_ROOT_PASSWORD ADMIN_PASSWORD SEED_PASSWORD

# 2. Detener los contenedores sin borrar volúmenes
docker compose down --remove-orphans

# 3. Realinear la contraseña del usuario de aplicación con la del .env
docker compose up -d db
docker compose exec -T db sh -c \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -u root -e "ALTER USER \"app\"@\"%\" IDENTIFIED BY \"$MYSQL_PASSWORD\"; FLUSH PRIVILEGES;"'

# 4. Si la contraseña de root tampoco coincide, cámbiela con acceso interactivo
#    (escriba la contraseña almacenada cuando la pida):
#    docker compose exec db mysql -u root -p
#    ALTER USER 'root'@'localhost' IDENTIFIED BY 'la-clave-nueva';

# 5. Aplicar columnas, tablas y permisos mínimos sin borrar filas
./scripts/migrar_instalacion_existente.sh

# 6. Recrear los servicios con el .env actual
docker compose up -d --build

# 7. Si cambió ADMIN_PASSWORD, rotar el hash almacenado
docker compose exec -T backend python /app/scripts/rotar_password_admin.py

# 8. Verificar
docker compose ps
docker compose logs seed | tail -5
```

## Recuperación destructiva (último recurso)

**Borra la base de datos y las tarjetas profesionales.** Úsela solo si los datos son descartables o ya están respaldados.

```bash
# 1. Limpiar variables exportadas en la terminal
unset WORKER_TOKEN SECRET_KEY DB_PASSWORD MYSQL_PASSWORD MYSQL_ROOT_PASSWORD ADMIN_PASSWORD SEED_PASSWORD

# 2. Detener los contenedores
docker compose down --remove-orphans

# 3. Eliminar los volúmenes del proyecto
docker volume rm seguridad-software_db-datos
docker volume rm seguridad-software_tarjetas-datos

# 4. Inicializar MySQL
docker compose up -d db

# 5. Verificar MySQL
docker compose ps

# 6. Comprobar acceso root
docker compose exec db sh -c \
'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot -e "SELECT VERSION();"'

# 7. Comprobar usuario de aplicación
docker compose exec db sh -c \
'MYSQL_PWD="$MYSQL_PASSWORD" mysql -uapp app -e "SELECT USER(), DATABASE();"'

# 8. Levantar el aplicativo
docker compose up -d --build

# 9. Revisar los logs del seed
docker compose logs -f seed
```

`docker compose down -v` es equivalente a los pasos 2 y 3 y borra ambos volúmenes de una vez. Si algún contenedor sigue usando el volumen, `docker volume rm` falla: detenga primero los servicios.

## Prevención

- Genere los secretos una sola vez con `python scripts/generar_secretos.py` y no edite `.env` después del primer arranque sin rotar las credenciales.
- Para rotar solo algunas variables: `python scripts/generar_secretos.py --solo ADMIN_PASSWORD,SEED_PASSWORD`.
- No exporte credenciales en la terminal; deje que Compose lea `.env`.
- `.env` está en `.gitignore` y no debe versionarse. `.env.example` solo contiene marcadores vacíos.
- Tras rotar `ADMIN_PASSWORD`, ejecute `scripts/rotar_password_admin.py`: cambiar el `.env` no actualiza las contraseñas ya almacenadas.

---