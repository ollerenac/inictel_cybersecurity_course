---
id: denylist
sidebar_position: 2
title: "Denylist"
tags: [intermedio, web-hacking, file-upload, apache, php, analisis-de-codigo]
---

# Denylist

| Campo | Valor |
|-------|-------|
| **Categoría** | Web Hacking |
| **Dificultad** | 🟡 Intermedio |
| **Herramientas** | Navegador, `curl`, Docker, Ubuntu 22.04, Apache HTTP Server, PHP 8.1 |
| **Concepto clave** | Una carga de archivos atraviesa la aplicación y el servidor web |
| **TTP** | Exploit Public-Facing Application (T1190) |

## Enunciado

> Bypass the file extension denylist on the server to upload a file and obtain the flag.

Antes de tocar la instancia CTF, la lección construye el modelo mental necesario para interpretar
lo que ocurre allí. El punto de partida es ubicar al servidor web dentro de una arquitectura
típica; después, la pregunta más básica: **¿qué sucede cuando un navegador pide una página a Apache?**

:::caution[Nota]
Todo lo que sigue se realiza en `localhost`, dentro de un contenedor propio. El CTF se visitará
más adelante, únicamente en su instancia sandbox asignada.
:::

---

## Dónde se ubica el servidor web

Antes de analizar una petición conviene ubicar a quien la recibe. Un despliegue web típico separa
tres responsabilidades, cada una en una capa distinta:

```mermaid
flowchart LR
    C["Cliente<br/>navegador · curl<br/>(PC, laptop, móvil)"] --> N["Red<br/>Internet o red interna"]
    N --> W["Servidor web<br/>Apache + runtime PHP<br/>archivos del sitio y cargas de usuarios"]
    W --> D["Base de datos<br/>(no interviene en esta lección)"]
    style W fill:#1a5b2a,color:#fff
    style D fill:#2a2a2a,color:#aaa
```

| Capa | Responsabilidad | Qué ve de la petición |
|---|---|---|
| **Cliente** | Construye y envía la petición HTTP; muestra la respuesta. | La URL que pidió y la respuesta que recibió. |
| **Red** | Transporta los paquetes entre cliente y servidor. | Conexiones y paquetes, sin saber qué archivo se leyó. |
| **Servidor web** | Recibe la petición, decide qué recurso corresponde y genera la respuesta. Normalmente sobre Linux. | Todo: URL, cabeceras, cuerpo, archivos en disco, configuración. |
| **Base de datos** | Guarda datos de la aplicación; solo la consulta el servidor web. | Nunca recibe peticiones HTTP del cliente. |

Dos consecuencias de este esquema importan para el reto:

- **El servidor web es la única capa expuesta al cliente.** La base de datos solo se alcanza a
  través de la aplicación. Por eso el TTP de esta lección es *Exploit Public-Facing Application*:
  lo que el atacante toca directamente es esta capa.
- **Los archivos viven en el servidor web.** El código PHP del sitio está en su disco, y todo lo
  que un usuario suba termina en ese mismo disco. Dentro de esa capa conviven dos piezas con
  responsabilidades distintas: Apache, que recibe HTTP y asocia URLs con archivos, y el runtime
  de PHP, que genera respuestas dinámicas. La etapa 5 las separa con detalle.

<details>
<summary>📦 Qué puede haber dentro de la caja «Servidor web»</summary>

La combinación concreta de software que ocupa esa capa se llama **pila tecnológica** o *stack*.
Siempre cumple dos roles: un **servidor HTTP**, que recibe peticiones y sirve archivos, y un
**runtime de aplicación**, que ejecuta código. Este laboratorio usa la pila clásica LAMP
(Linux, Apache, MySQL, PHP) sin la base de datos. Otras combinaciones frecuentes:

| Servidor HTTP | Runtime de aplicación | Pila típica | Extensión que se ejecuta |
|---|---|---|---|
| Apache | PHP como módulo (`mod_php`) o vía FastCGI (`php-fpm`) | LAMP, LEMP (con Nginx) | `.php` |
| Apache Tomcat | Servlets y JSP (Java) | Java EE | `.jsp` |
| IIS | ASP.NET | Microsoft | `.aspx` |
| Nginx como proxy inverso | Node.js, Django o Flask (Python), Rails (Ruby), Go | MEAN, Python, Ruby, Go | Ninguna: rutas, no archivos |

La última columna es la que importa para el reto. La pila decide **qué extensión convierte un
archivo subido en código que se ejecuta**: `.php` en LAMP, `.jsp` en Tomcat, y ninguna en pilas
donde el servidor HTTP no asocia archivos con un runtime. Por eso, identificar la pila (cabeceras
`Server:` y `X-Powered-By:`, extensiones visibles en las URL, páginas de error) es el primer paso
de cualquier análisis.

</details>

El diagrama es genérico. En esta lección aparece en tres contextos concretos:

| Capa | Diagrama | Laboratorio local | Instancia CTF |
|---|---|---|---|
| Cliente | Navegador, `curl` | Tu máquina | Tu máquina, desde el sandbox asignado |
| Red | Internet | `localhost` (`127.0.0.1:8080`, vía Docker) | Red interna del sandbox (ver etapa 7.5) |
| Servidor web | Apache + runtime | Ubuntu 22.04 con `apache2` en un contenedor (PHP desde la etapa 5) | La instancia del reto |
| Base de datos | SQL | No se usa | Fuera del alcance de esta lección |

:::note[Relación con el CTF]

El reto consiste en subir un archivo. Según este esquema, ese archivo termina en el disco de la
capa del servidor web: la misma capa donde Apache decide qué se sirve y qué se ejecuta. Toda la
lección gira en torno a esa capa.

:::

Con la posición de Apache clara, la pregunta siguiente es qué ocurre cuando una petición llega.

## Anatomía de una petición HTTP en Apache

- Al visitar una URL, el navegador identifica el servidor indicado por el host y el puerto, y le envía una petición HTTP para solicitar un recurso.
- El servidor web recibe la petición, determina qué recurso corresponde a la URL y devuelve una respuesta HTTP al navegador.
- En particular, Apache HTTP Server es una implementación de servidor web. En este laboratorio, Apache recibe la petición, aplica su configuración y decide cómo obtener o generar la respuesta.

La misma petición tiene dos perspectivas. La red muestra los paquetes que circulan entre el
cliente y Apache; la configuración del servidor explica qué decisiones se tomaron después de que
la petición llegó. Ambas perspectivas se observarán por separado.

La lección avanza en siete etapas. Cada una ejercita una parte de Apache y deja una pieza que el
reto necesita:

| Etapa | Parte de Apache | Pieza para el CTF |
|---|---|---|
| 1. Mapa | las cuatro partes | la cabecera `Server:` delata la versión |
| 2. Motor y configuración | qué hace Apache al arrancar | módulo instalado no es módulo activo; la configuración se lee una vez |
| 3. Configuración y contenido | qué hace Apache por cada petición | la URL se convierte en archivo; la extensión decide el tipo |
| 4. Configuración por directorio | `AllowOverride` y `.htaccess` | una carpeta pública cambia reglas solo si se le permite |
| 5. Motor | entra el módulo de PHP | el **nombre** del archivo decide si se entrega o se ejecuta |
| 6. Contenido y logs | una carga de archivos | lo que PHP guarda bajo `DocumentRoot` es alcanzable por URL |
| 7. El CTF | el código real | la aplicación filtra nombres; Apache decide por nombres; las listas no coinciden |

## 0. Levantar un Apache que pueda inspeccionarse

Se utiliza Docker para no instalar ni modificar nada en el sistema operativo propio. El contenedor
parte de un Ubuntu 22.04 limpio e instala el paquete `apache2` de la distribución: el mismo Apache,
con la misma estructura de archivos, que se encontraría en un servidor Ubuntu real.

:::info[En un servidor Ubuntu real]

```bash
sudo apt update && sudo apt install -y apache2   # instala el paquete
systemctl status apache2                         # el servicio ya quedó activo
ls -la /etc/apache2/                             # la estructura que se estudia abajo
```

El laboratorio hace exactamente lo mismo dentro de un contenedor. La única diferencia es que no
hay `systemd`: Apache se arranca a mano con `service apache2 start` y no se reactiva solo cuando
el contenedor se reinicia.

:::

La receta del contenedor es el archivo `labs/apache-intro/Dockerfile`:

```dockerfile
# Laboratorio base: Ubuntu 22.04 limpio. Apache NO viene instalado.
# El alumno lo instala dentro del contenedor con apt, siguiendo la guía.
FROM ubuntu:22.04

# Comodidad de la shell, ajena a la lección: autocompletado con Tab para apt, service, etc.
# La imagen base no trae el paquete y /etc/bash.bashrc lo deja desactivado.
RUN apt-get update \
 && apt-get install -y --no-install-recommends bash-completion \
 && echo '. /etc/bash_completion' >> /etc/bash.bashrc \
 && rm -rf /var/lib/apt/lists/*
# La última línea borra los índices de apt-get update (78 MB) para no engordar la imagen;
# el alumno vuelve a ejecutar apt update dentro del contenedor antes de instalar apache2.

# La salida a internet (para apt) la da Docker por defecto; no requiere configuración.
# EXPOSE solo documenta el puerto; se publica al ejecutar con -p 127.0.0.1:8080:80.
EXPOSE 80

# El contenedor arranca en una shell, no en un servidor.
CMD ["bash"]
```

