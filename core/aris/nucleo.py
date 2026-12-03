"""El cerebro: recibe texto, decide qué hacer, aplica permisos y responde."""
import inspect
import logging
import os
import re
import threading
import time

from . import config
from .biblioteca import Biblioteca
from .habilidades import AMARILLO, REGISTRO, ROJO, ErrorHabilidad, Respuesta, variar
from .habilidades.libros import calificar_respuesta, responder_dudosa
from .cerebro import HUECOS, Cerebro, Etiquetador, Redactor
from .intenciones import EJEMPLOS, PARAMETRO_FIJO, interpretar
from .habilidades.basicas import que_orden
from .memoria import Memoria
from .sistema import Sistema
from .texto import clave, limpiar, quitar_sugerencias

log = logging.getLogger("aris")
_MACRO = "macro:"
_PREGUNTA = re.compile(r"^(?:que|qué|como|cómo|cual|cuál|cuales|cuáles|cuando|cuándo|donde|dónde|por ?que|"
                       r"por ?qué|para que|para qué|quien|quién|explica|dime|hay|se puede|puedo)\b", re.I)


# «tuplas en python», «las listas»: un tema suelto, sin verbo; se explica como si preguntaras «qué es».
_TEMA_SUELTO = re.compile(r"(?i)^(?:(?:el|la|los|las|un|una|y|sobre)\s+)?[\wáéíóúñ#+.]+(?:\s+(?:en|de|del)\s+[\wáéíóúñ#+.]+)?$")

