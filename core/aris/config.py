"""Rutas y ajustes. Todo se puede cambiar con variables de entorno.

ARIS es portátil: todo lo que necesita vive en su carpeta (la que contiene core/), sea cual sea el disco, su
nombre o dónde se monte. Nada de rutas fijas:
  sistema/linux-x64/python      Python 3.13 portátil con todas sus librerías (núcleo, voz, oído, libros)
  sistema/linux-x64/python-voz  Python 3.11 portátil con la voz clonada (Chatterbox) para los videos
  sistema/linux-x64/node        Node.js portátil (Remotion, para montar los videos)
  datos/usuario                 tu memoria (aris.db), registros y las credenciales del correo y el calendario
  datos/modelos                 voces (Piper), oído (Vosk) y sentido; datos/huggingface: el modelo de la voz clonada
  Biblioteca                    tus libros
Los proyectos se buscan en la misma unidad donde está ARIS (ver UNIDAD y reubicar()).
"""
import os
import platform
import sys

HOME = os.path.expanduser("~")
# Carpeta de ARIS (la que contiene core/): aquí va todo.
PROYECTO = os.environ.get("ARIS_PROYECTO") or os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
DATOS_PROYECTO = os.path.join(PROYECTO, "datos")
DATOS = os.environ.get("ARIS_DATOS") or os.path.join(DATOS_PROYECTO, "usuario")
# Programas portátiles para este sistema (linux-x64; más adelante, win-x64).
PLATAFORMA = ("win" if sys.platform.startswith("win") else "linux") + "-" + (
    "x64" if platform.machine().lower() in ("x86_64", "amd64") else platform.machine().lower())
SISTEMA = os.path.join(PROYECTO, "sistema", PLATAFORMA)


def _python(carpeta):
    if PLATAFORMA.startswith("win"):
        return os.path.join(SISTEMA, carpeta, "python.exe")
    return os.path.join(SISTEMA, carpeta, "bin", "python3")


PYTHON = _python("python")           # el de ARIS (Piper, Vosk, PyMuPDF, ONNX…)
PYTHON_VOZ = _python("python-voz")   # el de la voz clonada de los videos
NODE = os.path.join(SISTEMA, "node", "bin")
VENV_PYTHON = PYTHON if os.path.isfile(PYTHON) else sys.executable     # nombre antiguo, por compatibilidad


def _unidad(ruta):
    """El punto de montaje del disco donde está ARIS (p. ej. /media/rocko/NAILY), se llame como se llame."""
    r = os.path.realpath(ruta)
    while not os.path.ismount(r) and os.path.dirname(r) != r:
        r = os.path.dirname(r)
    return r


UNIDAD = os.environ.get("ARIS_UNIDAD") or _unidad(PROYECTO)


def reubicar(ruta, bases=None, forzar=False):
    """Una ruta guardada que ya no existe porque el disco cambió de nombre, de PC o de punto de montaje
    (/media/rocko/NAILY/X/Y → /media/ana/DISCO/X/Y): busco su final, del más largo al más corto, dentro de la
    unidad de ARIS y de la carpeta de ARIS. Si no la encuentro, la devuelvo igual."""
    if not ruta or (os.path.exists(ruta) and not forzar):
        return ruta
    partes = [p for p in ruta.replace("\\", "/").split("/") if p and not p.endswith(":")]
    for base in bases or (UNIDAD, PROYECTO):
        for i in range(len(partes)):
            candidata = os.path.join(base, *partes[i:])
            if os.path.exists(candidata):
                return candidata
    return ruta


def en_la_unidad(ruta):
    """¿Está en el mismo disco que ARIS? (lo que no, no viaja con ella)."""
    return os.path.realpath(ruta).startswith(UNIDAD.rstrip(os.sep) + os.sep)


# Los programas portátiles, antes que los del sistema; el modelo de la voz clonada, dentro de ARIS y sin internet.
if os.path.isdir(NODE) and NODE not in os.environ.get("PATH", "").split(os.pathsep):
    os.environ["PATH"] = NODE + os.pathsep + os.environ.get("PATH", "")
os.environ.setdefault("HF_HOME", os.path.join(DATOS_PROYECTO, "huggingface"))
os.environ.setdefault("HF_HUB_OFFLINE", "1")

BASE_DATOS = os.path.join(DATOS, "aris.db")
SOCKET = os.environ.get("ARIS_SOCKET") or os.path.join(
    os.environ.get("XDG_RUNTIME_DIR") or DATOS, "aris.sock")
RAIZ_BUSQUEDA = os.environ.get("ARIS_RAIZ") or HOME
# Carpeta de libros: lo que se copie aquí se lee e indexa solo.
BIBLIOTECA = os.environ.get("ARIS_BIBLIOTECA") or os.path.join(PROYECTO, "Biblioteca")

UMBRAL_INTENCION = 0.55   # similitud mínima para aceptar lo que dice el clasificador
UMBRAL_MACRO = 0.75       # similitud mínima para lanzar una habilidad enseñada
# Con el modelo de sentido la similitud mezcla significado y letras: otros umbrales.
UMBRAL_INTENCION_SENTIDO = 0.57
UMBRAL_MACRO_SENTIDO = 0.78

# Voz: motores y modelos descargados una vez; después todo funciona sin internet.
MODELOS = os.path.join(DATOS_PROYECTO, "modelos")
# Voz femenina por defecto: "sharvard" (calidad media, rápida en CPU antigua), hablante F.
# Alternativa de más calidad y 3 veces más lenta: es_AR-daniela-high.onnx (ARIS_HABLANTE=).
VOZ = os.environ.get("ARIS_VOZ") or os.path.join(MODELOS, "piper-voz", "es_ES-sharvard-medium.onnx")
HABLANTE = os.environ.get("ARIS_HABLANTE", "1")
VOSK = os.path.join(MODELOS, "vosk-es")

# Sentido (embeddings): entender frases nuevas y buscar en los libros por significado.
SENTIDO = os.environ.get("ARIS_SENTIDO") or os.path.join(DATOS_PROYECTO, "modelos", "sentido")
SENTIDO_CACHE = os.path.join(DATOS_PROYECTO, "sentido.db")

# Wikipedia sin conexión: el .zim más reciente de la carpeta datos/wikipedia de ARIS.
WIKIPEDIA = os.environ.get("ARIS_WIKIPEDIA") or os.path.join(DATOS_PROYECTO, "wikipedia")

# Cerebro neuronal (redes pequeñas entrenadas en este PC): sus pesos, junto a los demás datos de ARIS.
CEREBRO = os.environ.get("ARIS_CEREBRO") or os.path.join(DATOS_PROYECTO, "cerebro")

# Videos: el programa SHORTS vive dentro de ARIS (sus programas pesados, node_modules y entornos de Python,
# en DATOS/shorts por enlace simbólico: en el disco NTFS irían lentos). Los videos terminados, con su
# descripción y hashtags, van a la carpeta de Videos.
SHORTS = os.environ.get("ARIS_SHORTS") or os.path.join(PROYECTO, "SHORTS")


def _carpeta_videos():
    try:
        with open(os.path.join(HOME, ".config", "user-dirs.dirs"), encoding="utf-8") as f:
            for linea in f:
                if linea.startswith("XDG_VIDEOS_DIR="):
                    return linea.split("=", 1)[1].strip().strip('"').replace("$HOME", HOME)
    except OSError:
        pass
    return os.path.join(HOME, "Videos")


VIDEOS = os.environ.get("ARIS_VIDEOS") or _carpeta_videos()
