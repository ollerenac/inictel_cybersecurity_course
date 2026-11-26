---
id: avoirdupois
sidebar_position: 3
title: "avoirdupois"
tags: [intermedio, crypto, base64, encoding, oraculo, pwntools]
---

# avoirdupois

| Campo | Valor |
|-------|-------|
| **Categoría** | Criptografía |
| **Dificultad** | 🟡 Intermedio |
| **Herramientas** | Python 3, pwntools |
| **Concepto clave** | Base64 con una tabla de alfabeto alterada; se reconstruye usándolo como oráculo |

## Enunciado

Al conectarse, el servidor muestra:

```
Wouldn't it be great if a byte were 6 bits instead of 8 bits?
If so, I could have made 4 letters with 3 letters...
Shall we experiment? >
```

El servidor codifica lo que le envíes con una función Base64 **personalizada** y te devuelve el
resultado, junto con la flag también codificada con esa misma tabla.

**Infraestructura del ejercicio:**
- Servidor del reto: `192.168.200.100`, puerto `4444`

---

## Teoría

### Qué es realmente Base64

Base64 **no es cifrado**: es una **codificación**. Su propósito es representar datos binarios
usando solo 64 caracteres imprimibles, para poder transportarlos por canales pensados para texto
(correo, URLs, JSON). No oculta nada; cualquiera con la tabla puede revertirlo.

La pista del enunciado — *"¿y si un byte tuviera 6 bits en vez de 8?"* — describe exactamente el
mecanismo:

- Un byte normal son **8 bits**.
- Base64 reagrupa los bits de **6 en 6**. Con 6 bits hay `2^6 = 64` combinaciones posibles.
- Cada grupo de 6 bits se traduce a uno de los 64 caracteres de la **tabla Base64**.
- Por eso **3 bytes** (24 bits) se convierten en **4 caracteres** (`24 / 6 = 4`). De ahí el
  *"hacer 4 letras con 3 letras"*.

```
3 bytes:   01001101 01100001 01101110      (M a n)
re-agrupa: 010011 010110 000101 101110      (4 grupos de 6 bits)
tabla:        T      W      F      u
```

### La tabla estándar

La tabla Base64 estándar asocia cada valor de 6 bits (0–63) con un carácter, en este orden:

```
ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/
```

El índice 0 es `A`, el 1 es `B`, …, el 63 es `/`. Decodificar consiste en: mirar la posición de
cada carácter en la tabla, escribir su número en 6 bits, concatenar todos los bits y volver a
cortarlos en grupos de 8 para recuperar los bytes originales.

### La vulnerabilidad: una tabla secreta pero deducible

En este reto la tabla **no es la estándar**: los 64 caracteres están en un orden distinto y
desconocido. Sin la tabla no se puede decodificar la flag. Pero el servidor comete un error fatal:

> **Te deja codificar texto que tú eliges y te muestra el resultado.**

Eso lo convierte en un **oráculo de codificación**. Si le envías una entrada cuya codificación
Base64 *estándar* ya conoces, y comparas con lo que él devuelve, puedes deducir, carácter a
carácter, cómo su tabla reordena el alfabeto. Reconstruida la tabla, decodificar la flag es
trivial.

---

## Solución

### Paso 1 — La idea del ataque

La clave es elegir una entrada que, codificada en Base64 estándar, produzca **los 64 caracteres de
la tabla, en orden, una sola vez cada uno**. ¿Cuál es esa entrada?

Si decodificamos la propia tabla estándar como si fuera Base64, obtenemos una secuencia de bytes
tal que, al volver a codificarla, cada posición de salida 0, 1, 2, …, 63 recorre el alfabeto
completo. Enviamos **esos bytes** al servidor; su salida será su tabla ordenada por índice —es
decir, la tabla personalizada completa.

```python
T = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
P = base64.b64decode(T)   # bytes cuya codificación estándar vuelve a ser T
M = P.hex()               # se envían en hexadecimal
```

Al enviar `M`, el servidor responde con los 64 caracteres de **su** tabla en el orden 0..63: justo
el mapeo que nos faltaba.

### Paso 2 — Decodificador con tabla arbitraria

Con la tabla reconstruida, el decodificador hace lo de siempre pero usando esa tabla: índice de
cada carácter → 6 bits → re-agrupar en bytes de 8.

```python
def custom_base64_decode(base_table, encoded_data):
    base64_chars = base_table
    decoded_data = b""
    bitstring = ""
    for char in encoded_data:
        char_index = base64_chars.index(char)
        bitstring += f"{char_index:06b}"
    for i in range(0, len(bitstring), 8):
        char_byte = int(bitstring[i:i+8], 2)
        decoded_data += bytes([char_byte])
    return decoded_data
```

### Paso 3 — Script de solución completo

```python
from pwn import *
import base64

def custom_base64_decode(base_table, encoded_data):
    base64_chars = base_table
    decoded_data = b""
    bitstring = ""
    for char in encoded_data:
        char_index = base64_chars.index(char)
        bitstring += f"{char_index:06b}"
    for i in range(0, len(bitstring), 8):
        char_byte = int(bitstring[i:i+8], 2)
        decoded_data += bytes([char_byte])
    return decoded_data

# Entrada elegida: al codificarla con la tabla del server, revela la tabla entera
T = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
P = base64.b64decode(T)
M = P.hex()

r = remote("192.168.200.100", 4444)
r.sendline(M)

# La respuesta trae la tabla personalizada (64 caracteres)
r.recvuntil(b" > ")
output = r.recvline()[-257:-1]
base64_table = output.decode("utf-8")

# La flag codificada con esa misma tabla
r.recvuntil(b"In a 6-bit world, flags look like this > ")
output2 = r.recvline()[:-1]
encrypt_flag = output2.decode("utf-8")

flag = custom_base64_decode(base64_table, encrypt_flag)
print(flag)
```

### Paso 4 — Ejecutar y leer la flag

```bash
python3 solve.py
```

:::info[Flag dinámica]
Este reto tiene **flag dinámica**: cambia en cada instancia. El valor concreto variará; el método
de reconstrucción de la tabla es lo que se reutiliza.
:::

---

## ¿Qué aprendimos?

- **Base64 es codificación, no cifrado.** Reagrupa bits de 8 en 6 y mapea cada grupo con una
  tabla de 64 caracteres. Con la tabla, es reversible por cualquiera.
- **Cambiar la tabla no aporta seguridad real si hay un oráculo.** Un servicio que codifica
  entradas que tú controlas filtra su propia tabla: eligiendo bien la entrada, se reconstruye
  entera.
- **Técnica general de "oráculo":** enviar datos conocidos y observar la salida para inferir un
  secreto interno. Aparece en muchos retos (padding oracle, timing, etc.), no solo en Base64.