| Línea | Efecto |
|---|---|
| `FROM ubuntu:22.04` | Punto de partida: un Ubuntu 22.04 mínimo, **sin Apache**. |
| `RUN apt-get … bash-completion` | Instala el autocompletado con Tab y lo activa para todas las shells. Comodidad para trabajar dentro del contenedor; no forma parte de la lección. |
| `EXPOSE 80` | Documenta que el servicio usará el puerto 80. No publica nada; la publicación real la decide `-p` al ejecutar. |
| `CMD ["bash"]` | Lo que se ejecuta al iniciar el contenedor: una shell. Apache se instala y se arranca desde esa shell, paso a paso, como en un servidor real. |

La imagen se construye una sola vez. El último argumento de `docker build` es la carpeta que
contiene el `Dockerfile`: desde la raíz del repositorio es `labs/apache-intro`; quien solo tenga el
`Dockerfile` en su carpeta actual escribe `.`:

```bash
docker build -t apache-intro labs/apache-intro
```

Este paso descarga la imagen base de Ubuntu 22.04 (unos 120 MB) y el paquete `bash-completion`. El
paquete `apache2` todavía no: se descargará después, desde dentro del contenedor. Ambos pasos
necesitan internet.

El contenedor se crea una sola vez y queda en segundo plano, como un servidor encendido:

```bash
docker run -dit --name apache-intro -p 127.0.0.1:8080:80 apache-intro
```

| Fragmento | Efecto |
|---|---|
| `-d` | Lo deja en segundo plano; la terminal queda libre. |
| `-it` | Mantiene abierta la entrada y asigna una terminal a la shell del `CMD`. Sin esto `bash` no tendría con quién hablar, terminaría al instante y el contenedor con él. |
| `--name apache-intro` | Nombre del contenedor; lo usan `docker exec`, `docker stop` y `docker start`. |
| `-p 127.0.0.1:8080:80` | Conecta el puerto 8080 de la máquina local con el 80 del contenedor, solo en la propia máquina. Apache aún no escucha ahí: lo hará cuando se instale y arranque. |

Se entra al contenedor como se entraría por SSH a un servidor, tantas veces y desde tantas
terminales como haga falta:

```bash
docker exec -it apache-intro bash
```

Dentro, Apache se instala y se arranca a mano:

```bash
ls /etc/apache2                        # No such file or directory: aún no hay Apache
apt update && apt install -y apache2
service apache2 start                  # AH00558 ServerName: aviso, no error
ls /etc/apache2
```

Desde la máquina local, `curl -i http://localhost:8080/` ya responde `HTTP/1.1 200 OK` con la
página de bienvenida de Ubuntu.

<details>
<summary>🔁 Ciclo de vida del contenedor</summary>

- `exit` cierra esa shell; el contenedor y Apache siguen en marcha.
- `docker stop apache-intro` lo apaga; `docker start apache-intro` lo enciende con todo lo
  instalado. Como no hay `systemd`, Apache no arranca solo: hay que repetir
  `service apache2 start`.
- `docker rm apache-intro` lo destruye, para volver a empezar desde un Ubuntu limpio.

</details>

Desde aquí, los comandos de inspección (`ls`, `grep`, `apache2ctl`, `tail`) se ejecutan en la
shell abierta dentro del contenedor. Los que hablan con el servidor desde fuera (`curl`,
Wireshark) van en una terminal de la máquina local.

## 1. Mapa: de qué se compone Apache

Apache se compone de cuatro partes. Cada una vive en una carpeta distinta:

```mermaid
flowchart LR
    R["Petición HTTP<br/>GET /"] --> B["/usr/sbin/apache2 + módulos<br/>proceso padre root, hijos www-data"]
    C["/etc/apache2/<br/>configuración"] -. "lee al arrancar" .-> B
    B -- "DocumentRoot" --> W["/var/www/html/<br/>contenido"]
    B -- "CustomLog · ErrorLog" --> L["/var/log/apache2/<br/>evidencia"]
    B --> S["Respuesta HTTP<br/>200 OK"]
    style C fill:#1a5b2a,color:#fff
```

| Parte | Carpeta | Qué es |
|---|---|---|
| **Motor** | `/usr/sbin/apache2`, `/usr/lib/apache2/modules/` | El binario y sus módulos. El padre arranca como `root` para abrir el puerto 80 y crea hijos como `www-data`, que atienden las peticiones. Todo lo que Apache o PHP escriban en disco pertenece a `www-data`. |
| **Configuración** | `/etc/apache2/` | Qué hacer. Se lee una vez al arrancar o al recargar. Cambiar un archivo no cambia nada hasta recargar. |
| **Contenido** | `/var/www/html/` | Lo que se sirve. Apache no sabe nada de él hasta que `DocumentRoot` lo señala. Una carpeta fuera de ahí es invisible por URL. |
| **Evidencia** | `/var/log/apache2/` | Lo que pasó. Apache lo escribe después de responder. |

La configuración es la parte que se estudia más. Su árbol:

```bash
ls -la /etc/apache2/
```

```text
total 92
drwxr-xr-x 8 root root  4096 Oct  9 18:30 .
drwxr-xr-x 1 root root  4096 Oct  9 18:30 ..
-rw-r--r-- 1 root root  7224 Oct  5 17:25 apache2.conf
drwxr-xr-x 2 root root  4096 Oct  9 18:30 conf-available
drwxr-xr-x 2 root root  4096 Oct  9 18:30 conf-enabled
-rw-r--r-- 1 root root  1782 Mar 18  2024 envvars
-rw-r--r-- 1 root root 31063 Mar 18  2024 magic
drwxr-xr-x 2 root root 12288 Oct  9 18:30 mods-available
drwxr-xr-x 2 root root  4096 Oct  9 18:30 mods-enabled
-rw-r--r-- 1 root root   320 Mar 18  2024 ports.conf
drwxr-xr-x 2 root root  4096 Oct  9 18:30 sites-available
drwxr-xr-x 2 root root  4096 Oct  9 18:30 sites-enabled
```

No hay ningún `httpd.conf`. El empaquetado de Debian y Ubuntu reparte la configuración en varios
archivos y carpetas, y el punto de entrada se llama `apache2.conf`. Apache mismo lo confirma:

```bash
apache2ctl -V | grep -E 'Server version|Server MPM|HTTPD_ROOT|SERVER_CONFIG_FILE'
```

```text
Server version: Apache/2.4.52 (Ubuntu)
Server MPM:     event
 -D HTTPD_ROOT="/etc/apache2"
 -D SERVER_CONFIG_FILE="apache2.conf"
```

| Línea | Qué enseña |
|---|---|
| `Server version` | Lo mismo que la cabecera `Server:` que verá `curl -i`. Apache se delata. |
| `Server MPM: event` | Modelo de procesos: padre más hijos con hilos. Cambiará en la etapa 5. |
| `HTTPD_ROOT` | Dónde empieza la configuración. |
| `SERVER_CONFIG_FILE` | Por qué no hay `httpd.conf`. |

:::caution[Trampa]
`apache2ctl -V` muestra valores de **compilación**, no los vigentes. Dice
`DEFAULT_ERRORLOG="logs/error_log"`, pero Ubuntu lo sobrescribe en configuración:
`/var/log/apache2/error.log`. Para lo vigente, `apache2ctl -S`. Es un hábito útil para el CTF: no
fiarse del valor por defecto, mirar la configuración efectiva.
:::

Cada pieza del árbol tiene una responsabilidad:

| Pieza | Responsabilidad |
|---|---|
| `apache2.conf` | Archivo principal. Define usuario, logs y permisos por directorio, e **incluye** el resto de archivos con `Include` e `IncludeOptional`. |
| `ports.conf` | Contiene `Listen 80`: dónde escucha Apache. |
| `envvars` | Variables que Apache lee al arrancar: usuario `www-data`, `APACHE_LOG_DIR=/var/log/apache2`, ruta del PID. `apache2ctl` las carga antes de lanzar el binario. |
| `mods-available/` → `mods-enabled/` | Módulos instalados → módulos activos. Los activos son enlaces simbólicos; el comando `a2enmod` los crea y `a2dismod` los borra. Aquí viven `dir.conf` y `mime.conf`, y en la etapa 5 entrarán `php8.1.load` y `php8.1.conf`. |
| `sites-available/` → `sites-enabled/` | Sitios definidos → sitios activos. El comando `a2ensite` crea el enlace. `000-default.conf` es el sitio por defecto y contiene `DocumentRoot` y `CustomLog`. |
| `conf-available/` → `conf-enabled/` | Fragmentos opcionales de configuración: `security.conf`, `charset.conf`. El comando `a2enconf` crea el enlace. |
| `magic` | Firmas de archivos para `mod_mime_magic`. El módulo no está activo: no participa. |
| `/var/www/html/` | Es el **DocumentRoot**: la raíz del contenido que Apache puede exponer por HTTP. |
| `/var/log/apache2/access.log` | Guarda una línea por cada petición que Apache atendió. |
| `/var/log/apache2/error.log` | Guarda errores y mensajes de inicio. Al arrancar registra `AH00558: apache2: Could not reliably determine the server's fully qualified domain name` (una advertencia por no definir `ServerName`, no un error) y `AH00094: Command line: '/usr/sbin/apache2'`, el binario que lanzó `service apache2 start`. |
| `/var/run/apache2/apache2.pid` | Guarda el identificador del proceso principal de Apache mientras está activo. |

El patrón `*-available` → `*-enabled` se repite tres veces y siempre significa lo mismo: lo
disponible se define en una carpeta; lo activo es un enlace simbólico en la otra. Apache solo lee
`*-enabled`. Los comandos `a2enmod`, `a2ensite` y `a2enconf` (y sus pares `a2dis…`) son un mismo
script con seis nombres: crean o borran ese enlace, nada más. El cambio no llega al proceso hasta
recargar (etapa 2).

## 2. Motor y configuración: qué hace Apache al arrancar

