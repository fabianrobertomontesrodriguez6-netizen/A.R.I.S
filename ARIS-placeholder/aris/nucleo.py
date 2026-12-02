"""El cerebro: recibe texto, decide qué hacer, aplica permisos y responde."""
import inspect
import logging
import re
import threading
import time

from . import config
from .biblioteca import Biblioteca
from .habilidades import AMARILLO, REGISTRO, ROJO, ErrorHabilidad, Respuesta
from .habilidades.libros import calificar_respuesta, responder_dudosa
from .cerebro import HUECOS, Cerebro, Etiquetador, Redactor
from .intenciones import EJEMPLOS, PARAMETRO_FIJO, interpretar
from .memoria import Memoria
from .sistema import Sistema
from .texto import clave, limpiar

log = logging.getLogger("aris")
_MACRO = "macro:"
_PREGUNTA = re.compile(r"^(?:que|qué|como|cómo|cual|cuál|cuales|cuáles|cuando|cuándo|donde|dónde|por ?que|"
                       r"por ?qué|para que|para qué|quien|quién|explica|dime|hay|se puede|puedo)\b", re.I)


_AUTO = object()
# Lo que pregunto cuando falta un dato, en vez de decir «no te entendí».
_PREGUNTAS = {
    "abrir": "¿Qué abro?", "buscar": "¿Qué busco?", "recordatorio": "¿Qué te recuerdo, y cuándo?",
    "recordar": "¿Qué anoto?", "definir": "¿Qué quieres que te explique?",
    "libros_buscar": "¿Qué busco en tus libros?", "crear_proyecto": "¿Cómo se llama el proyecto?",
    "abrir_proyecto": "¿Qué proyecto abro?", "papelera": "¿Qué archivo mando a la papelera?",
    "consultar": "¿Sobre qué?", "libros_tema": "¿Qué tema?", "olvidar": "¿Qué orden olvido?",
    "libro_anadir": "¿Qué libro? Dime su ruta.", "leer_libro": "¿Qué libro te leo?",
    "abrir_resultado": "¿Cuál de ellos?", "libro_quitar": "¿Qué libro olvido?",
    "carpeta_trabajo": "¿En qué carpeta? Dime la ruta.",
    "wikipedia": "¿Qué busco en la Wikipedia?",
}
# Si estoy esperando un dato, estas interpretaciones de la respuesta se toman como ese dato.
_RESPUESTA_LIBRE = {"definir", "libros_buscar", "seguimiento", "charla", "confirmar", "buscar"}
# Órdenes que no cuentan como «la última» para «otra vez».
_SIN_MEMORIA = {"repetir", "rehacer", "callar", "confirmar", "negar", "mas", "leer", "seguir_leyendo",
                "charla", "saludo", "aprobar", "rechazar", "examen_rendirse", "corregir", "ensenar"}
_NO_PROPONER = {"confirmar", "negar", "corregir", "ensenar", "callar", "charla", "saludo", "mas",
                "aprobar", "rechazar", "examen_rendirse", "olvidar"}


