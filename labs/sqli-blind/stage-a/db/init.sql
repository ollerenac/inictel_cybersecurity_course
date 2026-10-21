-- Etapa A: inyeccion ciega SIN filtro.
-- El nombre de la tabla del flag es CONOCIDO ("secret"): el objetivo es
-- practicar la extraccion caracter por caracter, no descubrir el esquema.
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

CREATE TABLE secret (
  flag VARCHAR(255)
) ENGINE=InnoDB;

INSERT INTO secret (flag) VALUES ('flag{bl1nd_sqli_s1n_f1ltro}');
