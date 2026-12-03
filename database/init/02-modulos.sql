-- Módulos de HealthSync 
-- MySQL 8.4, InnoDB, utf8mb4_general_ci

CREATE TABLE IF NOT EXISTS perfiles (
    cuenta_id BIGINT UNSIGNED PRIMARY KEY,
    fecha_nacimiento DATE NULL,
    tarjeta_ruta VARCHAR(255) NULL,
    tarjeta_nombre_original VARCHAR(255) NULL,
    tarjeta_mime VARCHAR(60) NULL,
    aprobado_en DATETIME NULL,
    aprobado_por BIGINT UNSIGNED NULL,
    motivo_rechazo VARCHAR(255) NULL,
    codigo_referido VARCHAR(20) NULL,
    referido_por BIGINT UNSIGNED NULL,
    puntos INT NOT NULL DEFAULT 0,
    -- Puntos acreditados por referidos que aún están en retención.
    puntos_retenidos INT NOT NULL DEFAULT 0,
    retencion_hasta DATETIME NULL,
    -- Fecha en que la cuenta confirmó su correo (NULL = no verificado).
    correo_verificado_en DATETIME NULL,
    premium_hasta DATE NULL,
    CONSTRAINT uq_perfiles_codigo_referido UNIQUE (codigo_referido),
    CONSTRAINT fk_perfiles_cuenta FOREIGN KEY (cuenta_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT fk_perfiles_aprobado_por FOREIGN KEY (aprobado_por) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT fk_perfiles_referido_por FOREIGN KEY (referido_por) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT ck_perfiles_puntos CHECK (puntos >= 0),
    CONSTRAINT ck_perfiles_retenidos CHECK (puntos_retenidos >= 0 AND puntos_retenidos <= puntos)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS solicitudes_profesional (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    cuenta_id BIGINT UNSIGNED NOT NULL,
    estado ENUM('pendiente','aprobada','rechazada') NOT NULL DEFAULT 'pendiente',
    origen ENUM('registro','manual','automatico') NOT NULL DEFAULT 'registro',
    -- El robot solo marca documentación completa; no habilita la cuenta.
    documentacion_completa TINYINT(1) NOT NULL DEFAULT 0,
    verificada_por_robot_en DATETIME NULL,
    revisado_por BIGINT UNSIGNED NULL,
    revisado_en DATETIME NULL,
    motivo VARCHAR(255) NULL,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    actualizado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT uq_solicitudes_cuenta UNIQUE (cuenta_id),
    CONSTRAINT fk_solicitudes_cuenta FOREIGN KEY (cuenta_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT fk_solicitudes_revisado_por FOREIGN KEY (revisado_por) REFERENCES cuentas(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS referidos (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    referidor_id BIGINT UNSIGNED NOT NULL,
    referido_id BIGINT UNSIGNED NOT NULL,
    puntos_otorgados INT NOT NULL,
    -- El referido nace pendiente y solo se acredita una vez verificado
    -- el correo y completada una actividad real del referido.
    estado ENUM('pendiente','acreditado','anulado') NOT NULL DEFAULT 'pendiente',
    acreditado_en DATETIME NULL,
    motivo VARCHAR(120) NULL,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_referidos_referido UNIQUE (referido_id),
    CONSTRAINT fk_referidos_referidor FOREIGN KEY (referidor_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT fk_referidos_referido FOREIGN KEY (referido_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT ck_referidos_puntos CHECK (puntos_otorgados > 0),
    INDEX ix_referidos_referidor_estado (referidor_id, estado)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- Tokens de verificación de correo. Se guarda solo el hash SHA-256.
CREATE TABLE IF NOT EXISTS verificaciones_correo (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    cuenta_id BIGINT UNSIGNED NOT NULL,
    token_hash CHAR(64) NOT NULL,
    expira_en DATETIME NOT NULL,
    usado_en DATETIME NULL,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_verificaciones_token UNIQUE (token_hash),
    CONSTRAINT fk_verificaciones_cuenta FOREIGN KEY (cuenta_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    INDEX ix_verificaciones_cuenta (cuenta_id, expira_en)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- Transferencias pendientes de confirmación por el destinatario.
CREATE TABLE IF NOT EXISTS transferencias_pendientes (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    referencia CHAR(32) NOT NULL,
    origen_id BIGINT UNSIGNED NOT NULL,
    email_destino VARCHAR(254) NOT NULL,
    monto_centavos BIGINT NOT NULL,
    descripcion VARCHAR(255) NOT NULL,
    estado ENUM('pendiente','confirmada','cancelada','expirada') NOT NULL DEFAULT 'pendiente',
    token_hash CHAR(64) NULL,
    expira_en DATETIME NOT NULL,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resuelto_en DATETIME NULL,
    CONSTRAINT uq_transferencias_referencia UNIQUE (referencia),
    CONSTRAINT uq_transferencias_token UNIQUE (token_hash),
    CONSTRAINT fk_transferencias_origen FOREIGN KEY (origen_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT ck_transferencias_monto CHECK (monto_centavos > 0),
    INDEX ix_transferencias_destino_estado (email_destino, estado),
    INDEX ix_transferencias_origen_estado (origen_id, estado)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS canjes_premium (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    cuenta_id BIGINT UNSIGNED NOT NULL,
    puntos_usados INT NOT NULL,
    meses INT NOT NULL,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_canjes_cuenta FOREIGN KEY (cuenta_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT ck_canjes_puntos CHECK (puntos_usados > 0),
    CONSTRAINT ck_canjes_meses CHECK (meses > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS dispositivos (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    cuenta_id BIGINT UNSIGNED NOT NULL,
    nombre VARCHAR(80) NOT NULL,
    fabricante VARCHAR(80) NOT NULL,
    modelo VARCHAR(80) NOT NULL,
    identificador VARCHAR(80) NOT NULL,
    estado ENUM('vinculado','desvinculado') NOT NULL DEFAULT 'vinculado',
    vinculado_en DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_dispositivos_identificador UNIQUE (cuenta_id, identificador),
    CONSTRAINT fk_dispositivos_cuenta FOREIGN KEY (cuenta_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    INDEX ix_dispositivos_cuenta_estado (cuenta_id, estado)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS metricas (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    cuenta_id BIGINT UNSIGNED NOT NULL,
    dispositivo_id BIGINT UNSIGNED NULL,
    tipo ENUM('heart-rate','step-count','oxygen-saturation','sleep-duration') NOT NULL,
    valor DECIMAL(10,2) NOT NULL,
    unidad VARCHAR(20) NOT NULL,
    medida_en DATETIME NOT NULL,
    origen_id VARCHAR(80) NOT NULL,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_metricas_deduplicacion UNIQUE (cuenta_id, tipo, origen_id),
    CONSTRAINT fk_metricas_cuenta FOREIGN KEY (cuenta_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT fk_metricas_dispositivo FOREIGN KEY (dispositivo_id) REFERENCES dispositivos(id) ON DELETE CASCADE,
    INDEX ix_metricas_cuenta_tipo_fecha (cuenta_id, tipo, medida_en),
    INDEX ix_metricas_fecha (medida_en)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS saldos (
    cuenta_id BIGINT UNSIGNED PRIMARY KEY,
    saldo_centavos BIGINT NOT NULL DEFAULT 0,
    actualizado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_saldos_cuenta FOREIGN KEY (cuenta_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT ck_saldos_no_negativo CHECK (saldo_centavos >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS movimientos_credito (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    cuenta_id BIGINT UNSIGNED NOT NULL,
    tipo ENUM('credito','debito','transferencia_entrante','transferencia_saliente','cobro_consulta','reembolso','canje') NOT NULL,
    monto_centavos BIGINT NOT NULL,
    saldo_resultante_centavos BIGINT NOT NULL,
    referencia VARCHAR(80) NULL,
    descripcion VARCHAR(255) NOT NULL,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_movimientos_cuenta FOREIGN KEY (cuenta_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT ck_movimientos_monto CHECK (monto_centavos > 0),
    CONSTRAINT ck_movimientos_saldo CHECK (saldo_resultante_centavos >= 0),
    INDEX ix_movimientos_cuenta_fecha (cuenta_id, creado_en)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS disponibilidad (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    profesional_id BIGINT UNSIGNED NOT NULL,
    inicio DATETIME NOT NULL,
    fin DATETIME NOT NULL,
    costo_centavos BIGINT NOT NULL,
    modalidad VARCHAR(30) NOT NULL DEFAULT 'virtual',
    estado ENUM('disponible','reservado','atendido','cancelado') NOT NULL DEFAULT 'disponible',
    consulta_id BIGINT UNSIGNED NULL,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_disponibilidad_profesional FOREIGN KEY (profesional_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT ck_disponibilidad_intervalo CHECK (fin > inicio),
    CONSTRAINT ck_disponibilidad_costo CHECK (costo_centavos >= 0),
    INDEX ix_disponibilidad_profesional_inicio (profesional_id, inicio),
    INDEX ix_disponibilidad_estado_inicio (estado, inicio)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS consultas (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    paciente_id BIGINT UNSIGNED NOT NULL,
    profesional_id BIGINT UNSIGNED NOT NULL,
    disponibilidad_id BIGINT UNSIGNED NOT NULL,
    costo_centavos BIGINT NOT NULL,
    estado ENUM('reservada','en_curso','finalizada','cancelada') NOT NULL DEFAULT 'reservada',
    consentimiento_metricas TINYINT(1) NOT NULL DEFAULT 0,
    consentimiento_en DATETIME NULL,
    diagnostico_resumen VARCHAR(500) NULL,
    notas_clinicas TEXT NULL,
    iniciada_en DATETIME NULL,
    finalizada_en DATETIME NULL,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_consultas_disponibilidad UNIQUE (disponibilidad_id),
    CONSTRAINT fk_consultas_paciente FOREIGN KEY (paciente_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT fk_consultas_profesional FOREIGN KEY (profesional_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT fk_consultas_disponibilidad FOREIGN KEY (disponibilidad_id) REFERENCES disponibilidad(id) ON DELETE CASCADE,
    CONSTRAINT ck_consultas_costo CHECK (costo_centavos >= 0),
    INDEX ix_consultas_paciente_fecha (paciente_id, creado_en),
    INDEX ix_consultas_profesional_fecha (profesional_id, creado_en),
    INDEX ix_consultas_estado (estado)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

ALTER TABLE disponibilidad
    ADD CONSTRAINT fk_disponibilidad_consulta
    FOREIGN KEY (consulta_id) REFERENCES consultas(id) ON DELETE CASCADE;

CREATE TABLE IF NOT EXISTS alertas (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    paciente_id BIGINT UNSIGNED NOT NULL,
    metrica ENUM('heart-rate','step-count','oxygen-saturation','sleep-duration') NOT NULL,
    operador ENUM('>','>=','<','<=') NOT NULL,
    umbral DECIMAL(10,2) NOT NULL,
    activa TINYINT(1) NOT NULL DEFAULT 1,
    profesional_id BIGINT UNSIGNED NULL,
    autorizacion_profesional TINYINT(1) NOT NULL DEFAULT 0,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    actualizado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_alertas_paciente FOREIGN KEY (paciente_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT fk_alertas_profesional FOREIGN KEY (profesional_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    INDEX ix_alertas_paciente_activa (paciente_id, activa),
    INDEX ix_alertas_profesional_autorizada (profesional_id, autorizacion_profesional)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS alertas_eventos (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    alerta_id BIGINT UNSIGNED NOT NULL,
    metrica_id BIGINT UNSIGNED NOT NULL,
    valor DECIMAL(10,2) NOT NULL,
    operador ENUM('>','>=','<','<=') NOT NULL,
    umbral DECIMAL(10,2) NOT NULL,
    correo_paciente_en DATETIME NULL,
    correo_profesional_en DATETIME NULL,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_alerta_metrica UNIQUE (alerta_id, metrica_id),
    CONSTRAINT fk_eventos_alerta FOREIGN KEY (alerta_id) REFERENCES alertas(id) ON DELETE CASCADE,
    CONSTRAINT fk_eventos_metrica FOREIGN KEY (metrica_id) REFERENCES metricas(id) ON DELETE CASCADE,
    INDEX ix_eventos_creado (creado_en)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS notificaciones (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    tipo VARCHAR(40) NOT NULL,
    referencia VARCHAR(80) NOT NULL,
    destinatario VARCHAR(254) NOT NULL,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_notificacion_unica UNIQUE (tipo, referencia, destinatario),
    INDEX ix_notificaciones_destinatario (destinatario)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;