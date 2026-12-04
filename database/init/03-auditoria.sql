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

-- Procedimiento único de inserción: concentra el formato del registro para que
-- los triggers no repitan la misma sentencia INSERT en cada tabla y evento.
DROP PROCEDURE IF EXISTS sp_auditoria_registrar $$
CREATE PROCEDURE sp_auditoria_registrar(
    IN p_accion VARCHAR(60),
    IN p_recurso_tipo VARCHAR(60),
    IN p_recurso_id VARCHAR(64),
    IN p_valor_anterior JSON,
    IN p_valor_posterior JSON
)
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
        p_accion, p_recurso_tipo, p_recurso_id,
        'EXITOSO', COALESCE(@audit_ip, 'desconocida'), COALESCE(@audit_request_id, UUID()), 'trigger', LEFT(COALESCE(@audit_user_agent, ''), 255),
        p_valor_anterior, p_valor_posterior
    );
END $$

-- Una función por tabla arma el JSON del registro. Así los triggers de INSERT,
-- UPDATE y DELETE comparten la misma definición de campos en lugar de repetirla.
DROP FUNCTION IF EXISTS fn_auditoria_consulta $$
CREATE FUNCTION fn_auditoria_consulta(
    p_id BIGINT UNSIGNED,
    p_paciente_id BIGINT UNSIGNED,
    p_profesional_id BIGINT UNSIGNED,
    p_disponibilidad_id BIGINT UNSIGNED,
    p_costo_centavos BIGINT,
    p_estado VARCHAR(20),
    p_consentimiento_metricas TINYINT,
    p_consentimiento_en DATETIME,
    p_iniciada_en DATETIME,
    p_finalizada_en DATETIME,
    p_creado_en TIMESTAMP
) RETURNS JSON DETERMINISTIC
RETURN JSON_OBJECT(
    'id', p_id,
    'paciente_id', p_paciente_id,
    'profesional_id', p_profesional_id,
    'disponibilidad_id', p_disponibilidad_id,
    'costo_centavos', p_costo_centavos,
    'estado', p_estado,
    'consentimiento_metricas', p_consentimiento_metricas,
    'consentimiento_en', p_consentimiento_en,
    'iniciada_en', p_iniciada_en,
    'finalizada_en', p_finalizada_en,
    'creado_en', p_creado_en
) $$

DROP FUNCTION IF EXISTS fn_auditoria_alerta $$
CREATE FUNCTION fn_auditoria_alerta(
    p_id BIGINT UNSIGNED,
    p_paciente_id BIGINT UNSIGNED,
    p_metrica VARCHAR(30),
    p_operador VARCHAR(5),
    p_umbral DECIMAL(10,2),
    p_activa TINYINT,
    p_profesional_id BIGINT UNSIGNED,
    p_autorizacion_profesional TINYINT,
    p_creado_en TIMESTAMP,
    p_actualizado_en TIMESTAMP
) RETURNS JSON DETERMINISTIC
RETURN JSON_OBJECT(
    'id', p_id,
    'paciente_id', p_paciente_id,
    'metrica', p_metrica,
    'operador', p_operador,
    'umbral', p_umbral,
    'activa', p_activa,
    'profesional_id', p_profesional_id,
    'autorizacion_profesional', p_autorizacion_profesional,
    'creado_en', p_creado_en,
    'actualizado_en', p_actualizado_en
) $$

DROP FUNCTION IF EXISTS fn_auditoria_solicitud $$
CREATE FUNCTION fn_auditoria_solicitud(
    p_id BIGINT UNSIGNED,
    p_cuenta_id BIGINT UNSIGNED,
    p_estado VARCHAR(20),
    p_origen VARCHAR(20),
    p_revisado_por BIGINT UNSIGNED,
    p_revisado_en DATETIME,
    p_motivo VARCHAR(255),
    p_creado_en TIMESTAMP,
    p_actualizado_en TIMESTAMP
) RETURNS JSON DETERMINISTIC
RETURN JSON_OBJECT(
    'id', p_id,
    'cuenta_id', p_cuenta_id,
    'estado', p_estado,
    'origen', p_origen,
    'revisado_por', p_revisado_por,
    'revisado_en', p_revisado_en,
    'motivo', p_motivo,
    'creado_en', p_creado_en,
    'actualizado_en', p_actualizado_en
) $$