`service apache2 start` ejecuta `apache2ctl start`, un script que carga `envvars` y lanza
`/usr/sbin/apache2`. Desde ahí, el binario sigue esta secuencia:

```text
1. apache2 (binario) arranca
2. lee /etc/apache2/apache2.conf
3. apache2.conf incluye el resto de archivos: módulos, puerto, fragmentos, sitio
4.   ports.conf                    → Listen 80
5.   sites-enabled/000-default.conf → DocumentRoot /var/www/html
6. abre el puerto 80 como root y crea hijos como www-data
7. espera peticiones
```

Cada paso, del 1 al 6, lleva un desplegable con el comando que lo demuestra, ejecutado dentro del
contenedor en `/etc/apache2`.

**1.** `apache2` (binario) arranca.

<details>
<summary>💻 <code>service apache2 start</code></summary>

```text
 * Starting Apache httpd web server apache2
AH00558: apache2: Could not reliably determine the server's fully qualified domain name, using 172.17.0.2.
```

</details>

**2.** Lee `/etc/apache2/apache2.conf`.

<details>
<summary>💻 <code>apache2ctl -V | grep -E 'HTTPD_ROOT|SERVER_CONFIG_FILE'</code></summary>

```text
 -D HTTPD_ROOT="/etc/apache2"
 -D SERVER_CONFIG_FILE="apache2.conf"
```

</details>

**3.** `apache2.conf` incluye el resto de archivos, en este orden.

<details>
<summary>💻 <code>grep -n '^Include' apache2.conf</code></summary>

```text
146:IncludeOptional mods-enabled/*.load      ← carga cada módulo activo (sub-pasos 3.1–3.5)
147:IncludeOptional mods-enabled/*.conf      ← configura cada módulo
150:Include ports.conf                       ← Listen 80
222:IncludeOptional conf-enabled/*.conf      ← fragmentos opcionales
225:IncludeOptional sites-enabled/*.conf     ← el sitio: DocumentRoot, CustomLog
```

`apache2.conf` es un índice. Cada `Include` corresponde a una carpeta del `ls -la` de la etapa 1,
y el orden de las líneas es el orden en que Apache las lee.

</details>

Por dentro, la línea 146 carga cada módulo en cinco sub-pasos. El módulo `dir` sirve de ejemplo:
define `DirectoryIndex`, la directiva que la etapa 3 usa. Todos los módulos entran igual.

**3.1** `mods-enabled/dir.load` es un enlace a `mods-available/dir.load`.

<details>
<summary>💻 <code>ls -l mods-enabled/dir.load</code></summary>

```text
lrwxrwxrwx 1 root root 26 Oct  9 18:30 mods-enabled/dir.load -> ../mods-available/dir.load
```

</details>

**3.2** El archivo contiene una sola línea: qué binario cargar.

<details>
<summary>💻 <code>cat mods-enabled/dir.load</code> · <code>ls -lh /usr/lib/apache2/modules/mod_dir.so</code></summary>

```text
LoadModule dir_module /usr/lib/apache2/modules/mod_dir.so
```

```text
-rw-r--r-- 1 root root 15K Oct  5 17:25 /usr/lib/apache2/modules/mod_dir.so
```

Un `.so` (*shared object*) es código compilado que un programa carga en su memoria mientras
corre; equivale a un `.dll` en Windows.

</details>

**3.3** `apache2` carga `mod_dir.so` en su memoria.

<details>
<summary>💻 <code>apache2ctl -M | grep dir_</code></summary>

```text
 dir_module (shared)
```

`apache2ctl -M` lista los módulos que Apache tiene cargados en memoria. `dir_module` aparece: el
paso ocurrió. `(shared)` indica que entró desde un `.so`, no compilado dentro del binario.

Cargado no es lo mismo que instalado. Dos cuentas lo muestran:

```bash
ls /usr/lib/apache2/modules/*.so | wc -l     # 118 en disco: el estante
apache2ctl -M | grep -c _module              # 27 en memoria: los que mods-enabled/*.load nombra
```

Existir en disco no es estar activo.

</details>

Cargar el `.so` no es solo meter un archivo en memoria. Al abrirlo, Apache busca la variable
`dir_module` y lee la tabla de directivas que trae. Cada entrada se suma al vocabulario de Apache.
Antes de este paso, la palabra `DirectoryIndex` no existía para Apache; ahora sí. El sub-paso
siguiente no es una acción nueva: es el efecto de esta.

**3.4** Efecto de 3.3: desde ahora existe la directiva `DirectoryIndex`.

<details>
<summary>💻 <code>apache2ctl -L | grep -A3 '^DirectoryIndex '</code></summary>

```text
DirectoryIndex (mod_dir.c)                       ← directiva y módulo que la aporta
    a list of file names                         ← qué valor acepta
    Allowed in *.conf anywhere and in .htaccess  ← dónde se puede escribir
    when AllowOverride includes Indexes          ← condición para usarla en .htaccess
```

Antes de cargar `mod_dir.so`, Apache no conocía la palabra `DirectoryIndex`; ahora sí.
`apache2ctl -L` lista las palabras que Apache conoce y qué módulo aporta cada una.

De dónde sale esa lista: el programador escribió el módulo en C, en un archivo `mod_dir.c`, con una
tabla de directivas (nombre, descripción, dónde se permite). El compilador convirtió ese fuente en
`mod_dir.so` y dejó la tabla dentro. En 3.3, Apache abrió el `.so`, encontró la variable
`dir_module` y registró cada entrada de la tabla. `apache2ctl -L` imprime esas tablas, módulo por
módulo; `(mod_dir.c)` es el nombre del fuente, que también viaja dentro del `.so`.

| Nombre | Qué es | Dónde aparece |
|---|---|---|
| `mod_dir.c` | el archivo fuente en C | `apache2ctl -L`, entre paréntesis |
| `mod_dir.so` | ese fuente, compilado | `LoadModule`, disco |
| `dir_module` | la variable dentro del `.so` que Apache busca al cargarlo | `LoadModule`, `apache2ctl -M` |

Prueba: `grep -a` lee el binario como texto y encuentra las mismas cadenas que `-L` muestra.

```bash
grep -a -o 'mod_dir\.c\|dir_module\|DirectoryIndex\|a list of file names' \
  /usr/lib/apache2/modules/mod_dir.so | sort | uniq -c
```

```text
      4 DirectoryIndex
      1 a list of file names
      1 dir_module
      1 mod_dir.c
```

Las dos últimas líneas dicen que esta directiva también se acepta en un archivo `.htaccess`, con
una condición. Qué es un `.htaccess`, qué es `AllowOverride` y qué significa `Indexes` se explica
en la etapa 4.

</details>

<details>
<summary>🧪 Prueba inversa: quitar el módulo y ver desaparecer la palabra</summary>

En un contenedor aparte, no en el del laboratorio. `a2dismod` borra el enlace de
`mods-enabled/`; `-f` hace falta porque Ubuntu marca `dir` como esencial. `apache2ctl -t -c`
valida una directiva suelta contra la configuración cargada.

```bash
apache2ctl -L | grep -c '^DirectoryIndex '     # 1
apache2ctl -t -c 'DirectoryIndex x'            # Syntax OK
a2dismod -f dir
apache2ctl -L | grep -c '^DirectoryIndex '     # 0
apache2ctl -t -c 'DirectoryIndex x'
```

```text
AH00526: Syntax error on line 1 of -c/-C directives:
Invalid command 'DirectoryIndex', perhaps misspelled or defined by a module not included in the server configuration
```

Sin el módulo, la palabra no existe. `a2enmod dir` la devuelve. Es el mismo error que daría
`dir.conf` sin su `<IfModule>`.

</details>

**3.5** Primer uso: la línea 147 lee `mods-enabled/dir.conf`, que configura el módulo con esa
directiva. Por eso `apache2.conf` incluye los `.load` (línea 146) antes que los `.conf` (147): la
palabra debe existir antes de que alguien la use.

<details>
<summary>💻 <code>cat mods-enabled/dir.conf</code></summary>

```apache
<IfModule mod_dir.c>
    DirectoryIndex index.html index.cgi index.pl index.php index.xhtml index.htm
</IfModule>
```

`<IfModule mod_dir.c>` es un condicional: Apache aplica el bloque solo si el módulo está cargado.
Sin él, un `a2dismod dir` rompería el arranque con `Invalid command 'DirectoryIndex'`, porque la
directiva deja de existir con su módulo. `mod_dir.c` es el nombre interno que `apache2ctl -L`
muestra entre paréntesis.

`DirectoryIndex` es la regla: cuando la URL apunta a una carpeta, Apache busca estos archivos en
este orden y entrega el primero que exista. Si existen `index.html` e `index.php`, gana
`index.html`.

Si no existe ninguno, la decisión sale de este archivo. La toma `Options Indexes`, en
`apache2.conf` dentro de `<Directory /var/www/>` (etapa 3), y la ejecuta otro módulo,
`mod_autoindex`, que genera el listado de la carpeta. Sin `Options Indexes`, la respuesta es
`403 Forbidden`.

</details>

Patrón: `*.load` carga el binario, `*.conf` lo configura.

**4.** Línea 150: `ports.conf` fija el puerto.

<details>
<summary>💻 <code>grep -n '^Listen' ports.conf</code></summary>

```text
5:Listen 80
```

</details>

**5.** Línea 225: `sites-enabled/000-default.conf` fija el `DocumentRoot`.

<details>
<summary>💻 <code>grep -n DocumentRoot sites-enabled/000-default.conf</code></summary>

```text
12:    DocumentRoot /var/www/html
```

