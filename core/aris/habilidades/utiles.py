"""Utilidades del día a día: temporizador, cronómetro, calculadora, conversiones, notas y borrar recordatorios.

Inspirado en las habilidades de OpenVoiceOS (antes Mycroft), pero escrito para ARIS: sin internet, salvo la
conversión de monedas, que solo se conecta cuando se la pides.
"""
import ast
import json
import math
import operator
import os
import re
import time
import urllib.request
from datetime import datetime

from ..texto import a_numero, cuando_legible, parse_cuando, plano
from . import AMARILLO, ErrorHabilidad, Respuesta, habilidad, variar


# --- temporizador y cronómetro ------------------------------------------------------------------------

def _duracion(texto):
    """«10 minutos», «una hora y media», «1:30» → segundos."""
    t = plano(texto or "").lower().replace("y media", "y 30 minutos" if "hora" in plano(texto or "") else "y 30 segundos")
    m = re.fullmatch(r"\s*(\d+):(\d{2})\s*", t)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))
    total = 0
    for n, u in re.findall(r"(\d+|un|una|media|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|quince|veinte|treinta"
                           r"|cuarenta|cincuenta|sesenta|noventa)\s*(segundo|seg|minuto|min|hora|h)\w*", t):
        try:
            v = 0.5 if n == "media" else 1 if n in ("un", "una") else a_numero(n)
        except ValueError:
            continue
        total += v * {"s": 1, "m": 60, "h": 3600}[u[0]]
    return int(total) or None


def _legible(seg):
    seg = int(round(seg))
    h, r = divmod(seg, 3600)
    m, s = divmod(r, 60)
    partes = ([f"{h} hora{'s' if h > 1 else ''}"] if h else []) + ([f"{m} minuto{'s' if m > 1 else ''}"] if m else []) \
        + ([f"{s} segundo{'s' if s > 1 else ''}"] if s and not h else [])
    return " y ".join(partes) or "0 segundos"


@habilidad("temporizador", "poner un temporizador", "pon un temporizador de 10 minutos", requiere=True, accion=True)
def temporizador(ctx, duracion, para=None):
    seg = _duracion(duracion)
    if not seg:
        raise ErrorHabilidad("¿De cuánto? Por ejemplo: «pon un temporizador de 10 minutos».")
    que = f"Temporizador de {_legible(seg)}" + (f" ({para.strip()})" if para else "") + " terminado"
    ctx.memoria.recordatorio_crear(time.time() + seg, que)
    return f"Temporizador de {_legible(seg)} en marcha" + (f" para {para.strip()}" if para else "") + "."


@habilidad("cronometro", "medir tiempo con un cronómetro", "pon el cronómetro")
def cronometro(ctx, modo="empezar"):
    inicio = ctx.memoria.ajuste("cronometro")
    if modo == "empezar":
        ctx.memoria.ajustar("cronometro", str(time.time()))
        return "Cronómetro en marcha. Di «para el cronómetro» o «cuánto llevo»."
    if not inicio:
        return "No hay ningún cronómetro en marcha. Di «pon el cronómetro»."
    pasado = time.time() - float(inicio)
    if modo == "parar":
        ctx.memoria.ajustar("cronometro", "")
        return f"Cronómetro parado: {_legible(pasado)}."
    return f"Llevas {_legible(pasado)}."


# --- calculadora ------------------------------------------------------------------------------------------

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv,
        ast.USub: operator.neg, ast.UAdd: operator.pos}
_FUNCIONES = {"sqrt": math.sqrt, "sin": lambda x: math.sin(math.radians(x)), "cos": lambda x: math.cos(math.radians(x)),
              "tan": lambda x: math.tan(math.radians(x)), "log": math.log10, "ln": math.log, "abs": abs,
              "round": round}
_PALABRAS = [   # español hablado → expresión
    (r"\bpor ciento de\b", "/100*"), (r"%\s*de\b", "/100*"), (r"\bpor ciento\b", "/100"),
    (r"\bmas\b", "+"), (r"\bmenos\b", "-"), (r"\b(?:por|multiplicado por|x)\b", "*"),
    (r"\b(?:entre|dividido (?:por|entre)|sobre)\b", "/"), (r"\belevado a(?: la)?\b", "**"),
    (r"\bal cuadrado\b", "**2"), (r"\bal cubo\b", "**3"), (r"\braiz cuadrada de\b", "sqrt "),
    (r"\b(?:el )?seno de\b", "sin "), (r"\b(?:el )?coseno de\b", "cos "), (r"\b(?:la )?tangente de\b", "tan "),
    (r"\blogaritmo de\b", "log "), (r"\bmodulo\b|\bresto de dividir\b", "%"), (r"\bpi\b", "3.141592653589793"),
    (r"(\d),(\d)", r"\1.\2"), (r"\babre parentesis\b", "("), (r"\bcierra parentesis\b", ")"),
]


