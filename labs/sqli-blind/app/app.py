"""Aplicación de tablón (board) deliberadamente vulnerable a SQL injection ciega.

Una sola base de código sirve para las dos etapas del laboratorio; el filtro de
lista negra se activa con la variable de entorno FILTER_ENABLED:

    FILTER_ENABLED=0  -> etapa A: inyeccion ciega SIN filtro.
    FILTER_ENABLED=1  -> etapa B: se añade la lista negra y hay que evadirla.

El unico endpoint vulnerable es /read: el parametro `idx` se concatena directo
en la consulta, sin parametrizar y sin forzar que sea un entero. Todo lo demas
(registro, login, escritura) esta parametrizado a proposito, para que el alumno
se concentre en /read.
"""
import os
import time
import inspect

import pymysql
from flask import Flask, request, jsonify

app = Flask(__name__)

FILTER_ENABLED = os.environ.get("FILTER_ENABLED", "0") == "1"

DB = dict(
    host=os.environ.get("DB_HOST", "db"),
    port=int(os.environ.get("DB_PORT", "3306")),
    user=os.environ.get("DB_USER", "web"),
    password=os.environ.get("DB_PASSWORD", "webpass"),
    database=os.environ.get("DB_NAME", "board"),
    cursorclass=pymysql.cursors.DictCursor,
    autocommit=True,
)

# Lista negra reproducida del reto. Es una COMPARACION POR SUBCADENA: si alguna
# de estas cadenas aparece dentro del idx (en minusculas), la peticion se
# rechaza. Notas didacticas:
#   - "or" tambien bloquea "information_schema" (contiene "or"): por eso el
#     bypass enumera tablas con mysql.innodb_table_stats.
#   - el espacio obliga a separar tokens con el comentario /**/.
#   - las comillas obligan a comparar numericamente con CONV(HEX(...)).
BLIST = [
    "admin", "or", "and", "where", "limit",
    "'", "0x", '"', " ", "%",
    "substr", "ascii", "substring", "replace",
    "union", "sleep", "benchmark", "if", "case",
]


def _filter(s):
    low = s.lower()
    for bad in BLIST:
        if bad in low:
            return True   # True = contiene algo prohibido -> se bloquea
    return False


def get_db():
    """Conecta a MariaDB reintentando: al arrancar el contenedor la base de
    datos puede tardar unos segundos en aceptar conexiones."""
    last = None
    for _ in range(60):
        try:
            return pymysql.connect(**DB)
        except pymysql.err.OperationalError as e:
            last = e
            time.sleep(1)
    raise last


PAGE = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Board</title>
<style>
  body {{ font-family: system-ui, sans-serif; max-width: 640px; margin: 2rem auto;
         padding: 0 1rem; color: #e8e8e8; background: #1b1b1b; }}
  h1 {{ font-size: 1.3rem; }}
  input, button {{ width: 100%; padding: .6rem; margin: .3rem 0; box-sizing: border-box;
                   background: #2a2a2a; color: #e8e8e8; border: 1px solid #444; border-radius: 4px; }}
  button {{ background: #333; cursor: pointer; }}
  pre {{ background: #000; padding: .8rem; border-radius: 4px; white-space: pre-wrap; word-break: break-all; }}
  footer {{ margin-top: 3rem; text-align: center; color: #3a3a3a; font-size: .75rem; }}
</style>
</head>
<body>
  <h1>Read from Board</h1>
  <p>Explore the functionality and discover hidden secrets.</p>
  <input id="idx" placeholder="Index (ej: 1)">
  <button onclick="read()">Read</button>
  <pre id="out"></pre>

  <script>
    async function read() {{
      const idx = document.getElementById('idx').value;
      const body = new URLSearchParams({{ idx }});
      const r = await fetch('/read', {{ method: 'POST', body }});
      document.getElementById('out').textContent = JSON.stringify(await r.json(), null, 2);
    }}
  </script>

  <footer>
    <!-- {hint} -->
  </footer>
</body>
</html>"""

# Las pistas solo tienen sentido en la etapa B (con filtro). En la etapa A se
# deja un comentario neutro para no adelantar nada.
HINT = ("Hint: /filter? -- Hint: What if the index isn't just a number?"
        if FILTER_ENABLED else "nothing to see here")


@app.get("/")
def index():
    return PAGE.format(hint=HINT)


@app.get("/filter")
def show_filter():
    """Endpoint de 'depuracion' expuesto a proposito: revela el codigo del
    filtro, igual que en el reto original. Es la pista principal de la etapa B."""
    src = inspect.getsource(_filter) + "\nBLIST = " + repr(BLIST) + "\n"
    return app.response_class(src, mimetype="text/plain")


# --- Endpoints de apoyo (parametrizados, NO vulnerables) --------------------
# Existen para que un script de explotacion pueda imitar el flujo del reto
# (registrarse, loguearse, escribir). La autenticacion esta simplificada: no
# es el objetivo del laboratorio.

@app.post("/register")
def register():
    return jsonify({"message": "ok"})


@app.post("/login")
def login():
    return jsonify({"message": "ok"})


@app.post("/write")
def write():
    title = request.form.get("title", "")
    content = request.form.get("content", "")
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("INSERT INTO posts (title, content) VALUES (%s, %s)",
                    (title, content))
    conn.close()
    return jsonify({"message": "ok"})


# --- Endpoint vulnerable ----------------------------------------------------

@app.post("/read")
def read():
    idx = request.form.get("idx", "")

    if FILTER_ENABLED and _filter(idx):
        return jsonify({"message": "Filtered"})

    # VULNERABILIDAD INTENCIONAL: idx se concatena directo en la consulta.
    # Lo correcto seria: cur.execute("... WHERE idx=%s", (int(idx),))
    query = f"SELECT idx, title, content FROM posts WHERE idx={idx}"
    try:
        conn = get_db()
        with conn.cursor() as cur:
            cur.execute(query)
            rows = cur.fetchall()
        conn.close()
    except Exception:
        # Un error SQL se trata igual que "sin resultado". Asi la inyeccion es
        # CIEGA: el atacante solo distingue verdadero/falso, nunca ve el error.
        return jsonify({"message": "No Post"})

    if not rows:
        return jsonify({"message": "No Post"})
    posts = [[r["idx"], r["title"], r["content"]] for r in rows]
    return jsonify({"message": "ok", "posts": posts})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
