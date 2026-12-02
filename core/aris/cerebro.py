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
from .intenciones import PATRON_ALGORITMOS, Clasificador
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


def _recordar(clave, valor, carpeta):
    """En la ARIS de verdad se guarda solo la última red de cada tipo: si no, cada reentreno dejaba la
    anterior en memoria para siempre (la RAM crecía con las horas). En las pruebas se guardan todas."""
    if carpeta:
        for k in [k for k in _memoria_proceso if k[0] == clave[0] and k != clave]:
            del _memoria_proceso[k]
    _memoria_proceso[clave] = valor


def _con_cache(nombre, huella, carpeta, entrenar, viejo=False):
    """La red guardada si sus datos no han cambiado; si no, la entrena y la guarda.
    Con viejo=True y una red guardada de datos anteriores, la devuelve igual (marcada «viejo») para no hacer
    esperar al arrancar: quien llama la reentrena en segundo plano."""
    clave = (nombre, huella)
    if clave in _memoria_proceso:
        return _memoria_proceso[clave]
    ruta = os.path.join(carpeta, f"{nombre}.npz") if carpeta else None
    if ruta and os.path.isfile(ruta):
        try:
            red, extra = Red.cargar(ruta)
            if extra.get("huella") == huella:
                _recordar(clave, (red, extra), carpeta)
                return red, extra
            if viejo:
                log.info("cerebro: arranco con la %s guardada y me reentreno en segundo plano", nombre)
                return red, dict(extra, viejo=True)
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
    _recordar(clave, (red, extra), carpeta)
    return red, extra


