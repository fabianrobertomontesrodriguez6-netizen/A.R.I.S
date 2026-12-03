"""El navegador interno de ARIS: un Firefox propio, sin ventana, que vive en su carpeta.

No usa el Firefox de Fabián ni abre ventanas: ARIS busca, lee y aprende por dentro.
  sistema/linux-x64/navegador   el motor (Firefox de Playwright, ~320 MB en disco)
  datos/usuario/navegador       su perfil: cookies y sesiones (WhatsApp, Instagram…), solo suyo

RAM (medido en el i5-2430M): ~500-600 MB mientras está abierto. Por eso se abre solo cuando hace falta y se
cierra solo tras unos minutos sin uso. Para lo sencillo (buscar, leer una página normal) ni se abre: basta una
descarga directa. Se usa cuando la página necesita JavaScript o el buscador no responde a la descarga directa.

Playwright (síncrono) exige que todo se haga desde el mismo hilo: un hilo propio recibe los trabajos por una
cola y los demás esperan su resultado.
"""
import html as _html
import logging
import os
import queue
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import config

log = logging.getLogger("aris")

MOTOR = os.path.join(config.SISTEMA, "navegador")
PERFIL = os.path.join(config.DATOS, "navegador")
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", MOTOR)

# Firefox ligero: un solo proceso de contenido, sin imágenes, sin caché en disco ni telemetría.
PREFERENCIAS = {
    "dom.ipc.processCount": 1, "dom.ipc.processCount.webIsolated": 1, "fission.autostart": False,
    "permissions.default.image": 2, "browser.cache.memory.capacity": 16384, "browser.cache.disk.enable": False,
    "media.autoplay.default": 5, "browser.sessionhistory.max_total_viewers": 0, "dom.ipc.keepProcessesAlive.web": 0,
    "browser.tabs.remote.warmup.enabled": False, "network.prefetch-next": False, "network.dns.disablePrefetch": True,
    "extensions.update.enabled": False, "app.update.enabled": False, "toolkit.telemetry.enabled": False,
    "datareporting.policy.dataSubmissionEnabled": False, "browser.aboutConfig.showWarning": False,
}
AGENTE_WEB = "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
INACTIVO = 180          # segundos sin uso antes de cerrarlo


class SinNavegador(Exception):
    """El motor no está instalado (ver instalar.sh) o no arranca."""


def disponible():
    return os.path.isdir(MOTOR) and any(n.startswith("firefox") for n in os.listdir(MOTOR))


class Navegador:
    def __init__(self, perfil=PERFIL, inactivo=INACTIVO):
        self.perfil = perfil
        self.inactivo = inactivo
        self._cola = queue.Queue()
        self._hilo = None
        self._lock = threading.Lock()
        self._ctx = self._pw = None
        self._visible = False
        self.usado = 0.0

    # --- el hilo del navegador --------------------------------------------------------------
    def _asegurar_hilo(self):
        with self._lock:
            if not self._hilo or not self._hilo.is_alive():
                self._hilo = threading.Thread(target=self._bucle, name="navegador", daemon=True)
                self._hilo.start()

    def _bucle(self):
        while True:
            try:
                trabajo = self._cola.get(timeout=15)
            except queue.Empty:
                if self._ctx and time.monotonic() - self.usado > self.inactivo and not self._visible:
                    self._cerrar()
                continue
            if trabajo is None:
                self._cerrar()
                return
            fn, visible, resultado = trabajo
            try:
                self._abrir(visible)
                self.usado = time.monotonic()
                resultado.put((True, fn(self._ctx)))
            except Exception as e:      # el que pidió el trabajo decide qué hacer
                resultado.put((False, e))
            finally:
                self.usado = time.monotonic()

    def _abrir(self, visible=False):
        if self._ctx and visible == self._visible:
            return
        self._cerrar()
        if not disponible():
            raise SinNavegador("El navegador interno no está instalado (sistema/linux-x64/navegador).")
        from playwright.sync_api import sync_playwright
        os.makedirs(self.perfil, exist_ok=True)
        self._pw = sync_playwright().start()
        self._ctx = self._pw.firefox.launch_persistent_context(
            self.perfil, headless=not visible, locale="es-ES",
            firefox_user_prefs=PREFERENCIAS if not visible else dict(PREFERENCIAS, **{"permissions.default.image": 1}),
            viewport={"width": 1280, "height": 900})
        self._visible = visible
        log.info("navegador: abierto (%s)", "con ventana" if visible else "sin ventana")

    def _cerrar(self):
        try:
            if self._ctx:
                self._ctx.close()
            if self._pw:
                self._pw.stop()
        except Exception:
            log.exception("navegador: fallo al cerrar")
        if self._ctx:
            log.info("navegador: cerrado (libero su memoria)")
        self._ctx = self._pw = None
        self._visible = False

    def hacer(self, fn, visible=False, tiempo=90):
        """Ejecuta fn(contexto) en el hilo del navegador y devuelve su resultado."""
        self._asegurar_hilo()
        resultado = queue.Queue()
        self._cola.put((fn, visible, resultado))
        try:
            ok, valor = resultado.get(timeout=tiempo)
        except queue.Empty:
            raise TimeoutError("el navegador interno no respondió a tiempo") from None
        if not ok:
            raise valor
        return valor

    def cerrar(self):
        if self._hilo and self._hilo.is_alive():
            self._cola.put(None)

    @property
    def abierto(self):
        return self._ctx is not None

    # --- lo que ARIS hace con él ------------------------------------------------------------
    def pagina(self, url, esperar="domcontentloaded", tiempo=45):
        """(url final, html) de una página, con su JavaScript ejecutado."""
        def fn(ctx):
            p = ctx.new_page()
            try:
                p.goto(url, timeout=tiempo * 1000, wait_until=esperar)
                try:
                    p.wait_for_load_state("networkidle", timeout=4000)
                except Exception:
                    pass
                return p.url, p.content()
            finally:
                p.close()
        return self.hacer(fn, tiempo=tiempo + 15)

    def mostrar(self, url):
        """Abre una ventana del navegador de ARIS (para que inicies sesión una vez: WhatsApp, Instagram…).
        La sesión queda guardada en su perfil; luego ARIS la usa sin ventana."""
        def fn(ctx):
            p = ctx.pages[0] if ctx.pages else ctx.new_page()
            p.goto(url, timeout=60000)
            return p.url
        return self.hacer(fn, visible=True)

    def ocultar(self):
        """Vuelve a trabajar sin ventana (cierra la visible; la sesión queda guardada)."""
        self.hacer(lambda ctx: None, visible=False)


