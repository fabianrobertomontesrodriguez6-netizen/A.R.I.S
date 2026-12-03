"""Cómo habla Fabián cuando trabaja: varias cosas en una frase, rutas dichas de memoria, erratas al escribir rápido.

  partir(t)              «abre X, ponlo en pantalla completa y léemelo» → ["abre X", "ponlo en pantalla completa",
                         "léemelo"]. Solo corta donde empieza otra orden (un verbo): «busca Docker y MySQL» no se corta.
  ruta_hablada(t)        «/home/descargas» → ~/Downloads; «/PROYECTOS en la partición ARIS» → /media/rocko/ARIS/Proyectos
  archivo_parecido(…)    «docmuneto Fundamentos de programacion web bloque 7» → el PDF que más se le parece
  corregir(t)            «habre el docmuneto» → «abre el documento» (con el vocabulario de ARIS y su diccionario)

Nada de esto adivina con un modelo de lenguaje: son reglas, el disco y el diccionario. Si algo no está claro, ARIS
pregunta en vez de inventar.
"""
import difflib
import functools
import os
import re
import sqlite3
import unicodedata

from . import config
from .texto import clave

HOME = os.path.expanduser("~")
UNIDAD = os.path.dirname(config.PROYECTO) if hasattr(config, "PROYECTO") else "/media/rocko/ARIS"

# Carpetas como se dicen → como se llaman en el disco
_ALIAS_CARPETA = {
    "descargas": "Downloads", "downloads": "Downloads", "documentos": "Documents", "documents": "Documents",
    "escritorio": "Desktop", "desktop": "Desktop", "imagenes": "Pictures", "fotos": "Pictures",
    "musica": "Music", "videos": "Videos", "plantillas": "Templates", "home": HOME, "inicio": HOME,
    "carpeta personal": HOME, "mi carpeta": HOME,
}

# --- partir una frase en pasos -----------------------------------------------------------------------------

_VERBOS = (r"abr[ea]|abrel[oa]s?|abreme(?:l[oa])?|habre|crea|creame|creal[oa]|copia|copial[oa]|copiatel[oa]|copiame|"
           r"lee|leel[oa]|leeme(?:l[oa])?|pon|ponl[oa]|ponme(?:l[oa])?|ponselo|borra|borral[oa]s?|elimina|eliminal[oa]s?|"
           r"busca|buscal[oa]|buscame|haz|hazme|hazl[oa]|cierra|cierral[oa]|guarda|guardal[oa]|guardame|mueve|muevel[oa]|"
           r"renombra|renombral[oa]|manda|mandal[oa]|envia|envial[oa]|muestra|muestramel[oa]|muestrame|ensename|"
           r"ensenamel[oa]|dime|ejecuta|ejecutal[oa]|corre|instala|descarga|descargal[oa]|resume|resumel[oa]|"
           r"resumeme(?:l[oa])?|revisa|revisal[oa]|traduce|traducel[oa]|apaga|reinicia|maximiza|maximizal[oa]|"
           r"aprende(?:tel[oa])?|aprendetel[oa]|anade|anadel[oa]|agrega|agregal[oa]|escribe|escribeme|genera|generame|"
           r"recuerdame|avisame|sube|baja|desecha|tira|marca|responde|contesta|explica(?:me|mel[oa])?|"
           r"investiga|documentate|prepara|preparame|dejal[oa]|deja|quita|quital[oa]|cambia|cambial[oa]|"
           r"llevame|lleval[oa]|mira|revisame|analiza|analizal[oa]|"
           # infinitivos con pronombre: «tú también deberías copiarlo», «y luego leérmelo»
           r"(?:\w+(?:ar|er|ir)(?:l[oa]s?|mel[oa]|tel[oa]|sel[oa]|me|te))")
_RELLENO = r"(?:(?:y|e|luego|despues|tambien|ademas|y luego|y despues|y tambien|tu tambien|y tu|por favor|porfa|"\
           r"deberias(?: de)?|tienes que|podrias|puedes|quiero que|me gustaria que|y ademas|a continuacion|ah|"\
           r"y ya|entonces|primero|segundo|por ultimo|finalmente|para|y para|asi|de)\s+)*"
