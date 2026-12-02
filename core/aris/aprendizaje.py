"""Aprender cada hora de lo que ARIS no sabía.

Cada hora (con el PC un rato sin usar) ARIS:
1. Reúne lo que aprendió desde la última vez: las correcciones («eso significa…», los «sí» a sus
   propuestas, el repaso de dudas) y las órdenes que entendió por parecido y nadie le dijo que
   estuvieran mal (confirmaciones implícitas).
2. Reentrena la red de intenciones con todo ello en segundo plano, sin bloquear la conversación.
3. Mide la red nueva y la vieja con un conjunto fijo de frases (tests/frases_reales.txt). Si la nueva
   acierta menos, la descarta, junto con las confirmaciones implícitas que la empeoraron.
4. Agrupa las frases que no entendió y busca qué orden pudo ser cada una, para preguntártelas.

Así no tiene que esperar a la noche para aprender, y nunca empeora sin que se note.
"""
import json
import logging
import os
import threading
import time

from . import config
from .intenciones import PARAMETRO_FIJO, interpretar
from .texto import limpiar

log = logging.getLogger("aris")
CADA = 60 * 60              # segundos entre dos ciclos de aprendizaje
INACTIVO = 3 * 60           # segundos sin hablarle antes de ponerse a entrenar (el i5 va justo)
TOLERANCIA = 0.02           # la red nueva puede acertar hasta 2 puntos menos (ruido) y se acepta
MAX_IMPLICITAS = 30         # confirmaciones implícitas por orden que entran al entrenamiento
FRASES_REALES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests",
                             "frases_reales.txt")
# Segundo examen, que no se usa para ajustar nada: mide si ARIS entiende frases que nunca vio.
FRASES_NUEVAS = os.path.join(os.path.dirname(FRASES_REALES), "frases_nuevas.txt")
_trabajando = threading.Lock()
MACRO = "macro:"
NADA = "nada"


# --- etiquetas ---------------------------------------------------------------------------------------

def etiqueta_de(comando, nucleo=None):
    """La etiqueta del clasificador que corresponde a una orden («sube el volumen» → «volumen/subir»),
    solo si la orden no lleva datos propios: «qué hora es» sirve para generalizar, «abre firefox» no
    (otra frase parecida no tiene por qué querer abrir firefox; para eso queda la habilidad enseñada)."""
    i = interpretar(limpiar(comando))
    if not i:
        return None
    nombre, params = i
    fijo = PARAMETRO_FIJO.get(nombre)
    libres = {k: v for k, v in params.items() if k != fijo}
    if libres:
        return None
    if nucleo is not None:
        fijos = {fijo: params[fijo]} if fijo and fijo in params else {}
        if nucleo._faltan(nombre, fijos):
            return None
    return f"{nombre}/{params[fijo]}" if fijo and fijo in params else nombre


def pares_aprendidos(memoria):
    """(frase, etiqueta) de las correcciones, para entrenar. Las explícitas entran todas; las
    implícitas, las más recientes de cada orden, y nunca las que ya empeoraron la red."""
    pares, por_etiqueta = [], {}
    for c in reversed(memoria.correcciones()):
        if c["usada"] == 2:
            continue
        if c["origen"] == "implicita":
            n = por_etiqueta.get(c["etiqueta"], 0)
            if n >= MAX_IMPLICITAS:
                continue
            por_etiqueta[c["etiqueta"]] = n + 1
        pares.append((c["frase"], c["etiqueta"]))
    return pares[::-1]


# --- medir -------------------------------------------------------------------------------------------

def leer_frases(ruta=FRASES_REALES):
    """[(frase, etiqueta esperada)] del archivo «frase | etiqueta» (# comenta)."""
    if not os.path.isfile(ruta):
        return []
    salida = []
    with open(ruta, encoding="utf-8") as f:
        for linea in f:
            linea = linea.split("#", 1)[0].strip()
            if "|" in linea:
                frase, etiqueta = (x.strip() for x in linea.rsplit("|", 1))
                if frase and etiqueta:
                    salida.append((frase, etiqueta))
    return salida


def entender(nucleo, frase, clasificador=None):
    """Qué orden entendería ARIS con esta frase, sin hacer nada: etiqueta, «macro» o «nada»."""
    c = clasificador or nucleo.clasificador
    t = limpiar(frase)
    if not t:
        return NADA
    if nucleo.memoria.habilidad(t):
        return "macro"
    i = interpretar(t)
    if i and i[0] in ("libros_buscar", "definir") and c.con_sentido:
        etq, sim = c.clasificar(t)               # mismo criterio que Nucleo.resolver
        base = (etq or "").partition("/")[0]
        if sim >= 0.75 and base not in ("libros_buscar", "definir", "ejemplo") and not base.startswith(MACRO):
            i = None
    if i:
        nombre, params = i
        fijo = PARAMETRO_FIJO.get(nombre)
        return f"{nombre}/{params[fijo]}" if fijo and fijo in params else nombre
    etq, sim = c.clasificar(t)
    u_int, u_mac = ((config.UMBRAL_INTENCION_SENTIDO, config.UMBRAL_MACRO_SENTIDO) if c.con_sentido
                    else (config.UMBRAL_INTENCION, config.UMBRAL_MACRO))
    if etq and etq.startswith(MACRO):
        return "macro" if sim >= u_mac else NADA
    return etq if etq and sim >= u_int else NADA


