"""Gramática española mínima para que ARIS redacte: singular y plural, género, artículos y concordancia."""
from .texto import clave, plano

_FEM_E = {"clase", "variable", "clave", "base", "red", "parte", "fuente", "llave", "imagen", "frase", "suerte", "noche",
          "gente", "calle", "nube", "torre", "serie", "especie", "superficie", "sal", "piel", "ley", "luz", "voz",
          "cruz", "raiz", "nariz", "vez", "tos", "mente", "muerte", "sangre", "hambre", "costumbre", "lumbre"}
_MASC_A = {"problema", "programa", "sistema", "esquema", "tema", "idioma", "dia", "mapa", "clima", "planeta",
           "lema", "dilema", "teorema", "diagrama", "algoritmo", "codigo", "poema", "sofa", "cometa", "fantasma"}
PALABRAS_CLAVE = {"for", "while", "if", "else", "elif", "def", "return", "class", "try", "except", "import", "lambda",
                  "break", "continue", "with", "yield", "switch", "do", "foreach", "finally", "raise", "pass"}
_BUCLES = {"for", "while", "do", "foreach"}
# Palabras que envuelven a un concepto: «bucle for» y «sentencia for» son el «for».
ENVOLTORIOS = {"bucle", "sentencia", "instruccion", "ciclo", "funcion", "metodo", "clase", "tipo", "comando", "objeto",
               "operador", "estructura", "palabra", "orden"}


def singular(w):
    p = plano(w).lower()
    if len(p) <= 3 or not p.endswith("s") or p.endswith(("is", "us")) or p in PALABRAS_CLAVE:
        return w
    if p.endswith("ces"):
        return w[:-3] + "z"
    if p.endswith("iones"):
        return w[:-5] + "ión"
    if p.endswith("es") and p[-3] in "rlndjy" and p[-4] in "aeiou":
        return w[:-2]                                   # colores → color; pero bucles → bucle
    return w[:-1]


def plural(w):
    p = plano(w).lower()
    if p in PALABRAS_CLAVE or (p.endswith("s") and singular(w) != w):
        return w
    if p.endswith("ion"):
        return w[:-3] + "iones"
    if p.endswith("z"):
        return w[:-1] + "ces"
    if p[-1] in "aeiou":
        return w + "s"
    return w + "es"


def genero(sustantivo):
    p = plano(sustantivo.split()[0]).lower()
    p = plano(singular(p)).lower()
    if p in _FEM_E:
        return "f"
    if p in _MASC_A or p in PALABRAS_CLAVE:
        return "m"
    if p.endswith(("a", "cion", "sion", "dad", "tad", "tud", "umbre", "ie")):
        return "f"
    return "m"


def grupo(concepto, pl=False):
    """«cadena de caracteres» en plural → «cadenas de caracteres» (cambia la primera palabra)."""
    partes = concepto.split()
    partes[0] = plural(singular(partes[0])) if pl else singular(partes[0])
    return " ".join(partes)


def articulo(concepto, pl=False, definido=True):
    g = genero(concepto)
    if definido:
        return {("m", False): "el", ("f", False): "la", ("m", True): "los", ("f", True): "las"}[(g, pl)]
    return {("m", False): "un", ("f", False): "una", ("m", True): "unos", ("f", True): "unas"}[(g, pl)]


def con_articulo(concepto, pl=False, definido=True):
    c = concepto
    if c.lower() in PALABRAS_CLAVE:                      # «while» → «el bucle while», «if» → «la sentencia if»
        c = ("bucle " if c.lower() in _BUCLES else "sentencia ") + c
    return f"{articulo(c, pl, definido)} {grupo(c, pl)}"


def concordar(adj, g, pl):
    base = singular(adj)
    if plano(base).lower().endswith(("o", "a")):
        base = base[:-1] + ("a" if g == "f" else "o")
    return plural(base) if pl else base


def mayuscula(t):
    return t[:1].upper() + t[1:] if t else t


def _adj_base(adj):
    """Forma para comparar adjetivos: singular, masculino, sin tildes."""
    return clave(concordar(adj, "m", False))


def opuestos(a, b):
    a, b = _adj_base(a), _adj_base(b)
    for x, y in ((a, b), (b, a)):
        if any(y == pre + x for pre in ("in", "im", "des", "ir", "i")):
            return True
    return False