def _eval(nodo):
    if isinstance(nodo, ast.Expression):
        return _eval(nodo.body)
    if isinstance(nodo, ast.Constant) and isinstance(nodo.value, (int, float)):
        return nodo.value
    if isinstance(nodo, ast.BinOp) and type(nodo.op) in _OPS:
        a, b = _eval(nodo.left), _eval(nodo.right)
        if isinstance(nodo.op, ast.Pow) and abs(b) > 100:
            raise ValueError("exponente demasiado grande")
        return _OPS[type(nodo.op)](a, b)
    if isinstance(nodo, ast.UnaryOp) and type(nodo.op) in _OPS:
        return _OPS[type(nodo.op)](_eval(nodo.operand))
    if isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name) and nodo.func.id in _FUNCIONES and len(nodo.args) == 1:
        return _FUNCIONES[nodo.func.id](_eval(nodo.args[0]))
    raise ValueError("no es una cuenta")


def expresion(texto):
    """«cuánto es 15 por ciento de 230» → «15/100*230». Solo números y operaciones: nunca ejecuta código."""
    t = plano(texto).lower().strip(" ?¿=")
    t = re.sub(r"^(?:cuanto es|cuanto son|calcula|calculame|resuelve|cuanto da|cuanto sale|dime cuanto es)\s+", "", t)
    t = re.sub(r"\b(?:la|el|los|las)\s+(?=raiz|seno|coseno|tangente|logaritmo|resto)", "", t)
    for patron, cambio in _PALABRAS:
        t = re.sub(patron, cambio, t)
    t = re.sub(r"\b(?:un|uno|una)\b", "1", t)
    t = re.sub(r"[a-zñ]+", lambda m: str(a_numero(m.group())) if _es_numero(m.group()) else m.group(), t)
    t = re.sub(r"\b(sqrt|sin|cos|tan|log|ln|abs)\s+([\d.]+)", r"\1(\2)", t)
    if re.search(r"[a-z_]{2,}", re.sub(r"\b(?:sqrt|sin|cos|tan|log|ln|abs|round)\b", "", t)):
        raise ValueError("palabras que no son números")
    return t.replace("^", "**")


def _es_numero(w):
    try:
        a_numero(w)
        return True
    except ValueError:
        return False


def _numero_bonito(x):
    if isinstance(x, float) and x.is_integer() and abs(x) < 1e15:
        x = int(x)
    if isinstance(x, float):
        x = round(x, 6)
    return f"{x:,}".replace(",", " ").replace(".", ",") if isinstance(x, int) else \
        f"{x:,.6f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",")


@habilidad("calcular", "hacer cuentas", "cuánto es 15 por ciento de 230", requiere=True)
def calcular(ctx, cuenta):
    try:
        expr = expresion(cuenta)
        resultado = _eval(ast.parse(expr, mode="eval"))
    except ZeroDivisionError:
        raise ErrorHabilidad("No se puede dividir entre cero.") from None
    except (ValueError, SyntaxError, TypeError, OverflowError):
        raise ErrorHabilidad("No entendí la cuenta. Prueba así: «cuánto es 25 por 4» o «raíz cuadrada de 81».") from None
    return f"{_numero_bonito(resultado)}."


# --- conversiones ----------------------------------------------------------------------------------------

