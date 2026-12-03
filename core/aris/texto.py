"""Limpieza de texto, números en palabras y expresiones de tiempo en español."""
import re
import unicodedata
from datetime import datetime, timedelta


def plano(s):
    """Quita acentos carácter a carácter: el resultado mide lo mismo que la entrada,
    así que las posiciones de una coincidencia sirven para cortar el texto original."""
    out = []
    for c in s:
        d = unicodedata.normalize("NFD", c)
        if len(d) > 1 and all(unicodedata.category(x) == "Mn" for x in d[1:]):
            out.append(d[0])
        else:
            out.append(c)
    return "".join(out)


def clave(s):
    """Forma canónica para comparar frases."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", plano(s).lower())).strip()


def limpiar(texto):
    """Normaliza lo oído o escrito: sin signos, sin la palabra de activación ni 'por favor'."""
    t = unicodedata.normalize("NFC", texto or "")
    t = re.sub(r"[¿?¡!]", "", t)
    t = re.sub(r"\s+", " ", t).strip().rstrip(".,;:").strip()
    m = re.match(r"(?i)(?:(?:oye|hey|ok) )?aris\b[, ]*", plano(t))
    if m:
        t = t[m.end():]
    m = re.match(r"(?i)por favor[, ]*", plano(t))
    if m:
        t = t[m.end():]
    m = re.search(r"(?i)[, ]*por favor$", plano(t))
    if m:
        t = t[:m.start()]
    # «tus tareas pendientes, aris»: mi nombre al final también es solo para llamarme (antes «las tuyas aris» era un saludo)
    m = re.search(r"(?i)(?<=\w)[, ]+aris$", plano(t))
    if m and not re.fullmatch(r"(?i)(?:hola|hey|oye|buenas|buenos dias|buenas tardes|buenas noches|adios|gracias|ok)",
                              plano(t[:m.start()]).strip()):
        t = t[:m.start()]
    t = re.sub(r"(?i)^haber\b", "a ver", t)            # «haber aris» se escribe rápido por «a ver, ARIS»
    return normalizar_habla(t.strip())


# --- la forma de hablar del usuario --------------------------------------------
# Abreviaturas de chat y erratas frecuentes, palabra por palabra (sin acentos, en minúsculas).
_ABREVIATURAS = {
    "q": "que", "k": "que", "ke": "que", "qe": "que", "xq": "porque", "pq": "porque",
    "porq": "porque", "xk": "porque", "pa": "para", "tb": "también", "tmb": "también",
    "tbn": "también", "dnd": "dónde", "dnde": "dónde", "nose": "no sé", "aver": "a ver",
    "ola": "hola", "holi": "hola", "wenas": "buenas", "weno": "bueno", "salu2": "saludos",
    "toy": "estoy", "ta": "está", "tas": "estás", "porfa": "", "porfis": "", "plis": "",
    "pls": "", "please": "", "xfa": "", "xfavor": "", "winows": "windows",
}
# Muletillas al principio de la frase: se quitan si detrás queda algo.
_MULETILLA = re.compile(
    r"(?i)^(?:(?:ya|dale|bueno|oye|a ver|eh|pues|entonces|vale|okey|ok|venga|"
    r"(?:si|no)(?:,? (?:si|no))+(?!,? (?:era|es)\b)|ahora),? )+(?=\S)")
# Peticiones educadas o indirectas -> orden directa: «puedes abrir», «me abres», «quiero que abras».
_VERBOS = {   # imperativo: (infinitivo, presente tú, subjuntivo tú)
    "abre": ("abrir", "abres", "abras"), "cierra": ("cerrar", "cierras", "cierres"),
    "busca": ("buscar", "buscas", "busques"), "borra": ("borrar", "borras", "borres"),
    "elimina": ("eliminar", "eliminas", "elimines"), "crea": ("crear", "creas", "crees"),
    "lee": ("leer", "lees", "leas"), "resume": ("resumir", "resumes", "resumas"),
    "explica": ("explicar", "explicas", "expliques"), "sube": ("subir", "subes", "subas"),
    "baja": ("bajar", "bajas", "bajes"), "pon": ("poner", "pones", "pongas"),
    "anota": ("anotar", "anotas", "anotes"), "apunta": ("apuntar", "apuntas", "apuntes"),
    "recuerda": ("recordar", "recuerdas", "recuerdes"), "busca en": ("buscar en", "buscas en", "busques en"),
    "inicia": ("iniciar", "inicias", "inicies"), "lanza": ("lanzar", "lanzas", "lances"),
    "ejecuta": ("ejecutar", "ejecutas", "ejecutes"), "actualiza": ("actualizar", "actualizas", "actualices"),
    "olvida": ("olvidar", "olvidas", "olvides"), "repasa": ("repasar", "repasas", "repases"),
    "silencia": ("silenciar", "silencias", "silencies"), "vacia": ("vaciar", "vacias", "vacies"),
    "limpia": ("limpiar", "limpias", "limpies"), "muestra": ("mostrar", "muestras", "muestres"),
    "aprueba": ("aprobar", "apruebas", "apruebes"), "rechaza": ("rechazar", "rechazas", "rechaces"),
    "dime": ("decirme", "me dices", "me digas"), "calla": ("callarte", "te callas", "te calles"),
    "entra": ("entrar", "entras", "entres"), "abre la": ("abrir la", "abres la", "abras la"),
}
_A_IMPERATIVO = {}
for _imp, _formas in _VERBOS.items():
    for _f in _formas:
        _A_IMPERATIVO[_f] = _imp
    _A_IMPERATIVO[_imp] = _imp
_A_IMPERATIVO.update({"decir": "dime", "dices": "dime", "digas": "dime", "callate": "callate",
                      "abreme": "abre", "cierrame": "cierra", "buscame": "busca", "borrame": "borra",
                      "subeme": "sube", "bajame": "baja", "explicame": "explícame",
                      "dame": "dime" })
_CLITICOS = {"abreme": "abre", "cierrame": "cierra", "buscame": "busca", "borrame": "borra",
             "subeme": "sube", "bajame": "baja", "eliminame": "elimina", "lanzame": "lanza",
             "iniciame": "inicia", "ejecutame": "ejecuta"}
_FORMAS = "|".join(sorted((re.escape(k) for k in _A_IMPERATIVO), key=len, reverse=True))
_CORTESIA = re.compile(
    rf"(?i)^(?:(?:me |tu )?(?:puedes|podrias|podras|quieres|pudieras|serias capaz de|sabes)(?: me)? |"
    rf"(?:quiero|necesito|me gustaria|quisiera|te pido) que (?:me )?|"
    rf"(?:me )?(?:ayudas|ayudame) a |(?:tienes|hay) que |me )"
    rf"(?P<v>{_FORMAS})\b")
# Primera palabra con una errata de una letra: se corrige solo hacia estas órdenes.
_ORDENES = ["abre", "abrelo", "abrela", "cierra", "cierralo", "cierrala", "busca", "borra",
            "elimina", "recuerda", "recuerdame", "anota", "apunta", "crea", "resume", "resumeme",
            "explica", "explicame", "define", "sube", "baja", "dime", "lee", "leelo", "leeme",
            "sigue", "olvida", "aprueba", "rechaza", "actualiza", "anade", "anadelo", "agrega",
            "preguntame", "examiname", "repasa", "callate", "silencio", "silencia", "hola",
            "gracias", "ayuda", "ayudame", "abreme", "vacia", "limpia", "muestrame", "inicia",
            "ejecuta", "busca", "entra", "detente", "basta", "adios", "cuando", "olvida"]


def _distancia1(a, b):
    """¿Están a una errata (cambio, falta, sobra o trueque de letras) de distancia?"""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        dif = [i for i in range(len(a)) if a[i] != b[i]]
        return len(dif) == 1 or (len(dif) == 2 and dif[1] == dif[0] + 1
                                 and a[dif[0]] == b[dif[1]] and a[dif[1]] == b[dif[0]])
    corta, larga = sorted((a, b), key=len)
    return any(larga[:i] + larga[i + 1:] == corta for i in range(len(larga)))


_CONOCIDAS = set()       # palabras que ARIS ya entiende: no se «corrigen»


def registrar_vocabulario(palabras):
    _CONOCIDAS.update(plano(p).lower() for p in palabras)


def _corregir_primera(t):
    m = re.match(r"(\w+)(.*)", t, re.S)
    if not m:
        return t
    w = plano(m.group(1)).lower()
    if len(w) < 4 or w in _CONOCIDAS or w in _ORDENES:
        return t
    for o in _ORDENES:
        if _distancia1(w, o):
            return o + m.group(2)
    return t


def normalizar_habla(t):
    """Lleva una frase escrita «como se habla» a la forma que entienden los patrones."""
    if not t:
        return t
    palabras = []
    for w in t.split(" "):
        if "/" in w or "." in w or any(c.isdigit() for c in w):
            palabras.append(w)            # rutas, archivos y números, tal cual
            continue
        # letras estiradas: «holaaa» -> «hola», «holaa» -> «hola»
        w = re.sub(r"([^\W\d_])\1{2,}", r"\1", w)
        w = re.sub(r"([aoAO])\1$", r"\1", w)
        r = _ABREVIATURAS.get(plano(w).lower().strip(","))
        palabras.append(w if r is None else r)
    t = re.sub(r"\s+", " ", " ".join(palabras)).strip(" ,")
    for _ in range(2):
        m = _MULETILLA.match(plano(t))
        if m and m.end() < len(t):
            t = t[m.end():]
        m = _CORTESIA.match(plano(t))
        if m:
            t = _A_IMPERATIVO[m["v"].lower()] + t[m.end():]
    m = re.match(r"(\w+)\b", plano(t))
    if m and m.group(1).lower() in _CLITICOS:     # «ábreme firefox» -> «abre firefox»
        t = _CLITICOS[m.group(1).lower()] + t[m.end():]
    t = _corregir_primera(t)
    return t.strip(" ,")


_NUM = {
    "cero": 0, "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5,
    "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12,
    "trece": 13, "catorce": 14, "quince": 15, "dieciseis": 16, "diecisiete": 17,
    "dieciocho": 18, "diecinueve": 19, "veinte": 20, "veintiun": 21, "veintiuno": 21,
    "veintiuna": 21, "veintidos": 22, "veintitres": 23, "veinticuatro": 24,
    "veinticinco": 25, "veintiseis": 26, "veintisiete": 27, "veintiocho": 28,
    "veintinueve": 29, "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60,
    "setenta": 70, "ochenta": 80, "noventa": 90, "cien": 100,
}
_PAL = "|".join(sorted(_NUM, key=len, reverse=True))
NUM1 = rf"(?:\d+|{_PAL})"                               # un solo número
NUM = rf"(?:\d+|(?:{_PAL})(?: y (?:{_PAL}))?)"          # admite "treinta y cinco"


def a_numero(s):
    s = plano(str(s)).lower().strip()
    if s.isdigit():
        return int(s)
    try:
        return sum(_NUM[p.strip()] for p in s.split(" y "))
    except KeyError:
        raise ValueError(f"no es un número: {s}") from None


_UNIDAD = {"segundo": 1, "minuto": 60, "hora": 3600, "dia": 86400}
_RE_EN = re.compile(
    rf"\b(?:en|dentro de) (?P<n>{NUM}|media) (?P<u>segundo|minuto|hora|dia)s?\b")
_RE_A_LAS = re.compile(
    rf"\b(?P<man>manana )?a las? (?P<h>{NUM1})"
    rf"(?:(?::| y | con )(?P<mi>\d{{1,2}}|media|cuarto|{NUM}))?"
    rf"(?: (?:de|por) la (?P<p>manana|tarde|noche))?\b")


def parse_cuando(texto, ahora=None):
    """Busca 'en 10 minutos', 'a las 5 y media de la tarde', 'mañana a las 9'...
    Devuelve (datetime, texto_sin_la_expresión) o None."""
    ahora = ahora or datetime.now()
    p = plano(texto).lower()
    m = _RE_EN.search(p)
    if m:
        n = 0.5 if m["n"] == "media" else a_numero(m["n"])
        cuando = ahora + timedelta(seconds=n * _UNIDAD[m["u"]])
    else:
        m = _RE_A_LAS.search(p)
        if not m:
            return None
        h = a_numero(m["h"])
        mi = m["mi"]
        mi = 0 if mi is None else 30 if mi == "media" else 15 if mi == "cuarto" else a_numero(mi)
        if h > 23 or mi > 59:
            return None
        if m["p"] in ("tarde", "noche") and h < 12:
            h += 12
        base = ahora.replace(hour=h, minute=mi, second=0, microsecond=0)
        if m["man"]:
            cuando = base + timedelta(days=1)
        elif base > ahora:
            cuando = base
        elif not m["p"] and h < 12 and base + timedelta(hours=12) > ahora:
            cuando = base + timedelta(hours=12)     # "a las 5" dicho a las 14:00 = 17:00
        else:
            cuando = base + timedelta(days=1)
    resto = (texto[:m.start()] + " " + texto[m.end():]).strip()
    resto = re.sub(r"\s+", " ", resto)
    resto = re.sub(r"(?i)^(que|de) ", "", resto).strip(" ,")
    return cuando, resto


DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]


def fecha_larga(d):
    return f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]} de {d.year}"


def cuando_legible(d, ahora=None):
    ahora = ahora or datetime.now()
    hora = f"{d.hour}:{d.minute:02d}"
    dias = (d.date() - ahora.date()).days
    if dias == 0:
        return f"hoy a las {hora}"
    if dias == 1:
        return f"mañana a las {hora}"
    return f"el {d.day} de {MESES[d.month - 1]} a las {hora}"


# --- de tu boca a la mía: lo que me dijiste, contado por mí ---------------------------------------
# «mi perro se llama Toby» → «tu perro se llama Toby»; «hazlo con tu voz» → «hazlo con mi voz».
# Se cambia todo a la vez (si no, «mi → tu» y luego «tu → mi» se desharían).
_PERSONA = {
    "mi": "tu", "mis": "tus", "me": "te", "yo": "tú", "conmigo": "contigo", "mio": "tuyo", "mia": "tuya",
    "mios": "tuyos", "mias": "tuyas", "tu": "mi", "tus": "mis", "te": "me", "contigo": "conmigo", "tuyo": "mío",
    "tuya": "mía", "ti": "mí",
    "soy": "eres", "estoy": "estás", "tengo": "tienes", "vivo": "vives", "trabajo": "trabajas", "estudio": "estudias",
    "quiero": "quieres", "puedo": "puedes", "se": "sé", "llamo": "llamas", "voy": "vas", "hago": "haces",
    "dije": "dijiste", "pregunte": "preguntaste", "pedi": "pediste", "hice": "hiciste", "conte": "contaste",
    "necesito": "necesitas", "prefiero": "prefieres", "gusto": "gustas", "eres": "soy", "estas": "estoy",
    "tienes": "tengo", "dijiste": "dije", "sabes": "sé", "puedes": "puedo", "quieres": "quiero", "haces": "hago", "he": "has", "has": "he", "estaba": "estabas",
}
# Palabras que solo se cambian si no hay acento que las distinga de otra («tú» pronombre / «tu» posesivo, «sé»).
_NO_TOCAR_SI_ACENTO = {"se"}


# Tras «mi» sin acento: si no sigue un nombre («de mi», «de mi, y…», «para mi que…»), era el pronombre «mí».
_ES_PRONOMBRE = re.compile(r"^\s*(?:$|[,.;:?!)»]|(?:y|o|pero|que|porque|tambien|también|mismo|misma)\b)", re.I)


def a_tu(texto):
    """Pasa a segunda persona lo que dijiste en primera (y al revés lo que dijiste de mí)."""
    if not texto:
        return texto

    def cambiar(m):
        w = m.group(0)
        base = plano(w).lower()
        if base in _NO_TOCAR_SI_ACENTO and w.lower() != base:
            return w
        if w.lower() == "tú":                      # «tú» (sujeto) → «yo»
            nuevo = "yo"
        elif w.lower() == "mí" or (base == "mi" and _ES_PRONOMBRE.match(m.string[m.end():])):
            nuevo = "ti"                           # «de mí», «sabes de mi?» → «de ti» (no «de tu»)
        else:
            nuevo = _PERSONA.get(base)
        if nuevo is None or base == "se":          # «se» casi siempre es el pronombre: «se llama»
            return w
        return nuevo[:1].upper() + nuevo[1:] if w[:1].isupper() else nuevo
    return re.sub(r"\w+", cambiar, texto)


# --- sin sugerir órdenes (pedido de Fabián, 3 dic) --------------------------------------------------
# ARIS no le dice a Fabián qué comandos usar («Di «léelo»…», «Prueba así: «…»»). Si tiene algo útil que ofrecer,
# lo pregunta con una oferta concreta («¿Quieres que te haga un archivo .py con estos ejemplos?») y lo hace si dice sí.
_ORDEN_CITADA = re.compile(
    r"(?i)\b(?:di|dime|dímelo|dimelo|prueba|pruébalo|pregúntame|preguntame|pídeme|pideme|pídemelo|escribe|escríbeme"
    r"|usa|puedes decir(?:me)?|dile|repítemelo|repitemelo|enséñamelo|ensenamelo|cuéntamelo|cuentamelo|vuelve a pedír?melo"
    r"|me lo dices|me dices|dímelo así)\b[^«\n]*«")
_SEGURIDAD = re.compile(r"(?i)«(?:aprueba|rechaza)\b")          # aprobar acciones peligrosas: eso sí se dice
_FRASE = re.compile(r"(?:[^.!?\n«]|«[^»\n]*»)*(?:[.!?]+|$)")      # lo que va entre «» no corta la frase


def quitar_sugerencias(texto):
    """Quita las frases que te dicen qué orden usar. Si no queda nada, devuelve None."""
    if not texto:
        return texto
    lineas = []
    for linea in str(texto).split("\n"):
        if linea.lstrip().startswith(("```", "    ", "\t")) or not _ORDEN_CITADA.search(linea):
            lineas.append(linea)
            continue
        linea = re.sub(r"\s*\([^()]*«[^()]*\)", lambda m: "" if _ORDEN_CITADA.search(m.group(0)) else m.group(0), linea)
        frases = [f for f in _FRASE.findall(linea) if f.strip()]
        quedan = [f for f in frases if not _ORDEN_CITADA.search(f) or _SEGURIDAD.search(f)]
        lineas.append("".join(quedan).strip() if quedan else None)
    salida, en_codigo = [], False
    for linea in lineas:
        if linea is None:
            continue
        if linea.lstrip().startswith("```"):
            en_codigo = not en_codigo
        salida.append(linea)
    t = re.sub(r"\n{3,}", "\n\n", "\n".join(salida)).strip()
    return t or None