`DocumentRoot` decide qué carpetas tienen URL. El CTF guarda la carga en `uploads/`, dentro del
`DocumentRoot`: por eso el archivo subido es alcanzable en una segunda petición (etapa 7.3). La
etapa 6 guarda fuera a propósito y obtiene `404`. Este archivo es también donde la etapa 4 añade
el `AllowOverride` del sitio.

</details>

**6.** Abre el puerto 80 como `root` y crea hijos como `www-data`.

<details>
<summary>💻 <code>ps -eo pid,ppid,user,cmd</code></summary>

```text
   PID    PPID USER     CMD
     1       0 root     bash                          ← CMD del contenedor; en un servidor sería systemd
     9       0 root     bash                          ← shell de docker exec (terminal 1)
  3483       0 root     bash                          ← shell de docker exec (terminal 2)
  3684       1 root     /usr/sbin/apache2 -k start    ← padre: abre el puerto 80, no atiende peticiones
  3687    3684 www-data /usr/sbin/apache2 -k start    ← hijo: atiende peticiones
  3688    3684 www-data /usr/sbin/apache2 -k start    ← hijo: atiende peticiones
  3857    3483 root     ps -eo pid,ppid,user,cmd      ← este mismo comando
```

El listado se lee por columnas. `PID` identifica al proceso; `PPID` identifica a quien lo creó;
`USER` dice con qué permisos corre.

- **`bash` con PID 1** es la shell del `CMD` del contenedor (etapa 0). Nadie está conectado a ella.
  En un servidor real, el PID 1 es `systemd`.
- **Los otros `bash`** son las shells que `docker exec` abrió, una por terminal. Su `PPID` es `0`
  porque Docker las inyectó desde fuera.
- **`apache2` con usuario `root` y `PPID 1`** es el proceso padre. `service apache2 start` lo
  lanzó y él se desprendió de la shell; por eso PID 1 lo adoptó. Arranca como `root` por una sola
  razón: solo `root` puede abrir un puerto menor que 1024. No atiende peticiones.
- **`apache2` con usuario `www-data`** son los hijos. El padre los creó y les bajó los permisos.
  Ellos atienden las peticiones, ejecutan PHP en la etapa 5 y escriben en disco en la etapa 6.
  Todo archivo que creen pertenece a `www-data`.
- **`-k start`** es el argumento con el que `apache2ctl` lanzó al padre; los hijos lo heredan.

Dos hijos es el valor de arranque del MPM `event` (`StartServers 2`). El padre crea más si llegan
más peticiones y los retira cuando sobran.

</details>

**7.** Espera peticiones. Lo que sigue ocurre por cada petición (etapa 3).

Una idea queda de esta secuencia: la configuración se lee **una vez**. Un cambio en disco no
afecta al proceso hasta `apache2ctl graceful` o `service apache2 restart`.

## 3. Configuración y contenido: qué hace Apache por cada petición

La etapa 2 mostró qué hace Apache una vez, al arrancar. Esta etapa muestra qué hace con esas
reglas **por cada petición**: cómo una URL se convierte en un archivo. Lo que llega es una
petición corta; lo que sale es un archivo concreto; en medio deciden dos directivas y un bloque de
permisos. Esas tres piezas son la base de la etapa 4.

### 3.1 La petición y la respuesta

Desde la máquina local:

```bash
curl -i http://localhost:8080/
```

```http
HTTP/1.1 200 OK
Server: Apache/2.4.52 (Ubuntu)
Content-Length: 10671
Content-Type: text/html

<!DOCTYPE html …>            ← la página de bienvenida de Ubuntu
```

El cliente pidió `/`. No dijo qué carpeta, qué archivo ni qué tipo. La respuesta trajo los tres:
una carpeta, un archivo llamado `index.html` y un `Content-Type: text/html`. Esa información no
venía en la petición; la puso Apache desde su configuración. La sección siguiente rastrea cada
dato hasta su directiva.

<details>
<summary>🔎 Opcional: la misma petición vista en Wireshark</summary>

Con la interfaz `any` y el filtro `tcp.port == 8080`, una petición con `curl` produce esta
captura:

![Intercambio TCP y HTTP entre curl y Apache local](/img/denylist/apache-http-exchange.png)

```text
Cliente:55844  →  Apache:8080  SYN / SYN,ACK / ACK   conexión TCP establecida
Cliente:55844  →  Apache:8080  GET / HTTP/1.1
Cliente:55844  ←  Apache:8080  HTTP/1.1 200 OK (text/html)
FIN / ACK                                           cierre ordenado
```

`8080` es el puerto que Docker publica en la máquina local; dentro del contenedor lo traduce al
`80`, donde Apache escucha. Wireshark demuestra que hubo una conexión y que por ella circuló
HTTP; no puede mostrar qué archivo leyó Apache ni qué directivas aplicó.

</details>

### 3.2 Dos directivas deciden el archivo

Cada dato se busca en el archivo donde Ubuntu lo guarda. `grep -n palabra archivo` imprime las
líneas que contienen esa palabra, con su número de línea.

**¿Qué carpeta?** La responde `DocumentRoot`, en el sitio activo:

```bash
grep -n DocumentRoot /etc/apache2/sites-enabled/000-default.conf
```

```text
12:    DocumentRoot /var/www/html
```

`DocumentRoot` es la carpeta que Apache considera raíz del contenido público. Convierte rutas de
URL en rutas de archivo. No es la raíz del disco: delimita dónde busca Apache.

```text
URL solicitada                   Archivo que Apache busca
──────────────────────────────   ─────────────────────────────────────────
http://localhost:8080/           /var/www/html/
http://localhost:8080/a.html     /var/www/html/a.html
http://localhost:8080/img/x.png  /var/www/html/img/x.png
```

**¿Qué archivo de esa carpeta?** La responde `DirectoryIndex`, en la configuración del módulo
`dir` (etapa 2, sub-paso 3.5):

```bash
grep -n DirectoryIndex /etc/apache2/mods-enabled/dir.conf
```

```text
2:    DirectoryIndex index.html index.cgi index.pl index.php index.xhtml index.htm
```

Cuando la URL apunta a una carpeta y no a un archivo, Apache recorre esta lista en orden y
entrega el primero que exista. `GET /` lleva a `/var/www/html/`; ahí existe `index.html`; ese es
el cuerpo de la respuesta. El navegador sigue mostrando `/`: la elección es interna.

El tercer dato, `Content-Type: text/html`, lo pone el módulo `mime` a partir de la extensión
`.html`. La extensión decide el tipo; en la etapa 5 decidirá también quién procesa el archivo.

:::caution[Una lista de nombres no es un intérprete]
Que `DirectoryIndex` incluya `index.php` no significa que Apache pueda ejecutar PHP. Solo dice qué
nombres buscar. Hoy, un `prueba.php` en el `DocumentRoot` se entrega como texto. La etapa 5 lo
demuestra.
:::

### 3.3 Un bloque da el permiso

Encontrar el archivo no basta: Apache necesita permiso para servir esa carpeta. Está en
`apache2.conf`:

```bash
grep -A3 '<Directory /var/www/>' /etc/apache2/apache2.conf
```

```apache
<Directory /var/www/>
    Options Indexes FollowSymLinks
    AllowOverride None
    Require all granted
</Directory>
```

- `Require all granted` permite responder peticiones para esta carpeta.
- `Options Indexes FollowSymLinks` activa dos interruptores: `Indexes`, listar la carpeta si no
  tiene archivo índice (reaparece en la etapa 7.4); `FollowSymLinks`, seguir enlaces simbólicos
  aunque apunten fuera del `DocumentRoot`.
- `AllowOverride None`: Apache ignora cualquier configuración escrita dentro de la carpeta. Es la
  línea que abre la etapa 4.

<details>
<summary>🧪 <code>DocumentRoot</code> señala; <code>&lt;Directory&gt;</code> autoriza</summary>

Son dos directivas independientes. `DocumentRoot`, en el sitio, es el mapa: a qué carpeta
corresponde la URL `/`. `<Directory /var/www/>`, en `apache2.conf`, es el permiso: qué puede hacer
Apache con los archivos bajo esa ruta. Se conectan solo porque `/var/www/html` está dentro de
`/var/www/`. El bloque no sabe que existe `DocumentRoot`; Ubuntu eligió ambos para que encajen.

Prueba en un contenedor aparte: se apunta `DocumentRoot` a una carpeta que ningún bloque abre.

```bash
mkdir -p /opt/site && echo '<h1>sitio en /opt/site</h1>' > /opt/site/index.html
sed -i 's|DocumentRoot /var/www/html|DocumentRoot /opt/site|' /etc/apache2/sites-available/000-default.conf
apache2ctl graceful
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8080/     # 403
tail -n 1 /var/log/apache2/error.log
```

```text
AH01630: client denied by server configuration: /opt/site/
```

El mapa funcionó: Apache tradujo `/` a `/opt/site/` y lo encontró; el log lo nombra. Pero mandó el
bloque raíz `<Directory />` con `Require all denied`. Se añade el permiso al sitio y se recarga:

```apache
<Directory /opt/site>
    Require all granted
</Directory>
```

```text
GET /  →  200  <h1>sitio en /opt/site</h1>
```

</details>

Todas las decisiones de esta etapa salieron de `/etc/apache2`, el árbol del administrador.
`AllowOverride None` dice que ninguna puede cambiarse desde dentro de la carpeta de contenido. La
etapa 4 pregunta qué pasa cuando el administrador permite lo contrario.

### 3.4 La evidencia que deja Apache

Después de cada petición, Apache escribe una línea:

```bash
tail -n 1 /var/log/apache2/access.log
```

```text
172.17.0.1 - - [09/Oct/2026:20:03:58 +0000] "GET / HTTP/1.1" 200 10926 "-" "curl/7.81.0"
```