_UNIDADES = {   # nombre: (magnitud, factor a la unidad base)
    "kilometro": ("l", 1000), "km": ("l", 1000), "metro": ("l", 1), "m": ("l", 1), "centimetro": ("l", 0.01),
    "cm": ("l", 0.01), "milimetro": ("l", 0.001), "mm": ("l", 0.001), "milla": ("l", 1609.344),
    "pie": ("l", 0.3048), "pies": ("l", 0.3048), "pulgada": ("l", 0.0254), "yarda": ("l", 0.9144),
    "kilo": ("m", 1000), "kilogramo": ("m", 1000), "kg": ("m", 1000), "gramo": ("m", 1), "g": ("m", 1),
    "libra": ("m", 453.59237), "onza": ("m", 28.349523125), "tonelada": ("m", 1e6),
    "litro": ("v", 1), "l": ("v", 1), "mililitro": ("v", 0.001), "ml": ("v", 0.001), "galon": ("v", 3.785411784),
    "taza": ("v", 0.24),
    "segundo": ("t", 1), "minuto": ("t", 60), "hora": ("t", 3600), "dia": ("t", 86400), "semana": ("t", 604800),
    "byte": ("d", 1), "kb": ("d", 1024), "kilobyte": ("d", 1024), "mb": ("d", 1024 ** 2), "megabyte": ("d", 1024 ** 2),
    "gb": ("d", 1024 ** 3), "giga": ("d", 1024 ** 3), "gigabyte": ("d", 1024 ** 3), "tb": ("d", 1024 ** 4),
    "terabyte": ("d", 1024 ** 4),
    "km/h": ("s", 1 / 3.6), "kilometro por hora": ("s", 1 / 3.6), "mph": ("s", 0.44704), "milla por hora": ("s", 0.44704),
    "m/s": ("s", 1), "metro por segundo": ("s", 1),
}
_TEMPERATURA = {"celsius": "c", "centigrado": "c", "grado": "c", "c": "c", "fahrenheit": "f", "f": "f", "kelvin": "k", "k": "k"}
_MONEDAS = {"dolar": "USD", "dolares": "USD", "usd": "USD", "euro": "EUR", "euros": "EUR", "eur": "EUR",
            "peso cubano": "CUP", "pesos cubanos": "CUP", "cup": "CUP", "peso mexicano": "MXN", "pesos mexicanos": "MXN",
            "mxn": "MXN", "libra esterlina": "GBP", "libras esterlinas": "GBP", "gbp": "GBP", "yen": "JPY", "yenes": "JPY",
            "peso argentino": "ARS", "pesos argentinos": "ARS", "peso colombiano": "COP", "pesos colombianos": "COP",
            "real": "BRL", "reales": "BRL", "franco suizo": "CHF", "yuan": "CNY", "rublo": "RUB", "rublos": "RUB"}


def _unidad(u):
    k = plano(u).lower().strip(" .")
    for cand in (k, re.sub(r"(?:es|s)$", "", k), re.sub(r"s\b", "", k)):
        if cand in _UNIDADES:
            return cand
    return None


def _temp(v, de, a):
    c = v if de == "c" else (v - 32) * 5 / 9 if de == "f" else v - 273.15
    return c if a == "c" else c * 9 / 5 + 32 if a == "f" else c + 273.15


@habilidad("convertir", "convertir unidades o monedas", "cuántos kilómetros son 10 millas", requiere=True)
def convertir(ctx, cantidad, de, a):
    try:
        v = float(cantidad.replace(",", ".")) if re.fullmatch(r"[\d.,]+", cantidad.strip()) else float(a_numero(cantidad))
    except ValueError:
        raise ErrorHabilidad("No entendí la cantidad.") from None
    kde, ka = plano(de).lower().strip(), plano(a).lower().strip()
    tde = next((x for w, x in _TEMPERATURA.items() if re.search(rf"\b{w}", kde)), None)
    ta = next((x for w, x in _TEMPERATURA.items() if re.search(rf"\b{w}", ka)), None)
    if tde and ta and ("grado" in kde + ka or len(kde) > 1):
        r = _temp(v, tde, ta)
        nombres = {"c": "grados Celsius", "f": "grados Fahrenheit", "k": "kelvin"}
        return f"{_numero_bonito(v)} {nombres[tde]} son {_numero_bonito(round(r, 1))} {nombres[ta]}."
    mde = next((c for w, c in sorted(_MONEDAS.items(), key=lambda x: -len(x[0])) if re.search(rf"\b{w}\b", kde)), None)
    ma = next((c for w, c in sorted(_MONEDAS.items(), key=lambda x: -len(x[0])) if re.search(rf"\b{w}\b", ka)), None)
    if mde and ma:
        return _moneda(v, mde, ma)
    ude, ua = _unidad(de), _unidad(a)
    if not ude or not ua:
        raise ErrorHabilidad(f"No conozco «{de if not ude else a}». Sé de longitud, peso, volumen, tiempo, datos, "
                             "velocidad, temperatura y monedas.")
    (mag1, f1), (mag2, f2) = _UNIDADES[ude], _UNIDADES[ua]
    if mag1 != mag2:
        raise ErrorHabilidad(f"No se puede pasar de {de} a {a}: miden cosas distintas.")
    r = v * f1 / f2
    return f"{_numero_bonito(v)} {de.strip()} son {_numero_bonito(round(r, 4) if abs(r) < 1e6 else round(r))} {a.strip()}."


def _moneda(v, de, a):
    """Con internet, y solo cuando se pide: tipos de cambio de open.er-api.com (gratis, sin cuenta)."""
    try:
        with urllib.request.urlopen(f"https://open.er-api.com/v6/latest/{de}", timeout=10) as r:
            datos = json.load(r)
        tasa = datos["rates"][a]
    except Exception:
        raise ErrorHabilidad("No pude consultar el cambio de moneda (hace falta internet).") from None
    nota = " (cambio oficial; en Cuba el informal suele ser otro)" if "CUP" in (de, a) else ""
    return f"{_numero_bonito(v)} {de} son unos {_numero_bonito(round(v * tasa, 2))} {a}{nota}."


