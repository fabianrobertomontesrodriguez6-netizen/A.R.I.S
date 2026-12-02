"""Rutas y ajustes. Todo se puede cambiar con variables de entorno."""
import os

HOME = os.path.expanduser("~")
# Carpeta de ARIS (la que contiene core/): aquí van sus datos grandes (Wikipedia, modelos).
PROYECTO = os.environ.get("ARIS_PROYECTO") or os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
DATOS_PROYECTO = os.path.join(PROYECTO, "datos")
DATOS = os.environ.get("ARIS_DATOS") or os.path.join(
    os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local", "share"), "aris")
BASE_DATOS = os.path.join(DATOS, "aris.db")
SOCKET = os.environ.get("ARIS_SOCKET") or os.path.join(
    os.environ.get("XDG_RUNTIME_DIR") or DATOS, "aris.sock")
RAIZ_BUSQUEDA = os.environ.get("ARIS_RAIZ") or HOME
# Carpeta de libros: lo que se copie aquí se lee e indexa solo.
BIBLIOTECA = os.environ.get("ARIS_BIBLIOTECA") or os.path.join(HOME, "ARIS-Biblioteca")

UMBRAL_INTENCION = 0.55   # similitud mínima para aceptar lo que dice el clasificador
UMBRAL_MACRO = 0.75       # similitud mínima para lanzar una habilidad enseñada
# Con el modelo de sentido la similitud mezcla significado y letras: otros umbrales.
UMBRAL_INTENCION_SENTIDO = 0.57
UMBRAL_MACRO_SENTIDO = 0.78

# Voz: motores y modelos descargados una vez; después todo funciona sin internet.
MODELOS = os.path.join(DATOS, "modelos")
# Piper y Vosk viven en un entorno virtual propio (DATOS/venv).
VENV_PYTHON = os.path.join(DATOS, "venv", "bin", "python")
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