Quién pidió (`172.17.0.1`, la red puente de Docker), cuándo, qué pidió, con qué estado respondió
Apache y cuántos bytes envió. El log prueba que la petición ocurrió y cómo terminó. No dice qué
directiva eligió el archivo: esa explicación solo está en la configuración.

<details>
<summary>📋 Opcional: el formato <code>combined</code></summary>

El sitio por defecto declara `CustomLog ${APACHE_LOG_DIR}/access.log combined`, y `apache2.conf`
define ese formato:

```bash
grep '" combined$' /etc/apache2/apache2.conf
```

```text
LogFormat "%h %l %u %t \"%r\" %>s %O \"%{Referer}i\" \"%{User-Agent}i\"" combined
```

| Token | Valor en la línea | Significado |
|---|---|---|
| `%h` | `172.17.0.1` | Quién pidió. |
| `%t` | `[09/Oct/2026:20:03:58 +0000]` | Cuándo. |
| `"%r"` | `"GET / HTTP/1.1"` | Qué se pidió. |
| `%>s` | `200` | Cómo respondió Apache. |
| `%O` | `10926` | Bytes enviados, **cabeceras incluidas**. Por eso no coincide con `Content-Length: 10671`, que solo cuenta el cuerpo. |
| `"%{User-Agent}i"` | `"curl/7.81.0"` | Qué programa hizo la petición. |

</details>

## 4. Configuración por directorio: `.htaccess` y `AllowOverride`

Hasta ahora, todas las reglas vistas estaban bajo `/etc/apache2/`: `apache2.conf`, `ports.conf`,
`sites-enabled/` y `mods-enabled/`. Ese árbol es la **configuración central**: pertenece al
administrador y puede definir el comportamiento de todo el servidor o de directorios específicos.

Apache también puede usar **configuración distribuida**: un archivo situado dentro de un directorio
publicado, normalmente llamado `.htaccess`, contiene reglas que pueden afectar ese directorio y sus
subdirectorios.

```text
Administrador                         Directorio publicado
──────────────────────────────        ───────────────────────────
/etc/apache2/                         /var/www/html/.htaccess
configuración central                 configuración por directorio
define qué se permite                 solo aplica si Apache la permite
```

La configuración central conserva siempre el control. Esta línea, vista en la etapa 3 dentro
del bloque `<Directory /var/www/>` de `apache2.conf`, decide si Apache debe leer configuración
distribuida dentro de `/var/www/html/`:

```apache
AllowOverride None
```

`None` significa que Apache ignora `.htaccess`. El archivo puede existir en el disco, pero no
cambia el comportamiento del servidor.

<details>
<summary>📖 En palabras simples: <code>.htaccess</code>, <code>AllowOverride</code> e <code>Indexes</code></summary>

**`.htaccess`** es un archivo de texto normal con directivas de Apache. Vive junto al contenido,
no en `/etc/apache2/`. Lo escribe quien pueda crear archivos en esa carpeta: un desarrollador, un
cliente de hosting, o alguien que logró subir un archivo. Existe para el hosting compartido: el
administrador deja que cada cliente ajuste su propia carpeta sin tocar la configuración central.

**`AllowOverride`** es el interruptor del permiso. Se escribe en la configuración central, dentro
de un bloque `<Directory /ruta>`, y responde a dos preguntas: ¿un `.htaccess` puede cambiar mis
reglas en esta carpeta? ¿Sobre qué temas?

| Valor | Significado |
|---|---|
| `None` | No. Apache ignora cualquier `.htaccess`. Valor de Ubuntu para `/var/www/`. |
| `All` | Sí, sobre todos los temas. |
| `Indexes`, `FileInfo`, `AuthConfig`, `Limit`, `Options` | Sí, solo sobre los temas listados. |

**`Indexes`**, en `AllowOverride`, es el nombre de un tema: las directivas sobre índices y
listados de carpeta, entre ellas `DirectoryIndex`. `FileInfo` es otro tema: cómo tratar tipos de
archivo y manejadores. Ese segundo tema es el peligroso en una carpeta de cargas: un `.htaccess`
podría decir "trata los `.txt` como PHP".

La misma palabra `Indexes` aparece en `Options Indexes` (etapa 3) con otro sentido: "si no hay
archivo índice, muestra el listado de la carpeta". En `AllowOverride` es un permiso; en `Options`,
un comportamiento.

**Dos condiciones, las dos a la vez.** Que un `.htaccess` pueda cambiar `DirectoryIndex` depende
de dos partes distintas:

```text
condición 1: el módulo (fija, compilada en mod_dir.c; la mostró apache2ctl -L en la etapa 2)
   "DirectoryIndex: Allowed in .htaccess when AllowOverride includes Indexes"
   → el programador clasificó la directiva en la clase Indexes. Es un techo; no concede nada.

condición 2: el administrador (configurable, en apache2.conf o en el sitio)
   <Directory /var/www/>
       AllowOverride None      → NO: Apache ni abre el .htaccess        (paso 1)
       AllowOverride Indexes   → SÍ: acepta las directivas de clase Indexes (paso 2)
   </Directory>
```

Por eso en el paso 1 el `.htaccess` existe y no hace nada: el módulo lo permitiría, pero el
administrador dijo `None`.

| Pieza | Archivo | Qué decide |
|---|---|---|
| `DirectoryIndex …` | `mods-enabled/dir.conf` | la lista por defecto de archivos índice; nada que ver con `.htaccess` |
| `AllowOverride Indexes` | `<Directory>` en `apache2.conf` o en el sitio | si un `.htaccess` puede redefinir directivas de la clase `Indexes` |
| `Options Indexes` | `<Directory /var/www/>` en `apache2.conf` | si una carpeta sin archivo índice muestra su listado |

Analogía: un edificio. El administrador tiene el reglamento (configuración central). Cada
departamento (carpeta) puede pegar una nota en su puerta (`.htaccess`). El administrador decide
por piso si las notas cuentan (`AllowOverride`) y sobre qué temas (`Indexes`, `FileInfo`). El
portero (Apache) lee la nota solo si el reglamento le permite ese tema.

</details>

<details>
<summary>🧪 El interruptor, por dentro: cinco pruebas</summary>

`AllowOverride` es la condición literal para abrir el archivo. Por cada petición, Apache recorre
la ruta del archivo pedido carpeta por carpeta (`/`, `/var`, `/var/www`, `/var/www/html`). En
cada una consulta el `AllowOverride` vigente. Con `None` no abre el `.htaccess`. Con otro valor lo
lee y aplica sus directivas, solo las de las clases permitidas. En un contenedor aparte:

| | `AllowOverride` | Contenido de `.htaccess` | `GET /` | `error.log` |
|---|---|---|---|---|
| A | `None` | `ESTO NO ES UNA DIRECTIVA VALIDA` | `200` | nada: el archivo no se abrió |
| B | `Indexes` | el mismo | `500` | `.htaccess: Invalid command 'ESTO'` |
| C | `Indexes` | `DirectoryIndex portada.html` | `portada.html` | |
| D | `Indexes` | `Options -Indexes` | `500` | `.htaccess: Options not allowed here` |
| E | `Indexes` | se edita, sin recargar Apache | la petición siguiente ya lo refleja | |

A y B usan el mismo archivo inválido: con `None` es invisible; con `Indexes` se lee y falla. D
muestra que el permiso es por clase: `Options` no pertenece a `Indexes`. E muestra la diferencia
con la configuración central: lo central se lee una vez al arrancar (etapa 2); el `.htaccess` se
lee en cada petición. Cómodo para el cliente de un hosting; peligroso en una carpeta donde un
desconocido puede escribir.

Los bloques `<Directory>` de `apache2.conf` no dicen dónde buscar contenido; eso lo dicen
`DocumentRoot` y `Alias`. Dicen qué está permitido bajo cada ruta si algo lleva ahí. Que el sitio
esté en `/var/www/html` es una convención de Ubuntu, no de Apache.

</details>

### Paso 1: comprobar el perfil seguro

Se crean dos archivos en el `DocumentRoot`, dentro del contenedor: una segunda página y una regla
local que pide usarla como índice.

```bash
cat > /var/www/html/portada.html <<'EOF'
<!doctype html>
<html lang="es">
  <head><meta charset="utf-8"><title>Portada</title></head>
  <body><h1>Apache aplicó la configuración distribuida</h1></body>
</html>
EOF

cat > /var/www/html/.htaccess <<'EOF'
DirectoryIndex portada.html
EOF

ls -la /var/www/html/
```

```text
-rw-r--r-- 1 root root    28 Oct  9 20:03 .htaccess
-rw-r--r-- 1 root root 10671 Oct  9 20:03 index.html
-rw-r--r-- 1 root root   170 Oct  9 20:03 portada.html
```

La regla dice que el índice deseado sería `portada.html`. Sin embargo, al abrir
`http://localhost:8080/` o ejecutar el comando siguiente desde la máquina local, Apache continúa
sirviendo `index.html`:

```bash
curl -s http://localhost:8080/ | grep -o '<title>.*</title>'
```

```text
<title>Apache2 Ubuntu Default Page: It works</title>
```

La regla local no falló: simplemente fue ignorada por `AllowOverride None`.

### Paso 2: permitir una clase limitada de reglas locales

No se toca `apache2.conf`. Se añade, dentro del sitio, una sección de directorio más específica
que la global. Se edita `/etc/apache2/sites-available/000-default.conf` con `nano` y se insertan
tres líneas después de `DocumentRoot`:

```diff
     DocumentRoot /var/www/html
+
+    <Directory /var/www/html>
+        AllowOverride Indexes
+    </Directory>
```

Apache combina las secciones `<Directory>` de la ruta más corta a la más larga, y las de un sitio
después de las globales. Para `/var/www/html` gana entonces `AllowOverride Indexes`, aunque
`/var/www/` siga con `None`. Así es como un administrador habilita `.htaccess` para un solo sitio
sin modificar `apache2.conf`.