def _al_dia_en_fondo(nombre, huella, carpeta, entrenar, poner):
    """Reentrena en otro hilo y cambia la red en caliente al terminar (sin cortar a nadie)."""
    def trabajar():
        try:
            red, extra = _con_cache(nombre, huella, carpeta, entrenar)
            poner(red, extra)
            log.info("cerebro: %s al día, cambiada en caliente", nombre)
        except Exception:
            log.exception("fallo al reentrenar %s en segundo plano", nombre)
    threading.Thread(target=trabajar, daemon=True, name=f"cerebro-{nombre}").start()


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
mi mujer dice que ya es tarde
mi esposa esta cocinando
mi hijo esta jugando
hoy fui al medico
manana tengo que trabajar temprano
se fue la luz otra vez
volvio la corriente
la bateria del portatil ya no sirve
tengo que comprar un cargador nuevo
el apagon duro dos horas
estoy aprendiendo a programar en c sharp
estoy haciendo un juego
el juego ya casi funciona
me gusta como quedo la interfaz
el orbe se ve bonito
creo que voy a cambiar el color
eso me parece bien
me parece buena idea
no estoy seguro
no se que hacer con este error
a lo mejor es un problema de permisos
el disco es ntfs
estaba viendo una pelicula
ayer jugue al futbol
la comida estaba buena
que calor hace hoy
hace frio
me voy a duchar y vuelvo
espera un momento
dejame pensar
a ver que pasa
ya veremos
bueno
pues nada
ok entiendo
vale vale
claro claro
interesante lo que dices
eso lo sabia
me lo explico un amigo
lo vi en youtube
el profesor no vino hoy
la clase de hoy fue aburrida
tengo muchas tareas
la conexion va muy lenta
el wifi va fatal hoy
internet no carga
la red esta caida
el navegador va lento
firefox se colgo
el vscode se cerro solo
la terminal se quedo pillada
""".strip().splitlines()


def galimatias(n, rng):
    """Ristras sin sentido («blablabla zzz», «asdf qwer»): tampoco son órdenes."""
    silabas = ["bla", "ja", "je", "zz", "mm", "eh", "xd", "asd", "qwe", "lol", "ña", "pff", "tra", "lala", "tu",
               "ke", "plu", "xy", "gh", "uf", "ah", "oh", "brr", "tic", "toc"]
    salida = ["blablabla", "bla bla bla", "blablabla z", "bla bla", "jajaja", "jejeje", "jaja", "xd", "zzz", "mmm",
              "asdf", "asdfgh", "qwerty", "hmm", "ehh", "uff", "ajam", "pff", "lalala", "tralala", "jkl", "asdf jkl",
              "ñlkj", "poiu", "zxcv", "qwer asdf", "fgfg", "hjkl", "sdfsdf", "dddd", "aaaa", "kkkk"] * 3
    filas = ["qwertyuiop", "asdfghjklñ", "zxcvbnm"]
    for _ in range(n // 3):          # aporreos de teclado: letras vecinas
        f = rng.choice(filas)
        i = rng.randrange(len(f) - 3)
        salida.append(f[i:i + rng.randint(3, 6)] + (" " + rng.choice(filas)[:rng.randint(2, 4)] if rng.random() < 0.3 else ""))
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
        self._actual = (None, [])       # (red, etiquetas): se cambian juntas, también en caliente
        self.lineal = None
        self._q = None

    @property
    def red(self):
        return self._actual[0]

    @property
    def etiquetas(self):
        return self._actual[1]

    def entrenar(self, pares, al_arrancar=False):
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

        red, extra = _con_cache("intenciones", huella, self.carpeta, entrenar, viejo=al_arrancar)
        self._actual = (red, extra["etiquetas"])
        if extra.get("viejo"):
            def poner(r, e):
                self._actual = (r, e["etiquetas"])
            _al_dia_en_fondo("intenciones", huella, self.carpeta, entrenar, poner)
        self.lineal = Lineal.entrenar(self._matriz, [e for _, e in pares], self.sentido) \
            if self._matriz is not None else None

    def opinion(self, texto):
        """(etiqueta, probabilidad) según la red, y la probabilidad de que no sea una orden."""
        red, etiquetas = self._actual
        p = red.probabilidades([rasgos_frase(texto)])[0]
        i = int(p.argmax())
        return etiquetas[i], float(p[i]), float(p[etiquetas.index(NADA)])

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
        lin, plin = self.lineal.opinion(self._q) if self.lineal is not None and self._q is not None \
            else (None, 0.0)
        if lin not in (None, NADA, etq) and plin >= 0.65 and sims.get(lin, 0.0) >= 0.45 and sim < 0.95:
            return lin, max(sims[lin], 0.45 + 0.5 * plin)    # el sentido ve claro lo que el vecino no
        if neuronal == NADA and nada >= 0.6 and sim < 0.85 and not (lin == etq and plin >= 0.5):
            return etq, min(sim, 0.4)                       # no parece una orden: no la disparo
        apoyo = sims.get(neuronal, 0.0)
        segunda = sims[orden[1]] if len(orden) > 1 else 0.0
        if neuronal != etq and neuronal in orden[:2] and sim - segunda < 0.06 and p >= 0.6 and apoyo >= 0.4:
            return neuronal, max(apoyo, 0.45 + 0.5 * p)      # el vecino duda entre dos: desempata la red
        # La red solo refuerza o corrige si el vecino más cercano también ve algo parecido: con frases
        # muy distintas a todo lo que conoce, una red pequeña se equivoca con mucha seguridad.
        if neuronal == etq and p >= 0.5 and sim >= 0.45:
            return etq, max(sim, 0.45 + 0.5 * p)            # las dos opinan lo mismo
        if neuronal not in (etq, NADA) and p >= 0.85 and apoyo >= 0.45 and sim < 0.85:
            return neuronal, max(apoyo, 0.45 + 0.5 * p)      # la red está muy segura y el vecino duda
        return etq, sim


class Lineal:
    """Regresión logística sobre el vector de sentido de la frase (384 números del modelo MiniLM).
    Ve el significado entero de la frase, no sus palabras: acierta paráfrasis que el vecino más
    cercano y la red de rasgos dudan («arráncame el vscode», «ya terminé con firefox»). Pesa < 100 KB
    y se entrena en menos de un segundo con los vectores que el clasificador ya tiene calculados."""
    ESCALA = 4.0            # los vectores están normalizados: estirarlos da probabilidades más firmes

    def __init__(self, W, b, etiquetas):
        self.W, self.b, self.etiquetas = W, b, etiquetas

    @classmethod
    def entrenar(cls, matriz, etiquetas_pares, sentido, vueltas=400, ritmo=0.5, l2=1e-3):
        try:
            nada = sentido.frases(NO_ORDENES)
        except Exception:
            log.exception("no pude vectorizar las frases que no son órdenes")
            return None
        X = np.vstack([matriz, nada]).astype(np.float32) * cls.ESCALA
        etiquetas_y = list(etiquetas_pares) + [NADA] * len(nada)
        etiquetas = sorted(set(etiquetas_y))
        idx = {e: i for i, e in enumerate(etiquetas)}
        y = np.array([idx[e] for e in etiquetas_y])
        C = len(etiquetas)
        Y = np.eye(C, dtype=np.float32)[y]
        cuenta = np.bincount(y, minlength=C)
        peso = ((len(y) / (C * np.maximum(cuenta, 1))) ** 0.5)[y][:, None].astype(np.float32)
        W = np.zeros((X.shape[1], C), np.float32)
        b = np.zeros(C, np.float32)
        for _ in range(vueltas):
            z = X @ W + b
            z -= z.max(1, keepdims=True)
            p = np.exp(z)
            p /= p.sum(1, keepdims=True)
            g = (p - Y) * peso / len(y)
            W -= ritmo * (X.T @ g + l2 * W)
            b -= ritmo * g.sum(0)
        return cls(W, b, etiquetas)

    def opinion(self, q):
        z = (np.asarray(q, np.float32) * self.ESCALA) @ self.W + self.b
        p = np.exp(z - z.max())
        p /= p.sum()
        i = int(p.argmax())
        return self.etiquetas[i], float(p[i])


# Órdenes que deshacen algo: solo si la frase lo dice (el sentido confunde «abre» y «cierra»).
CON_SEGURO = {
    "cerrar": re.compile(r"\b(?:cierr\w*|cerr\w*|quita\w*|mata\w*|termin\w*|apag\w*|fuera|sal\w* de|"
                         r"(?:ya )?no (?:quiero|necesito|uso)|deja de)\b"),
}

CON_SEGURO.update({
    # El sentido confunde subir y bajar, y aprobar y rechazar: cada una necesita su palabra.
    "volumen/subir": re.compile(r"\b(?:sub\w*|aument\w*|mas (?:alto|fuerte|duro|volumen|sonido)|duro"
                                r"|no (?:se )?(?:oye|oigo|escucho|se escucha))\b"),
    "volumen/bajar": re.compile(r"\b(?:baj\w*|reduc\w*|menos|fuerte|alto|molest\w*|ruido|flojit\w*|suave\w*)\b"),
    "volumen/silenciar": re.compile(r"\b(?:silenci\w*|mute\w*|sin (?:sonido|audio|volumen)|call\w*"
                                    r"|quit\w* (?:el )?(?:sonido|audio))\b"),
    "aprobar": re.compile(r"\b(?:aprueb\w*|aprob\w*|acept\w*|autoriz\w*|adelante|hazlo|dale|permit\w*)\b"),
    "rechazar": re.compile(r"\b(?:rechaz\w*|descart\w*|cancel\w*|denieg\w*|no lo hagas|no,? gracias|ni hablar)\b"),
    # Código de muestra solo si se nombra algo que sé escribir («el código ya funciona» no es un pedido).
    "plantilla_codigo": re.compile(r"\b(?:hola mundo|hello world|bucles?|ciclos?|loop|for|while|if|condicional\w*"
                                   r"|funcion(?:es)?|clases?|metodos?|leer|teclado|entrada)\b"),
    "papelera_vaciar": re.compile(r"\b(?:papelera|basura)\b"),
    # Órdenes con su tema propio: sin nombrarlo, no son ellas («qué sueño tengo» no es «qué videos tengo»).
    "video_lista": re.compile(r"\b(?:videos?|shorts?|guion\w*|reels?|tiktoks?)\b"),
    "correo_nuevos": re.compile(r"\b(?:correos?|e-?mails?|mails?|bandeja|gmail|mensajes?|escrit\w*|llegad\w*|llego)\b"),
    "correo_leer": re.compile(r"\b(?:correos?|e-?mails?|mails?|mensajes?)\b"),
    "correo_buscar": re.compile(r"\b(?:correos?|e-?mails?|mails?|mensajes?|escrit\w*)\b"),
    "agenda": re.compile(r"\b(?:calendario|agenda|eventos?|citas?|reunion\w*|compromisos?|hoy|manana|semana|lunes|martes"
                         r"|miercoles|jueves|viernes|sabado|domingo)\b"),
    # «ayer terminé el proyecto» cuenta algo; abrirlo pide un verbo de abrir o de ponerse a trabajar.
    "abrir_proyecto": re.compile(r"\b(?:abr\w*|trabaj\w*|segu\w*|sigo|sigue|continu\w*|vamos|entr\w*|pon\w*|carg\w*"
                                 r"|retom\w*|volv\w*|vuelv\w*|metete|llevame)\b"),
    # Las skills del 2 dic (tarde): cada una necesita su palabra.
    "temporizador": re.compile(r"\b(?:temporizador\w*|cuenta atras)\b"),     # «avísame en 20 min» es un recordatorio
    "cronometro/empezar": re.compile(r"\bcronometr\w*"), "cronometro/parar": re.compile(r"\bcronometr\w*"),
    "recordatorio_borrar": re.compile(r"\b(?:recordatorios?|alarmas?|avisos?)\b"),
    "calcular": re.compile(r"\d|\b(?:cuenta|calcula\w*|raiz|cuanto (?:es|son|da)|mas|menos|por|entre|dividido)\b"),
    "convertir": re.compile(r"\b(?:convierte\w*|pasa\w*|cuant[oa]s|equivale\w*|grados|metros?|kilos?|dolares?|euros?|pesos?"
                            r"|millas?|litros?|gigas?)\b"),
    # «qué es una lista» habla de Python, no de mis notas: hace falta pedir que apunte algo.
    "nota": re.compile(r"\b(?:notas?|apunta\w*|anota\w*|anade\w*|agrega\w*|mete\w*|pon\w*)\b"),
    "notas_leer": re.compile(r"\b(?:notas?|lista de (?:la )?compras?|mi lista|mis listas)\b"),
    "captura": re.compile(r"\b(?:captura|pantallazo|screenshot|pantalla)\b"),
    "brillo/subir": re.compile(r"\b(?:brillo|oscur\w*|pantalla)\b"), "brillo/bajar": re.compile(r"\b(?:brillo|brilla\w*|pantalla)\b"),
    "musica/pausar": re.compile(r"\b(?:pausa\w*|para|paralo|deten\w*|stop)\b"),    # «baja la música» es el volumen
    "musica/siguiente": re.compile(r"\b(?:cancion|tema|pista|siguiente)\b"),
    "musica/que": re.compile(r"\b(?:cancion|tema|suena|sonando|musica)\b"),
    "buscar_web": re.compile(r"\b(?:internet|google\w*|youtube|web|online|navegador|red)\b"),
    "abrir_web": re.compile(r"\b(?:youtube|gmail|github|facebook|whatsapp|linkedin|drive|instagram|twitter|pagina|web|\w+\.com)\b"),
    "clima": re.compile(r"\b(?:tiempo|clima|llov\w*|lluvia|temperatura|grados|calor|frio|pronostico|paraguas|viento|sol)\b"),
    "git_commit": re.compile(r"\b(?:commit\w*|comit|git)\b"), "git_push": re.compile(r"\b(?:push\w*|sube|subir|github|remoto)\b"),
    "git_estado": re.compile(r"\b(?:cambi\w*|estado|status|git)\b"),
    "proyecto_info": re.compile(r"\b(?:proyecto|repo|repositorio)\b"),
    "codigo_definicion": re.compile(r"\b(?:defin\w*|declar\w*|archivo)\b"),
    "codigo_buscar": re.compile(r"\b(?:proyecto|codigo|repo|repositorio)\b"),
    "comando": re.compile(r"\b(?:comando|terminal|consola|uso|usa|ejemplos?)\b"),
    "algoritmo": re.compile(rf"\b(?:{PATRON_ALGORITMOS}|algoritmos?)\b"),
    "chiste": re.compile(r"\b(?:chistes?|reir|gracios\w*|broma)\b"),
    "entrenarse": re.compile(r"\b(?:entren\w*|aprende)\b"),
    # Correo: borrar, clasificar y enseñar importancia necesitan su verbo y hablar del correo.
    "correo_borrar": re.compile(r"^(?=.*\b(?:borr\w*|elimin\w*|tir\w*|quit\w*|suprim\w*|papelera|limpi\w*)\b)"
                                r"(?=.*\b(?:correos?|e-?mails?|mails?|bandeja|gmail|buzon)\b)"),
    "correo_importancia": re.compile(r"^(?=.*\b(?:importan\w*|urgent\w*|priori\w*|clasific\w*|orden\w*|separ\w*)\b)"
                                     r"(?=.*\b(?:correos?|e-?mails?|mails?|bandeja|gmail)\b)"),
    "correo_regla": re.compile(r"^(?=.*\b(?:importan\w*|urgent\w*|basura|spam|publicidad|propaganda|igual)\b)"
                               r"(?=.*\b(?:correos?|e-?mails?|mails?)\b)"),
    "traducir": re.compile(r"\b(?:traduc\w*|ingles|espanol|castellano|como se dice|significa)\b"),
    "diccionario_aprender": re.compile(r"\b(?:diccionario|ingles|idiomas?)\b"),
    "documentarse": re.compile(r"\b(?:document\w*|inform\w*|investig\w*|averigu\w*|internet|buscalo|wikipedia)\b"),
    # Tareas: retomar o descartar algo exige decirlo.
    # («sigue con la lectura» es seguir leyendo: «sigue»/«continúa» solo valen si se nombra la tarea).
    "tarea_retomar": re.compile(r"\b(?:retom\w*|reanud\w*|reintent\w*|tareas?)\b"),
    "tarea_descartar": re.compile(r"\btareas?\b"),
    # Mandar a la papelera pasa por aprobación, pero mejor no proponerlo si la frase no lo dice.
    "papelera": re.compile(r"\b(?:borr\w*|elimin\w*|papelera|basura|tir\w*|suprim\w*|deshaz\w* de)\b"),
})

# Y al revés: lo que la frase niega no se hace.
NI_HABLAR = {"abrir": re.compile(r"\b(?:no (?:quiero|necesito|uses|abras|pongas)|ya no|termin\w* con|acab\w* con"
                                r"|(?:esta|va|anda|funciona) (?:muy |super |un poco |algo )?(?:lent\w*|rapid\w*|fatal|mal|bien|caid\w*))\b"),
             "papelera": re.compile(r"\bno (?:borres|elimines|tires|quiero borrar|lo borres)\b"),
             "correo_borrar": re.compile(r"\bno (?:borres|elimines|tires|quiero borrar|lo borres|los borres)\b"),
             "cerrar": re.compile(r"\bno (?:cierres|lo cierres|quiero cerrar)\b")}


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
    "papelera": ("ruta", ["borra {X}", "borra el archivo {X}", "elimina {X}", "manda {X} a la papelera",
                          "tira {X} a la basura", "quiero borrar {X}", "deshazte de {X}", "borrame {X}"]),
    "recordatorio": ("resto", ["recuerdame {X}", "avisame {X}", "no me dejes olvidar {X}", "acuerdame {X}",
                               "ponme un recordatorio para {X}", "pon una alarma para {X}"]),
    "libro_quitar": ("titulo", ["olvida el libro {X}", "quita el libro {X}", "saca {X} de la biblioteca",
                                "ya no quiero el libro {X}", "borra el libro {X}"]),
    "editor_ajuste": ("editor", ["mi editor es {X}", "usa {X} para programar", "quiero programar con {X}",
                                 "abre el codigo con {X}", "a partir de ahora usa {X}"]),
    "carpeta_trabajo": ("ruta", ["trabajo en {X}", "estoy trabajando en {X}", "mi carpeta es {X}",
                                 "trabajemos en {X}", "ahora estoy en {X}"]),
    "libro_anadir": ("ruta", ["añade el libro {X}", "lee el pdf {X}", "aprendete {X}", "agrega el documento {X}",
                              "estudia el libro {X}"]),
    "concepto_mapa": ("a", ["mapa de {X}", "con que se relaciona {X}", "relaciones de {X}",
                            "que tiene que ver con {X}", "conexiones de {X}"]),
    "olvidar": ("frase", ["olvida {X}", "olvida la orden {X}", "ya no hagas {X}", "borra la habilidad {X}",
                          "olvidate de {X}"]),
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
    "ruta": ["/home/yo/notas.txt", "~/Descargas/viejo.zip", "el borrador", "informe.docx", "la carpeta temporal",
             "/media/disco/fotos", "~/proyectos/web", "~/ARIS-Biblioteca/libro.pdf", "practica.pdf", "el archivo viejo",
             "/home/yo/php/POO", "Ej-7.php", "la foto vieja"],
    "resto": ["llamar a mama en diez minutos", "sacar la basura a las ocho", "estudiar mañana", "pagar la luz el lunes",
              "tomar la pastilla en una hora", "la reunion a las cinco", "apagar el horno en media hora"],
    "editor": ["kate", "vscode", "visual studio code", "vim", "gedit", "sublime", "neovim", "nano", "geany"],
    "frase": ["modo programar", "buenos dias", "hora de estudiar", "a programar", "modo trabajo", "repasa git"],
}


def rellenos_reales(sistema=None, proyectos=None, biblioteca=None, tope=40):
    """Tus programas, proyectos y libros: el dato real se parecerá más a lo que el etiquetador aprendió."""
    extra = {}
    try:
        apps = sorted(sistema.aplicaciones())[:tope] if sistema else []
    except Exception:
        apps = []
    if apps:
        extra["programa"] = extra["objetivo"] = apps
    try:
        nombres = sorted(n for n in os.listdir(proyectos) if not n.startswith("."))[:tope] if proyectos else []
    except OSError:
        nombres = []
    if nombres:
        extra["nombre"] = [n.replace("_", " ") for n in nombres]
    try:
        titulos = sorted(plano(l["titulo"]).lower() for l in biblioteca.libros())[:tope] if biblioteca else []
    except Exception:
        titulos = []
    if titulos:
        extra["titulo"] = titulos
    return extra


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

    def __init__(self, carpeta=None, extra=None, al_arrancar=False):
        self.rellenos = {k: list(v) for k, v in RELLENOS.items()}
        for tipo, valores in (extra or {}).items():
            self.rellenos[tipo] = list(dict.fromkeys(self.rellenos.get(tipo, []) + list(valores)))
        huella = _huella(HUECOS, self.rellenos, _ANTES, _DESPUES)
        self.red, extra = _con_cache("etiquetador", huella, carpeta, self._entrenar, viejo=al_arrancar)
        if extra.get("viejo"):
            _al_dia_en_fondo("etiquetador", huella, carpeta, self._entrenar,
                             lambda red, _: setattr(self, "red", red))

    def _entrenar(self):
        rng = random.Random(1)
        X, y = [], []
        for intencion, (_, moldes) in HUECOS.items():
            tipo = HUECOS[intencion][0]
            rellenos = self.rellenos.get(tipo) or self.rellenos["tema"]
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


# «En Git, …», «Con este comando, …», «Si lo lanzas sin parámetros, …»: un conector de secuencia delante suena mal.
_EMPIEZA_COMPLEMENTO = re.compile(r"^(?:en|con|para|por|desde|si|cuando|al|sin|tras|según|segun|como)\b[^,.]{0,50},",
                                  re.I)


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
        except Exception as e:
            log.warning("no pude cargar el redactor (%s); lo vuelvo a entrenar", e)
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
        if clase == "secuencia" and _EMPIEZA_COMPLEMENTO.match(frase):
            return None             # «Después, en Git, es…»: la frase ya arranca con un complemento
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
