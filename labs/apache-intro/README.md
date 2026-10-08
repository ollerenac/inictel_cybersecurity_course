# Apache local: laboratorio 0

Este laboratorio sirve contenido estático en `http://localhost:8080` desde un Ubuntu 22.04 con el
paquete `apache2` de la distribución. No incluye PHP, formularios ni archivos de carga.

## Estructura

```text
Dockerfile                          Ubuntu 22.04 + apt-get install apache2
conf/000-default.conf               sitio por defecto de Ubuntu (perfil seguro)
conf/000-default-distributed.conf   mismo sitio + AllowOverride Indexes para /var/www/html
public/                             DocumentRoot, montado como /var/www/html de solo lectura
logs/                               /var/log/apache2 del contenedor
```

## Construcción (una sola vez, necesita internet)

```bash
docker build -t apache-intro labs/apache-intro
```

## Arranque

Desde la raíz del repositorio:

```bash
docker run --rm --name apache-intro -p 127.0.0.1:8080:80 \
  -v "$PWD/labs/apache-intro/conf/000-default.conf:/etc/apache2/sites-available/000-default.conf:ro" \
  -v "$PWD/labs/apache-intro/public:/var/www/html:ro" \
  -v "$PWD/labs/apache-intro/logs:/var/log/apache2" \
  apache-intro
```

Detén el laboratorio con `Ctrl+C`. El contenedor se elimina automáticamente; la configuración,
el contenido y los logs permanecen en esta carpeta.

## Comprobaciones

En otra terminal:

```bash
curl -i http://localhost:8080/
tail -n 1 labs/apache-intro/logs/access.log
docker exec apache-intro ls -la /etc/apache2/
docker exec apache-intro apache2ctl -V | grep -E 'HTTPD_ROOT|SERVER_CONFIG_FILE'
```

## Configuración central frente a configuración distribuida

`apache2.conf` contiene `AllowOverride None` para `/var/www/`, por lo que Apache ignora
`public/.htaccess`.

1. Inicia el laboratorio con el comando anterior y visita `http://localhost:8080/`. Devuelve
   `index.html`.
2. Inspecciona la regla local:

   ```bash
   cat labs/apache-intro/public/.htaccess
   ```

   Contiene `DirectoryIndex portada.html`, sin efecto mientras rija `AllowOverride None`.
3. Detén el contenedor con `Ctrl+C`. Compara ambos perfiles:

   ```bash
   diff -u labs/apache-intro/conf/000-default.conf \
     labs/apache-intro/conf/000-default-distributed.conf
   ```

   El perfil distribuido añade `<Directory /var/www/html>` con `AllowOverride Indexes` dentro
   del sitio.
4. Inicia Apache con el perfil distribuido:

   ```bash
   docker run --rm --name apache-intro -p 127.0.0.1:8080:80 \
     -v "$PWD/labs/apache-intro/conf/000-default-distributed.conf:/etc/apache2/sites-available/000-default.conf:ro" \
     -v "$PWD/labs/apache-intro/public:/var/www/html:ro" \
     -v "$PWD/labs/apache-intro/logs:/var/log/apache2" \
     apache-intro
   ```

5. Desde otra terminal, ejecuta `curl -i http://localhost:8080/`. La misma URL ahora devuelve
   `portada.html`, porque Apache aplicó la regla local.
6. Detén el contenedor y vuelve a iniciarlo con `conf/000-default.conf` para restaurar el perfil
   seguro.

No se usa PHP en esta demostración. El cambio visible proviene únicamente de una regla de Apache
por directorio.