-- Sin password_hash: el hash nunca debe quedar en la auditoría.
DROP FUNCTION IF EXISTS fn_auditoria_cuenta $$
CREATE FUNCTION fn_auditoria_cuenta(
    p_id BIGINT UNSIGNED,
    p_nombre VARCHAR(120),
    p_email VARCHAR(254),
    p_rol VARCHAR(30),
    p_estado VARCHAR(20),
    p_sesion_version INT UNSIGNED,
    p_creado_en TIMESTAMP,
    p_actualizado_en TIMESTAMP
) RETURNS JSON DETERMINISTIC
RETURN JSON_OBJECT(
    'id', p_id,
    'nombre', p_nombre,
    'email', p_email,
    'rol', p_rol,
    'estado', p_estado,
    'sesion_version', p_sesion_version,
    'creado_en', p_creado_en,
    'actualizado_en', p_actualizado_en
) $$

-- La propia tabla de auditoría es inmutable.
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
    CALL sp_auditoria_registrar('DB_INSERT', 'consulta', CAST(NEW.id AS CHAR), NULL,
        fn_auditoria_consulta(NEW.id, NEW.paciente_id, NEW.profesional_id, NEW.disponibilidad_id,
            NEW.costo_centavos, NEW.estado, NEW.consentimiento_metricas, NEW.consentimiento_en,
            NEW.iniciada_en, NEW.finalizada_en, NEW.creado_en));
END $$

DROP TRIGGER IF EXISTS tr_consultas_au_auditoria $$
CREATE TRIGGER tr_consultas_au_auditoria
AFTER UPDATE ON consultas
FOR EACH ROW
BEGIN
    CALL sp_auditoria_registrar('DB_UPDATE', 'consulta', CAST(NEW.id AS CHAR),
        fn_auditoria_consulta(OLD.id, OLD.paciente_id, OLD.profesional_id, OLD.disponibilidad_id,
            OLD.costo_centavos, OLD.estado, OLD.consentimiento_metricas, OLD.consentimiento_en,
            OLD.iniciada_en, OLD.finalizada_en, OLD.creado_en),
        fn_auditoria_consulta(NEW.id, NEW.paciente_id, NEW.profesional_id, NEW.disponibilidad_id,
            NEW.costo_centavos, NEW.estado, NEW.consentimiento_metricas, NEW.consentimiento_en,
            NEW.iniciada_en, NEW.finalizada_en, NEW.creado_en));
END $$

DROP TRIGGER IF EXISTS tr_consultas_ad_auditoria $$
CREATE TRIGGER tr_consultas_ad_auditoria
AFTER DELETE ON consultas
FOR EACH ROW
BEGIN
    CALL sp_auditoria_registrar('DB_DELETE', 'consulta', CAST(OLD.id AS CHAR),
        fn_auditoria_consulta(OLD.id, OLD.paciente_id, OLD.profesional_id, OLD.disponibilidad_id,
            OLD.costo_centavos, OLD.estado, OLD.consentimiento_metricas, OLD.consentimiento_en,
            OLD.iniciada_en, OLD.finalizada_en, OLD.creado_en),
        NULL);
END $$