_AUTO = object()
# Lo que pregunto cuando falta un dato, en vez de decir «no te entendí».
_PREGUNTAS = {
    "abrir": "¿Qué abro?", "buscar": "¿Qué busco?", "carta_crear": "¿A qué empresa va dirigida la carta?", "recordatorio": "¿Qué te recuerdo, y cuándo?",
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
_SIN_MEMORIA = {"como_pedir", "repetir", "rehacer", "callar", "confirmar", "negar", "mas", "leer", "seguir_leyendo",
                "charla", "saludo", "aprobar", "rechazar", "examen_rendirse", "corregir", "ensenar",
                "nombre", "trato", "quien_soy", "hora_formato", "modo_avion", "correo_leer", "correo_configurar",
                "correo_borrar", "correo_regla", "tarea_retomar", "tarea_descartar", "documentarse", "traducir",
                "conversacion", "perfil_preguntar", "perfil_decir", "fuentes"}
_NO_PROPONER = {"como_pedir", "confirmar", "negar", "corregir", "ensenar", "callar", "charla", "saludo", "mas",
                "aprobar", "rechazar", "examen_rendirse", "olvidar", "nombre", "trato"}
# Datos cortos (un nombre, un programa, un libro): una frase larga no es la respuesta a «¿cómo se llama?».
_DATO_CORTO = {"crear_proyecto", "abrir", "abrir_proyecto", "leer_libro", "libro_quitar", "olvidar", "papelera",
               "abrir_resultado", "buscar", "cerrar"}
# «dímelo aquí», «no sé», «para qué»: contestan a la pregunta, pero no son el dato que pedí.
_REPLICA = re.compile(r"^(?:dimelo|damelo|hazlo|ponlo|escribelo|muestramelo|no se|ni idea|para que|por que|"
                      r"como que|que\??$|eh|cualquiera|el que sea|lo que quieras|tu eliges|elige tu)\b", re.I)
# En un examen, lo que empieza así es una petición nueva, no la respuesta a la pregunta.
_PETICION = re.compile(r"^(?:dime|dame|hazme|haz|pon|ponme|abre|abreme|crea|creame|busca|buscame|cierra|quiero|"
                       r"necesito|puedes|podrias|explicame|ensename|muestrame|escribeme|llamame|me llamo|"
                       r"recuerdame|recuerda|lee|leeme|cambia|quita|activa|olvida|para|deja)\b", re.I)


# Trabajos largos que merece la pena apuntar aunque no cambien nada (si se cortan, quizá quieras retomarlos).
_LARGAS = {"video_guion", "video_hacer", "entrenarse", "entrenarse_github", "libro_anadir", "importar_guias",
           "correo_borrar", "entrenarse_ia", "libro_descargar"}


def reubicar_ajustes(memoria):
    """Las rutas que guardo (proyectos, carpeta de trabajo, último guion), a donde estén ahora."""
    for k in ("proyectos", "carpeta_trabajo", "video_actual"):
        v = memoria.ajuste(k)
        if v and config.reubicar(v) != v:
            memoria.ajustar(k, config.reubicar(v))


def _titulo(descripcion):
    """La primera línea de una descripción con lista («mandar a la papelera 3 correos:»), sin los dos puntos."""
    return descripcion.splitlines()[0].rstrip(" :")


def _se_apunta(h):
    return h.accion or h.nombre in _LARGAS


def _describir(h, params):
    datos = [str(v) for k, v in params.items() if isinstance(v, (str, int, float)) and str(v).strip()]
    if h.nombre == "correo_borrar" and params.get("correos"):
        datos = [f"{len(params['correos'])} correos"]
    extra = ", ".join(datos)
    return h.descripcion + (f" ({extra[:80]})" if extra else "")


class Nucleo:
    def __init__(self, memoria=None, sistema=None, raiz_busqueda=None, biblioteca=_AUTO, sentido=_AUTO,
                 wikipedia=_AUTO):
        self.memoria = memoria or Memoria(config.BASE_DATOS)
        self.sistema = sistema or Sistema()
        self.raiz_busqueda = raiz_busqueda or config.RAIZ_BUSQUEDA
        if self.memoria.ruta == config.BASE_DATOS:
            reubicar_ajustes(self.memoria)       # el disco pudo cambiar de nombre o de PC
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
        # Correo y calendario: solo en la ARIS de verdad (en las pruebas se ponen a mano).
        self.correo = self.calendario = self.internet = None
        self.sin_saber = None       # lo último que no supe responder (para «documéntate» / «búscalo»)
        if self.memoria.ruta == config.BASE_DATOS:
            from .correo import cargar as cargar_correo
            from .internet import cargar as cargar_internet
            self.correo, self.calendario = cargar_correo(self.memoria.ruta)
            self.internet = cargar_internet()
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
        self.turno_actual = None    # id en la memoria de lo que acabas de decir (para no contármelo a mí misma)
        # Lo que te ofrezco al terminar («¿Quieres que te haga un archivo .py con estos ejemplos?»): si dices «sí»,
        # lo hago. {"pregunta", "intencion", "params"}. Lo pone la habilidad en ctx.oferta.
        self.oferta = None
        self.habilidad_turno = None
        self.habilidad_anterior = None
        # Las dos opciones de un plan (pedido de Fabián, 3 dic): hago la A y la ventana enseña la B. Una habilidad
        # que elige entre varias cosas (qué programa, qué archivo) deja en `alternativa` la segunda mejor.
        self.alternativa = None     # {"ruta", "nombre"}: lo que habría elegido en segundo lugar
        self.eleccion = None        # lo que elegí («Shotcut», «bloque-07.pdf»)
        self.plan_b = None          # {"frase", "pasos"}: lo que hago si dices «usa la opción B»
        self._registro_plan = None  # [(paso, intención, texto, ok, elección, alternativa)] mientras hago un plan
        self._recuperar_contexto()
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
        extra = None
        if carpeta:                            # en la ARIS de verdad: tus programas, proyectos y libros
            from .cerebro import rellenos_reales
            extra = rellenos_reales(self.sistema, self.memoria.ajuste("proyectos"), biblioteca)
        self.etiquetador = Etiquetador(carpeta, extra, al_arrancar=carpeta is not None)
        self.redactor = Redactor.cargar(carpeta)
        self.variar = carpeta is not None      # respuestas con variaciones (en pruebas, siempre la misma)
        self.por_confirmar = None   # {"frase", "etiqueta"}: la entendí por parecido; ¿acerté?
        self.equivocada = None      # frase que entendí mal según me acabas de decir
        self._lock = threading.RLock()
        self.tarea_actual, self.tarea_en_fondo = None, False
        self.memoria.tareas_interrumpidas()     # lo que dejó a medias la ARIS anterior (cierre, apagón)
        # Al arrancar no se hace esperar: con la red guardada ya responde y se pone al día en segundo plano.
        self.reentrenar(al_arrancar=carpeta is not None)

    # --- aprendizaje -------------------------------------------------------
    def pares_entrenamiento(self):
        """Ejemplos de órdenes, habilidades enseñadas y lo aprendido de tus correcciones."""
        from .aprendizaje import pares_aprendidos
        pares = [(f, intencion) for intencion, frases in EJEMPLOS.items() for f in frases]
        pares += [(h["frase"], _MACRO + h["frase"]) for h in self.memoria.habilidades()]
        from .externos import pares_externos
        from .ia import pares_ia
        return pares + pares_aprendidos(self.memoria) + pares_externos(self.memoria) + pares_ia(self.memoria)

    def reentrenar(self, al_arrancar=False):
        self.clasificador.entrenar(self.pares_entrenamiento(), al_arrancar=al_arrancar)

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
            self.turno_actual = self.memoria.episodio("usuario", t)
            self._revisar_lo_anterior(t)
            self.habilidad_anterior = self.habilidad_turno       # «bien», «esa no»: ¿a qué responde?
            oferta, self.oferta, self.habilidad_turno, self._fallo_turno = self.oferta, None, None, False
            reintento, self.reintento = getattr(self, "reintento", None), None
            self.alternativa = self.eleccion = None
            self._plan_emitido = False
            respuesta = self._usar_plan_b(t)
            if respuesta is None:
                respuesta = self._contestar_oferta(t, oferta)
            if respuesta is None:
                respuesta = self._planificar(t)       # varias cosas en una frase, o «está en tal carpeta»
            aclarado = self._aclaracion(t) if respuesta is None and reintento else None
            if aclarado:
                # «haz un video sobre PO» → no lo encontré → «Programacion Orientada a Objetos»: lo intento con eso
                respuesta = self._hacer(reintento["nombre"],
                                       dict(reintento["params"], **{reintento.get("hueco", "tema"): aclarado}), t, 0)
            if respuesta is None:
                respuesta = self.resolver(t, 0)
            respuesta = self._pulir(respuesta)
            self.memoria.episodio("aris", str(respuesta))
            if respuesta:
                self.ultima_respuesta = respuesta
            if not self._plan_emitido and self.alternativa and self.habilidad_turno in self._CON_ARCHIVO:
                # una sola orden, pero con otra opción (otro editor, otro archivo parecido): también la enseño
                self._emitir_plan(t, [(t, self.habilidad_turno, str(respuesta), not self._fallo_turno,
                                       self.eleccion, self.alternativa)])
            self._guardar_contexto()
            self.emitir("contexto", self.contexto_ui())
            return respuesta

    # Órdenes que hacen algo grande (un video, un entrenamiento, un documento, un proyecto): solo si las pides con sus
    # palabras. Que la red vea la frase parecida no basta (pedido de Fabián: «si no le digo «haz un video sobre X»,
    # no hace nada»).
    _EXPLICITAS = {
        "video_guion": r"\bvideos?\b|\bguion|\bshorts?\b", "video_nuevo": r"\bvideos?\b|\bguion", "video_hacer": r"\bvideos?\b",
        "entrenarse": r"entren", "entrenarse_github": r"github", "entrenarse_ia": r"\bias?\b|groq|inteligencia",
        "documento_crear": r"documento|\bword\b|\bpdf\b|informe", "carta_crear": r"carta|solicitud|candidatura|presentacion", "crear_proyecto": r"proyecto",
        "papelera_vaciar": r"papelera", "correo_borrar": r"correo|mail|papelera",
    }

    def _lo_pediste(self, nombre, t):
        patron = self._EXPLICITAS.get(nombre)
        return not patron or bool(re.search(patron, clave(t)))

    # Lo que te ofrezco por defecto después de cada cosa (si la habilidad no ofreció otra). Solo si salió bien.
    def _oferta_por_defecto(self, nombre):
        tema = re.sub(r"(?i)^(?:(?:que|qué) (?:es|son)|como funcionan?|(?:el|la|los|las|un|una|unos|unas))\s+", "",
                      str(self.tema_actual or "")).strip()
        tema = re.sub(r"(?i)^(?:el|la|los|las|un|una)\s+", "", tema)
        if not tema or getattr(self, "_fallo_turno", False):
            return None
        from .internet import es_codigo
        if nombre in ("definir", "libros_buscar", "wikipedia", "documentarse", "buscar_web", "libros_tema"):
            if es_codigo(tema) or nombre == "definir":
                return {"pregunta": f"¿Quieres que te ponga un ejemplo de {tema}?", "intencion": "ejemplo",
                        "params": {"tema": tema}}
            return {"pregunta": f"¿Quieres que te prepare un documento sobre {tema} para que lo tengas a mano?",
                    "intencion": "documento_crear", "params": {"tema": tema}}
        if nombre == "revisar_codigo" and getattr(self, "ultimos_errores", None):
            return {"pregunta": "¿Te llevo al primer error en el editor?", "intencion": "ir_al_error", "params": {}}
        return None

    # Habilidades donde sí se enseñan órdenes: porque tú preguntaste cómo se pide algo.
    _ENSENAN_ORDENES = {"ayuda", "como_pedir", "que_orden"}

    # --- el planificador: varias órdenes en una frase ------------------------------------------------------
    _DONDE = re.compile(r"(?i)^(?:(?:cierto|perdon|perdona|ah|oye|no|ojo|bueno),?\s+)*(?:el (?:archivo|documento|pdf|fichero)|eso|"
                        r"lo|la carpeta)?\s*(?:esta|está|estan|están|se encuentra|lo tengo|lo puse|lo guarde|lo guardé)\s+"
                        r"(?:en|dentro de)\s+(?P<donde>.+?)(?:,?\s+(?:perdon|perdona|disculpa|sorry))?$")
    _REPITE = re.compile(r"(?i)^(?:y )?(?:haz|has|hazme) (?:lo que te (?:pedi|pedí|dije)|lo mismo|lo de antes)|"
                         r"(?:intentalo|inténtalo|prueba|hazlo) (?:otra vez|de nuevo|ahora)$")

    def _planificar(self, t):
        from .planificador import partir, ruta_hablada
        entera = interpretar(t)
        if entera and entera[0] in self._COMPUESTAS:
            return None                           # «abre la consola y ejecuta ls» es una sola orden
        pasos = partir(t)
        unico = len(pasos) == 1
        if unico and not (self._DONDE.match(t) and getattr(self, "plan_fallido", None)):
            if entera and entera[0] in self._CON_ARCHIVO:
                self.plan_fallido = t             # «está en tal carpeta» justo después: lo repito ahí
            return None
        hechos, repetido = [], False
        self._registro_plan = []
        for p in pasos:
            m = self._DONDE.match(p)
            if m:
                carpeta = ruta_hablada(m.group("donde"))
                if not carpeta:
                    hechos.append((p, f"No encuentro la carpeta «{m.group('donde')}».", False))
                    continue
                self.pista_carpeta = carpeta
                previo, self.plan_fallido = getattr(self, "plan_fallido", None), None
                if previo and not repetido:
                    repetido = True
                    hechos.append((p, f"Vale, busco en {carpeta}.", True))
                    self.pista_manda = True       # la carpeta que me corriges manda sobre la que dijiste antes
                    try:
                        hechos += self._pasos(partir(previo))
                    finally:
                        self.pista_manda = False
                else:
                    hechos.append((p, f"Vale, lo busco en {carpeta}.", True))
                continue
            if self._REPITE.match(p):
                previo, self.plan_fallido = getattr(self, "plan_fallido", None), None
                if previo and not repetido:
                    repetido = True
                    hechos += self._pasos(partir(previo))
                elif not repetido:
                    hechos.append((p, "No tengo nada pendiente de antes.", False))
                continue
            if repetido and self._ya_hecho(p, hechos):
                continue                          # «cópiatelo» después de repetir lo que ya incluía copiarlo
            hechos += self._pasos([p])
        if not repetido and (any(not ok for _, _, ok in hechos) or
                             any((interpretar(p) or ("",))[0] in self._CON_ARCHIVO for p in pasos)):
            self.plan_fallido = t                 # si me dices dónde está o lo corriges, lo repito
        registro, self._registro_plan = self._registro_plan, None
        if registro:
            self._emitir_plan(t, registro)
        return self._informe(hechos)

    # --- las dos opciones de un plan (la ventana las enseña a la izquierda) ------------------------------------
    # Cómo se pide cada paso de la opción B a partir de la ruta alternativa (programa .desktop o archivo).
    _VERBO_B = {"abrir": "abre", "abrir_archivo": "abre", "documento_leer": "léeme",
                "biblioteca_copiar": "copia a tu biblioteca"}
    _USAR_B = re.compile(r"^(?:(?:vale|ok|mejor|no)\s*,?\s+)?(?:usa|haz|hazlo con|prefiero|quiero|elijo|pon)?\s*"
                         r"(?:la\s+)?(?:opcion|alternativa|otra opcion)\s*b?$|^(?:usa|haz|elijo|prefiero)\s+la\s+b$")

    @staticmethod
    def _resumen(texto, largo=90):
        linea = str(texto or "").strip().split("\n")[0]
        return linea if len(linea) <= largo else linea[:largo - 1] + "…"

    def _emitir_plan(self, frase, registro, hecho="a", b_previa=None):
        """Mando a la ventana lo que hice (A) y lo que habría hecho con la segunda mejor elección (B)."""
        a = [{"paso": p, "hace": self._resumen(r), "eleccion": e, "ok": ok} for p, _, r, ok, e, _ in registro]
        pasos_b, b, cambia = [], [], False
        for p, intencion, r, ok, e, alt in registro:
            verbo = self._VERBO_B.get(intencion or "")
            if alt and verbo:
                cambia = True
                pasos_b.append(f"{verbo} {alt['ruta']}")
                b.append({"paso": pasos_b[-1], "hace": f"{alt['nombre']} en vez de {e}" if e else alt["nombre"],
                          "eleccion": alt["nombre"], "cambia": True})
            else:
                pasos_b.append(p)
                b.append({"paso": p, "hace": "igual que en A", "eleccion": e, "cambia": False})
        if b_previa:                                 # acabo de hacer la B: la otra opción es volver a la A
            pasos_b, b, cambia = b_previa, [{"paso": x, "hace": x, "eleccion": None, "cambia": True}
                                            for x in b_previa], True
        self.plan_b = {"frase": frase, "pasos": pasos_b} if cambia else None
        self._plan_emitido = True
        self.emitir("plan", {"frase": frase, "hecho": hecho, "a": a, "b": b if cambia else None})

    def _usar_plan_b(self, t):
        """«usa la opción B» (o el botón de la ventana): rehago el plan con la otra elección."""
        if not self._USAR_B.match(clave(t)):
            return None
        plan = self.plan_b
        if not plan:
            return "No tengo ninguna opción B ahora mismo."
        self._registro_plan = []
        try:
            hechos = self._pasos(list(plan["pasos"]))
        finally:
            registro, self._registro_plan = self._registro_plan, None
        from .planificador import partir
        self._emitir_plan(plan["frase"], registro or [], hecho="b", b_previa=partir(plan["frase"]))
        return self._informe(hechos)

    def contexto_ui(self):
        """Dónde estoy mirando, para la ventana: la carpeta de trabajo, el archivo a mano y de qué hablamos."""
        objeto = getattr(self, "objeto", None) or {}
        archivo = objeto.get("ruta") if isinstance(objeto, dict) else None
        carpeta = None
        try:
            carpeta = self.memoria.ajuste("carpeta_trabajo")
        except Exception:
            pass
        if archivo:
            import os
            carpeta = archivo if os.path.isdir(archivo) else os.path.dirname(archivo)
        return {"carpeta": carpeta or getattr(self, "pista_carpeta", None) or self.raiz_busqueda,
                "archivo": archivo, "tema": str(self.tema_actual or "") or None,
                "pista": getattr(self, "pista_carpeta", None)}

    def _ya_hecho(self, p, hechos):
        i = interpretar(p)
        return bool(i) and i[0] in getattr(self, "_hecho_nombres", set())

    # Órdenes que buscan un archivo: si luego me dices «está en tal carpeta», las repito allí.
    _CON_ARCHIVO = {"abrir", "abrir_archivo", "documento_leer", "biblioteca_copiar", "crear_archivo"}
    _COMPUESTAS = {"consola_ejecutar", "ensenar", "recordatorio", "apagar", "corregir", "buscar_web", "nota", "recordar"}
    # «pónmelo», «léemelo», «cópiatelo», «ábrelo»: dependen de lo que hizo el paso anterior
    _DEPENDE = re.compile(r"(?i)\b\w+(?:melo|mela|telo|tela|selo|lo|la|los|las)\b|\b(?:eso|ese|esa|esto)\b")

    def _pasos(self, pasos):
        from .planificador import corregir
        salida = []
        self._hecho_nombres = getattr(self, "_hecho_nombres", set())
        self.en_plan = True
        try:
            return self._pasos_en_plan(pasos, salida, corregir)
        finally:
            self.en_plan = False

    def _pasos_en_plan(self, pasos, salida, corregir):
        fallo = False
        for p in pasos:
            if fallo and self._DEPENDE.search(clave(p)):
                salida.append((p, f"No hice «{p}» porque el paso anterior no salió.", False))
                continue
            self.oferta = None                    # solo vale la oferta del último paso
            self._fallo_turno, self._no_entendido = False, False
            self.alternativa = self.eleccion = None
            i = interpretar(p) or interpretar(corregir(p))
            if i:
                r = self._hacer(i[0], i[1], p, 1)
                self._hecho_nombres.add(i[0])
            else:
                r = self.resolver(corregir(p), 1)
            ok = not (self._fallo_turno or self._no_entendido)
            if self._no_entendido:
                r = f"Este paso no lo sé hacer todavía: «{p}»."
            fallo = fallo or not ok
            salida.append((p, str(r), ok))
            if self._registro_plan is not None:
                self._registro_plan.append((p, i[0] if i else None, str(r), ok, self.eleccion, self.alternativa))
        return salida

    def _informe(self, hechos):
        self._hecho_nombres = set()
        if not hechos:
            return None
        if len(hechos) == 1:
            return hechos[0][1]
        lineas = [f"{n}. {'' if ok else '✗ '}{texto}" for n, (_, texto, ok) in enumerate(hechos, 1)]
        bien = sum(ok for _, _, ok in hechos)
        voz = ("Hecho." if bien == len(hechos) else
               f"Hice {bien} de {len(hechos)} cosas; te dejo en pantalla lo que no pude.")
        largas = [texto for _, texto, ok in hechos if ok and len(texto) > 200]
        if largas and bien == len(hechos):
            voz = largas[-1]                      # si una era leerte algo, eso es lo que digo en voz alta
        return Respuesta("\n".join(lineas), voz=voz)

    @staticmethod
    def _aclaracion(t):
        """Un tema suelto, sin ser una orden ni una pregunta: «Programacion Orientada a Objetos», «me refiero a X»."""
        t = re.sub(r"(?i)^(?:no,?\s+)?(?:me refiero a|quiero decir|o sea|osea|digo|es|sobre|de)\s+", "", t.strip())
        if t and len(t.split()) <= 7 and "?" not in t and not interpretar(t) and not _PREGUNTA.match(t):
            return t
        return None

    def _contestar_oferta(self, t, oferta):
        """«sí» / «dale» / «hazlo» a lo que te ofrecí → lo hago; «no» → lo dejo. Otra cosa: sigue la conversación."""
        if not oferta:
            return None
        i = interpretar(t)
        if i and i[0] == "confirmar":
            self.propuesta = None
            return self._hacer(oferta["intencion"], dict(oferta.get("params") or {}), t, 0)
        if i and i[0] == "negar":
            self.propuesta = None
            return "Vale, no lo hago."
        return None

    def _pulir(self, respuesta):
        """Sin sugerirte órdenes (pedido de Fabián, 3 dic) y, si tengo algo que ofrecerte, te lo pregunto."""
        if self.oferta is None and self.habilidad_turno:
            try:
                self.oferta = self._oferta_por_defecto(self.habilidad_turno)
            except Exception:
                log.exception("no pude preparar la oferta")
        if respuesta is None or self.habilidad_turno in self._ENSENAN_ORDENES:
            texto, voz = respuesta, getattr(respuesta, "voz", None)
        else:
            texto = quitar_sugerencias(str(respuesta)) or "Dime qué necesitas exactamente."
            voz = getattr(respuesta, "voz", None)
            voz = quitar_sugerencias(voz) if voz else None
        if self.oferta and self.oferta.get("pregunta"):
            texto = f"{texto}\n\n{self.oferta['pregunta']}"
            voz = f"{voz or texto} {self.oferta['pregunta']}" if voz else None
        return Respuesta(str(texto), voz=voz) if (voz or isinstance(respuesta, Respuesta)) else texto

    # El hilo de la conversación vivía solo en la RAM: cada reinicio (la carga en caliente, un corte, cerrar la
    # ventana) lo borraba y ARIS olvidaba de qué hablábamos. Ahora se guarda en la base de datos tras cada turno.
    # plan_fallido / pista_carpeta / objeto: «está en tal carpeta, haz lo que te pedí» y «ábrelo» tras reiniciarme.
    _CONTEXTO = ("tema_actual", "ultima_intencion", "ultima_orden", "plan_fallido", "pista_carpeta", "objeto",
                 "ultimo_libro", "plan_b", "borrador", "direccion_hallada")

    def _guardar_contexto(self):
        if self.memoria.ruta == ":memory:":
            return
        try:
            datos = {k: getattr(self, k, None) for k in self._CONTEXTO}
            datos["ultima_respuesta"] = str(self.ultima_respuesta)[:2000] if self.ultima_respuesta else None
            self.memoria.contexto_guardar(datos)
        except Exception:
            log.exception("no pude guardar el contexto")

    def _recuperar_contexto(self):
        if self.memoria.ruta == ":memory:":
            return
        d = self.memoria.contexto_cargar()
        for k in self._CONTEXTO + ("ultima_respuesta",):
            v = d.get(k)
            if v is not None:
                setattr(self, k, tuple(v) if k == "ultima_orden" and isinstance(v, list) else v)
        if d:
            log.info("contexto recuperado: tema=%s, última orden=%s", d.get("tema_actual"),
                     (d.get("ultima_orden") or [None])[0])

    _DE_TI = re.compile(r"\b(?:mi|mis|yo)\b", re.I)
    _GENERICAS = (None, "seguimiento", "definir", "libros_buscar", "consultar", "charla")
    _DATO_TUYO = re.compile(r"\b(?:como se llama(?:ba)?|cual (?:es|era)|quien (?:es|era)|de que (?:raza|color|marca) "
                            r"(?:es|era)|cuantos anos tiene|cuando (?:es|era|cumple)) (?:mi|mis) (\w+(?: \w+)?)$")

    def _sobre_ti(self, t, interpretado):
        """Una pregunta sobre algo tuyo que ya me contaste, dicha de una forma que la gramática no conoce
        («y cómo se llamaba mi perro»): si una palabra coincide con un dato de tu perfil, respondo con él
        en vez de buscar en los libros. Lo deciden tus datos, no una regla por cada forma de preguntar."""
        if (interpretado or (None,))[0] not in self._GENERICAS or not self._DE_TI.search(t):
            return interpretado
        if not (_PREGUNTA.match(t) or t.rstrip().endswith("?") or re.match(r"(?i)^(?:y|oye|pues|sabes|te acuerdas)\b", t)):
            return interpretado
        f = self.memoria.perfil_buscar(t)
        if f:
            return "perfil_preguntar", {"sujeto": f["sujeto"]}
        # No está en el perfil: ¿me lo contaste alguna vez? (la conversación entera está guardada)
        palabras = {w for w in clave(t).split() if len(w) > 3}
        for d in self.memoria.buscar_episodios(t, limite=40, antes_de=self.turno_actual):
            i = interpretar(limpiar(d["texto"]))
            if i and i[0] == "perfil_decir" and palabras & set(clave(i[1].get("sujeto", "")).split()):
                return "perfil_preguntar", {"sujeto": i[1]["sujeto"]}
        # Pregunta por un dato tuyo que nunca me diste («cómo se llamaba mi perro»): no busco en los libros.
        m = self._DATO_TUYO.search(clave(t))
        return ("perfil_preguntar", {"sujeto": m.group(1)}) if m else interpretado

    def _revisar_lo_anterior(self, t):
        """Si la orden anterior la entendí por parecido, lo que dices ahora dice si acerté: «no, eso no»
        o «eso significa…» → me equivoqué (la apunto como duda y espero la corrección); cualquier
        otra cosa → acerté, y la frase entra en el próximo entrenamiento."""
        pc, self.por_confirmar = self.por_confirmar, None
        self.equivocada = None
        if not pc:
            return
        i = interpretar(t)
        if i and (i[0] in ("negar", "corregir") or i == ("charla", {"tipo": "frustracion"})):
            self.memoria.duda_anotar(pc["frase"])
            self._no_entendi(pc["frase"])          # «eso significa …» la corrige
            self.equivocada = pc["frase"]
        else:
            self.memoria.correccion(pc["frase"], pc["etiqueta"], "implicita")

    def resolver(self, t, profundidad=0):
        if profundidad > 5:
            return "Esa habilidad se llama a sí misma; la detengo."
        macro = self.memoria.habilidad(t)
        if macro:
            return self._macro(macro, profundidad)
        interpretado = interpretar(t)
        if not interpretado and profundidad == 0:
            from .planificador import corregir
            c = corregir(t)
            if c != t and interpretar(c):         # «habre el docmuneto» → «abre el documento»
                t, interpretado = c, interpretar(c)
        if profundidad == 0:
            interpretado = self._sobre_ti(t, interpretado)
        if profundidad == 0 and self.esperando:
            esp, self.esperando = self.esperando, None
            if interpretado and interpretado[0] == "negar":
                if esp.get("tarea"):
                    self.memoria.tarea_cerrar(esp["tarea"], "descartada")
                return "Vale, lo dejo."
            otra, sim = self.clasificador.clasificar(t) if not interpretado else (None, 0)
            otra_orden = sim >= 0.72 and (otra or "").partition("/")[0] != esp["intencion"]
            if esp["intencion"] in _DATO_CORTO and not interpretado and (
                    len(t.split()) > 4 or _PETICION.match(t) or _REPLICA.match(t)):
                if not otra_orden:                  # «dímelo aquí en chat» no es el nombre de un proyecto
                    h = REGISTRO[esp["intencion"]]
                    return (f"Eso no me sirve como respuesta, así que lo dejo. Cuando quieras {h.descripcion}, "
                            f"dímelo así: «{h.ejemplo}».")
            elif (not interpretado and not otra_orden) or (interpretado and interpretado[0] in _RESPUESTA_LIBRE):
                if esp.get("tarea"):
                    self.memoria.tarea_borrar(esp["tarea"])    # llegó el dato: ya no está a medias
                return self._hacer(esp["intencion"], dict(esp["params"], **{esp["param"]: t}), t,
                                   profundidad)
        if self.examen and (not interpretado or interpretado[0] in ("definir", "libros_buscar",
                                                                       "confirmar", "negar")):
            if _PETICION.match(t) and len(t.split()) >= 3:
                self.examen = None                  # me pides otra cosa: dejo la pregunta sin nota
            else:
                return calificar_respuesta(self, t)     # lo que digo es la respuesta a su pregunta
        ruta_pegada = os.path.expanduser(t.strip().strip("'\"")) if t.strip()[:1] in "/~'\"" else None
        if not interpretado and ruta_pegada and os.path.exists(ruta_pegada):
            # Una ruta pegada tal cual: la abro (antes la red la confundía con otra orden, como hacer una carta)
            return self._hacer("abrir_archivo" if os.path.isfile(ruta_pegada) else "abrir",
                               {"que": ruta_pegada} if os.path.isfile(ruta_pegada) else {"objetivo": ruta_pegada},
                               t, profundidad)
        if not interpretado and getattr(self, "borrador", None) and re.fullmatch(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", t.strip()):
            return self._hacer("correo_enviar", {"para": t.strip()}, t, profundidad)   # la dirección para el borrador
        if not interpretado and re.fullmatch(r"\d+", t.strip()):
            # Un número suelto sin nada pendiente: no lo busco en los libros (salían cosas como «(1, 2) (1, 3)»)
            return f"¿{t.strip()} de qué, Señor? No tengo nada pendiente que se responda con un número."
        if interpretado and interpretado[0] == "como_pedir" and not que_orden(self, interpretado[1].get("orden")):
            interpretado = None      # «cómo hago para que mi código compile» no pregunta por una orden mía
        if interpretado and interpretado[0] in ("libros_buscar", "definir") and self.clasificador.con_sentido:
            # «cómo te encuentras» encaja en el patrón de pregunta, pero por su sentido es charla.
            etq, sim = self.clasificador.clasificar(t)
            base = (etq or "").partition("/")[0]
            # Solo charla: una pregunta («qué es una lista en python») no puede acabar lanzando una orden
            # (un guion de video, un entrenamiento) porque la red la vea parecida.
            if sim >= 0.75 and base in ("charla", "saludo", "chiste", "estado"):
                interpretado = None
        if profundidad == 0 and not self.esperando:
            from .habilidades.paginas import desvio
            web = desvio(self, t, interpretado)        # trabajando en una página: «bien», «esa no», «borra la galería»
            if web:
                return self._hacer(web[0], web[1], t, profundidad)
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
        elif etiqueta and sim >= umbral_intencion and self._lo_pediste(etiqueta.partition("/")[0], t):
            nombre, _, valor = etiqueta.partition("/")
            if self.examen:
                self.examen = None
            params = {PARAMETRO_FIJO[nombre]: valor} if valor else {}
            if profundidad == 0 and nombre not in _SIN_MEMORIA and nombre not in _NO_PROPONER:
                self.por_confirmar = {"frase": t, "etiqueta": etiqueta}
            return self._hacer(nombre, self._rellenar(nombre, params, t), t, profundidad)
        self._no_entendi(t)
        if _PREGUNTA.match(t) or _TEMA_SUELTO.match(t):
            try:
                encontrada = responder_dudosa(self, t)
            except Exception:
                log.exception("fallo al buscar en la biblioteca")
                encontrada = None
            if encontrada:
                return encontrada
        if profundidad == 0:
            self.memoria.duda_anotar(t)        # para repasarla esta noche
        return self._no_se(t, etiqueta, sim)

    def _no_se(self, t, etiqueta, sim):
        """Qué digo cuando no entiendo: si sospecho algo, lo propongo; si no, varío la frase."""
        self._no_entendido = True
        base = (etiqueta or "").partition("/")[0]
        h = REGISTRO.get(base)
        try:
            _, _, nada = self.clasificador.opinion(t) if getattr(self.clasificador, "red", None) else (0, 0, 0.0)
        except Exception:
            nada = 0.0
        if h and sim >= 0.45 and nada < 0.5 and base not in _NO_PROPONER and base not in ("seguimiento", "ayuda") \
                and self._lo_pediste(base, t):
            return variar(self, [
                "No te entendí del todo. ¿Querías {d}? Dímelo, por ejemplo, así: «{e}».",
                "No estoy segura. ¿Era {d}? Prueba con «{e}» y, si es eso, aprendo tu forma de decirlo.",
            ], d=h.descripcion, e=h.ejemplo)
        return variar(self, [
            "No te entendí. Si me dices «eso significa…» seguido de una orden que conozca, lo aprendo.",
            "No te he entendido. ¿Me lo dices de otra forma?",
            "Eso aún no lo sé hacer. Di «ayuda» para ver lo que sé, o enséñamelo con «eso significa…».",
            "No lo pillo. Repítemelo con otras palabras y, si lo entiendo, aprendo tu forma de decirlo.",
        ])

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
                return self.preguntar_dato(nombre, faltan[0], params)
            return f"Para {h.descripcion} me falta algo. Prueba así: «{h.ejemplo}»."
        if profundidad == 0 and nombre not in ("confirmar", "negar", "corregir", "mas", "dudas"):
            self.duda_actual = None
            if self.modo == "dudas":
                self.modo = None
        if profundidad == 0:
            self.habilidad_turno = nombre
        respuesta = self.ejecutar(nombre, params)
        if profundidad == 0:
            if nombre not in _SIN_MEMORIA:
                self.ultima_orden = (nombre, dict(params))
            if proponer:
                respuesta = self._proponer_aprender(t, nombre, respuesta)
        return respuesta

    def preguntar_dato(self, nombre, param, params, tid=None):
        """Pregunto el dato que falta y lo apunto como tarea a medias, por si no llega la respuesta."""
        h = REGISTRO[nombre]
        if tid is None:
            for t in self.memoria.tareas_sin_terminar():       # la misma pregunta otra vez: no la apunto dos veces
                if t["estado"] == "a_medias" and t["habilidad"] == nombre and t["params"] == params:
                    self.memoria.tarea_borrar(t["id"])
            tid = self.memoria.tarea_crear(nombre, params, h.descripcion, estado="a_medias", falta=param)
        self.esperando = {"intencion": nombre, "param": param, "params": params, "tarea": tid}
        return _PREGUNTAS[nombre]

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
                texto = (f"Necesito tu aprobación para {descripcion.rstrip()}\n\nDi «aprueba {pid}» o «rechaza {pid}»."
                         if "\n" in descripcion else
                         f"Necesito tu aprobación para {descripcion}. Di «aprueba {pid}» o «rechaza {pid}».")
                if "\n" in descripcion:          # una lista: en voz, solo lo primero
                    return Respuesta(texto, voz=f"Necesito tu aprobación para {_titulo(descripcion)}. Te dejo la "
                                                f"lista en pantalla. Di aprueba {pid} o rechaza {pid}.")
                return texto
            tid = self.memoria.tarea_crear(nombre, params, _describir(h, params)) if _se_apunta(h) else None
            self.tarea_actual, self.tarea_en_fondo = tid, False
            try:
                resultado = h.fn(self, **params)
            except ErrorHabilidad:
                if tid:
                    self.memoria.tarea_borrar(tid)     # una explicación («no existe ese archivo»), no una tarea
                raise
            except Exception as e:
                if tid:
                    self.memoria.tarea_cerrar(tid, "fallida", str(e)[:300])
                raise
            if tid and not self.tarea_en_fondo:
                self.memoria.tarea_cerrar(tid, "hecha")
        except ErrorHabilidad as e:
            self._fallo_turno = True
            firma = inspect.signature(h.fn).parameters
            # Si me aclaras lo que faltaba, lo reintento: el tema de un video, o lo que te pregunté («¿Qué resumo?»)
            hueco = "tema" if "tema" in firma else next(
                (p for p in ("que", "q") if p in firma and not str(params.get(p) or "").strip()), None)
            if hueco:
                self.reintento = {"nombre": nombre, "params": dict(params), "hueco": hueco}
            return str(e)
        except Exception as e:
            log.exception("fallo en la habilidad %s", nombre)
            return f"Algo falló al {h.descripcion}: {e}"
        finally:
            self.tarea_actual = None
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
                return f"Descartado: {_titulo(p['descripcion'])}."
            return self.ejecutar(p["habilidad"], p["params"], aprobado=True)

    def recordatorios_vencidos(self):
        return self.memoria.recordatorios_vencidos()
