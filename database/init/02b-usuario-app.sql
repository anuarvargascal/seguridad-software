-- Usuario de aplicación con permisos mínimos sobre la base real.
-- Se ejecuta después de 02-modulos.sql y antes de 03-auditoria.sql.
--
-- La imagen de MySQL crea MYSQL_USER con ALL sobre MYSQL_DATABASE. Aquí se
-- reduce a DML a nivel de tabla: sin DDL, sin gestión de usuarios, sin
-- privilegios globales y sin acceso a otras bases. El permiso se concede tabla
-- por tabla para que 03-auditoria.sql pueda revocar UPDATE/DELETE sobre
-- `auditoria` sin afectar al resto del esquema.
--
-- El usuario debe llamarse `app` (valor por defecto de MYSQL_USER en
-- docker-compose.yml). Si no existe, el script no hace nada.

SET @hs_app_user = 'app';

SET @hs_sql = IF(
    (SELECT COUNT(*) FROM mysql.user WHERE User = @hs_app_user AND Host = '%') > 0,
    CONCAT('REVOKE ALL PRIVILEGES, GRANT OPTION FROM ''', @hs_app_user, '''@''%'''),
    'SELECT 1'
);
PREPARE hs_stmt FROM @hs_sql;
EXECUTE hs_stmt;
DEALLOCATE PREPARE hs_stmt;

DELIMITER $$

DROP PROCEDURE IF EXISTS hs_grant_dml $$
CREATE PROCEDURE hs_grant_dml()
BEGIN
    DECLARE fin INT DEFAULT 0;
    DECLARE tabla VARCHAR(64);
    DECLARE cur CURSOR FOR
        SELECT TABLE_NAME
        FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_TYPE = 'BASE TABLE'
          AND TABLE_NAME <> 'auditoria';
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET fin = 1;

    OPEN cur;
    bucle: LOOP
        FETCH cur INTO tabla;
        IF fin = 1 THEN
            LEAVE bucle;
        END IF;
        SET @hs_sql = CONCAT(
            'GRANT SELECT, INSERT, UPDATE, DELETE ON `', DATABASE(), '`.`', tabla,
            '` TO ''app''@''%'''
        );
        PREPARE hs_stmt FROM @hs_sql;
        EXECUTE hs_stmt;
        DEALLOCATE PREPARE hs_stmt;
    END LOOP;
    CLOSE cur;
END $$

DELIMITER ;

CALL hs_grant_dml();
DROP PROCEDURE IF EXISTS hs_grant_dml;

-- La tabla auditoria es de solo lectura y registro para la aplicación: sin
-- UPDATE ni DELETE. Se concede aquí si ya existe; en una instalación
-- nueva la crea 03-auditoria.sql y este bloque no hace nada.
SET @hs_sql = IF(
    (SELECT COUNT(*) FROM information_schema.TABLES
     WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'auditoria') > 0,
    CONCAT('GRANT SELECT, INSERT ON `', DATABASE(), '`.`auditoria` TO ''app''@''%'''),
    'SELECT 1'
);
PREPARE hs_stmt FROM @hs_sql;
EXECUTE hs_stmt;
DEALLOCATE PREPARE hs_stmt;

FLUSH PRIVILEGES;