_CORTE = re.compile(rf"(?:\s*[,;.]\s*|\s+(?=(?:y|e|luego|despues|tambien|ademas|tu|para)\b)){_RELLENO}(?=(?:{_VERBOS})\b)"
                    r"|\s*[,;]\s*(?=(?:hay|cuales?|cuantos?|cuantas|tengo|donde|cuando)\b)")


def _sin_tildes(t):
    """Minúsculas y sin tildes, letra por letra (misma longitud: los cortes valen para el original)."""
    return "".join((unicodedata.normalize("NFD", c)[0] if c not in "ñÑ" else "n").lower()[:1] or c for c in t)


def partir(t):
    """Los pasos de una frase. Trabaja sobre la forma sin tildes (clave) y devuelve los trozos del original."""
    k = _sin_tildes(t)
    pasos, inicio = [], 0
    for m in _CORTE.finditer(k):
        pasos.append(t[inicio:m.start()].strip(" ,;."))
        inicio = m.end()
    pasos.append(t[inicio:].strip(" ,;."))
    return [p for p in pasos if p]


# --- rutas dichas de memoria -------------------------------------------------------------------------------

def _parecido(a, b):
    a, b = clave(a), clave(b)
    if a == b:
        return 1.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def _hijo(carpeta, nombre, minimo=0.78):
    """La subcarpeta de `carpeta` que más se parece a `nombre` (Proyectos ↔ PROYECTOS, descargas ↔ Downloads)."""
    alias = _ALIAS_CARPETA.get(clave(nombre))
    if alias and os.path.isabs(alias):
        return alias
    try:
        hijos = [h for h in os.listdir(carpeta) if os.path.isdir(os.path.join(carpeta, h))]
    except OSError:
        return None
    mejor = max(hijos, key=lambda h: max(_parecido(h, nombre), _parecido(h, alias or "")), default=None)
    if mejor and max(_parecido(mejor, nombre), _parecido(mejor, alias or "")) >= minimo:
        return os.path.join(carpeta, mejor)
    return None


_UNIDAD_DICHA = re.compile(r"(?i)\b(?:en |de )?(?:la )?(?:particion|partición|disco|unidad)\s+(?:de\s+)?(\w+)")


def ruta_hablada(texto):
    """La carpeta real de lo que dijo Fabián, o None. Acepta «/home/descargas», «/PROYECTOS en la partición ARIS»,
    «en el escritorio», «en mis descargas», «~/Documentos»."""
    if not texto:
        return None
    base_unidad = None
    u = _UNIDAD_DICHA.search(texto)
    if u:
        cand = os.path.join("/media", os.path.basename(HOME), u.group(1))
        cand = next((os.path.join(os.path.dirname(cand), h) for h in _ls(os.path.dirname(cand))
                     if clave(h) == clave(u.group(1))), None)
        base_unidad = cand
    m = re.search(r"(?:~|/)[^\s,;]*", texto)
    if m:
        crudo = m.group(0).rstrip("/.")
        real = os.path.expanduser(crudo)
        if real.rstrip("/") == "/home":
            return HOME                    # «está en /home»: en mi carpeta personal
        if os.path.isdir(real):
            return real
        partes = [p for p in real.split("/") if p]
        if base_unidad:
            actual = base_unidad
        elif crudo.startswith("~"):
            actual, partes = HOME, [p for p in crudo[1:].split("/") if p]
        else:
            actual = "/"
        for i, p in enumerate(partes):
            siguiente = os.path.join(actual, p)
            if os.path.isdir(siguiente):
                actual = siguiente
                continue
            if actual == "/" and clave(p) == "home":
                actual = HOME              # «/home/descargas» quiere decir mi carpeta personal
                continue
            if actual == "/home" and p not in _ls("/home"):
                actual = HOME
            h = _hijo(actual, p)
            if not h:
                return None
            actual = h
        return actual
    if base_unidad:
        return base_unidad
    for dicho, real in _ALIAS_CARPETA.items():
        if re.search(rf"\b{dicho}\b", clave(texto)):
            return real if os.path.isabs(real) else os.path.join(HOME, real)
    return None


def _ls(c):
    try:
        return os.listdir(c)
    except OSError:
        return []


# --- archivos por parecido -----------------------------------------------------------------------------------