<details>
<summary>📂 Los cuatro <code>&lt;Directory&gt;</code> de <code>apache2.conf</code></summary>

`grep -A3 Directory apache2.conf` muestra las reglas por carpeta de disco que trae Ubuntu, de la
más general a la más concreta:

| Bloque | Qué dice | Por qué existe |
|---|---|---|
| `<Directory />` | `Require all denied`, `AllowOverride None` | La raíz del disco. Todo prohibido por defecto: Apache no sirve nada que un bloque más específico no abra. |
| `<Directory /usr/share>` | `Require all granted` | Los paquetes de Debian instalan aplicaciones web ahí y las publican con `Alias`. |
| `<Directory /var/www/>` | `Require all granted`, `Options Indexes FollowSymLinks`, `AllowOverride None` | La ruta bajo la que Ubuntu coloca el `DocumentRoot` (`/var/www/html`). El bloque no lo sabe; solo abre `/var/www/`. Es el bloque de la etapa 3. |
| `#<Directory /srv/>` | comentado | Plantilla para sitios bajo `/srv`. No está activo. |

Se aplican por ruta de archivo, no por URL. Para servir `/var/www/html/index.html`, Apache funde
los bloques cuya ruta contiene ese archivo, del más corto al más largo: primero `/`, después
`/var/www/`. Cada bloque más específico sobrescribe lo que define y hereda lo que no. El modelo
es denegar por defecto y abrir por zonas. El bloque recién añadido,
`<Directory /var/www/html>`, es el más largo: entra el último en la fusión y por eso gana.

</details>


`Indexes` permite una clase limitada de directivas relacionadas con directorios, incluida
`DirectoryIndex`. No habilita todas las directivas de Apache.

El cambio está en disco, pero el proceso sigue con la configuración vieja (etapa 2). Se valida y
se recarga:

```bash
apache2ctl -t            # Syntax OK
apache2ctl graceful      # recarga sin cortar conexiones en curso
```

Desde la máquina local, se repite exactamente la misma petición:

```bash
curl -s http://localhost:8080/ | grep -o '<title>.*</title>'
```

Esta vez la respuesta es distinta:

```text
<title>Portada</title>
```

La URL no cambió. El archivo `.htaccess` tampoco cambió. Lo único que cambió fue la autorización
central para que Apache leyera la regla distribuida.

### Qué se observó y qué lo explica

| Evidencia | Qué demuestra |
|---|---|
| Las tres líneas añadidas al sitio | El sitio añadió `AllowOverride Indexes` para `/var/www/html`: la configuración central pasó de ignorar a permitir esa clase. |
| Misma URL, título distinto | Apache aplicó la regla `DirectoryIndex portada.html` desde `.htaccess`. |
| `access.log` | Dos líneas `"GET / HTTP/1.1" 200`, con `10926` y `423` bytes. El log prueba las dos respuestas, pero no detalla qué regla eligió cada una. |

Esta es una distinción útil: los paquetes de red y el `access.log` prueban que existió una
petición y una respuesta; el cambio de configuración y el resultado visible explican **por qué**
la respuesta cambió.

### Restaurar el perfil seguro

Se eliminan las tres líneas de `000-default.conf` y se ejecuta `apache2ctl graceful`. Así vuelve a
regir el `AllowOverride None` de `apache2.conf` y Apache ignora `.htaccess` de nuevo. El
`.htaccess` puede quedarse en disco: es inofensivo mientras nadie lo autorice.

:::note[Relación con el CTF]

La lección todavía no usa PHP ni una carga de archivos. Solo demuestra el principio necesario para
el reto: una regla guardada dentro de un directorio público puede tener efecto si la configuración
central de Apache se lo concede.

:::

## 5. Motor: entra PHP

### 5.1 Un `.php` sin PHP es texto

Antes de instalar nada, se comprueba qué hace Apache con un archivo `.php`. Dentro del contenedor:

```bash
printf '<?php echo "hola"; ?>\n' > /var/www/html/prueba.php
```

Desde la máquina local:

```bash
curl -i http://localhost:8080/prueba.php
```

```http
HTTP/1.1 200 OK
Server: Apache/2.4.52 (Ubuntu)

<?php echo "hola"; ?>
```

Apache entregó el código fuente tal cual, sin cabecera `Content-Type` siquiera: no sabe qué es un
`.php`. No hay módulo PHP cargado, no hay regla `x-httpd-php` en `/etc/apache2/` ni `php` en
`/etc/mime.types`. Un archivo `.php` en un servidor sin PHP es inofensivo. Es texto.

### 5.2 Instalar el módulo

PHP se añade a Apache como un módulo más, igual que `dir` en la etapa 2. En Ubuntu el paquete se
llama `libapache2-mod-php`:

```bash
apt install -y libapache2-mod-php
php -v
```

```text
PHP 8.1.2-1ubuntu2.26 (cli) (built: Sep  2 2026 12:42:10) (NTS)
```

La instalación se detiene una vez con un menú de texto: PHP depende de `tzdata`, y `tzdata`
pregunta la zona horaria. Se elige `America` y luego `Lima`. `-y` responde a la pregunta de `apt`
("¿instalar estos paquetes?"), no a las preguntas de los paquetes. Para instalar desde un script,
sin terminal, se antepone `DEBIAN_FRONTEND=noninteractive` y el menú se salta con el valor por
defecto.

El paquete tocó `mods-enabled/`. Lo que cambió:

```bash
ls -l /etc/apache2/mods-enabled/ | grep -E 'php|mpm'
```

```text
mpm_prefork.conf -> ../mods-available/mpm_prefork.conf
mpm_prefork.load -> ../mods-available/mpm_prefork.load
php8.1.conf -> ../mods-available/php8.1.conf
php8.1.load -> ../mods-available/php8.1.load
```

Cuatro enlaces nuevos, dos pares. El par `php8.1` es el mismo patrón `.load` más `.conf` de la
etapa 2:

```bash
cat /etc/apache2/mods-enabled/php8.1.load
```

```apache
# Conflicts: php5
# Depends: mpm_prefork
LoadModule php_module /usr/lib/apache2/modules/libphp8.1.so
```

```bash
grep -v '^\s*#' /etc/apache2/mods-enabled/php8.1.conf | grep -v '^\s*$' | head -8
```

```apache
<FilesMatch ".+\.ph(ar|p|tml)$">
    SetHandler application/x-httpd-php
</FilesMatch>
<FilesMatch ".+\.phps$">
    SetHandler application/x-httpd-php-source
    Require all denied
</FilesMatch>
```

El `.load` carga el motor: `libphp8.1.so`, el intérprete de PHP dentro de cada proceso hijo de
Apache. El `.conf` decide **qué nombres** van al motor: todo archivo cuyo nombre termine en `.php`,
`.phar` o `.phtml`. Esa expresión regular es la pieza central del reto. Una denylist que solo
bloquea `.php` deja pasar otros dos nombres que Apache ejecuta igual.

El par `mpm_prefork` sustituye a `mpm_event`. MPM (*Multi-Processing Module*) es el módulo que
decide cómo Apache reparte el trabajo entre procesos e hilos; siempre hay exactamente uno activo.
`event` venía activo desde `apt install apache2` (etapa 1, `Server MPM: event`; etapa 2,
`mods-enabled/`). `libphp` no puede correr en hilos (`Depends: mpm_prefork`), así que el paquete
desactivó `event` y activó `prefork`: muchos procesos hijo, un hilo cada uno. `apache2ctl -V`
ahora dice `Server MPM: prefork` y el `ps` muestra cinco hijos `www-data` en vez de dos. Es el
único caso de la lección en que instalar un paquete cambia un módulo que ya estaba activo.

### 5.3 El proceso sigue viejo hasta reiniciar

El paquete intentó reiniciar Apache y no pudo: dentro de un contenedor, `policy-rc.d` lo impide.
Por eso, si se repite `curl -i http://localhost:8080/prueba.php`, Apache sigue entregando texto.
La configuración cambió en disco; el proceso no la ha leído (etapa 2).

```bash
service apache2 restart
```

Un `graceful` no basta aquí: el MPM solo cambia con un arranque completo. Se repite la petición:

```bash
curl -i http://localhost:8080/prueba.php
```

```http
HTTP/1.1 200 OK
Server: Apache/2.4.52 (Ubuntu)
Content-Type: text/html; charset=UTF-8

hola
```

El mismo archivo, la misma URL. Ahora Apache lo entregó al motor y el cliente recibió la salida
del script, no su código. Nada cambió en el archivo: cambió la regla que decide por su nombre.

Las cabeceras delatan cuál de los dos caminos siguió una respuesta. Las dos completas, un
archivo entregado y uno generado:

```http
curl -i http://localhost:8080/index.html          curl -i http://localhost:8080/prueba.php

HTTP/1.1 200 OK                                   HTTP/1.1 200 OK
Date: Fri, 09 Oct 2026 20:03:58 GMT               Date: Sat, 10 Oct 2026 01:21:38 GMT
Server: Apache/2.4.52 (Ubuntu)                    Server: Apache/2.4.52 (Ubuntu)
Last-Modified: Fri, 09 Oct 2026 20:03:56 GMT      Content-Length: 4
ETag: "29af-65d6dd92c0fc0"                        Content-Type: text/html; charset=UTF-8
Accept-Ranges: bytes
Content-Length: 10671
Vary: Accept-Encoding
Content-Type: text/html
```