# --- notas ------------------------------------------------------------------------------------------------

def ruta_notas(ctx):
    from .equipo import carpetas_usuario
    docs = carpetas_usuario(os.path.expanduser("~")).get("documentos") or os.path.expanduser("~/Documentos")
    return ctx.memoria.ajuste("notas") or os.path.join(docs, "Notas de ARIS.md")


@habilidad("nota", "apuntar algo en tus notas", "apunta en mis notas comprar café", requiere=True, accion=True)
def nota(ctx, texto):
    ruta = ruta_notas(ctx)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    nueva = not os.path.isfile(ruta)
    with open(ruta, "a", encoding="utf-8") as f:
        if nueva:
            f.write("# Notas de ARIS\n\n")
        f.write(f"- {datetime.now().strftime('%d/%m/%Y %H:%M')} — {texto.strip()}\n")
    return variar(ctx, ["Apuntado en tus notas.", "Anotado.", "Hecho, está en tus notas."])


@habilidad("notas_leer", "leerte tus notas", "léeme mis notas")
def notas_leer(ctx, n=None):
    ruta = ruta_notas(ctx)
    try:
        lineas = [l[2:].strip() for l in open(ruta, encoding="utf-8") if l.startswith("- ")]
    except OSError:
        lineas = []
    if not lineas:
        return "Tus notas están vacías. Di «apunta en mis notas …»."
    ultimas = lineas[-10:]
    texto = "Tus últimas notas:\n" + "\n".join(f"- {l}" for l in reversed(ultimas)) + f"\n(Están en {ruta}.)"
    voz = "Tus últimas notas: " + ". ".join(l.split(" — ", 1)[-1] for l in reversed(ultimas[-5:])) + "."
    return Respuesta(texto, voz=voz)


# --- recordatorios: borrar y cambiar --------------------------------------------------------------------

def _recordatorio_de(ctx, que):
    rs = ctx.memoria.recordatorios()
    if not rs:
        raise ErrorHabilidad("No tienes recordatorios.")
    k = plano(que or "").lower().strip()
    k = re.sub(r"^(?:el |la |los |de |del |que |para )+", "", k)
    if k in ("", "ultimo", "el ultimo", "eso"):
        return [max(rs, key=lambda r: r["id"])]
    if k in ("todos", "todo"):
        return rs
    if k.isdigit() or k in ("primero", "segundo", "tercero"):
        i = {"primero": 1, "segundo": 2, "tercero": 3}.get(k) or int(k)
        if 1 <= i <= len(rs):
            return [rs[i - 1]]
    hallados = [r for r in rs if all(w in plano(r["texto"]).lower() for w in k.split() if len(w) > 2)]
    if not hallados:
        raise ErrorHabilidad(f"No tengo ningún recordatorio de «{que}». Di «qué recordatorios tengo».")
    return hallados


@habilidad("recordatorio_borrar", "borrar un recordatorio", "borra el recordatorio de llamar a Ana", accion=True)
def recordatorio_borrar(ctx, que=None):
    rs = _recordatorio_de(ctx, que)
    if len(rs) > 1 and plano(que or "").lower().strip() not in ("todos", "todo"):
        return "Hay varios:\n" + "\n".join(f"- {r['texto']}" for r in rs) + "\nDime cuál con más palabras."
    for r in rs:
        ctx.memoria.recordatorio_borrar(r["id"])
    if len(rs) > 1:
        return f"He borrado tus {len(rs)} recordatorios."
    return f"Borrado: «{rs[0]['texto']}»."


@habilidad("recordatorio_cambiar", "cambiar la hora de un recordatorio", "cambia el recordatorio de Ana a las 6",
           requiere=True, accion=True)
def recordatorio_cambiar(ctx, cuando, que=None):
    rs = _recordatorio_de(ctx, que)
    if len(rs) > 1:
        return "Hay varios:\n" + "\n".join(f"- {r['texto']}" for r in rs) + "\nDime cuál con más palabras."
    r = parse_cuando(cuando)
    if not r:
        raise ErrorHabilidad("¿A qué hora? Por ejemplo: «a las 6 de la tarde» o «en 20 minutos».")
    nueva = r[0]
    ctx.memoria.recordatorio_borrar(rs[0]["id"])
    ctx.memoria.recordatorio_crear(nueva.timestamp(), rs[0]["texto"])
    return f"Cambiado: «{rs[0]['texto']}», ahora {cuando_legible(nueva)}."
