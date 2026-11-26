---
id: company-leak
sidebar_position: 3
title: "Company A — Fuga de información confidencial"
tags: [avanzado, forensics, disk-forensics, sqlite, sqlcipher, artefactos, registro-windows]
---

# Company A — Caso de fuga confidencial

| Campo | Valor |
|-------|-------|
| **Categoría** | Forense |
| **Dificultad** | 🔴 Avanzado |
| **Herramientas** | FTK Imager, DB Browser for SQLite / SQLCipher, REGA, DCode, HxD, ccl_chromium_snss2.py, Chrome Cache View, XPS Viewer |
| **Concepto clave** | Reconstruir una fuga de datos cruzando artefactos de varias aplicaciones de Windows |

## Enunciado

El investigador **Alex** filtró tecnología confidencial de la empresa. Sobre una imagen de disco
`.ad1` hay que responder cuatro preguntas; cada respuesta es un fragmento de la flag final:

1. ¿Quién recibió el archivo confidencial que entregó Alex? *(en minúsculas)*
2. ¿Cuál fue la recompensa por filtrar el archivo? *(hasta 3 decimales)*
3. ¿A qué hora se detectó la subida del archivo, según la líder Sera? *(`YYYY-MM-DD_HH:MM:SS`)*
4. ¿Cuál es el contenido del archivo confidencial filtrado? *(cadena)*

La flag se arma concatenando las cuatro respuestas.

---

## Teoría

### Forense de artefactos: la huella que deja cada app

Este reto no se resuelve con un solo truco, sino entendiendo que **cada aplicación deja rastros
(artefactos) en lugares conocidos del disco**. El trabajo del analista es saber *dónde mira cada
programa* y *cómo leer su formato*. Casi todo vive bajo el perfil del usuario:

```
C:\Users\user\AppData\
   ├── Roaming\Notion\              → notas (base SQLite)
   ├── Roaming\Session\             → mensajería Session (SQLite cifrado con SQLCipher)
   └── Local\Google\DriveFS\...     → metadatos de Google Drive (SQLite)
   └── Local\Google\Chrome\...      → sesiones y caché del navegador
C:\Windows\System32\spool\PRINTERS\ → trabajos de impresión en cola (spool)
```

### Las piezas técnicas que aparecen

| Artefacto | Qué es | Cómo se lee |
|---|---|---|
| **SQLite** | Base de datos en un solo archivo. Notion, Session, Drive y Chrome la usan. | DB Browser for SQLite, consultas SQL |
| **SQLCipher** | SQLite **cifrada**. Necesita una clave (RAW key) para abrirse. | DB Browser for SQLCipher + la clave |
| **Registro de Windows** | Config del sistema, incluida la zona horaria. | REGA u otro visor de registro |
| **Timestamps** | Las apps guardan tiempos en formatos como *Unix ms (Java Time)*. | DCode para convertirlos, cuidando la zona horaria |
| **Spool de impresión** | Ficheros `.SHD` (metadatos) y `.SPL` (datos) de cada impresión. | HxD; el `.SPL` XPS es un ZIP renombrado |

El hilo conductor es el **tiempo**: distintos artefactos usan distintas zonas horarias, y una de
las preguntas depende de convertir correctamente entre UTC-7 (la del equipo) y UTC+0.

---

## Solución

### I. ¿Quién recibió el archivo? → `natasha`

1. Con **FTK Imager**, exporta `…\AppData\Roaming\Notion\notion.db`.
2. Ábrelo con **DB Browser for SQLite**. En la tabla `block`, filtra los registros con
   `type = page`: hay 3 páginas (*First meeting*, *Second meeting*, *Confidential*). La relevante
   es **Confidential**.
3. Reconstruyendo el contenido de esa página de Notion (los bloques van encadenados por `id`), se
   lee que el objetivo es entregar la tecnología a la **líder Natasha de la empresa B**.

> **Respuesta 1:** `natasha`

### II. ¿Cuál fue la recompensa? → `20.385`

1. La ruta `…\AppData\Roaming\Session` confirma el uso del mensajero **Session**. Su base de
   conversaciones es `…\Session\sql\db.sqlite`, pero está **cifrada** (SQLCipher).