| Cabecera | `index.html`, entregado | `prueba.php`, generado | Por qué |
|---|---|---|---|
| `Last-Modified`, `ETag`, `Accept-Ranges` | presentes | ausentes | describen un archivo en disco; una salida generada no los tiene |
| `Content-Type` | `text/html`, por la extensión | `text/html; charset=UTF-8`, lo fija PHP | el tipo ya no lo decide `mime` |
| `Content-Length` | `10671`, tamaño del archivo | `4`, tamaño de la salida (`hola`) | no coincide con el archivo en disco |

Ninguna de las dos trae `X-Powered-By`: Ubuntu instala PHP con `expose_php = Off`. Otras
instalaciones la envían con la versión de PHP; en el CTF es una pista de fingerprinting.

Esta lectura sirve en la etapa 7: si un archivo subido responde sin `Last-Modified` y con
`charset=UTF-8`, el servidor lo ejecutó.

### 5.4 Apache y PHP: dos responsabilidades

- El caso más simple es el de la etapa 3: Apache recibe una petición y entrega un archivo que ya
  existe en el `DocumentRoot`.
- PHP añade una segunda responsabilidad: generar el contenido de una respuesta mientras Apache
  conserva el control del tráfico HTTP y de su configuración.
- La tabla siguiente representa el **recorrido temporal de una petición**. Apache y su módulo PHP
  se cargaron al iniciar el servidor; lo que sucede de forma secuencial es el tratamiento de una
  solicitud concreta.

| Paso | Componente que actúa | Responsabilidad en una petición a `prueba.php` |
|---:|---|---|
| 1 | Apache | Escucha la conexión, interpreta HTTP, asocia la URL con un recurso y aplica su configuración. |
| 2 | Apache y el manejador de PHP | Apache entrega el recurso al manejador de PHP que `FilesMatch` asoció con ese nombre. |
| 3 | Script PHP | PHP ejecuta el script, usa los datos disponibles, genera cabeceras y cuerpo de respuesta, y devuelve esa salida. |
| 4 | Apache | Envía la respuesta generada al cliente y registra los datos de la petición. |

PHP no reemplaza a Apache. Apache conserva la entrada y la salida HTTP; el código PHP participa
solo cuando una regla de Apache indica que el recurso solicitado debe ser tratado por su manejador.

### 5.5 Qué regla activa PHP

- La frase «Apache activa PHP» es correcta si se entiende con precisión.
- Apache carga el módulo una vez al arrancar; no crea un intérprete nuevo para cada `GET`.
- Durante una petición, la regla `SetHandler` hace que Apache despache el archivo ya localizado a
  ese módulo, si su nombre coincide con `FilesMatch`.
- `mod_php` ejecuta entonces el script dentro del proceso de Apache y devuelve el resultado al
  servidor web.
- Existe otra arquitectura: Apache puede delegar PHP a un proceso externo, PHP-FPM, mediante
  FastCGI (`mod_proxy_fcgi`). Conserva la misma separación conceptual, pero el motor de PHP no
  está dentro de Apache. `apache2ctl -M` distingue las dos: `php_module` o `proxy_fcgi_module`.

### 5.6 El recorrido completo de `GET /prueba.php`

```text
Cliente ── GET /prueba.php ────► Apache
                                    │
                                    ├─ aplica VirtualHost, Directory y demás reglas
                                    ├─ ubica /var/www/html/prueba.php
                                    ├─ el nombre coincide con FilesMatch ".+\.ph(ar|p|tml)$"
                                    ▼
                                  PHP ejecuta prueba.php
                                    │
                                    └─ ejecuta echo "hola" y genera cabeceras y cuerpo
                                    ▼
                                  Apache ── registra método, URL, estado y tamaño ──► access.log
                                    │
Cliente ◄── HTTP 200 + HTML ──────┘
```

- El `access.log` no es parte del cuerpo de la respuesta ni del camino hacia el cliente. Es un
  efecto lateral de Apache al completar el tratamiento de la petición.
- Una entrada como `GET /prueba.php HTTP/1.1 200 ...` prueba que Apache atendió la solicitud,
  pero no describe la lógica interna del script. Para entenderla se debe leer el script y
  contrastar su código con la respuesta obtenida mediante `curl`.

:::note[Relación con el CTF]

El reto de Denylist involucra ambas capas. PHP puede decidir si acepta y guarda una carga según la
lógica de la aplicación. Más tarde, si la carga queda dentro de un directorio publicado, Apache
aplica sus propias reglas al recibir una petición para ese archivo. Y esas reglas deciden por el
**nombre**: la aplicación filtra nombres, Apache decide por nombres, y las dos listas no tienen por
qué coincidir. Analizar una sola capa no basta para determinar el comportamiento final.

:::

## 6. Contenido y logs: trazar una carga dentro de PHP

La etapa 7 exige leer el código del CTF: `$_FILES`, `pathinfo`, `strtolower`, `in_array`,
`move_uploaded_file`. Esta etapa muestra, con un script de veinte líneas, qué recibe PHP en una
carga y qué decide cada función. El script hace lo contrario que el CTF a propósito: lista
permitida en vez de denylist, y destino fuera del `DocumentRoot`.

### 6.1 El script y su destino

Dentro del contenedor. El destino queda fuera de `/var/www/html` y pertenece a `www-data`, el
usuario de los procesos hijos de Apache (etapa 1): es quien escribirá ahí.

```bash
mkdir -p /var/lab-uploads && chown www-data:www-data /var/lab-uploads
ls -ld /var/lab-uploads
```

```text
drwxr-xr-x 2 www-data www-data 4096 Oct 10 01:36 /var/lab-uploads
```

```bash
cat > /var/www/html/upload.php <<'EOF'
<?php
// Traza de una carga: qué recibe PHP y qué decide.
$f = $_FILES['document'] ?? null;
if ($f === null) { http_response_code(400); exit("sin archivo\n"); }

$nombre    = $f['name'];                                      // lo declaró el cliente
$temporal  = $f['tmp_name'];                                  // lo creó PHP
$extension = strtolower(pathinfo($nombre, PATHINFO_EXTENSION));

header('Content-Type: text/plain; charset=UTF-8');
echo "name:      $nombre\n";
echo "tmp_name:  $temporal\n";
echo "error:     {$f['error']}\n";
echo "type:      {$f['type']}\n";
echo "extension: $extension\n";

if ($extension !== 'txt') { http_response_code(415); exit("decision:  rechazar\n"); }

$destino = '/var/lab-uploads/' . bin2hex(random_bytes(4)) . '.txt';
move_uploaded_file($temporal, $destino);
echo "decision:  aceptar\ndestino:   $destino\n";
EOF
```

### 6.2 La evidencia

Desde la máquina local, `curl -F` arma una petición `POST` con `multipart/form-data`, igual que
un formulario del navegador:

```bash
echo 'Contenido inocuo para trazar una carga de archivos en PHP.' > carga-inocua.txt
curl -i -F 'document=@carga-inocua.txt' http://localhost:8080/upload.php
```

```http
HTTP/1.1 200 OK
Content-Type: text/plain; charset=UTF-8

name:      carga-inocua.txt
tmp_name:  /tmp/phpe2kqtG
error:     0
type:      text/plain
extension: txt
decision:  aceptar
destino:   /var/lab-uploads/2d9e40a1.txt
```

El mismo contenido, con otro nombre:

```bash
cp carga-inocua.txt carga.php
curl -i -F 'document=@carga.php' http://localhost:8080/upload.php
```

```http
HTTP/1.1 415 Unsupported Media Type
Content-Type: text/plain; charset=UTF-8

name:      carga.php
tmp_name:  /tmp/php16rgbx
error:     0
type:      application/octet-stream
extension: php
decision:  rechazar
```

Bytes idénticos, decisión distinta. La decisión se tomó sobre el nombre; el `415` lo eligió el
script. Nótese `type`: `curl` lo dedujo del nombre del archivo, no de su contenido. También es un
dato del cliente.

En el contenedor, el archivo aceptado existe y pertenece a `www-data`. Por URL no existe:
`/var/lab-uploads` está fuera del `DocumentRoot`, y lo que `DocumentRoot` no señala no existe
para Apache (etapa 3).

```bash
ls -l /var/lab-uploads/                                      # dentro del contenedor
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8080/lab-uploads/   # desde fuera
```

```text
-rw-r--r-- 1 www-data www-data 59 Oct 10 01:36 2d9e40a1.txt
404
```

`access.log` registra las peticiones con su estado. Como en la etapa 3, prueba que ocurrieron;
no dice qué decidió el script:

```text
172.17.0.1 - - [10/Oct/2026:01:36:18 +0000] "POST /upload.php HTTP/1.1" 415 301 "-" "curl/7.81.0"
172.17.0.1 - - [10/Oct/2026:01:36:18 +0000] "GET /lab-uploads/ HTTP/1.1" 404 435 "-" "curl/7.81.0"
```

### 6.3 Qué recibió PHP y qué decidió

PHP analiza el `multipart/form-data` antes de ejecutar el script y rellena `$_FILES['document']`:

| Campo | Quién lo pone | Qué hace el script |
|---|---|---|
| `name` | el cliente | deriva la extensión; nunca lo usa como ruta |
| `tmp_name` | PHP | único origen que se entrega a `move_uploaded_file` |
| `error` | PHP | `0` es `UPLOAD_ERR_OK` |
| `type` | el cliente | se imprime; no se usa para decidir: es un dato declarado, no comprobado |

La cadena de decisión:

```text
$_FILES['document']['name']            ← dato del cliente
        │ pathinfo(…, PATHINFO_EXTENSION)   deriva la extensión del nombre; no mira el contenido
        │ strtolower                        "TXT" y "txt" comparan igual
        ▼
extensión === 'txt' ?  ──no──► 415, rechazar
        │ sí
        ▼
move_uploaded_file(tmp_name, destino)  ← el servidor elige el destino; el nombre del cliente no entra en la ruta
```