-- ============================ alertas ============================
DROP TRIGGER IF EXISTS tr_alertas_ai_auditoria $$
CREATE TRIGGER tr_alertas_ai_auditoria
AFTER INSERT ON alertas
FOR EACH ROW
BEGIN
    CALL sp_auditoria_registrar('DB_INSERT', 'alerta', CAST(NEW.id AS CHAR), NULL,
        fn_auditoria_alerta(NEW.id, NEW.paciente_id, NEW.metrica, NEW.operador, NEW.umbral,
            NEW.activa, NEW.profesional_id, NEW.autorizacion_profesional,
            NEW.creado_en, NEW.actualizado_en));
END $$

DROP TRIGGER IF EXISTS tr_alertas_au_auditoria $$
CREATE TRIGGER tr_alertas_au_auditoria
AFTER UPDATE ON alertas
FOR EACH ROW
BEGIN
    CALL sp_auditoria_registrar('DB_UPDATE', 'alerta', CAST(NEW.id AS CHAR),
        fn_auditoria_alerta(OLD.id, OLD.paciente_id, OLD.metrica, OLD.operador, OLD.umbral,
            OLD.activa, OLD.profesional_id, OLD.autorizacion_profesional,
            OLD.creado_en, OLD.actualizado_en),
        fn_auditoria_alerta(NEW.id, NEW.paciente_id, NEW.metrica, NEW.operador, NEW.umbral,
            NEW.activa, NEW.profesional_id, NEW.autorizacion_profesional,
            NEW.creado_en, NEW.actualizado_en));
END $$

DROP TRIGGER IF EXISTS tr_alertas_ad_auditoria $$
CREATE TRIGGER tr_alertas_ad_auditoria
AFTER DELETE ON alertas
FOR EACH ROW
BEGIN
    CALL sp_auditoria_registrar('DB_DELETE', 'alerta', CAST(OLD.id AS CHAR),
        fn_auditoria_alerta(OLD.id, OLD.paciente_id, OLD.metrica, OLD.operador, OLD.umbral,
            OLD.activa, OLD.profesional_id, OLD.autorizacion_profesional,
            OLD.creado_en, OLD.actualizado_en),
        NULL);
END $$

-- ============================ solicitudes_profesional ============================
DROP TRIGGER IF EXISTS tr_solicitudes_prof_ai_auditoria $$
CREATE TRIGGER tr_solicitudes_prof_ai_auditoria
AFTER INSERT ON solicitudes_profesional
FOR EACH ROW
BEGIN
    CALL sp_auditoria_registrar('DB_INSERT', 'solicitud_profesional', CAST(NEW.id AS CHAR), NULL,
        fn_auditoria_solicitud(NEW.id, NEW.cuenta_id, NEW.estado, NEW.origen, NEW.revisado_por,
            NEW.revisado_en, NEW.motivo, NEW.creado_en, NEW.actualizado_en));
END $$

DROP TRIGGER IF EXISTS tr_solicitudes_prof_au_auditoria $$
CREATE TRIGGER tr_solicitudes_prof_au_auditoria
AFTER UPDATE ON solicitudes_profesional
FOR EACH ROW
BEGIN
    CALL sp_auditoria_registrar('DB_UPDATE', 'solicitud_profesional', CAST(NEW.id AS CHAR),
        fn_auditoria_solicitud(OLD.id, OLD.cuenta_id, OLD.estado, OLD.origen, OLD.revisado_por,
            OLD.revisado_en, OLD.motivo, OLD.creado_en, OLD.actualizado_en),
        fn_auditoria_solicitud(NEW.id, NEW.cuenta_id, NEW.estado, NEW.origen, NEW.revisado_por,
            NEW.revisado_en, NEW.motivo, NEW.creado_en, NEW.actualizado_en));
END $$

DROP TRIGGER IF EXISTS tr_solicitudes_prof_ad_auditoria $$
CREATE TRIGGER tr_solicitudes_prof_ad_auditoria
AFTER DELETE ON solicitudes_profesional
FOR EACH ROW
BEGIN
    CALL sp_auditoria_registrar('DB_DELETE', 'solicitud_profesional', CAST(OLD.id AS CHAR),
        fn_auditoria_solicitud(OLD.id, OLD.cuenta_id, OLD.estado, OLD.origen, OLD.revisado_por,
            OLD.revisado_en, OLD.motivo, OLD.creado_en, OLD.actualizado_en),
        NULL);
