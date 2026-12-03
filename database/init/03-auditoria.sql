-- Auditoría: trazabilidad de accesos clínicos y acciones administrativas.
-- Idempotente: puede ejecutarse múltiples veces.

CREATE TABLE IF NOT EXISTS auditoria (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    actor_id BIGINT UNSIGNED NULL,
    actor_usuario VARCHAR(254) NULL,
    actor_rol VARCHAR(30) NULL,
    accion VARCHAR(60) NOT NULL,
    recurso_tipo VARCHAR(60) NOT NULL,
    recurso_id VARCHAR(64) NULL,
    resultado ENUM('EXITOSO','FALLIDO','DENEGADO') NOT NULL,
    ip_origen VARCHAR(45) NULL,
    identificador_peticion VARCHAR(64) NOT NULL,
    origen_evento VARCHAR(20) NOT NULL DEFAULT 'app',
    user_agent VARCHAR(255) NULL,
    momento DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    valor_anterior JSON NULL,
    valor_posterior JSON NULL,
    INDEX ix_auditoria_actor_fecha (actor_id, momento),
    INDEX ix_auditoria_recurso_fecha (recurso_tipo, recurso_id, momento),
    INDEX ix_auditoria_accion_fecha (accion, momento),
    INDEX ix_auditoria_resultado_fecha (resultado, momento),
    INDEX ix_auditoria_request (identificador_peticion)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

DELIMITER $$

DROP TRIGGER IF EXISTS tr_auditoria_bu $$
CREATE TRIGGER tr_auditoria_bu
BEFORE UPDATE ON auditoria
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La tabla auditoria es inmutable: UPDATE no permitido.';
END $$

DROP TRIGGER IF EXISTS tr_auditoria_bd $$
CREATE TRIGGER tr_auditoria_bd
BEFORE DELETE ON auditoria
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La tabla auditoria es inmutable: DELETE no permitido.';
END $$

-- ============================ consultas (sin contenido clínico) ============================
DROP TRIGGER IF EXISTS tr_consultas_ai_auditoria $$
CREATE TRIGGER tr_consultas_ai_auditoria
AFTER INSERT ON consultas
FOR EACH ROW
BEGIN
    INSERT INTO auditoria (
        actor_id, actor_usuario, actor_rol,
        accion, recurso_tipo, recurso_id,
        resultado, ip_origen, identificador_peticion, origen_evento, user_agent,
        valor_anterior, valor_posterior
    ) VALUES (
        @audit_actor_id,
        COALESCE(@audit_actor_usuario, 'sistema'),
        COALESCE(@audit_actor_rol, 'sistema'),
        'DB_INSERT', 'consulta', CAST(NEW.id AS CHAR),
        'EXITOSO', COALESCE(@audit_ip, 'desconocida'), COALESCE(@audit_request_id, UUID()), 'trigger', LEFT(COALESCE(@audit_user_agent, ''), 255),
        NULL,
        JSON_OBJECT(
            'id', NEW.id,
            'paciente_id', NEW.paciente_id,
            'profesional_id', NEW.profesional_id,
            'disponibilidad_id', NEW.disponibilidad_id,
            'costo_centavos', NEW.costo_centavos,
            'estado', NEW.estado,
            'consentimiento_metricas', NEW.consentimiento_metricas,
            'consentimiento_en', NEW.consentimiento_en,
            'iniciada_en', NEW.iniciada_en,
            'finalizada_en', NEW.finalizada_en,
            'creado_en', NEW.creado_en
        )
    );
END $$

DROP TRIGGER IF EXISTS tr_consultas_au_auditoria $$
CREATE TRIGGER tr_consultas_au_auditoria
AFTER UPDATE ON consultas
FOR EACH ROW
BEGIN
    INSERT INTO auditoria (
        actor_id, actor_usuario, actor_rol,
        accion, recurso_tipo, recurso_id,
        resultado, ip_origen, identificador_peticion, origen_evento, user_agent,
        valor_anterior, valor_posterior
    ) VALUES (
        @audit_actor_id,
        COALESCE(@audit_actor_usuario, 'sistema'),
        COALESCE(@audit_actor_rol, 'sistema'),
        'DB_UPDATE', 'consulta', CAST(NEW.id AS CHAR),
        'EXITOSO', COALESCE(@audit_ip, 'desconocida'), COALESCE(@audit_request_id, UUID()), 'trigger', LEFT(COALESCE(@audit_user_agent, ''), 255),
        JSON_OBJECT(
            'id', OLD.id,
            'paciente_id', OLD.paciente_id,
            'profesional_id', OLD.profesional_id,
            'disponibilidad_id', OLD.disponibilidad_id,
            'costo_centavos', OLD.costo_centavos,
            'estado', OLD.estado,
            'consentimiento_metricas', OLD.consentimiento_metricas,
            'consentimiento_en', OLD.consentimiento_en,
            'iniciada_en', OLD.iniciada_en,
            'finalizada_en', OLD.finalizada_en,
            'creado_en', OLD.creado_en
        ),
        JSON_OBJECT(
            'id', NEW.id,
            'paciente_id', NEW.paciente_id,
            'profesional_id', NEW.profesional_id,
            'disponibilidad_id', NEW.disponibilidad_id,
            'costo_centavos', NEW.costo_centavos,
            'estado', NEW.estado,
            'consentimiento_metricas', NEW.consentimiento_metricas,
            'consentimiento_en', NEW.consentimiento_en,
            'iniciada_en', NEW.iniciada_en,
            'finalizada_en', NEW.finalizada_en,
            'creado_en', NEW.creado_en
        )
    );
END $$

DROP TRIGGER IF EXISTS tr_consultas_ad_auditoria $$
CREATE TRIGGER tr_consultas_ad_auditoria
AFTER DELETE ON consultas
FOR EACH ROW
BEGIN
    INSERT INTO auditoria (
        actor_id, actor_usuario, actor_rol,
        accion, recurso_tipo, recurso_id,
        resultado, ip_origen, identificador_peticion, origen_evento, user_agent,
        valor_anterior, valor_posterior
    ) VALUES (
        @audit_actor_id,
        COALESCE(@audit_actor_usuario, 'sistema'),
        COALESCE(@audit_actor_rol, 'sistema'),
        'DB_DELETE', 'consulta', CAST(OLD.id AS CHAR),
        'EXITOSO', COALESCE(@audit_ip, 'desconocida'), COALESCE(@audit_request_id, UUID()), 'trigger', LEFT(COALESCE(@audit_user_agent, ''), 255),
        JSON_OBJECT(
            'id', OLD.id,
            'paciente_id', OLD.paciente_id,
            'profesional_id', OLD.profesional_id,
            'disponibilidad_id', OLD.disponibilidad_id,
            'costo_centavos', OLD.costo_centavos,
            'estado', OLD.estado,
            'consentimiento_metricas', OLD.consentimiento_metricas,
            'consentimiento_en', OLD.consentimiento_en,
            'iniciada_en', OLD.iniciada_en,
            'finalizada_en', OLD.finalizada_en,
            'creado_en', OLD.creado_en
        ),
        NULL
    );
END $$

-- ============================ alertas ============================
DROP TRIGGER IF EXISTS tr_alertas_ai_auditoria $$
CREATE TRIGGER tr_alertas_ai_auditoria
AFTER INSERT ON alertas
FOR EACH ROW
BEGIN
    INSERT INTO auditoria (
        actor_id, actor_usuario, actor_rol,
        accion, recurso_tipo, recurso_id,
        resultado, ip_origen, identificador_peticion, origen_evento, user_agent,
        valor_anterior, valor_posterior
    ) VALUES (
        @audit_actor_id,
        COALESCE(@audit_actor_usuario, 'sistema'),
        COALESCE(@audit_actor_rol, 'sistema'),
        'DB_INSERT', 'alerta', CAST(NEW.id AS CHAR),
        'EXITOSO', COALESCE(@audit_ip, 'desconocida'), COALESCE(@audit_request_id, UUID()), 'trigger', LEFT(COALESCE(@audit_user_agent, ''), 255),
        NULL,
        JSON_OBJECT(
            'id', NEW.id,
            'paciente_id', NEW.paciente_id,
            'metrica', NEW.metrica,
            'operador', NEW.operador,
            'umbral', NEW.umbral,
            'activa', NEW.activa,
            'profesional_id', NEW.profesional_id,
            'autorizacion_profesional', NEW.autorizacion_profesional,
            'creado_en', NEW.creado_en,
            'actualizado_en', NEW.actualizado_en
        )
    );
END $$

DROP TRIGGER IF EXISTS tr_alertas_au_auditoria $$
CREATE TRIGGER tr_alertas_au_auditoria
AFTER UPDATE ON alertas
FOR EACH ROW
BEGIN
    INSERT INTO auditoria (
        actor_id, actor_usuario, actor_rol,
        accion, recurso_tipo, recurso_id,
        resultado, ip_origen, identificador_peticion, origen_evento, user_agent,
        valor_anterior, valor_posterior
    ) VALUES (
        @audit_actor_id,
        COALESCE(@audit_actor_usuario, 'sistema'),
        COALESCE(@audit_actor_rol, 'sistema'),
        'DB_UPDATE', 'alerta', CAST(NEW.id AS CHAR),
        'EXITOSO', COALESCE(@audit_ip, 'desconocida'), COALESCE(@audit_request_id, UUID()), 'trigger', LEFT(COALESCE(@audit_user_agent, ''), 255),
        JSON_OBJECT(
            'id', OLD.id,
            'paciente_id', OLD.paciente_id,
            'metrica', OLD.metrica,
            'operador', OLD.operador,
            'umbral', OLD.umbral,
            'activa', OLD.activa,
            'profesional_id', OLD.profesional_id,
            'autorizacion_profesional', OLD.autorizacion_profesional,
            'creado_en', OLD.creado_en,
            'actualizado_en', OLD.actualizado_en
        ),
        JSON_OBJECT(
            'id', NEW.id,
            'paciente_id', NEW.paciente_id,
            'metrica', NEW.metrica,
            'operador', NEW.operador,
            'umbral', NEW.umbral,
            'activa', NEW.activa,
            'profesional_id', NEW.profesional_id,
            'autorizacion_profesional', NEW.autorizacion_profesional,
            'creado_en', NEW.creado_en,
            'actualizado_en', NEW.actualizado_en
        )
    );
END $$

DROP TRIGGER IF EXISTS tr_alertas_ad_auditoria $$
CREATE TRIGGER tr_alertas_ad_auditoria
AFTER DELETE ON alertas
FOR EACH ROW
BEGIN
    INSERT INTO auditoria (
        actor_id, actor_usuario, actor_rol,
        accion, recurso_tipo, recurso_id,
        resultado, ip_origen, identificador_peticion, origen_evento, user_agent,
        valor_anterior, valor_posterior
    ) VALUES (
        @audit_actor_id,
        COALESCE(@audit_actor_usuario, 'sistema'),
        COALESCE(@audit_actor_rol, 'sistema'),
        'DB_DELETE', 'alerta', CAST(OLD.id AS CHAR),
        'EXITOSO', COALESCE(@audit_ip, 'desconocida'), COALESCE(@audit_request_id, UUID()), 'trigger', LEFT(COALESCE(@audit_user_agent, ''), 255),
        JSON_OBJECT(
            'id', OLD.id,
            'paciente_id', OLD.paciente_id,
            'metrica', OLD.metrica,
            'operador', OLD.operador,
            'umbral', OLD.umbral,
            'activa', OLD.activa,
            'profesional_id', OLD.profesional_id,
            'autorizacion_profesional', OLD.autorizacion_profesional,
            'creado_en', OLD.creado_en,
            'actualizado_en', OLD.actualizado_en
        ),
        NULL
    );
END $$

-- ============================ solicitudes_profesional ============================
DROP TRIGGER IF EXISTS tr_solicitudes_prof_ai_auditoria $$
CREATE TRIGGER tr_solicitudes_prof_ai_auditoria
AFTER INSERT ON solicitudes_profesional
FOR EACH ROW
BEGIN
    INSERT INTO auditoria (
        actor_id, actor_usuario, actor_rol,
        accion, recurso_tipo, recurso_id,
        resultado, ip_origen, identificador_peticion, origen_evento, user_agent,
        valor_anterior, valor_posterior
    ) VALUES (
        @audit_actor_id,
        COALESCE(@audit_actor_usuario, 'sistema'),
        COALESCE(@audit_actor_rol, 'sistema'),
        'DB_INSERT', 'solicitud_profesional', CAST(NEW.id AS CHAR),
        'EXITOSO', COALESCE(@audit_ip, 'desconocida'), COALESCE(@audit_request_id, UUID()), 'trigger', LEFT(COALESCE(@audit_user_agent, ''), 255),
        NULL,
        JSON_OBJECT(
            'id', NEW.id,
            'cuenta_id', NEW.cuenta_id,
            'estado', NEW.estado,
            'origen', NEW.origen,
            'revisado_por', NEW.revisado_por,
            'revisado_en', NEW.revisado_en,
            'motivo', NEW.motivo,
            'creado_en', NEW.creado_en,
            'actualizado_en', NEW.actualizado_en
        )
    );
END $$

DROP TRIGGER IF EXISTS tr_solicitudes_prof_au_auditoria $$
CREATE TRIGGER tr_solicitudes_prof_au_auditoria
AFTER UPDATE ON solicitudes_profesional
FOR EACH ROW
BEGIN
    INSERT INTO auditoria (
        actor_id, actor_usuario, actor_rol,
        accion, recurso_tipo, recurso_id,
        resultado, ip_origen, identificador_peticion, origen_evento, user_agent,
        valor_anterior, valor_posterior
    ) VALUES (
        @audit_actor_id,
        COALESCE(@audit_actor_usuario, 'sistema'),
        COALESCE(@audit_actor_rol, 'sistema'),
        'DB_UPDATE', 'solicitud_profesional', CAST(NEW.id AS CHAR),
        'EXITOSO', COALESCE(@audit_ip, 'desconocida'), COALESCE(@audit_request_id, UUID()), 'trigger', LEFT(COALESCE(@audit_user_agent, ''), 255),
        JSON_OBJECT(
            'id', OLD.id,
            'cuenta_id', OLD.cuenta_id,
            'estado', OLD.estado,
            'origen', OLD.origen,
            'revisado_por', OLD.revisado_por,
            'revisado_en', OLD.revisado_en,
            'motivo', OLD.motivo,
            'creado_en', OLD.creado_en,
            'actualizado_en', OLD.actualizado_en
        ),
        JSON_OBJECT(
            'id', NEW.id,
            'cuenta_id', NEW.cuenta_id,
            'estado', NEW.estado,
            'origen', NEW.origen,
            'revisado_por', NEW.revisado_por,
            'revisado_en', NEW.revisado_en,
            'motivo', NEW.motivo,
            'creado_en', NEW.creado_en,
            'actualizado_en', NEW.actualizado_en
        )
    );
END $$

DROP TRIGGER IF EXISTS tr_solicitudes_prof_ad_auditoria $$
CREATE TRIGGER tr_solicitudes_prof_ad_auditoria
AFTER DELETE ON solicitudes_profesional
FOR EACH ROW
BEGIN
    INSERT INTO auditoria (
        actor_id, actor_usuario, actor_rol,
        accion, recurso_tipo, recurso_id,
        resultado, ip_origen, identificador_peticion, origen_evento, user_agent,
        valor_anterior, valor_posterior
    ) VALUES (
        @audit_actor_id,
        COALESCE(@audit_actor_usuario, 'sistema'),
        COALESCE(@audit_actor_rol, 'sistema'),
        'DB_DELETE', 'solicitud_profesional', CAST(OLD.id AS CHAR),
        'EXITOSO', COALESCE(@audit_ip, 'desconocida'), COALESCE(@audit_request_id, UUID()), 'trigger', LEFT(COALESCE(@audit_user_agent, ''), 255),
        JSON_OBJECT(
            'id', OLD.id,
            'cuenta_id', OLD.cuenta_id,
            'estado', OLD.estado,
            'origen', OLD.origen,
            'revisado_por', OLD.revisado_por,
            'revisado_en', OLD.revisado_en,
            'motivo', OLD.motivo,
            'creado_en', OLD.creado_en,
            'actualizado_en', OLD.actualizado_en
        ),
        NULL
    );
END $$

-- ============================ cuentas (sin password_hash) ============================
DROP TRIGGER IF EXISTS tr_cuentas_ai_auditoria $$
CREATE TRIGGER tr_cuentas_ai_auditoria
AFTER INSERT ON cuentas
FOR EACH ROW
BEGIN
    INSERT INTO auditoria (
        actor_id, actor_usuario, actor_rol,
        accion, recurso_tipo, recurso_id,
        resultado, ip_origen, identificador_peticion, origen_evento, user_agent,
        valor_anterior, valor_posterior
    ) VALUES (
        @audit_actor_id,
        COALESCE(@audit_actor_usuario, 'sistema'),
        COALESCE(@audit_actor_rol, 'sistema'),
        'DB_INSERT', 'cuenta', CAST(NEW.id AS CHAR),
        'EXITOSO', COALESCE(@audit_ip, 'desconocida'), COALESCE(@audit_request_id, UUID()), 'trigger', LEFT(COALESCE(@audit_user_agent, ''), 255),
        NULL,
        JSON_OBJECT(
            'id', NEW.id,
            'nombre', NEW.nombre,
            'email', NEW.email,
            'rol', NEW.rol,
            'estado', NEW.estado,
            'sesion_version', NEW.sesion_version,
            'creado_en', NEW.creado_en,
            'actualizado_en', NEW.actualizado_en
        )
    );
END $$

DROP TRIGGER IF EXISTS tr_cuentas_au_auditoria $$
CREATE TRIGGER tr_cuentas_au_auditoria
AFTER UPDATE ON cuentas
FOR EACH ROW
BEGIN
    INSERT INTO auditoria (
        actor_id, actor_usuario, actor_rol,
        accion, recurso_tipo, recurso_id,
        resultado, ip_origen, identificador_peticion, origen_evento, user_agent,
        valor_anterior, valor_posterior
    ) VALUES (
        @audit_actor_id,
        COALESCE(@audit_actor_usuario, 'sistema'),
        COALESCE(@audit_actor_rol, 'sistema'),
        'DB_UPDATE', 'cuenta', CAST(NEW.id AS CHAR),
        'EXITOSO', COALESCE(@audit_ip, 'desconocida'), COALESCE(@audit_request_id, UUID()), 'trigger', LEFT(COALESCE(@audit_user_agent, ''), 255),
        JSON_OBJECT(
            'id', OLD.id,
            'nombre', OLD.nombre,
            'email', OLD.email,
            'rol', OLD.rol,
            'estado', OLD.estado,
            'sesion_version', OLD.sesion_version,
            'creado_en', OLD.creado_en,
            'actualizado_en', OLD.actualizado_en
        ),
        JSON_OBJECT(
            'id', NEW.id,
            'nombre', NEW.nombre,
            'email', NEW.email,
            'rol', NEW.rol,
            'estado', NEW.estado,
            'sesion_version', NEW.sesion_version,
            'creado_en', NEW.creado_en,
            'actualizado_en', NEW.actualizado_en
        )
    );
END $$

DROP TRIGGER IF EXISTS tr_cuentas_ad_auditoria $$
CREATE TRIGGER tr_cuentas_ad_auditoria
AFTER DELETE ON cuentas
FOR EACH ROW
BEGIN
    INSERT INTO auditoria (
        actor_id, actor_usuario, actor_rol,
        accion, recurso_tipo, recurso_id,
        resultado, ip_origen, identificador_peticion, origen_evento, user_agent,
        valor_anterior, valor_posterior
    ) VALUES (
        @audit_actor_id,
        COALESCE(@audit_actor_usuario, 'sistema'),
        COALESCE(@audit_actor_rol, 'sistema'),
        'DB_DELETE', 'cuenta', CAST(OLD.id AS CHAR),
        'EXITOSO', COALESCE(@audit_ip, 'desconocida'), COALESCE(@audit_request_id, UUID()), 'trigger', LEFT(COALESCE(@audit_user_agent, ''), 255),
        JSON_OBJECT(
            'id', OLD.id,
            'nombre', OLD.nombre,
            'email', OLD.email,
            'rol', OLD.rol,
            'estado', OLD.estado,
            'sesion_version', OLD.sesion_version,
            'creado_en', OLD.creado_en,
            'actualizado_en', OLD.actualizado_en
        ),
        NULL
    );
END $$

DELIMITER ;


-- Endurecimiento por permisos (cuando existe un usuario funcional dedicado).
-- Nota: en este proyecto el backend suele usar root en local; en producción se
-- recomienda un usuario sin privilegios de UPDATE/DELETE sobre auditoria.
SET @sql = NULL;
SELECT IF(
    COUNT(*) > 0,
    CONCAT("REVOKE UPDATE, DELETE ON `", DATABASE(), "`.auditoria FROM 'app'@'%'") ,
    'SELECT 1'
) INTO @sql
FROM information_schema.TABLE_PRIVILEGES
WHERE TABLE_SCHEMA = DATABASE()
  AND TABLE_NAME = 'auditoria'
  AND GRANTEE = "'app'@'%'"
  AND PRIVILEGE_TYPE IN ('UPDATE', 'DELETE');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql = NULL;
SELECT IF(
    COUNT(*) > 0,
    CONCAT("REVOKE UPDATE, DELETE ON `", DATABASE(), "`.auditoria FROM 'app'@'localhost'") ,
    'SELECT 1'
) INTO @sql
FROM information_schema.TABLE_PRIVILEGES
WHERE TABLE_SCHEMA = DATABASE()
  AND TABLE_NAME = 'auditoria'
  AND GRANTEE = "'app'@'localhost'"
  AND PRIVILEGE_TYPE IN ('UPDATE', 'DELETE');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;