2. La clave está en texto plano en `…\Session\config.json`:

   ```json
   {
     "key": "2260d6b78be1c1eaad1e3441cd7a3b135cfc9506307b352e6f2c627e0a3c3c7e",
     "opengroupPruning": true
   }
   ```

3. Abre `db.sqlite` con **DB Browser for SQLCipher** e introduce la clave como **RAW key**,
   anteponiendo `0x`:

   ```
   0x2260d6b78be1c1eaad1e3441cd7a3b135cfc9506307b352e6f2c627e0a3c3c7e
   ```

4. En las tablas `conversations` y `messages`, la conversación entre Alex y Natasha revela el
   acuerdo: **20.385 BTC** a cambio del diagrama del circuito.

> **Respuesta 2:** `20.385`

### III. ¿Hora de detección de la subida? → `2024-05-04_15:34:01`

Esta es la pregunta con trampa: hay que cruzar tres artefactos y manejar la zona horaria.

1. **Google Drive** deja metadatos en
   `…\Local\Google\DriveFS\<id>\metadata_sqlite_db` (con sus ficheros `db-shm` y `db-wal`). En la
   tabla `items`, el `test.txt` tiene `viewed_by_me_date = 1714836841335` (Unix ms).
2. **Zona horaria**: con **REGA** se lee
   `HKLM\SYSTEM\CurrentControlSet\Control\TimeZoneInformation → ActiveTimeBias = 0x1A4` = 420
   minutos = 7 horas → el sistema está en **UTC-7**.
3. Con **DCode**, convierte `1714836841335` (Unix Milliseconds, *Java Time*) a UTC-7:
   **2024-05-04 08:34:01 (UTC-7)**.
4. La **caché de Google Chat** (recuperada con `ccl_chromium_snss2.py` sobre las sesiones de
   Chrome, y `Chrome Cache View` con el *Space ID* `AAAASu-skm8`) contiene el mensaje de la líder
   **Sera** avisando de que se detectó la subida de `test.txt` a las **08:34:01 del 2024-05-04**.
5. La pregunta pide la hora en **UTC+0**: `08:34:01 (UTC-7)` → **`15:34:01 (UTC+0)`**.

> **Respuesta 3:** `2024-05-04_15:34:01`

### IV. ¿Contenido del archivo filtrado? → `C0nfid3ntial_Sch3mat1c`

1. En el spool de impresión `C:\Windows\System32\spool\PRINTERS` hay dos archivos de un trabajo:
   `CONFIDENTIAL.SHD` (metadatos) y `00002.SPL` (datos).
2. Abre `CONFIDENTIAL.SHD` con **HxD** para ver el nombre del documento impreso. El `00002.SPL` es
   un documento **XPS**, que internamente es un ZIP: cambia su extensión a `.zip` y extráelo.
3. Dentro, en `Documents\1\Pages\3.fpage` (XML del documento, verificable con **XPS Viewer**),
   aparece el texto impreso:

   ```
   This is a confidential file. Therefore, external leakage is prohibited.
   FLAG : C0nfid3ntial_Sch3mat1c
   ```

> **Respuesta 4:** `C0nfid3ntial_Sch3mat1c`

### Flag final

Concatenando las cuatro respuestas:

```
flag_natasha_20.385_2024-05-04_15:34:01_C0nfid3ntial_Sch3mat1c
```

---

## ¿Qué aprendimos?

- **Un caso real se arma con muchos artefactos.** Notion, Session, Google Drive, Chrome y el spool
  de impresión aportaron cada uno una pieza; ninguno bastaba solo.
- **SQLite está en todas partes.** Muchísimas apps de escritorio guardan su estado en bases SQLite;
  saber consultarlas (y descifrarlas con SQLCipher cuando hace falta) es una habilidad central.
- **El tiempo es un campo minado.** Los timestamps vienen en formatos distintos (Unix ms) y en
  zonas horarias distintas; la zona sale del registro de Windows (`ActiveTimeBias`) y hay que
  convertir con cuidado.
- **Hasta imprimir deja huella.** El spool conserva `.SHD`/`.SPL`; un `.SPL` XPS es un ZIP que
  revela el documento impreso íntegro.