_VACIAS = {"el", "la", "los", "las", "de", "del", "en", "un", "una", "que", "esta", "y", "a", "al", "mi", "tu", "documento",
           "archivo", "fichero", "pdf", "carpeta", "se", "llama", "llamado", "llamada", "lo", "le"}


def _palabras(t):
    return [w for w in re.findall(r"[a-z0-9]+", clave(t)) if w not in _VACIAS and (len(w) > 1 or w.isdigit())]


def archivo_parecido(nombre, carpetas, profundidad=3, minimo=0.6):
    """[(puntos, ruta)] de los archivos cuyo nombre se parece a lo dicho, mejor primero. Tolera erratas y palabras
    de más («bloque 7» ↔ «bloque-07»)."""
    pedidas = _palabras(nombre)
    if not pedidas:
        return []
    salida = []
    for raiz in carpetas:
        if not raiz or not os.path.isdir(raiz):
            continue
        base = raiz.rstrip("/").count("/")
        for carpeta, subs, archivos in os.walk(raiz):
            if carpeta.count("/") - base >= profundidad:
                subs[:] = []
            subs[:] = [s for s in subs if not s.startswith(".") and s not in ("node_modules", "__pycache__")]
            for a in archivos + subs:
                tiene = _palabras(os.path.splitext(a)[0])
                if not tiene:
                    continue
                aciertos = 0.0
                numeros = [str(int(x)) for x in tiene if x.isdigit()]
                if any(p.isdigit() and str(int(p)) not in numeros for p in pedidas):
                    continue                    # «bloque 5» no es el bloque 07: los números mandan
                for p in pedidas:
                    if p in tiene or (p.isdigit() and str(int(p)) in [str(int(x)) for x in tiene if x.isdigit()]):
                        aciertos += 1
                    else:
                        aciertos += max((_parecido(p, x) for x in tiene), default=0) >= 0.8
                puntos = aciertos / len(pedidas)
                if puntos >= minimo:
                    salida.append((round(puntos - 0.01 * len(tiene), 3), os.path.join(carpeta, a)))
    salida.sort(key=lambda x: -x[0])
    return salida


# --- erratas -------------------------------------------------------------------------------------------------

_PROPIAS = {"documento", "archivo", "carpeta", "pantalla", "completa", "biblioteca", "proyecto", "proyectos", "abre",
            "crea", "copia", "borra", "busca", "aprobada", "solicitud", "empleo", "correos", "correo", "importantes",
            "basados", "basandonos", "informes", "video", "particion", "descargas", "escritorio", "maqueta",
            "recomiendame", "implementarlo", "datos", "sqlite", "sesion", "apagar", "cierra", "leermelo", "ponmelo",
            "copiatelo", "elimina", "basura", "programacion", "fundamentos", "indice", "dentro", "llamado"}


@functools.lru_cache(maxsize=1)
def _vocabulario():
    from .intenciones import EJEMPLOS
    v = set(_PROPIAS)
    for frases in (EJEMPLOS.values() if isinstance(EJEMPLOS, dict) else []):
        for f in frases:
            v.update(re.findall(r"[a-z]+", clave(f)))
    espanol = set()
    ruta = os.path.join(config.DATOS_PROYECTO, "diccionarios", "diccionario.db")
    try:
        db = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)
        for (k,) in db.execute("SELECT DISTINCT es_clave FROM pares"):
            espanol.update(k.split())
        db.close()
    except Exception:
        pass
    return v, espanol


def corregir(t):
    """La frase con las erratas corregidas (solo palabras que no existen y se parecen mucho a una conocida)."""
    propio, espanol = _vocabulario()
    conocidas = propio | espanol

    def arreglar(m):
        w = m.group(0)
        k = clave(w)
        if len(k) < 4 or k in conocidas or not k.isalpha() or (w[:1].isupper() and m.start() > 0):
            return w
        c = difflib.get_close_matches(k, propio, n=1, cutoff=0.75)
        if not c:
            parecidas = [x for x in espanol if x[:1] == k[:1] and abs(len(x) - len(k)) <= 1]
            c = difflib.get_close_matches(k, parecidas, n=1, cutoff=0.85)
        return c[0] if c else w
    # Rutas y nombres de archivo no se tocan
    return re.sub(r"(?<![/\w.~-])[A-Za-zÁÉÍÓÚáéíóúÑñü]+(?![/\w.-])", arreglar, t)
