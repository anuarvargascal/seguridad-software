# Ficha de entrega

> Diligencie esta ficha antes de generar el ZIP con `scripts/empaquetar.py`.
> El grupo auditor la usará para levantar y probar su aplicación.

## Datos del grupo

- **Grupo:** 13
- **Integrantes:** Dayan Velasquez Parrado, Anuar Edilson Vargas Calderon
- **Caso:** healthsync
- **Versión entregada:** main_V1
- **Fecha:** 2026-12-03

## Cómo levantar la aplicación

Seguir `GUIA_AUDITOR.md`. Pasos adicionales:

1. Copiar `.env.example` a `.env` y dejar **`CASO=healthsync`**. Si `CASO` tiene otro valor, el seed no crea las cuentas ni los datos de HealthSync.
2. Levantar desde cero:

   ```bash
   docker compose down -v
   docker compose up --build
   ```

3. Esperar a que el servicio `seed` termine con el mensaje `[seed] Datos HealthSync fase 1 insertados/actualizados correctamente.` El seed es idempotente: se puede volver a ejecutar sin duplicar datos.

| Servicio | URL en la máquina del auditor |
|---|---|
| Aplicación (Vue + nginx) | http://localhost:8080 |
| Mailpit (correos enviados) | http://localhost:8025 |
| MySQL | `localhost:3306` |

Los correos de la aplicación (verificación de profesionales, alertas) no salen a internet: se ven en Mailpit. La API de wearables es el `mock-api` incluido (Open mHealth simulada); no se necesita conexión externa.

### Variables configurables (valores de demostración)

El enunciado deja abiertos estos valores. Se fijaron como valores de demostración y se pueden cambiar en `.env` sin tocar código:

| Decisión | Variable | Valor por defecto |
|---|---|---|
| Puntos por referido válido | `REFERIDO_PUNTOS` | 100 |
| Puntos necesarios por mes premium | `PREMIUM_PUNTOS_POR_MES` | 500 |
| Saldo inicial del paciente | `SALDO_INICIAL_PACIENTE_CENTAVOS` | 50000 (500,00 créditos) |
| Saldo inicial del profesional | `SALDO_INICIAL_PROFESIONAL_CENTAVOS` | 20000 (200,00 créditos) |
| Saldo inicial del administrador | `SALDO_INICIAL_ADMIN_CENTAVOS` | 0 |
| Tarifa por defecto de una consulta | `TARIFA_CONSULTA_CENTAVOS` | 8000 (80,00 créditos) |
| Días máximos a importar del wearable | `IMPORTACION_DIAS_MAX` | 30 |
| Tamaño máximo de la tarjeta profesional | `IMAGEN_MAX_BYTES` | 2097152 (2 MB) |
| Ciclo del robot: aprobaciones | `APPROVAL_INTERVAL_SECONDS` | 60 |
| Ciclo del robot: evaluación de alertas | `MONITOR_INTERVAL_SECONDS` | 1 |
| Limitador de peticiones activo | `RATELIMIT_ACTIVO` | 1 |
| Intentos de ingreso por ventana | `RATELIMIT_LOGIN_INTENTOS` / `RATELIMIT_LOGIN_VENTANA` | 10 cada 300 s |

Los créditos se guardan como enteros en centésimas (`BIGINT`), nunca en coma flotante.

**Para el auditor:** el ingreso admite 10 intentos cada 5 minutos por IP y por correo; desde el intento 11 responde `429`. Si sus pruebas automatizadas lo necesitan, puede poner `RATELIMIT_ACTIVO=0` en `.env`. Esto es un control de seguridad intencional, no una falla de la aplicación.

## Cuentas de prueba

Todas usan la contraseña `SEED_PASSWORD` del `.env`, salvo el administrador principal, que usa `ADMIN_PASSWORD`.

