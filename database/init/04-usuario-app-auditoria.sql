-- Permisos del usuario de aplicación sobre la tabla auditoria.
-- Se ejecuta después de 03-auditoria.sql, que ya creó la tabla y revocó
-- UPDATE/DELETE. La aplicación solo necesita leer y registrar eventos; los
-- triggers de auditoría se ejecutan con los privilegios de su definidor.

SET @hs_app_user = 'app';

SET @hs_sql = IF(
    (SELECT COUNT(*) FROM mysql.user WHERE User = @hs_app_user AND Host = '%') > 0,
    CONCAT('GRANT SELECT, INSERT ON `', DATABASE(), '`.`auditoria` TO ''', @hs_app_user, '''@''%'''),
    'SELECT 1'
);
PREPARE hs_stmt FROM @hs_sql;
EXECUTE hs_stmt;
DEALLOCATE PREPARE hs_stmt;

FLUSH PRIVILEGES;