El CTF (etapa 7.2) usa la misma cadena con dos cambios: compara contra una denylist (`!in_array`)
y forma el destino con `basename($name)` dentro de `uploads/`. `basename` quita las carpetas de
un nombre; no lo hace confiable.

Tres ideas quedan de esta etapa: `name` es un dato del atacante; la decisión se toma sobre el
nombre, no sobre los bytes; el destino que elige el servidor decide si el archivo tiene URL.

## 7. El CTF

### 7.1 Por qué `GET /` muestra código PHP

- Al visitar `http://<IP-del-sandbox>/`, el navegador no solicita directamente el sistema de
  archivos ni el `DocumentRoot`.
- El navegador envía una petición HTTP con la ruta `/`.
- `DocumentRoot` es una ruta interna que Apache usa para convertir esa URL en una ubicación del
  servidor.
- En la instancia observada, la respuesta de la raíz muestra código PHP coloreado. Esa evidencia
  no implica que Apache entregue el texto fuente de `index.php` como un archivo estático.
- El código observado contiene `highlight_file(__FILE__)`. Esa función lee el archivo PHP que se
  está ejecutando y escribe una representación HTML coloreada de su contenido.

#### Del `GET /` a la respuesta visible

- El recorrido que explica la respuesta observada es el siguiente:

```text
Navegador ── GET / ──► Apache
                         │
                         ├─ selecciona el sitio y su DocumentRoot
                         ├─ resuelve el índice del directorio como index.php
                         ├─ asigna index.php al manejador de PHP
                         ▼
                       PHP ejecuta index.php
                         │
                         ├─ en un GET no existe $_FILES['file']
                         └─ highlight_file(__FILE__) genera HTML con el propio código
                         ▼
Navegador ◄── HTML coloreado ◄── Apache
```

- La selección de `index.php` depende de una regla `DirectoryIndex` configurada en Apache
  (etapa 3).
- La ejecución depende, además, de que una regla de manejador asocie el archivo `.php` con PHP
  (etapa 5).
- La presencia de código coloreado es evidencia de que `highlight_file` se ejecutó; no es evidencia
  de que Apache tenga una configuración insegura que entregue normalmente los archivos PHP sin
  interpretarlos.
- Si se dispusiera de la configuración completa del servidor, esa configuración permitiría probar
  directamente la regla `DirectoryIndex`; la respuesta HTTP y el código observado permiten
  reconstruir el recorrido con alta confianza.

#### Qué revela `highlight_file(__FILE__)`

- `__FILE__` se sustituye por la ruta del archivo PHP actual durante la ejecución.
- `highlight_file` lee ese archivo y envía al cuerpo de la respuesta una versión con colores de
  sintaxis.
- En una petición `GET /`, la condición `isset($_FILES['file'])` resulta falsa, por lo que la rama
  de carga no se ejecuta antes de mostrar el código.
- Esa divulgación permite que el estudiante analice la lógica real sin adivinar qué funciones usa
  la aplicación.

:::caution[Alcance]

- La divulgación de código es una condición propia de esta instancia de práctica.
- Una aplicación de producción no debería invocar `highlight_file` sobre su propio código en una
  respuesta accesible al público.

:::

### 7.2 Del código observado a la decisión de PHP

- El siguiente extracto conserva las decisiones relevantes del código observado. El arreglo se
  abrevia solo para concentrar la lectura en el flujo de datos:

```php
$denylist = [/* extensiones denegadas observadas */];

if (isset($_FILES['file'])) {
    $file_ext = strtolower(pathinfo($_FILES['file']['name'], PATHINFO_EXTENSION));

    if (!in_array($file_ext, $denylist)) {
        move_uploaded_file(
            $_FILES['file']['tmp_name'],
            'uploads/' . basename($_FILES['file']['name'])
        );
    }
}
```

- El campo del formulario se llama `file`; por esa razón PHP expone sus metadatos en
  `$_FILES['file']`.
- `pathinfo(..., PATHINFO_EXTENSION)` deriva una extensión a partir del nombre declarado por el
  cliente.
- `strtolower` normaliza las mayúsculas antes de comparar.
- `!in_array(...)` invierte el resultado de la búsqueda: la aplicación guarda un archivo solo si
  la extensión derivada no aparece en la denylist.
- `move_uploaded_file` usa el archivo temporal reconocido por PHP como origen y construye el
  destino con `uploads/` y el nombre base declarado por el cliente.

#### Qué datos se usan y cuáles se omiten

| Dato | Procedencia | Tratamiento en el código observado |
|---|---|---|
| `$_FILES['file']['name']` | Cliente | Se usa para derivar la extensión y para formar el nombre de destino. |
| `$_FILES['file']['tmp_name']` | PHP | Se usa como origen de `move_uploaded_file`. |
| Extensión derivada | Aplicación | Se normaliza y se compara contra la denylist. |
| Tipo MIME declarado | Cliente | No participa en esa decisión. |
| Contenido del archivo | Archivo recibido | No participa en esa decisión. |
| Código de error de la carga | PHP | No se comprueba de forma explícita en este fragmento. |

- La denylist del CTF y la allowlist de la etapa 6 son políticas distintas:

| Política | Pregunta que responde | Riesgo principal |
|---|---|---|
| Allowlist del laboratorio | «¿La extensión está entre los valores permitidos?» | Sigue siendo una validación basada en el nombre si no se inspecciona el contenido. |
| Denylist del CTF | «¿La extensión no está entre los valores bloqueados?» | Requiere anticipar todos los valores que deberían rechazarse. La etapa 5 mostró que Apache ejecuta tres: `.php`, `.phar`, `.phtml`. |

- El estudiante debe tratar `name` y `type` como datos declarados por el cliente, no como pruebas
  de la naturaleza real del archivo.
- El estudiante debe distinguir la decisión de PHP sobre el nombre de cualquier decisión posterior
  de Apache sobre el archivo almacenado.

### 7.3 Guardar un archivo no equivale a publicarlo ni ejecutarlo

- La llamada a `move_uploaded_file` ocurre durante la petición `POST` de carga.
- Una solicitud posterior del archivo sería una segunda petición, normalmente un `GET`, recibida y
  tratada por Apache.
- La cadena `uploads/` del código expresa un destino relativo. El fragmento, por sí solo, no prueba
  la ruta absoluta resultante ni que exista una URL pública para ese directorio.
- La publicación depende de cómo el sitio relacione su `DocumentRoot` con el directorio donde PHP
  guardó el archivo. La etapa 6 guardó fuera y obtuvo `404`; un `uploads/` relativo a `index.php`
  queda dentro.
- La ejecución depende de las reglas Apache aplicables cuando llegue esa segunda petición.

```text
POST /index.php                         GET /ruta-del-archivo
────────────────                         ────────────────────
Cliente ─► PHP                           Cliente ─► Apache
            │                                         │
            ├─ valida el nombre                       ├─ localiza un recurso
            └─ mueve el temporal                      ├─ aplica reglas del directorio
                                                      └─ elige cómo responder
```

- Ninguna de las dos flechas posteriores se deduce únicamente de `move_uploaded_file`.
- La evidencia necesaria procede de la ruta efectiva de almacenamiento, de la configuración Apache
  o de observaciones controladas en el sandbox autorizado.

### 7.4 Apache vuelve a intervenir en `uploads/`

- Si un directorio de cargas queda publicado, Apache aplica las reglas que correspondan a ese
  directorio cuando recibe una URL para un archivo almacenado.
- `AllowOverride` determina si Apache considera archivos `.htaccess` situados en ese directorio
  (etapa 4).
- Las clases de directivas permitidas determinan qué cambios por directorio puede aceptar Apache.
- `FilesMatch`, `SetHandler` y asociaciones de tipo son mecanismos de Apache que pueden influir en
  el manejador elegido para un recurso (etapa 5).
- `Options Indexes` (etapa 3) decide si una carpeta sin índice muestra su listado.
- Una asociación de manejador no procede de PHP ni del nombre por sí solo: debe existir una regla
  Apache aplicable y el módulo correspondiente debe estar cargado.

#### Preguntas que debe responder la investigación

- ¿El destino efectivo de `uploads/` está bajo una ubicación publicada por Apache?
- ¿Qué URL, si existe, corresponde a un archivo almacenado allí?
- ¿Qué configuración central y por directorio evalúa Apache para esa URL?
- ¿`AllowOverride` permite que Apache considere `.htaccess` en ese directorio?
- ¿Qué directivas y qué manejador quedan activos después de aplicar esa configuración?
- ¿La respuesta observada confirma la hipótesis formulada para cada paso?

- La lección explica qué significa cada pregunta, pero no adelanta sus respuestas para la instancia
  CTF ni proporciona una secuencia para obtener la flag.

### 7.5 Comprobaciones en la instancia CTF

- El estudiante puede documentar la investigación con la siguiente tabla:

| Pregunta | Evidencia que debe reunirse | Conclusión permitida |
|---|---|---|
| ¿Qué script recibe la carga? | Formulario, método HTTP y código observado | Se identifica el punto de entrada de PHP. |
| ¿Qué valor valida PHP? | Lectura de `pathinfo`, `strtolower` e `in_array` | Se identifica la propiedad usada en la decisión. |
| ¿Dónde intenta guardar PHP? | Segundo argumento de `move_uploaded_file` | Se formula una hipótesis de ruta, aún por verificar. |
| ¿La ruta está publicada? | Respuesta HTTP y configuración autorizada | Se confirma o descarta una URL accesible. |
| ¿Qué manejador aplica Apache? | Configuración efectiva y respuesta a una solicitud | Se explica cómo Apache trata el recurso. |