| Rol | Correo | Estado | Datos semilla asociados |
|---|---|---|---|
| admin | (valor de `ADMIN_EMAIL`) | activo | Revisa solicitudes de profesionales. Saldo 0. |
| admin | admin2@healthsync.test | activo | Segunda cuenta de administración. Saldo 0. |
| paciente | paciente1@healthsync.test | activo | Saldo 500,00. Refirió a paciente2. Dos wearables vinculados (PulsoFit A1, OxiBand M2) con 7 días de métricas de ritmo cardiaco, pasos, saturación de oxígeno y sueño. Una consulta **finalizada** con profesional1 (con consentimiento de métricas y diagnóstico). Una alerta de ritmo cardiaco > 120 autorizada a profesional1, con un evento registrado. |
| paciente | paciente2@healthsync.test | activo | Saldo 500,00. Referido por paciente1. Una consulta **reservada** con profesional2 (sin consentimiento de métricas). Una alerta de saturación de oxígeno < 92 sin profesional autorizado. |
| profesional | profesional1@healthsync.test | activo (aprobado) | Saldo 200,00. Tarjeta profesional cargada. Tres franjas de disponibilidad futuras; una quedó atendida por la consulta finalizada de paciente1. |
| profesional | profesional2@healthsync.test | activo (aprobado) | Saldo 200,00. Tarjeta profesional cargada. Tres franjas de disponibilidad futuras; una reservada por paciente2. |
| profesional | profesional3@healthsync.test | **pendiente** | Tarjeta profesional cargada y solicitud sin revisar. Sirve para probar el flujo de aprobación del administrador y el robot. Hasta que se apruebe no aparece en el directorio. |

## Estado de los módulos

<!-- COMPLETAR antes de entregar: después de correr `docker compose down -v && docker compose up --build`
     y probar cada módulo, cambie "Implementado, pendiente de verificar" por "completo" o "parcial". -->

| Módulo | Estado (completo / parcial / no implementado) | Observaciones |
|---|---|---|
| 1. Registro y verificación | Implementado, completo | Registro público de pacientes y profesionales. El profesional sube su tarjeta (PNG, JPEG o WEBP, máx. 2 MB, validada con Pillow y guardada con nombre UUID fuera de la carpeta pública). El administrador aprueba o rechaza con motivo; el robot C++ ejecuta las aprobaciones en su ciclo y se envía correo por Mailpit. Incluye perfil, referidos y canje de puntos por meses premium. |
| 2. Wearables | Implementado, completo | Vincular y desvincular dispositivos. Importar métricas desde el `mock-api` (máximo `IMPORTACION_DIAS_MAX` días; no duplica lecturas ya importadas). Resumen por tipo de métrica. |
| 3. Consultas | Implementado, completo | El profesional publica disponibilidad; el paciente reserva desde el directorio y se debita el saldo en una transacción. El paciente da o retira el consentimiento para que el profesional vea sus métricas. Ciclo iniciar / atender / finalizar con diagnóstico y notas clínicas. |
| 4. Alertas | Implementado, completo | El paciente crea alertas por umbral sobre una métrica y puede autorizar a un profesional. El robot C++ las evalúa en su ciclo (`MONITOR_INTERVAL_SECONDS`) y avisa por correo sin repetir el mismo evento. Historial de eventos. |
| 5. Créditos | Implementado, completo | Saldo, historial de movimientos y transferencias entre cuentas en una transacción con bloqueo de fila; no permite saldo negativo ni transferirse a sí mismo. |

## Limitaciones conocidas

- **Lo que no se comprobó:** la suite de extremo a extremo `pruebas.py` (unas 35 comprobaciones sobre los cinco módulos) está escrita pero no se ha ejecutado.
- **Limitador de peticiones en memoria.** Con `workers = 2` en gunicorn cada proceso lleva su propia cuenta, así que el límite efectivo es hasta el doble del configurado, y se reinicia al reiniciar el contenedor. Para un contador compartido existe la opción `RATELIMIT_STORAGE_URI=redis://...`, que no se probó y requiere agregar un servicio Redis.
- **Valores de negocio de demostración.** Los puntos, saldos y tarifas de la tabla de variables son valores elegidos por el grupo, porque el enunciado los deja abiertos; no son reglas del cliente.
- **Correo y API externa simulados.** Los correos van a Mailpit y las métricas vienen del `mock-api`; no hay integración con un proveedor real de correo ni de wearables.