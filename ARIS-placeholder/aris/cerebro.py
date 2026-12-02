"""Cerebro neuronal de ARIS: tres redes pequeñas (red.py) entrenadas en el propio PC. No es un LLM:
no inventa texto, decide.

1. **Intenciones.** Aprende de los ejemplos de órdenes, de lo que le enseñas y de miles de frases que
   NO son órdenes (tus libros y charla). Se combina con el clasificador de siempre (vecino más
   cercano): si los dos coinciden, ARIS gana confianza; si la red ve que la frase no es una orden,
   impide que se dispare una al azar («creo que me falta un punto y coma» ya no es «qué hay pendiente»).
2. **Etiquetador.** Marca palabra a palabra qué parte de la frase es el dato de la orden
   («me abres el vscode porfa» → «vscode»), para no tener que preguntarlo.
3. **Redactor.** Aprende de tus libros qué conector une dos frases («Por ejemplo», «Sin embargo»,
   «Además», «Por lo tanto»…) o si no hace falta ninguno; así las respuestas compuestas con frases
   de los libros se leen como un texto y no como frases sueltas.

Los pesos se guardan en A.R.I.S/datos/cerebro/ y se reentrenan solos cuando cambian sus datos.
"""
import hashlib
import json
import logging
import os
import random
import re
import threading

import numpy as np

from . import config
from .intenciones import Clasificador
from .red import Red, rasgo
from .texto import plano

log = logging.getLogger("aris")
DIM = 1 << 16
NADA = "__nada__"
VERSION = 1
_memoria_proceso = {}           # redes ya entrenadas en este proceso (los tests crean muchos núcleos)


def _palabras(texto):
    return re.findall(r"[a-z0-9ñ_/.+#~-]+", plano(texto).lower())


def rasgos_frase(texto):
    """Palabras, parejas de palabras y trozos de 3 letras (aguantan erratas y conjugaciones)."""
    ws = _palabras(texto)
    r = [f"w:{w}" for w in ws] + [f"b:{a}_{b}" for a, b in zip(ws, ws[1:])]
    for w in ws:
        t = f"<{w}>"
        r += [f"c:{t[i:i + 3]}" for i in range(len(t) - 2)]
    if not ws:
        r.append("vacia")
    return [rasgo(x, DIM) for x in r]


