---
id: recover-file
sidebar_position: 2
title: "Recover File"
tags: [avanzado, forensics, disk-forensics, mft, file-recovery, ftk-imager]
---

# Recover File

| Campo | Valor |
|-------|-------|
| **Categoría** | Forense |
| **Dificultad** | 🔴 Avanzado |
| **Herramientas** | FTK Imager, AnalyzeMFT, un extractor ZIP |
| **Concepto clave** | Recuperar un archivo borrado de una imagen de disco y hallar en el MFT la clave que lo repara |

## Enunciado

> Analyze the provided disk image file to recover deleted files and find the flag contained within.

Se entrega una **imagen de disco** (formato `.ad1`) que contiene archivos borrados. Dentro hay un
`flag.zip` eliminado y dañado; recuperarlo y repararlo da la flag.

---

## Teoría

### Qué es una imagen de disco forense

Una **imagen forense** es una copia bit a bit de un disco o partición: no solo los archivos
visibles, sino todo el contenido físico, incluyendo zonas marcadas como "libres" donde aún viven
archivos borrados. El formato `.ad1` es un contenedor lógico de AccessData (los creadores de FTK
Imager); otros formatos habituales son `.dd`, `.img` y `.E01`.

La regla de oro del forense: **se trabaja siempre sobre la imagen, nunca sobre el disco original**,
para preservar la evidencia (cadena de custodia).

### Qué es el MFT y por qué importa

En un sistema de archivos **NTFS** (el de Windows), existe una estructura central llamada **MFT**
(*Master File Table*). Es un índice donde NTFS guarda **una entrada por cada archivo y carpeta**,
con sus metadatos: nombre, tamaño, fechas (creación, modificación, acceso) y los punteros a dónde
están sus datos en el disco.

El detalle que convierte al MFT en oro forense:

> **Borrar un archivo no borra su entrada en el MFT inmediatamente.** Solo se marca como "libre".

Mientras esa entrada y los bloques de datos no se sobrescriban, el archivo se puede **recuperar**.
Y aunque los datos se hayan perdido, los **metadatos** del MFT (nombres, fechas, rastros) suelen
sobrevivir y aportan pistas.

### El plan del reto

1. Cargar la imagen y localizar los archivos borrados → aparece `flag.zip`, pero está corrupto.
2. Analizar el MFT para encontrar metadatos y un archivo auxiliar (`keyfile`) con la pista.
3. Usar esa pista para reparar/extraer `flag.zip` y leer la flag.

---

## Solución

### Paso 1 — Cargar la imagen y buscar archivos borrados

Abre la imagen `.ad1` con **FTK Imager** (`File → Add Evidence Item → Image File`). FTK reconstruye
el árbol de archivos, marcando con un icono distinto los **borrados** (recuperables).

Entre ellos aparece `flag.zip`: el nombre confirma que ahí está la flag. Al intentar abrirlo,
está **dañado** y no se descomprime directamente. Hace falta más información.

### Paso 2 — Analizar el MFT para obtener pistas

Exporta el `$MFT` y analízalo con **AnalyzeMFT** (u otra herramienta de parsing de MFT). El
análisis revela los metadatos del sistema de archivos y, entre las entradas, un archivo clave
llamado **`keyfile`** que contiene la información necesaria para recuperar `flag.zip`.

Localiza el `keyfile` con una búsqueda de cadenas (*string search*) sobre la imagen.

### Paso 3 — Recuperar el keyfile y reparar el ZIP

Con FTK Imager recupera (`Export Files`) tanto el `keyfile` como el `flag.zip` borrado. El
contenido del `keyfile` indica el dato que repara el ZIP: en esta instancia, el valor **`166`**.

Aplicando ese dato para reparar/extraer el `flag.zip`, se obtiene un archivo con la flag dentro.

### Paso 4 — Verificar la flag

El archivo recuperado contiene:

```
FLAG: flag_2vid_1MaGe166
```

:::tip[Fíjate en el patrón]
La flag termina en `166`, el mismo valor que guardaba el `keyfile`. Es una señal de que el reto
estaba diseñado para que ese dato del MFT/keyfile fuera la pieza que faltaba.
:::

---

## ¿Qué aprendimos?

- **Borrar no es destruir.** En NTFS, un archivo eliminado deja su entrada en el MFT y sus datos en
  disco hasta que algo los sobrescribe; por eso se puede recuperar.
- **El MFT es el mapa del sistema de archivos.** Guarda nombres, fechas y punteros de cada archivo,
  incluidos los borrados. Herramientas como AnalyzeMFT lo convierten en una línea de tiempo legible.
- **FTK Imager es la navaja suiza para imágenes forenses:** montar `.ad1`/`.E01`, ver borrados,
  exportar archivos y hacer búsquedas de cadenas.
- **Un artefacto puede guardar la clave de otro.** Aquí el `keyfile` contenía el dato que reparaba
  el `flag.zip`: en forense, una pista suele llevar a la siguiente.