END $$

-- ============================ cuentas (sin password_hash) ============================
DROP TRIGGER IF EXISTS tr_cuentas_ai_auditoria $$
CREATE TRIGGER tr_cuentas_ai_auditoria
AFTER INSERT ON cuentas
FOR EACH ROW
BEGIN
    CALL sp_auditoria_registrar('DB_INSERT', 'cuenta', CAST(NEW.id AS CHAR), NULL,
        fn_auditoria_cuenta(NEW.id, NEW.nombre, NEW.email, NEW.rol, NEW.estado,
            NEW.sesion_version, NEW.creado_en, NEW.actualizado_en));
END $$

DROP TRIGGER IF EXISTS tr_cuentas_au_auditoria $$
CREATE TRIGGER tr_cuentas_au_auditoria
AFTER UPDATE ON cuentas
FOR EACH ROW
BEGIN
    CALL sp_auditoria_registrar('DB_UPDATE', 'cuenta', CAST(NEW.id AS CHAR),
        fn_auditoria_cuenta(OLD.id, OLD.nombre, OLD.email, OLD.rol, OLD.estado,
            OLD.sesion_version, OLD.creado_en, OLD.actualizado_en),
        fn_auditoria_cuenta(NEW.id, NEW.nombre, NEW.email, NEW.rol, NEW.estado,
            NEW.sesion_version, NEW.creado_en, NEW.actualizado_en));
END $$

DROP TRIGGER IF EXISTS tr_cuentas_ad_auditoria $$
CREATE TRIGGER tr_cuentas_ad_auditoria
AFTER DELETE ON cuentas
FOR EACH ROW
BEGIN
    CALL sp_auditoria_registrar('DB_DELETE', 'cuenta', CAST(OLD.id AS CHAR),
        fn_auditoria_cuenta(OLD.id, OLD.nombre, OLD.email, OLD.rol, OLD.estado,
            OLD.sesion_version, OLD.creado_en, OLD.actualizado_en),
        NULL);
END $$

DELIMITER ;


-- Endurecimiento por permisos (cuando existe un usuario funcional dedicado).
-- Nota: en este proyecto el backend suele usar root en local; en producción se
-- recomienda un usuario sin privilegios de UPDATE/DELETE sobre auditoria.
-- Un único procedimiento recorre los otorgantes afectados y revoca en cada uno.
DELIMITER $$

DROP PROCEDURE IF EXISTS sp_revocar_privilegios_auditoria $$
CREATE PROCEDURE sp_revocar_privilegios_auditoria()
BEGIN
    DECLARE fin INT DEFAULT 0;
    DECLARE otorgante VARCHAR(128);
    DECLARE otorgantes CURSOR FOR
        SELECT DISTINCT GRANTEE
        FROM information_schema.TABLE_PRIVILEGES
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = 'auditoria'
          AND GRANTEE IN ("'app'@'%'", "'app'@'localhost'")
          AND PRIVILEGE_TYPE IN ('UPDATE', 'DELETE');
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET fin = 1;

    OPEN otorgantes;
    bucle: LOOP
        FETCH otorgantes INTO otorgante;
        IF fin = 1 THEN
            LEAVE bucle;
        END IF;
        SET @sql = CONCAT("REVOKE UPDATE, DELETE ON `", DATABASE(), "`.auditoria FROM ", otorgante);
        PREPARE stmt FROM @sql;
        EXECUTE stmt;
        DEALLOCATE PREPARE stmt;
    END LOOP;
    CLOSE otorgantes;
END $$

CALL sp_revocar_privilegios_auditoria() $$
DROP PROCEDURE sp_revocar_privilegios_auditoria $$

DELIMITER ;
