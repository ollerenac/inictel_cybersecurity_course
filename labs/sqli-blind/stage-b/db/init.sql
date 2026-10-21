-- Etapa B: inyeccion ciega CON filtro de lista negra.
-- El nombre de la tabla del flag NO es adivinable, y hay varias tablas señuelo.
-- Como "information_schema" queda bloqueado por "or", el alumno debe enumerar
-- los nombres de tabla con mysql.innodb_table_stats, para lo que hace falta el
-- GRANT del final.
USE board;

CREATE TABLE posts (
  idx     INT PRIMARY KEY AUTO_INCREMENT,
  title   VARCHAR(255),
  content TEXT
) ENGINE=InnoDB;

INSERT INTO posts (title, content) VALUES
  ('hola',  'primer post de prueba'),
  ('board', 'segundo post de prueba'),
  ('notas', 'tercer post de prueba');

-- Tablas señuelo: dan sentido a enumerar el esquema.
CREATE TABLE users    (id INT, username VARCHAR(64), passwd VARCHAR(64)) ENGINE=InnoDB;
CREATE TABLE sessions (id INT, token VARCHAR(64))                        ENGINE=InnoDB;
CREATE TABLE messages (id INT, body TEXT)                                ENGINE=InnoDB;

-- Tabla del flag con nombre no adivinable. Contiene literalmente "flag" (para
-- poder localizarla entre los nombres enumerados) pero con sufijo aleatorio,
-- y SIN subcadenas de la lista negra, para que se pueda volver a inyectar.
CREATE TABLE flag_vault_9c3e1 (
  flag VARCHAR(255)
) ENGINE=InnoDB;

INSERT INTO flag_vault_9c3e1 (flag) VALUES ('flag{bl1nd_sqli_bypass_d3_f1ltro}');

-- Forzar que InnoDB publique estadisticas persistentes, para que las tablas
-- aparezcan en mysql.innodb_table_stats de inmediato.
ANALYZE TABLE posts, users, sessions, messages, flag_vault_9c3e1;

-- Sin este permiso, el usuario de la app no puede leer mysql.innodb_table_stats
-- y la enumeracion del esquema seria imposible (igual que en el reto original,
-- donde la cuenta de BD si tenia ese acceso).
GRANT SELECT ON mysql.innodb_table_stats TO 'web'@'%';
FLUSH PRIVILEGES;
