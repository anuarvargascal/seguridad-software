-- Módulos de HealthSync 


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
    premium_hasta DATE NULL,
    CONSTRAINT uq_perfiles_codigo_referido UNIQUE (codigo_referido),
    CONSTRAINT fk_perfiles_cuenta FOREIGN KEY (cuenta_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT fk_perfiles_aprobado_por FOREIGN KEY (aprobado_por) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT fk_perfiles_referido_por FOREIGN KEY (referido_por) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT ck_perfiles_puntos CHECK (puntos >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS solicitudes_profesional (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    cuenta_id BIGINT UNSIGNED NOT NULL,
    estado ENUM('pendiente','aprobada','rechazada') NOT NULL DEFAULT 'pendiente',
    origen ENUM('registro','manual','automatico') NOT NULL DEFAULT 'registro',
    revisado_por BIGINT UNSIGNED NULL,
    revisado_en DATETIME NULL,
    motivo VARCHAR(255) NULL,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    actualizado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT uq_solicitudes_cuenta UNIQUE (cuenta_id),
    CONSTRAINT fk_solicitudes_cuenta FOREIGN KEY (cuenta_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT fk_solicitudes_revisado_por FOREIGN KEY (revisado_por) REFERENCES cuentas(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS referidos (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    referidor_id BIGINT UNSIGNED NOT NULL,
    referido_id BIGINT UNSIGNED NOT NULL,
    puntos_otorgados INT NOT NULL,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_referidos_referido UNIQUE (referido_id),
    CONSTRAINT fk_referidos_referidor FOREIGN KEY (referidor_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT fk_referidos_referido FOREIGN KEY (referido_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT ck_referidos_puntos CHECK (puntos_otorgados > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS saldos (
    cuenta_id BIGINT UNSIGNED PRIMARY KEY,
    saldo_centavos BIGINT NOT NULL DEFAULT 0,
    actualizado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_saldos_cuenta FOREIGN KEY (cuenta_id) REFERENCES cuentas(id) ON DELETE CASCADE,
    CONSTRAINT ck_saldos_no_negativo CHECK (saldo_centavos >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS notificaciones (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    tipo VARCHAR(40) NOT NULL,
    referencia VARCHAR(80) NOT NULL,
    destinatario VARCHAR(254) NOT NULL,
    creado_en TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_notificacion_unica UNIQUE (tipo, referencia, destinatario),
    INDEX ix_notificaciones_destinatario (destinatario)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;