def medir(nucleo, frases=None, clasificador=None):
    """(aciertos, total, fallos) con el conjunto fijo de frases."""
    frases = leer_frases() if frases is None else frases
    fallos = []
    for frase, esperada in frases:
        obtenida = entender(nucleo, frase, clasificador)
        ok = obtenida == esperada or (esperada.endswith("/*") and obtenida.partition("/")[0] == esperada[:-2])
        if not ok:
            fallos.append((frase, esperada, obtenida))
    return len(frases) - len(fallos), len(frases), fallos


# --- el ciclo de cada hora ---------------------------------------------------------------------------

def toca(nucleo, ahora=None):
    ahora = ahora or time.time()
    ultimo = float(nucleo.memoria.ajuste("ultimo_aprendizaje", "0") or 0)
    from .habilidades.videos import ocupado as video_en_marcha
    from .noche import _trabajando as noche_trabajando
    return (ahora - ultimo >= CADA and time.monotonic() - nucleo.ultimo_uso > INACTIVO
            and not _trabajando.locked() and not noche_trabajando.locked() and not video_en_marcha())


def ciclo(nucleo):
    """Un ciclo de aprendizaje. Devuelve un resumen (también para las pruebas)."""
    if not _trabajando.acquire(blocking=False):
        return None
    try:
        m = nucleo.memoria
        m.ajustar("ultimo_aprendizaje", str(time.time()))
        resumen = {"nuevas": m.correcciones_nuevas(), "reentrenada": False, "aceptada": None}
        if resumen["nuevas"]:
            resumen.update(_reentrenar_con_garantia(nucleo))
        from .noche import preparar_dudas
        resumen["dudas"] = preparar_dudas(nucleo)
        m.ajustar("aprendizaje_resumen", repr(resumen))
        if resumen["nuevas"] or resumen["dudas"]:
            log.info("aprendizaje: %s", resumen)
        return resumen
    except Exception:
        log.exception("fallo en el ciclo de aprendizaje")
        return None
    finally:
        _trabajando.release()


def _reentrenar_con_garantia(nucleo):
    from .cerebro import Cerebro
    m = nucleo.memoria
    frases = leer_frases()
    nuevo = Cerebro(nucleo.sentido, nucleo.carpeta_cerebro, nucleo.biblioteca)
    nuevo.entrenar(nucleo.pares_entrenamiento())
    antes = medir(nucleo, frases)[0] if frases else 0
    despues = medir(nucleo, frases, nuevo)[0] if frases else 0
    total = len(frases) or 1
    aceptada = despues / total >= antes / total - TOLERANCIA
    if aceptada:
        with nucleo._lock:
            nucleo.clasificador = nuevo
        m.correcciones_usadas()
    else:
        # Lo que la empeoró son las confirmaciones implícitas (las explícitas las dijiste tú): fuera.
        m.correcciones_descartar_implicitas()
        nucleo.reentrenar()
        m.correcciones_usadas()
    log.info("aprendizaje: red %s (acierta %d/%d; la anterior %d/%d)",
             "nueva aceptada" if aceptada else "nueva descartada", despues, total, antes, total)
    return {"reentrenada": True, "aceptada": aceptada, "acierto_antes": antes, "acierto_despues": despues,
            "total": len(frases)}


def en_fondo(nucleo):
    threading.Thread(target=ciclo, args=(nucleo,), daemon=True).start()


# --- aprender de los datos de GitHub (MASSIVE, OpenVoiceOS), con examen antes y después -------------------

def probar_externos(nucleo, al_terminar=None):
    """Se entrena con los ejemplos de GitHub y se mide con los dos exámenes. Se queda con ellos solo si no
    empeora (ni en el examen fijo ni en el de frases nuevas). Devuelve el resumen."""
    from .cerebro import Cerebro
    if not _trabajando.acquire(blocking=False):
        return None
    try:
        m = nucleo.memoria
        fijo, nuevas = leer_frases(), leer_frases(FRASES_NUEVAS)
        antes = (medir(nucleo, fijo)[0], medir(nucleo, nuevas)[0])
        previo = m.ajuste("usar_externos")
        m.ajustar("usar_externos", "1")
        from .externos import construir
        n = len(construir())
        candidato = Cerebro(nucleo.sentido, nucleo.carpeta_cerebro, nucleo.biblioteca)
        candidato.entrenar(nucleo.pares_entrenamiento())
        despues = (medir(nucleo, fijo, candidato)[0], medir(nucleo, nuevas, candidato)[0])
        aceptada = despues[0] >= antes[0] - TOLERANCIA * len(fijo) and despues[1] >= antes[1]
        if aceptada:
            with nucleo._lock:
                nucleo.clasificador = candidato
        else:
            m.ajustar("usar_externos", previo or "0")
        r = {"ejemplos": n, "aceptada": aceptada, "fijo": (antes[0], despues[0], len(fijo)),
             "nuevas": (antes[1], despues[1], len(nuevas))}
        m.ajustar("externos_resumen", json.dumps(r))
        log.info("datos de GitHub: %s", r)
        if al_terminar:
            al_terminar(r)
        return r
    except Exception:
        log.exception("fallo al aprender de los datos de GitHub")
        return None
    finally:
        _trabajando.release()