class Nucleo:
    def __init__(self, memoria=None, sistema=None, raiz_busqueda=None, biblioteca=_AUTO, sentido=_AUTO,
                 wikipedia=_AUTO):
        self.memoria = memoria or Memoria(config.BASE_DATOS)
        self.sistema = sistema or Sistema()
        self.raiz_busqueda = raiz_busqueda or config.RAIZ_BUSQUEDA
        if biblioteca is _AUTO:
            biblioteca = None if self.memoria.ruta == ":memory:" else \
                Biblioteca(self.memoria.ruta, config.BIBLIOTECA)
        self.biblioteca = biblioteca
        if sentido is _AUTO:
            from .sentido import cargar
            sentido = None if self.memoria.ruta == ":memory:" else cargar()
        self.sentido = sentido
        if biblioteca:
            biblioteca.sentido = sentido
            biblioteca.al_avisar = lambda texto: self.emitir("aviso", {"texto": texto,
                                                                      "habilidad": "biblioteca"})
        from .conceptos import Mapa
        self.mapa = Mapa(biblioteca) if biblioteca else None
        if wikipedia is _AUTO:
            from .wikipedia import cargar as cargar_wikipedia
            wikipedia = None if self.memoria.ruta == ":memory:" else cargar_wikipedia()
        self.wikipedia = wikipedia
        self.ultimo_uso = time.monotonic()
        self.duda_actual = None
        self.ultimos_resultados = []
        self.no_entendida = None
        self.no_entendida_ts = 0.0
        self.propuesta = None       # {"frase", "comando"}: aprender si el usuario dice «sí»
        self.ultimo_abierto = None  # lo último que abrí, para «ciérralo»
        # Hilo de la conversación
        self.esperando = None       # {"intencion", "param", "params"}: pregunté por un dato
        self.ultima_orden = None    # para «otra vez»
        self.ultima_respuesta = None    # para «repite»
        self.tema_actual = None     # de qué hablamos: «¿y en PHP?», «dame un ejemplo»
        self.ultima_intencion = None
        # Estado de la conversación con los libros.
        self.modo = None            # "libros" | "examen"
        self.lectura = None         # {"resultados", "i"}
        self.pasaje = None          # último fragmento mostrado
        self.examen = None          # tarjeta preguntada y aún sin responder
        self.examen_tema = None
        self.oyentes = []                 # funciones (tipo, datos) para avisos y aprobaciones
        # Cerebro neuronal: sus pesos se guardan solo para la ARIS de verdad (no en pruebas).
        carpeta = config.CEREBRO if self.memoria.ruta == config.BASE_DATOS else None
        self.carpeta_cerebro = carpeta
        self.clasificador = Cerebro(sentido, carpeta, biblioteca)
        self.etiquetador = Etiquetador(carpeta)
        self.redactor = Redactor.cargar(carpeta)
        self._lock = threading.RLock()
        self.reentrenar()

    # --- aprendizaje -------------------------------------------------------
    def reentrenar(self):
        pares = [(f, intencion) for intencion, frases in EJEMPLOS.items() for f in frases]
        pares += [(h["frase"], _MACRO + h["frase"]) for h in self.memoria.habilidades()]
        self.clasificador.entrenar(pares)

    def emitir(self, tipo, datos):
        for oyente in self.oyentes:
            try:
                oyente(tipo, datos)
            except Exception:
                log.exception("fallo en un oyente")

    # --- entrada principal -------------------------------------------------
    def procesar(self, texto, origen="texto"):
        t = limpiar(texto)
        if not t:
            return ""
        self.ultimo_uso = time.monotonic()
        with self._lock:
            self.memoria.episodio("usuario", t)
            respuesta = self.resolver(t, 0)
            self.memoria.episodio("aris", respuesta)
            if respuesta:
                self.ultima_respuesta = respuesta
            return respuesta

    def resolver(self, t, profundidad=0):
        if profundidad > 5:
            return "Esa habilidad se llama a sí misma; la detengo."
        macro = self.memoria.habilidad(t)
        if macro:
            return self._macro(macro, profundidad)
        interpretado = interpretar(t)
        if profundidad == 0 and self.esperando:
            esp, self.esperando = self.esperando, None
            if interpretado and interpretado[0] == "negar":
                return "Vale, lo dejo."
            otra, sim = self.clasificador.clasificar(t) if not interpretado else (None, 0)
            otra_orden = sim >= 0.72 and (otra or "").partition("/")[0] != esp["intencion"]
            if (not interpretado and not otra_orden) or (interpretado and interpretado[0] in _RESPUESTA_LIBRE):
                return self._hacer(esp["intencion"], dict(esp["params"], **{esp["param"]: t}), t,
                                   profundidad)
        if self.examen and (not interpretado or interpretado[0] in ("definir", "libros_buscar",
                                                                       "confirmar", "negar")):
            return calificar_respuesta(self, t)     # lo que digo es la respuesta a su pregunta
        if interpretado and interpretado[0] in ("libros_buscar", "definir") and self.clasificador.con_sentido:
            # «cómo te encuentras» encaja en el patrón de pregunta, pero por su sentido es charla.
            etq, sim = self.clasificador.clasificar(t)
            base = (etq or "").partition("/")[0]
            if sim >= 0.75 and base not in ("libros_buscar", "definir", "ejemplo") \
                    and not base.startswith(_MACRO):
                interpretado = None
        if interpretado:
            if self.examen and interpretado[0] not in ("mas", "examen_rendirse", "examen"):
                self.examen = None                    # cambié de tema: la pregunta queda sin nota
            if interpretado[0] not in ("confirmar", "negar"):
                self.propuesta = None
            return self._hacer(*interpretado, t, profundidad, proponer=True)
        etiqueta, sim = self.clasificador.clasificar(t)
        umbral_intencion, umbral_macro = (
            (config.UMBRAL_INTENCION_SENTIDO, config.UMBRAL_MACRO_SENTIDO) if self.clasificador.con_sentido
            else (config.UMBRAL_INTENCION, config.UMBRAL_MACRO))
        if etiqueta and etiqueta.startswith(_MACRO):
            macro = self.memoria.habilidad(etiqueta[len(_MACRO):]) if sim >= umbral_macro else None
            if macro:
                return self._macro(macro, profundidad)
        elif etiqueta and sim >= umbral_intencion:
            nombre, _, valor = etiqueta.partition("/")
            if self.examen:
                self.examen = None
            params = {PARAMETRO_FIJO[nombre]: valor} if valor else {}
            return self._hacer(nombre, self._rellenar(nombre, params, t), t, profundidad)
        self._no_entendi(t)
        if _PREGUNTA.match(t):
            try:
                encontrada = responder_dudosa(self, t)
            except Exception:
                log.exception("fallo al buscar en la biblioteca")
                encontrada = None
            if encontrada:
                return encontrada
        if profundidad == 0:
            self.memoria.duda_anotar(t)        # para repasarla esta noche
        return ("No te entendí. Si me dices «eso significa…» seguido de una orden que conozca, "
                "lo aprendo.")

    def _rellenar(self, nombre, params, t):
        """Entendí la orden por su parecido, no por la gramática: el etiquetador busca en la frase el
        dato que le falta («me abres el vscode porfa» → vscode), para no tener que preguntarlo."""
        hueco = HUECOS.get(nombre, (None,))[0]
        if not hueco or hueco in params or hueco not in inspect.signature(REGISTRO[nombre].fn).parameters:
            return params
        try:
            valor = self.etiquetador.extraer(t, nombre)
        except Exception:
            log.exception("fallo en el etiquetador")
            valor = None
        return dict(params, **{hueco: valor}) if valor else params

    def _faltan(self, nombre, params):
        firma = inspect.signature(REGISTRO[nombre].fn).parameters
        return [p for i, (p, v) in enumerate(firma.items())
                if i > 0 and v.default is inspect.Parameter.empty and p not in params]

    def _hacer(self, nombre, params, t, profundidad, proponer=False):
        """Ejecuta una intención ya entendida; si le falta un dato, lo pregunta y lo espera."""
        faltan = self._faltan(nombre, params)
        if faltan:
            h = REGISTRO[nombre]
            if len(faltan) == 1 and nombre in _PREGUNTAS and profundidad == 0:
                self.esperando = {"intencion": nombre, "param": faltan[0], "params": params}
                return _PREGUNTAS[nombre]
            return f"Para {h.descripcion} me falta algo. Prueba así: «{h.ejemplo}»."
        if profundidad == 0 and nombre not in ("confirmar", "negar", "corregir", "mas", "dudas"):
            self.duda_actual = None
            if self.modo == "dudas":
                self.modo = None
        respuesta = self.ejecutar(nombre, params)
        if profundidad == 0:
            if nombre not in _SIN_MEMORIA:
                self.ultima_orden = (nombre, dict(params))
            if proponer:
                respuesta = self._proponer_aprender(t, nombre, respuesta)
        return respuesta

    def _no_entendi(self, t):
        self.no_entendida, self.no_entendida_ts = t, time.monotonic()

    def _proponer_aprender(self, t, intencion, respuesta):
        """Si lo que acabo de entender es otra forma de decir lo que no entendí hace un momento,
        ofrezco aprenderlo: así ARIS se adapta a cómo hablas."""
        nf = self.no_entendida
        if (not nf or intencion in _NO_PROPONER or time.monotonic() - self.no_entendida_ts > 120
                or len(nf.split()) > 8 or _PREGUNTA.match(nf)):
            return respuesta
        # Solo si parecen la misma petición: comparten una palabra con contenido, o mi clasificador
        # ya sospechaba esta misma intención. «ábreme firefox» y luego «cierra firefox» no lo son.
        sospecha, sim = self.clasificador.clasificar(nf)
        sospecha = (sospecha or "").partition("/")[0]
        umbral = config.UMBRAL_INTENCION_SENTIDO if self.clasificador.con_sentido else config.UMBRAL_INTENCION
        palabras = lambda x: {w for w in clave(x).split() if len(w) >= 4}
        if sim >= umbral and sospecha != intencion:
            return respuesta
        if sospecha != intencion and not (palabras(nf) & palabras(t)):
            return respuesta
        self.no_entendida = None
        self.propuesta = {"frase": nf, "comando": t}
        extra = f"\n¿Era esto lo que querías decir con «{nf}»? Di «sí» y lo aprendo."
        voz = getattr(respuesta, "voz", None)
        return Respuesta(str(respuesta) + extra, voz=None if voz is None else voz + extra)

    def _macro(self, macro, profundidad):
        partes = [self.resolver(limpiar(p), profundidad + 1) for p in macro["pasos"]]
        voces = [getattr(p, "voz", None) or p for p in partes]
        return Respuesta(" ".join(partes), voz=" ".join(voces))

    # --- ejecución con permisos --------------------------------------------
    def ejecutar(self, nombre, params, aprobado=False):
        h = REGISTRO[nombre]
        try:
            if h.nivel == ROJO and not aprobado:
                descripcion = h.descripcion
                if h.preparar:
                    params, descripcion = h.preparar(self, **params)
                pid = self.memoria.pendiente_crear(nombre, params, descripcion)
                self.emitir("pedir_aprobacion",
                            {"pendiente": pid, "descripcion": descripcion, "habilidad": nombre})
                return (f"Necesito tu aprobación para {descripcion}. "
                        f"Di «aprueba {pid}» o «rechaza {pid}».")
            resultado = h.fn(self, **params)
        except ErrorHabilidad as e:
            return str(e)
        except Exception as e:
            log.exception("fallo en la habilidad %s", nombre)
            return f"Algo falló al {h.descripcion}: {e}"
        texto, reversa = resultado if isinstance(resultado, tuple) else (resultado, None)
        if h.accion:
            self.memoria.accion(nombre, params, h.nivel, texto, reversa)
        if h.nivel == AMARILLO:
            self.emitir("aviso", {"texto": texto, "habilidad": nombre})
        return texto

    def resolver_pendiente(self, pid, aprobado):
        with self._lock:
            if pid is None:
                todos = self.memoria.pendientes()
                if not todos:
                    return "No hay nada pendiente."
                if len(todos) > 1:
                    return f"Hay {len(todos)} pendientes; dime el número."
                p = todos[0]
            else:
                p = self.memoria.pendiente(pid)
                if not p:
                    return f"No hay ningún pendiente con el número {pid}."
            estado = "aprobado" if aprobado else "rechazado"
            self.memoria.pendiente_cerrar(p["id"], estado)
            self.emitir("pendiente_cerrado", {"pendiente": p["id"], "estado": estado})
            if not aprobado:
                return f"Descartado: {p['descripcion']}."
            return self.ejecutar(p["habilidad"], p["params"], aprobado=True)

    def recordatorios_vencidos(self):
        return self.memoria.recordatorios_vencidos()
