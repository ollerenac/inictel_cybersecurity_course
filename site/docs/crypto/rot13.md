---
id: rot13
sidebar_position: 2
title: "ROT13"
tags: [avanzado, crypto, criptografia-clasica, rot13, pwntools]
---

# ROT13

| Campo | Valor |
|-------|-------|
| **Categoría** | Criptografía |
| **Dificultad** | 🔴 Avanzado |
| **Herramientas** | Python 3, pwntools |
| **Concepto clave** | ROT13 es su propia inversa: aplicarlo dos veces devuelve el texto original |

## Enunciado

> An encrypted message is given, and you are prompted to enter the original message.

El servidor envía un mensaje cifrado y pide que introduzcas el mensaje **original**. Si tu
respuesta es incorrecta, responde `Nope`.

**Infraestructura del ejercicio:**
- Servidor del reto: `192.168.200.100`, puerto `5000`

---

## Teoría

### Cifrados por sustitución y el César

ROT13 es un caso particular del **cifrado César**, uno de los cifrados por sustitución más
antiguos que existen. La idea es simple: cada letra del alfabeto se reemplaza por otra situada un
número fijo de posiciones más adelante. En el César clásico ese desplazamiento es de 3; en ROT13,
de 13.

```
Texto claro:  A B C D E F G H I J K L M N O P Q R S T U V W X Y Z
ROT13:        N O P Q R S T U V W X Y Z A B C D E F G H I J K L M
```

Así, `A → N`, `B → O`, `HOLA → UBYN`. Los caracteres que no son letras (números, espacios,
símbolos) se dejan intactos.

### La propiedad clave: ROT13 es involutivo

El alfabeto latino tiene **26 letras**, y 13 es exactamente la mitad. Eso le da a ROT13 una
propiedad especial: **es su propia operación inversa**. Desplazar 13 y luego otras 13 equivale a
desplazar 26, que es volver a la misma letra:

```
cifrar(cifrar(m)) = m        porque   (x + 13 + 13) mod 26 = (x + 26) mod 26 = x
```

Una función que cumple `f(f(x)) = x` se llama **involución**. La consecuencia práctica es
contundente: **para descifrar ROT13 no hace falta una función de descifrado**. Se usa exactamente
la misma función que cifra. Por eso ningún otro desplazamiento del César comparte esta comodidad:
solo 13, la mitad de 26, la tiene.

### ¿Dónde está el "reto" aquí?

El cifrado en sí no ofrece ninguna resistencia: el nombre del reto delata el método. La parte que
convierte esto en un ejercicio es la **interacción con el servidor**: hay que conectarse por red,
leer el mensaje cifrado que envía, transformarlo y devolver la respuesta dentro de la misma
conexión. Ahí es donde entra `pwntools`, la librería estándar para automatizar diálogos con
servicios de CTF.

---

## Solución

### Paso 1 — Entender el diálogo del servidor

Al conectarse, el servidor envía una línea del estilo `... : <mensaje_cifrado>`. El plan es:

1. Leer esa línea y quedarse con la parte posterior a `": "`.
2. Aplicar ROT13 (la misma función de cifrado del `run.py` del reto).
3. Enviar el resultado como respuesta.
4. Leer la flag.

### Paso 2 — Implementar ROT13

La función recorre cada carácter y, si es una letra, la desplaza 13 posiciones dentro de su rango
(mayúsculas o minúsculas) con aritmética modular. El resto de caracteres no se tocan:

```python
def encryption(text):
    result = []
    for char in text:
        if 'A' <= char <= 'Z':
            result.append(chr((ord(char) - ord('A') + 13) % 26 + ord('A')))
        elif 'a' <= char <= 'z':
            result.append(chr((ord(char) - ord('a') + 13) % 26 + ord('a')))
        else:
            result.append(char)
    return ''.join(result)
```

### Paso 3 — Script de solución completo

```python
# pip install pwntools
from pwn import *

def encryption(text):
    result = []
    for char in text:
        if 'A' <= char <= 'Z':
            result.append(chr((ord(char) - ord('A') + 13) % 26 + ord('A')))
        elif 'a' <= char <= 'z':
            result.append(chr((ord(char) - ord('a') + 13) % 26 + ord('a')))
        else:
            result.append(char)
    return ''.join(result)

r = remote("192.168.200.100", 5000)

# El servidor envía "...: <mensaje_cifrado>"
encrypted_message = r.recvline().strip().split(b": ")[1]

# Como ROT13 es involutivo, cifrar el texto cifrado lo descifra
m_recovered = encryption(encrypted_message.decode())
print(m_recovered)

r.sendline(m_recovered.encode())
r.interactive()
```

### Paso 4 — Ejecutar y leer la flag

```bash
python3 solve.py
```

El servidor acepta el mensaje recuperado y devuelve la flag.

:::info[Flag dinámica]
Este reto genera una **flag dinámica**: cambia en cada instancia. Tu valor será distinto al de
cualquier writeup; lo importante es el método, no la cadena concreta.
:::

---

## ¿Qué aprendimos?

- **ROT13 es un César con desplazamiento 13.** Al ser 13 la mitad de 26, la misma función cifra y
  descifra: es una involución.
- **El nombre de un reto suele ser la pista principal.** Reconocer el esquema (ROT13) resuelve la
  parte criptográfica de inmediato.
- **La dificultad real es automatizar el diálogo por red.** `pwntools` (`remote`, `recvline`,
  `sendline`, `interactive`) es la herramienta estándar para leer el reto, responder y capturar la
  flag dentro de una misma conexión.
