"""Ejemplos de entrenamiento sacados de GitHub (descargados una vez en A.R.I.S/datos/github):

- MASSIVE de Amazon (CC BY 4.0): ~16.500 órdenes reales a un asistente, en español de España. Solo se usan las
  intenciones que ARIS sabe hacer, traducidas a sus etiquetas, y unas pocas por intención (para no ahogar tus
  propios ejemplos ni hacer lento el clasificador).
- OpenVoiceOS (Apache 2.0): las plantillas en español de sus habilidades (volumen, tiempo, temporizador,
  Wikipedia, saludos…), con sus alternativas desplegadas.

Se usan solo si el ajuste «usar_externos» vale «1»: ARIS (con su profesor) mide con y sin ellos antes de quedárselos.
"""
import itertools
import json
import logging
import os
import random
import re

from . import config
from .texto import plano

log = logging.getLogger("aris")
GITHUB = os.path.join(config.DATOS_PROYECTO, "github")
CACHE = os.path.join(GITHUB, "entrenamiento.json")
POR_ETIQUETA = 40

MASSIVE = {   # intención de MASSIVE: etiqueta de ARIS (o una función que la elige según la frase)
    "email_query": "correo_nuevos", "calendar_query": "agenda", "alarm_set": "recordatorio",
    "alarm_query": "recordatorios", "alarm_remove": "recordatorio_borrar", "weather_query": "clima",
    "audio_volume_up": "volumen/subir", "audio_volume_down": "volumen/bajar", "audio_volume_mute": "volumen/silenciar",
    "music_query": "musica/que", "general_joke": "chiste", "qa_maths": "calcular", "qa_definition": "definir",
    "qa_factoid": "wikipedia", "lists_createoradd": "nota", "lists_query": "notas_leer", "general_greet": "saludo",
    "datetime_query": lambda f: "hora" if re.search(r"\bhoras?\b", f) else "fecha" if re.search(r"\b(?:dia|fecha|mes|ano)\b", f)
    else None,
}
OVOS = {   # (habilidad, archivo .intent): etiqueta de ARIS
    ("ovos-skill-hello-world", "greetings.intent"): "saludo", ("ovos-skill-hello-world", "how_are_you.intent"): "charla/estado",
    ("ovos-skill-hello-world", "thank_you_intent.intent"): "charla/gracias",
    ("ovos-skill-personal", "who_are_you.intent"): "charla/quien", ("ovos-skill-personal", "what_are_you.intent"): "charla/quien",
    ("ovos-skill-volume", "increase_volume.intent"): "volumen/subir", ("ovos-skill-volume", "less_volume.intent"): "volumen/bajar",
    ("ovos-skill-volume", "volume_mute.intent"): "volumen/silenciar",
    ("ovos-skill-weather", "weather.intent"): "clima", ("ovos-skill-weather", "next_rain.intent"): "clima",
    ("ovos-skill-weather", "temperature.intent"): "clima", ("ovos-skill-weather", "is_wind.intent"): "clima",
    ("ovos-skill-wikipedia", "wiki.intent"): "wikipedia",
    ("skill-ovos-timer", "start.timer.intent"): "temporizador",
    ("ovos-skill-date-time", "what_time_is_it.intent"): "hora", ("ovos-skill-date-time", "what_day_is_it.intent"): "fecha",
}
RELLENOS = {"duration": ["10 minutos", "media hora", "5 minutos", "una hora"], "name": ["la pasta", "el horno"],
            "location": ["madrid", "la habana", "holguin"], "query": ["albert einstein", "la revolucion francesa"],
            "date": ["mañana", "el lunes"], "amount": ["50", "20 por ciento"], "level": ["alto"], "time": ["las cinco"]}


def desplegar(plantilla, tope=30):
    """«(hola|buenas) {location}» → ["hola madrid", "buenas madrid", …]. Las alternativas vacías («|)») cuentan."""
    t = plantilla.strip()
    if not t or t.startswith("#"):
        return []
    for ent in set(re.findall(r"\{(\w+)\}", t)):
        if ent not in RELLENOS:
            return []
        t = t.replace("{" + ent + "}", "(" + "|".join(RELLENOS[ent][:2]) + ")")
    partes = re.split(r"(\([^()]*\))", t)
    opciones = [p[1:-1].split("|") if p.startswith("(") else [p] for p in partes]
    salida = []
    for combinacion in itertools.islice(itertools.product(*opciones), tope):
        f = re.sub(r"\s+", " ", "".join(combinacion)).strip(" .")
        if f:
            salida.append(f)
    return salida


def _massive(rng):
    ruta = next((os.path.join(d, f) for d, _, fs in os.walk(os.path.join(GITHUB, "massive")) for f in fs if f == "es-ES.jsonl"), None)
    if not ruta:
        return []
    por = {}
    with open(ruta, encoding="utf-8") as fh:
        for linea in fh:
            d = json.loads(linea)
            if d.get("partition") != "train":
                continue
            destino = MASSIVE.get(d["intent"])
            frase = plano(d["utt"]).lower().strip(" ?¿!¡.")
            if callable(destino):
                destino = destino(frase)
            if destino:
                por.setdefault(destino, []).append(frase)
    pares = []
    for etq, frases in por.items():
        frases = sorted(set(frases))
        rng.shuffle(frases)
        pares += [(f, etq) for f in frases[:POR_ETIQUETA]]
    return pares


def _ovos(rng):
    pares = []
    for (skill, archivo), etq in OVOS.items():
        base = os.path.join(GITHUB, "ovos", skill)
        rutas = [os.path.join(d, archivo) for d, _, fs in os.walk(base) if archivo in fs and re.search(r"locale/es-es", d.lower())]
        frases = sorted({plano(f).lower() for r in rutas for l in open(r, encoding="utf-8") for f in desplegar(l)})
        rng.shuffle(frases)
        if etq == "temporizador":
            frases = [f for f in frases if "temporizador" in f]        # «avísame en 10 min» es un recordatorio
        pares += [(f, etq) for f in frases[:POR_ETIQUETA // 2]]
    return pares


def construir():
    """Lee los datos de GitHub y guarda los pares en datos/github/entrenamiento.json."""
    rng = random.Random(7)
    pares = _massive(rng) + _ovos(rng)
    os.makedirs(GITHUB, exist_ok=True)
    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump(pares, f, ensure_ascii=False)
    return pares


def pares_externos(memoria):
    if memoria.ajuste("usar_externos") != "1":
        return []
    try:
        return [tuple(p) for p in json.load(open(CACHE, encoding="utf-8"))]
    except (OSError, ValueError):
        try:
            return construir()
        except Exception:
            log.exception("no pude leer los datos de GitHub para entrenar")
            return []