def _huella(*partes):
    return hashlib.sha1(json.dumps([VERSION, *partes], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def _con_cache(nombre, huella, carpeta, entrenar):
    """La red guardada si sus datos no han cambiado; si no, la entrena y la guarda."""
    clave = (nombre, huella)
    if clave in _memoria_proceso:
        return _memoria_proceso[clave]
    ruta = os.path.join(carpeta, f"{nombre}.npz") if carpeta else None
    if ruta and os.path.isfile(ruta):
        try:
            red, extra = Red.cargar(ruta)
            if extra.get("huella") == huella:
                _memoria_proceso[clave] = (red, extra)
                return red, extra
        except Exception:
            log.warning("no pude leer %s; la vuelvo a entrenar", ruta)
    red, extra = entrenar()
    extra["huella"] = huella
    if ruta:
        try:
            os.makedirs(carpeta, exist_ok=True)
            red.guardar(ruta[:-4], **extra)
        except OSError:
            log.warning("no pude guardar %s", ruta)
    _memoria_proceso[clave] = (red, extra)
    return red, extra


# --- aumentar datos: otras formas de decir lo mismo -----------------------------------------------

_ANTES = ["", "", "", "aris ", "oye ", "oye aris ", "porfa ", "por favor ", "puedes ", "podrias ", "me puedes ",
          "quiero que ", "necesito que ", "a ver ", "bueno ", "ey ", "dale "]
_DESPUES = ["", "", "", " porfa", " por favor", " aris", " ya", " plis", " anda", " rapido", " ahora"]


def _errata(w, rng):
    if len(w) < 4:
        return w
    i = rng.randrange(1, len(w) - 1)
    op = rng.random()
    if op < 0.4:
        return w[:i] + w[i + 1:]                         # se come una letra
    if op < 0.7:
        return w[:i] + w[i + 1] + w[i] + w[i + 2:]       # cambia dos de orden
    return w[:i] + w[i] + w[i:]                          # repite una


def variantes(frase, n, rng):
    ws = frase.split()
    salida = [frase]
    for _ in range(n):
        v = list(ws)
        if len(v) >= 3 and rng.random() < 0.2:
            del v[rng.randrange(len(v))]
        if v and rng.random() < 0.35:
            j = rng.randrange(len(v))
            v[j] = _errata(v[j], rng)
        salida.append((rng.choice(_ANTES) + " ".join(v) + rng.choice(_DESPUES)).strip())
    return salida


# Frases que no son órdenes: cuentas cosas, opinas, charlas. Sin ellas, la red solo sabría elegir
# entre órdenes, y cualquier frase acabaría en alguna.
NO_ORDENES = """
creo que me falta un punto y coma
me falta un punto y coma en la linea 20
el error estaba en el bucle
ya arregle el error del login
hoy estoy cansado
hoy estoy muy cansado de programar
estoy contento porque me salio el programa
estoy aburrido
estoy un poco triste hoy
me duele la cabeza
tengo sueño
tengo hambre
mañana tengo examen de bases de datos
el examen me salio bien
el profesor nos mando un proyecto nuevo
mi proyecto de la universidad va bien
me costo mucho entender los punteros
hoy aprendi a usar git rebase
hoy aprendi algo nuevo de python
python me parece mas facil que c++
php no me gusta mucho
me gusta mas programar de noche
el codigo compila pero no hace lo que quiero
creo que el problema es la conexion a la base de datos
la funcion devuelve none y no se por que
anoche no dormi bien
voy a tomar un cafe
ahora vuelvo
estaba pensando en hacer una pagina web
quiero aprender inteligencia artificial algun dia
mi hermano tambien programa
el portatil esta un poco lento hoy
llovio todo el dia
hace mucho calor
que buen dia hace
eso no es lo que te pedi
no era eso
eso esta mal
casi lo tengo
ya casi termino la practica
me quede atascado con la recursion
la recursion es dificil
los arrays empiezan en cero
el compilador me da un warning raro
termine la tarea de php
tengo que entregar la practica el viernes
mi novia dice que programo demasiado
el lunes empiezo las clases
me encanta este tema
que interesante
no lo sabia
ah vale ya entiendo
tiene sentido
pues no se
quiza mañana
puede ser
la verdad es que si
la verdad es que no
mi nombre es carlos
me llamo carlos
yo soy de cuba
vivo en la habana
estudio informatica
trabajo como programador
tengo veinte años
mi color favorito es el azul
mi lenguaje favorito es python
el otro dia vi un video de linux
linux es mejor que windows para programar
uso visual studio code para todo
la terminal me da miedo a veces
git es muy util
hice un commit sin querer en main
creo que borre una rama sin querer
el servidor se cayo otra vez
la base de datos tiene tres tablas
el formulario no envia los datos
el boton no hace nada cuando lo pulso
la pagina se ve rara en el movil
""".strip().splitlines()


def galimatias(n, rng):
    """Ristras sin sentido («blablabla zzz», «asdf qwer»): tampoco son órdenes."""
    silabas = ["bla", "ja", "je", "zz", "mm", "eh", "xd", "asd", "qwe", "lol", "ña", "pff", "tra", "lala", "tu",
               "ke", "plu", "xy", "gh", "uf", "ah", "oh", "brr", "tic", "toc"]
    salida = ["blablabla", "bla bla bla", "blablabla z", "bla bla", "jajaja", "jejeje", "jaja", "xd", "zzz", "mmm",
              "asdf", "asdfgh", "qwerty", "hmm", "ehh", "uff", "ajam", "pff", "lalala", "tralala"] * 3
    for _ in range(n):
        palabras = ["".join(rng.choice(silabas) for _ in range(rng.randint(1, 4))) for _ in range(rng.randint(1, 3))]
        if rng.random() < 0.4:                       # letras sueltas: «blablabla z»
            palabras.insert(rng.randint(0, len(palabras)), rng.choice("abcdefghijklmnopqrstuvwxyz"))
        salida.append(" ".join(palabras))
    return salida


def _frases_de_libros(biblioteca, n=1500, semilla=0):
    """Frases sueltas de tus libros: ejemplos de lo que NO es una orden."""
    if not biblioteca:
        return []
    try:
        with biblioteca._lock:
            filas = biblioteca._db.execute("SELECT texto FROM fragmentos ORDER BY id").fetchall()
    except Exception:
        return []
    rng = random.Random(semilla)
    rng.shuffle(filas)
    salida = []
    for (texto,) in filas:
        for f in re.split(r"(?<=[.!?])\s+", texto):
            ws = f.split()
            if 4 <= len(ws) <= 22 and not re.search(r"[{}=<>;]|\.\.\.", f) and not f.rstrip().endswith("?"):
                salida.append(f.strip())
                break
        if len(salida) >= n:
            break
    return salida


# --- 1. intenciones ----------------------------------------------------------------------------------

class Cerebro(Clasificador):
    """El clasificador de siempre más una red neuronal que decide con él."""

    def __init__(self, sentido=None, carpeta=None, biblioteca=None):
        super().__init__(sentido)
        self.carpeta = carpeta
        self.biblioteca = biblioteca
        self.red = None
        self.etiquetas = []

    def entrenar(self, pares):
        pares = list(pares)
        super().entrenar(pares)
        libros = _frases_de_libros(self.biblioteca)
        huella = _huella(sorted(pares), libros, NO_ORDENES)

        def entrenar():
            rng = random.Random(0)
            etiquetas = sorted({e for _, e in pares}) + [NADA]
            idx = {e: i for i, e in enumerate(etiquetas)}
            X, y = [], []
            for frase, e in pares:
                for v in variantes(plano(frase).lower(), 14, rng):
                    X.append(rasgos_frase(v))
                    y.append(idx[e])
            for f in NO_ORDENES:
                for v in variantes(f, 3, rng):
                    X.append(rasgos_frase(v))
                    y.append(idx[NADA])
            for f in libros + galimatias(300, rng):
                X.append(rasgos_frase(f))
                y.append(idx[NADA])
            cuenta = np.bincount(y, minlength=len(etiquetas)).astype(float)
            pesos = (cuenta.sum() / (len(etiquetas) * np.maximum(cuenta, 1))) ** 0.5
            red = Red(len(etiquetas), dim=DIM).entrenar(X, y, epocas=10, pesos=pesos)
            log.info("cerebro: red de intenciones entrenada con %d frases y %d etiquetas", len(X), len(etiquetas))
            return red, {"etiquetas": etiquetas}

        self.red, extra = _con_cache("intenciones", huella, self.carpeta, entrenar)
        self.etiquetas = extra["etiquetas"]

    def opinion(self, texto):
        """(etiqueta, probabilidad) según la red, y la probabilidad de que no sea una orden."""
        p = self.red.probabilidades([rasgos_frase(texto)])[0]
        i = int(p.argmax())
        return self.etiquetas[i], float(p[i]), float(p[self.etiquetas.index(NADA)])

    def clasificar(self, texto):
        sims = self.puntuaciones(texto)
        if not sims:
            return None, 0.0
        orden = sorted(sims, key=sims.get, reverse=True)
        etq = orden[0]
        sim = sims[etq]
        if self.red is not None:
            etq, sim = self._decidir(texto, sims, orden, etq, sim)
        p = plano(texto).lower()
        if etq in CON_SEGURO and not CON_SEGURO[etq].search(p):
            return etq, min(sim, 0.4)                       # cerrar sin decir «cierra»: no lo hago
        if etq in NI_HABLAR and NI_HABLAR[etq].search(p):
            return etq, min(sim, 0.4)                       # «no necesito el navegador»: no lo abro
        return etq, sim

    def _decidir(self, texto, sims, orden, etq, sim):
        neuronal, p, nada = self.opinion(texto)
        if neuronal == NADA and nada >= 0.6 and sim < 0.85:
            return etq, min(sim, 0.4)                       # no parece una orden: no la disparo
        apoyo = sims.get(neuronal, 0.0)
        segunda = sims[orden[1]] if len(orden) > 1 else 0.0
        if neuronal != etq and neuronal in orden[:2] and sim - segunda < 0.06 and p >= 0.6:
            return neuronal, max(apoyo, 0.45 + 0.5 * p)      # el vecino duda entre dos: desempata la red
        # La red solo refuerza o corrige si el vecino más cercano también ve algo parecido: con frases
        # muy distintas a todo lo que conoce, una red pequeña se equivoca con mucha seguridad.
        if neuronal == etq and p >= 0.5 and sim >= 0.45:
            return etq, max(sim, 0.45 + 0.5 * p)            # las dos opinan lo mismo
        if neuronal not in (etq, NADA) and p >= 0.85 and apoyo >= 0.45 and sim < 0.85:
            return neuronal, max(apoyo, 0.45 + 0.5 * p)      # la red está muy segura y el vecino duda
        return etq, sim


# Órdenes que deshacen algo: solo si la frase lo dice (el sentido confunde «abre» y «cierra»).
CON_SEGURO = {
    "cerrar": re.compile(r"\b(?:cierr\w*|cerr\w*|quita\w*|mata\w*|termin\w*|apag\w*|fuera|sal\w* de|"
                         r"(?:ya )?no (?:quiero|necesito|uso)|deja de)\b"),
}

# Y al revés: lo que la frase niega no se hace.
NI_HABLAR = {"abrir": re.compile(r"\b(?:no (?:quiero|necesito|uses|abras|pongas)|ya no)\b")}


# --- 2. etiquetador de datos --------------------------------------------------------------------------

# Qué dato le falta a cada orden y frases de ejemplo con el hueco {X}.
HUECOS = {
    "abrir": ("objetivo", ["abre {X}", "abreme {X}", "me abres {X}", "abre el {X}", "abreme el {X}", "pon el {X}",
                           "lanza {X}", "inicia {X}", "arranca el {X}", "quiero usar {X}", "quiero abrir {X}",
                           "necesito el {X}", "entra en {X}", "me pones el {X}", "ejecuta {X}"]),
    "cerrar": ("programa", ["cierra {X}", "cierra el {X}", "cierrame {X}", "quita {X}", "mata {X}",
                            "termina {X}", "ya no quiero el {X}", "cierra el {X} ya"]),
    "buscar": ("nombre", ["busca {X}", "buscame {X}", "busca el archivo {X}", "donde esta {X}", "encuentra {X}",
                          "donde deje {X}", "no encuentro {X}", "localiza {X}", "busca un archivo llamado {X}"]),
    "recordar": ("hecho", ["recuerda que {X}", "apunta que {X}", "anota que {X}", "no olvides que {X}",
                           "guarda que {X}", "acuerdate de que {X}", "toma nota de que {X}"]),
    "consultar": ("tema", ["que sabes de {X}", "que recuerdas de {X}", "que te dije de {X}",
                           "que tienes apuntado de {X}", "que sabes sobre {X}"]),
    "definir": ("tema", ["que es {X}", "que es un {X}", "que es una {X}", "que significa {X}", "explicame {X}",
                         "define {X}", "que son los {X}", "hablame de {X}", "que quiere decir {X}", "para que sirve {X}"]),
    "wikipedia": ("tema", ["busca {X} en wikipedia", "que dice wikipedia de {X}", "quien fue {X}", "quien es {X}",
                           "wikipedia {X}", "mira en wikipedia {X}"]),
    "crear_proyecto": ("nombre", ["crea un proyecto llamado {X}", "nuevo proyecto {X}", "crea el proyecto {X}",
                                  "hazme un proyecto que se llame {X}", "empieza un proyecto {X}"]),
    "abrir_proyecto": ("nombre", ["abre el proyecto {X}", "vamos a trabajar en {X}", "abreme el proyecto {X}",
                                  "quiero seguir con el proyecto {X}", "entra al proyecto {X}"]),
    "leer_libro": ("titulo", ["lee el libro {X}", "leeme {X}", "quiero que me leas {X}", "empieza a leer {X}"]),
    "libros_tema": ("tema", ["que libros hablan de {X}", "en que libros sale {X}", "donde se habla de {X}",
                             "que libro trata {X}"]),
}
RELLENOS = {
    "programa": ["firefox", "vscode", "spotify", "la terminal", "el navegador", "kate", "gimp", "chrome", "telegram",
                 "discord", "vlc", "libreoffice", "obs", "steam", "visual studio code"],
    "objetivo": ["firefox", "vscode", "visual studio code", "la terminal", "el navegador", "kate", "gimp", "spotify",
                 "descargas", "la carpeta de documentos", "libreoffice", "chrome", "telegram", "el gestor de archivos",
                 "dolphin", "vlc", "steam", "discord", "thunderbird", "la calculadora", "obs", "blender"],
    "nombre": ["informe", "el informe final", "notas", "tarea de php", "calculadora", "mi_web", "foto del perfil",
               "practica3.py", "curriculum", "presupuesto 2026", "tienda", "juego", "apuntes de redes", "login",
               "proyecto final", "Ej-7.php", "agenda", "chat", "tienda online", "red social", "gestor de notas",
               "app del clima", "fotos de la boda"],
    "hecho": ["la llave esta en el cajon", "el router esta en el salon", "mi examen es el viernes",
              "la clave del wifi esta en la libreta", "mi perro se llama toby", "el profe se llama carlos",
              "tengo que pagar la luz", "el proyecto se entrega en junio"],
    "tema": ["una tupla", "las listas", "git", "recursion", "una clase", "los punteros", "una rama", "un commit",
             "la herencia", "expresiones regulares", "el bucle while", "diccionarios", "funciones lambda",
             "python", "php", "bases de datos", "el router", "el examen", "cervantes", "la segunda guerra mundial",
             "napoleon", "linux", "los decoradores", "una lista en python", "los arrays en php", "un puntero en c",
             "las clases en c++", "un commit en git", "la herencia en java"],
    "titulo": ["python para todos", "pro git", "el tutorial de python", "el glosario", "la referencia de python"],
}


def _tokens(texto):
    return [(m.group(), m.start(), m.end()) for m in re.finditer(r"\S+", texto)]


def _forma(w):
    if "/" in w:
        return "ruta"
    if re.search(r"\.\w{1,4}$", w):
        return "archivo"
    if w.isdigit():
        return "num"
    if w[:1].isupper():
        return "Mayus"
    return "min"


def rasgos_token(ws, i, intencion):
    """Lo que la red ve de la palabra i: ella, sus vecinas, su forma y la orden de la que forma parte."""
    p = [plano(w).lower().strip(",.;:¿?¡!«»\"'") for w in ws]
    w = p[i]
    r = [f"w:{w}", f"s3:{w[-3:]}", f"p3:{w[:3]}", f"f:{_forma(ws[i])}", f"i:{intencion}", f"iw:{intencion}:{w}",
         f"pos:{min(i, 4)}", f"fin:{min(len(ws) - 1 - i, 4)}"]
    for d in (-2, -1, 1, 2):
        j = i + d
        v = p[j] if 0 <= j < len(p) else ("<ini>" if j < 0 else "<fin>")
        r += [f"{d}:{v}", f"i{d}:{intencion}:{v}"]
    return [rasgo(x, DIM) for x in r]


# «quiero abrir un programa»: aquí no hay dato, hay que preguntarlo.
GENERICOS = ["un programa", "algo", "una cosa", "un archivo", "el archivo", "un documento", "mi documento", "eso",
             "esto", "una carpeta", "la carpeta", "un proyecto", "el proyecto", "un libro", "el libro", "un tema",
             "una aplicacion", "la aplicacion", "lo que te dije", "lo otro"]


class Etiquetador:
    O, B, I = 0, 1, 2

    def __init__(self, carpeta=None):
        huella = _huella(HUECOS, RELLENOS, _ANTES, _DESPUES)
        self.red, _ = _con_cache("etiquetador", huella, carpeta, self._entrenar)

    def _entrenar(self):
        rng = random.Random(1)
        X, y = [], []
        for intencion, (_, moldes) in HUECOS.items():
            tipo = HUECOS[intencion][0]
            rellenos = RELLENOS.get(tipo) or RELLENOS["tema"]
            for molde in moldes:
                for _ in range(12):
                    generico = rng.random() < 0.15
                    valor = rng.choice(GENERICOS if generico else rellenos)
                    antes, despues = molde.split("{X}")
                    frase = (rng.choice(_ANTES) + antes).split() + ["\x00"] + (despues + rng.choice(_DESPUES)).split()
                    ws, etq = [], []
                    for w in frase:
                        if w == "\x00":
                            vs = valor.split()
                            ws += vs
                            etq += [self.O] * len(vs) if generico else [self.B] + [self.I] * (len(vs) - 1)
                        else:
                            ws.append(_errata(w, rng) if rng.random() < 0.1 else w)
                            etq.append(self.O)
                    for i in range(len(ws)):
                        X.append(rasgos_token(ws, i, intencion))
                        y.append(etq[i])
        red = Red(3, dim=DIM, emb=32, oculta=64).entrenar(X, y, epocas=6)
        log.info("cerebro: etiquetador entrenado con %d palabras", len(X))
        return red, {}

    def extraer(self, texto, intencion):
        """El dato de la orden dentro de la frase, o None."""
        if intencion not in HUECOS:
            return None
        toks = _tokens(texto)
        if not toks:
            return None
        ws = [t[0] for t in toks]
        p = self.red.probabilidades([rasgos_token(ws, i, intencion) for i in range(len(ws))])
        dentro = [i for i in range(len(ws)) if p[i, self.O] < 0.5]
        if not dentro:
            return None
        a = dentro[0]
        b = a
        while b + 1 < len(ws) and p[b + 1, self.O] < 0.5:
            b += 1
        valor = texto[toks[a][1]:toks[b][2]].strip(" ,.;:¿?¡!")
        if plano(valor).lower() in GENERICOS:
            return None
        return valor or None


# --- 3. redactor: cómo se unen dos frases ------------------------------------------------------------

CLASES_CONECTOR = ["ninguno", "ejemplo", "adicion", "contraste", "consecuencia", "aclaracion", "secuencia"]
_CONECTOR_DE = [
    ("ejemplo", r"por ejemplo|for example|for instance|como ejemplo"),
    ("adicion", r"además|también|asimismo|del mismo modo|igualmente|also|moreover|additionally|furthermore"),
    ("contraste", r"sin embargo|no obstante|pero|en cambio|aunque|mientras que|por otro lado|por otra parte|"
                  r"however|but|on the other hand"),
    ("consecuencia", r"por lo tanto|por tanto|por eso|así que|de esta forma|de este modo|entonces|por consiguiente|"
                     r"therefore|thus|so"),
    ("aclaracion", r"es decir|en otras palabras|o sea|de hecho|en particular|in other words|in fact|that is"),
    ("secuencia", r"luego|después|finalmente|por último|a continuación|primero|then|finally|next"),
]
_CONECTOR_RE = [(c, re.compile(rf"^(?:{p})\b,?\s*", re.I)) for c, p in _CONECTOR_DE]
# Confianza mínima para usar cada clase (medida en tus libros: con ella aciertan ~62-65 %).
CONFIANZA = {"ejemplo": 0.9, "secuencia": 0.9}
# Cómo se dice cada clase (se alterna para no repetir).
FORMAS = {
    "ejemplo": ["Por ejemplo, "],
    "adicion": ["Además, ", "También "],
    "contraste": ["Sin embargo, ", "En cambio, "],
    "consecuencia": ["Por eso, ", "Por lo tanto, "],
    "aclaracion": ["Es decir, ", "De hecho, "],
    "secuencia": ["Luego, ", "Después, "],
}


def quitar_conector(frase):
    """(clase, frase sin su conector inicial)."""
    for clase, rx in _CONECTOR_RE:
        m = rx.match(frase)
        if m:
            resto = frase[m.end():]
            return clase, (resto[:1].upper() + resto[1:]) if resto else resto
    return "ninguno", frase


def rasgos_pareja(a, b):
    wa, wb = _palabras(a)[-14:], _palabras(b)[:16]
    r = [f"a:{w}" for w in wa] + [f"b:{w}" for w in wb]
    r += [f"b{i}:{w}" for i, w in enumerate(wb[:3])] + [f"a$:{w}" for w in wa[-2:]]
    if re.search(r"[=(){}\[\]]|>>>|\$ ", b):
        r.append("b:codigo")
    if re.search(r"\d", b):
        r.append("b:numero")
    if a.rstrip().endswith(":"):
        r.append("a:dospuntos")
    if set(wa) & set(wb):
        r.append("comparten")
    return [rasgo(x, DIM) for x in r]


def parejas_de_libros(biblioteca, maximo_ninguno=4000, semilla=0):
    """(frase anterior, frase sin conector, clase) sacadas de tus libros."""
    with biblioteca._lock:
        filas = biblioteca._db.execute("SELECT texto FROM fragmentos ORDER BY libro, orden").fetchall()
    rng = random.Random(semilla)
    con, sin = [], []
    for (texto,) in filas:
        fr = [f.strip() for f in re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚ¿¡])", texto) if f.strip()]
        for a, b in zip(fr, fr[1:]):
            if len(b.split()) < 4:
                continue
            clase, resto = quitar_conector(b)
            if clase == "ninguno":
                sin.append((a, b, clase))
            elif len(resto.split()) >= 3:
                con.append((a, resto, clase))
    rng.shuffle(sin)
    return con + sin[:maximo_ninguno]


class Redactor:
    """Elige el conector entre dos frases de un texto compuesto con frases de los libros."""

    def __init__(self, red):
        self.red = red
        self._vez = 0

    @classmethod
    def cargar(cls, carpeta):
        ruta = os.path.join(carpeta or "", "redactor.npz")
        if not carpeta or not os.path.isfile(ruta):
            return None
        try:
            red, extra = Red.cargar(ruta)
            r = cls(red)
            r.huella = extra.get("huella")
            r.precision = extra.get("precision")
            return r
        except Exception:
            log.exception("no pude cargar el redactor")
            return None

    @staticmethod
    def huella_de(biblioteca):
        try:
            with biblioteca._lock:
                libros = [tuple(f) for f in biblioteca._db.execute(
                    "SELECT libro, count(*) FROM fragmentos GROUP BY libro").fetchall()]
        except Exception:
            return None
        return _huella(sorted(libros), CLASES_CONECTOR, _CONECTOR_DE)

    @classmethod
    def entrenar(cls, biblioteca, carpeta=None):
        datos = parejas_de_libros(biblioteca)
        if len(datos) < 300:
            return None
        rng = random.Random(2)
        rng.shuffle(datos)
        corte = max(len(datos) // 10, 1)
        prueba, entreno = datos[:corte], datos[corte:]
        X = [rasgos_pareja(a, b) for a, b, _ in entreno]
        y = [CLASES_CONECTOR.index(c) for _, _, c in entreno]
        cuenta = np.bincount(y, minlength=len(CLASES_CONECTOR)).astype(float)
        pesos = (cuenta.sum() / (len(CLASES_CONECTOR) * np.maximum(cuenta, 1))) ** 0.5
        red = Red(len(CLASES_CONECTOR), dim=DIM, emb=48, oculta=64).entrenar(X, y, epocas=6, pesos=pesos)
        p = red.probabilidades([rasgos_pareja(a, b) for a, b, _ in prueba])
        acierto = float(np.mean(p.argmax(1) == np.array([CLASES_CONECTOR.index(c) for _, _, c in prueba])))
        base = max(np.bincount([CLASES_CONECTOR.index(c) for _, _, c in prueba])) / len(prueba)
        log.info("cerebro: redactor entrenado con %d parejas; acierta el %.0f%% (al azar mayoritario: %.0f%%)",
                 len(X), 100 * acierto, 100 * base)
        r = cls(red)
        r.huella, r.precision = cls.huella_de(biblioteca), acierto
        if carpeta:
            os.makedirs(carpeta, exist_ok=True)
            red.guardar(os.path.join(carpeta, "redactor"), huella=r.huella, precision=acierto, base=float(base))
        return r

    def clase(self, anterior, frase):
        p = self.red.probabilidades([rasgos_pareja(anterior, frase)])[0]
        return CLASES_CONECTOR[int(p.argmax())], float(p.max())

    def conector(self, anterior, frase):
        """Texto con el que empezar `frase` tras `anterior`, o None si la red no está segura (entonces
        se une como siempre). Medido con tus libros: solo acierta lo bastante con «Por ejemplo» y
        con los de secuencia («Luego»), y solo cuando está muy segura; los demás no se usan."""
        clase, p = self.clase(anterior, frase)
        if p < CONFIANZA.get(clase, 2.0):
            return None
        formas = FORMAS[clase]
        self._vez += 1
        return formas[self._vez % len(formas)]


_entrenando = threading.Lock()


def redactor_al_dia(nucleo):
    """Entrena el redactor si los libros cambiaron (en segundo plano: unos segundos)."""
    b = nucleo.biblioteca
    if not b or not _entrenando.acquire(blocking=False):
        return
    try:
        huella = Redactor.huella_de(b)
        actual = getattr(nucleo, "redactor", None)
        if huella and (not actual or getattr(actual, "huella", None) != huella):
            nuevo = Redactor.entrenar(b, getattr(nucleo, "carpeta_cerebro", None))
            if nuevo:
                nucleo.redactor = nuevo
    except Exception:
        log.exception("fallo al entrenar el redactor")
    finally:
        _entrenando.release()