# --- buscar en la web ------------------------------------------------------------------------

def _bajar(url, tiempo=20):
    peticion = urllib.request.Request(url, headers={"User-Agent": AGENTE_WEB, "Accept-Language": "es-ES,es;q=0.9"})
    with urllib.request.urlopen(peticion, timeout=tiempo) as r:
        return r.read().decode("utf-8", errors="replace")


def resultados_ddg(pagina, n=8):
    """[{titulo, url, resumen}] de la página de resultados de DuckDuckGo (versión HTML)."""
    salida = []
    for m in re.finditer(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>(.*?)(?=<a[^>]+class="result__a"|$)',
                         pagina, re.S):
        href, titulo, resto = m.groups()
        if "duckduckgo.com/y.js" in href or "ad_domain" in href:        # anuncios
            continue
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(_html.unescape(href)).query)
        url = q.get("uddg", [_html.unescape(href)])[0]
        if url.startswith("//"):
            url = "https:" + url
        r = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', resto, re.S)
        limpio = lambda s: _html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()     # noqa: E731
        salida.append({"titulo": limpio(titulo), "url": url, "resumen": limpio(r.group(1) if r else "")})
        if len(salida) >= n:
            break
    return salida


def buscar(q, n=8, navegador=None):
    """Busca en DuckDuckGo. Primero con una descarga directa (sin abrir nada); si el buscador no responde así,
    con el navegador interno."""
    url = "https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": q, "kl": "es-es"})
    try:
        res = resultados_ddg(_bajar(url), n)
        if res:
            return res
    except (urllib.error.URLError, OSError) as e:
        log.info("navegador: búsqueda directa falló (%s); pruebo con el navegador interno", e)
    if navegador is None:
        return []
    _, pagina = navegador.pagina(url)
    return resultados_ddg(pagina, n)


def leer(url, navegador=None, minimo=600):
    """HTML de una página. Descarga directa primero; si viene casi vacía (la arma JavaScript), el navegador."""
    pagina = ""
    try:
        pagina = _bajar(url)
    except urllib.error.HTTPError as e:
        if e.code not in (403, 406, 429, 503) or navegador is None:
            raise
    texto = re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", pagina, flags=re.S)
    if len(texto.split()) * 6 < minimo and navegador is not None:
        _, pagina = navegador.pagina(url)
    return pagina


_NAVEGADOR = None


def compartido():
    """El navegador de esta ARIS (uno solo para todo: buscar, aprender, mensajería)."""
    global _NAVEGADOR
    if _NAVEGADOR is None and disponible():
        _NAVEGADOR = Navegador()
    return _NAVEGADOR


def cerrar_compartido(espera=15):
    """Al cerrarse o recargarse ARIS: cierro su Firefox para no dejarlo huérfano gastando RAM."""
    nv = _NAVEGADOR
    if nv and nv._hilo and nv._hilo.is_alive():
        nv.cerrar()
        nv._hilo.join(espera)
