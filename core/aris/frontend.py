"""Frontend estático (HTML y CSS) sin LLM: ARIS arma páginas con PIEZAS y las mejora con recompensas.

Cómo escribe código (Fabián, 3 dic 2026: «que aprenda HTML y CSS, con recompensas, supervisada por Groq y por mí»):
- Una página es un **modelo** (título, tema, colores, letra, modo claro/oscuro y una lista de secciones). Cada sección
  es una **pieza**: un trozo de HTML con su CSS, escrito y probado (las de base, abajo) o aprendido (de Fabián o de
  Claude mientras ella mira, `observar.py`, o de una corrección de la profesora). ARIS no inventa texto de código:
  elige piezas, las rellena y las ordena.
- Del pedido saca qué piezas poner con **pesos** palabra → pieza, que suben y bajan con las recompensas.
- **Supervisión** (`supervisar`): la profesora (Groq) le pone nota de 0 a 10 y le dice qué falla, solo con las
  operaciones que ARIS sabe aplicar (`OPERACIONES`). ARIS las aplica y lo vuelve a intentar hasta aprobar (nota ≥ 8 y
  su propio validador sin problemas) o hasta `MAX_INTENTOS`. Recompensa = nota final − 1,5 por intento de más.
  Groq no escribe la página: solo la corrige. Si falta una pieza que ARIS no tiene, puede enseñársela (HTML + CSS);
  ARIS la valida antes de guardarla.
- **Fabián** corrige con las mismas operaciones en palabras («ponle el fondo oscuro», «quita la galería», «4
  tarjetas») y valora («bien», «perfecto»). Sus correcciones pesan el doble que las de Groq.
"""
import html
import html.parser
import json
import logging
import os
import re
import threading
import time
import unicodedata
from datetime import datetime

from . import config

log = logging.getLogger("aris")
CARPETA = os.path.join(config.DATOS_PROYECTO, "frontend")
PIEZAS_APRENDIDAS = os.path.join(CARPETA, "piezas.json")
PESOS = os.path.join(CARPETA, "pesos.json")
HISTORIAL = os.path.join(CARPETA, "historial.jsonl")
AJUSTES_CSS = os.path.join(CARPETA, "ajustes_css.json")
MAX_INTENTOS = 6
APROBADO = 8
_cerrojo = threading.RLock()

# --- piezas de base: escritas a mano y validadas -----------------------------------------------------------------
# {titulo} {tema} {texto} {items} {anio}; «item» se repite n veces con {i} {nombre} {texto}.
BASE = {
    "cabecera": {
        "palabras": ["cabecera", "header", "menu", "navegacion", "barra", "nav", "logo"],
        "html": '<header class="cabecera">\n  <a class="logo" href="#">{titulo}</a>\n  <nav aria-label="Principal">\n'
                '    <ul class="menu">\n{items}    </ul>\n  </nav>\n</header>',
        "item": '      <li><a href="#{ancla}">{nombre}</a></li>\n',
        "css": ".cabecera { display: flex; align-items: center; justify-content: space-between; gap: 1rem;"
               " padding: 1rem 5%; background: var(--superficie); border-bottom: 1px solid var(--borde);"
               " position: sticky; top: 0; z-index: 10; }\n"
               ".logo { font-weight: 700; font-size: 1.3rem; color: var(--acento); text-decoration: none; }\n"
               ".menu { display: flex; flex-wrap: wrap; gap: 1.2rem; list-style: none; margin: 0; padding: 0; }\n"
               ".menu a { color: var(--texto); text-decoration: none; }\n"
               ".menu a:hover, .menu a:focus { color: var(--acento); }",
    },
    "portada": {
        "palabras": ["portada", "hero", "bienvenida", "inicio", "banner", "presentacion", "landing", "eslogan"],
        "html": '<section class="portada" id="inicio">\n  <h1>{titulo}</h1>\n  <p>{texto}</p>\n'
                '  <a class="boton" href="#contacto">Contáctanos</a>\n</section>',
        "css": ".portada { text-align: center; padding: 5rem 5%; background: linear-gradient(135deg, var(--acento),"
               " var(--acento2)); color: #fff; }\n"
               ".portada h1 { font-size: clamp(2rem, 5vw, 3.2rem); margin: 0 0 1rem; }\n"
               ".portada p { font-size: 1.2rem; max-width: 40rem; margin: 0 auto 2rem; }\n"
               ".boton { display: inline-block; padding: .8rem 1.6rem; border-radius: 999px; background: #fff;"
               " color: var(--acento); font-weight: 700; text-decoration: none; }\n"
               ".boton:hover, .boton:focus { transform: translateY(-2px); box-shadow: 0 6px 18px rgba(0,0,0,.2); }",
    },
    "sobre": {
        "palabras": ["sobre", "nosotros", "quienes", "somos", "historia", "biografia", "acerca", "mi", "perfil"],
        "html": '<section class="sobre" id="sobre">\n  <h2>Sobre nosotros</h2>\n  <p>{texto}</p>\n</section>',
        "css": ".sobre { max-width: 50rem; margin: 0 auto; padding: 4rem 5%; }",
    },
    "tarjetas": {
        "palabras": ["tarjetas", "servicios", "productos", "caracteristicas", "ventajas", "cards", "platos", "menu",
                     "carta", "cursos", "proyectos", "portafolio", "portfolio", "trabajos"],
        "html": '<section class="tarjetas" id="servicios">\n  <h2>Lo que ofrecemos</h2>\n  <div class="rejilla">\n'
                '{items}  </div>\n</section>',
        "item": '    <article class="tarjeta">\n      <h3>{nombre} {i}</h3>\n      <p>{texto}</p>\n    </article>\n',
        "n": 3,
        "css": ".tarjetas { padding: 4rem 5%; }\n.tarjetas h2 { text-align: center; }\n"
               ".rejilla { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 1.5rem; }\n"
               ".tarjeta { background: var(--superficie); border: 1px solid var(--borde); border-radius: 12px;"
               " padding: 1.5rem; box-shadow: 0 2px 10px rgba(0,0,0,.06); }\n"
               ".tarjeta h3 { margin-top: 0; color: var(--acento); }",
    },
    "galeria": {
        "palabras": ["galeria", "fotos", "imagenes", "fotografias", "album", "instagram"],
        "html": '<section class="galeria" id="galeria">\n  <h2>Galería</h2>\n  <div class="fotos">\n{items}  </div>\n'
                '</section>',
        "item": '    <figure>\n      <img src="img/foto-{i}.jpg" alt="Foto {i} de {tema}" loading="lazy" width="600"'
                ' height="400">\n      <figcaption>Foto {i}</figcaption>\n    </figure>\n',
        "n": 6,
        "css": ".galeria { padding: 4rem 5%; }\n.galeria h2 { text-align: center; }\n"
               ".fotos { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 1rem; }\n"
               ".fotos figure { margin: 0; }\n"
               ".fotos img { width: 100%; height: auto; aspect-ratio: 3 / 2; object-fit: cover; border-radius: 8px;"
               " background: var(--borde); }\n"
               ".fotos figcaption { font-size: .9rem; opacity: .8; }",
    },
    "lista": {
        "palabras": ["lista", "pasos", "puntos", "requisitos", "beneficios"],
        "html": '<section class="lista" id="lista">\n  <h2>Puntos clave</h2>\n  <ul>\n{items}  </ul>\n</section>',
        "item": '    <li>{nombre} {i}: {texto}</li>\n',
        "n": 4,
        "css": ".lista { max-width: 50rem; margin: 0 auto; padding: 3rem 5%; }\n.lista li { margin-bottom: .6rem; }",
    },
    "tabla": {
        "palabras": ["tabla", "horario", "horarios", "comparativa", "calendario", "datos"],
        "html": '<section class="tabla" id="horario">\n  <h2>Horario</h2>\n  <table>\n    <caption>Horario de {tema}'
                '</caption>\n    <thead>\n      <tr><th scope="col">Día</th><th scope="col">Horario</th></tr>\n'
                '    </thead>\n    <tbody>\n{items}    </tbody>\n  </table>\n</section>',
        "item": '      <tr><td>{nombre}</td><td>9:00 – 18:00</td></tr>\n',
        "nombres": ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"],
        "n": 5,
        "css": ".tabla { max-width: 50rem; margin: 0 auto; padding: 3rem 5%; overflow-x: auto; }\n"
               ".tabla table { width: 100%; border-collapse: collapse; }\n"
               ".tabla th, .tabla td { padding: .7rem; border-bottom: 1px solid var(--borde); text-align: left; }\n"
               ".tabla thead { background: var(--superficie); }",
    },
    "precios": {
        "palabras": ["precios", "tarifas", "planes", "suscripcion", "paquetes", "precio", "cuotas"],
        "html": '<section class="precios" id="precios">\n  <h2>Precios</h2>\n  <div class="planes">\n{items}  </div>\n'
                '</section>',
        "item": '    <article class="plan">\n      <h3>{nombre}</h3>\n      <p class="cifra">{precio} €<span>/mes'
                '</span></p>\n      <ul>\n        <li>{texto}</li>\n      </ul>\n'
                '      <a class="boton-plan" href="#contacto">Elegir</a>\n    </article>\n',
        "nombres": ["Básico", "Profesional", "Empresa", "Premium"],
        "n": 3,
        "css": ".precios { padding: 4rem 5%; text-align: center; }\n"
               ".planes { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 1.5rem; }\n"
               ".plan { border: 1px solid var(--borde); border-radius: 12px; padding: 2rem 1.5rem;"
               " background: var(--superficie); }\n"
               ".plan ul { list-style: none; padding: 0; }\n"
               ".cifra { font-size: 2.2rem; font-weight: 700; color: var(--acento); margin: .5rem 0; }\n"
               ".cifra span { font-size: 1rem; font-weight: 400; opacity: .7; }\n"
               ".boton-plan { display: inline-block; padding: .6rem 1.4rem; border-radius: 8px; background: var(--acento);"
               " color: #fff; text-decoration: none; }",
    },
    "testimonios": {
        "palabras": ["testimonios", "opiniones", "resenas", "clientes", "comentarios", "valoraciones"],
        "html": '<section class="testimonios" id="opiniones">\n  <h2>Opiniones</h2>\n{items}</section>',
        "item": '  <blockquote>\n    <p>«{texto}»</p>\n    <cite>Cliente {i}</cite>\n  </blockquote>\n',
        "n": 3,
        "css": ".testimonios { max-width: 50rem; margin: 0 auto; padding: 4rem 5%; }\n"
               ".testimonios blockquote { margin: 0 0 1.5rem; padding: 1rem 1.5rem; border-left: 4px solid"
               " var(--acento); background: var(--superficie); }\n.testimonios cite { opacity: .75; }",
    },
    "preguntas": {
        "palabras": ["preguntas", "frecuentes", "faq", "dudas", "ayuda"],
        "html": '<section class="preguntas" id="preguntas">\n  <h2>Preguntas frecuentes</h2>\n{items}</section>',
        "item": '  <details>\n    <summary>Pregunta {i}</summary>\n    <p>{texto}</p>\n  </details>\n',
        "n": 4,
        "css": ".preguntas { max-width: 50rem; margin: 0 auto; padding: 4rem 5%; }\n"
               ".preguntas details { border-bottom: 1px solid var(--borde); padding: .8rem 0; }\n"
               ".preguntas summary { cursor: pointer; font-weight: 600; }",
    },
    "formulario": {
        "palabras": ["formulario", "contacto", "contactar", "escribenos", "reservas", "reserva", "suscribete",
                     "newsletter", "registro"],
        "html": '<section class="formulario" id="contacto">\n  <h2>Contacto</h2>\n  <form action="#" method="post">\n'
                '    <label for="nombre">Nombre</label>\n    <input id="nombre" name="nombre" type="text"'
                ' autocomplete="name" required>\n    <label for="email">Correo electrónico</label>\n'
                '    <input id="email" name="email" type="email" autocomplete="email" required>\n'
                '    <label for="mensaje">Mensaje</label>\n    <textarea id="mensaje" name="mensaje" rows="5" required>'
                '</textarea>\n    <button type="submit">Enviar</button>\n  </form>\n</section>',
        "css": ".formulario { max-width: 36rem; margin: 0 auto; padding: 4rem 5%; }\n"
               ".formulario form { display: grid; gap: .6rem; }\n"
               ".formulario input, .formulario textarea { width: 100%; padding: .7rem; border: 1px solid var(--borde);"
               " border-radius: 8px; font: inherit; background: var(--fondo); color: var(--texto);"
               " box-sizing: border-box; }\n"
               ".formulario button { justify-self: start; padding: .7rem 1.6rem; border: 0; border-radius: 8px;"
               " background: var(--acento); color: #fff; font: inherit; cursor: pointer; }\n"
               ".formulario input:focus, .formulario textarea:focus { outline: 2px solid var(--acento); }",
    },
    "pie": {
        "palabras": ["pie", "footer", "copyright", "redes", "sociales"],
        "html": '<footer class="pie">\n  <p>&copy; {anio} {titulo}. Todos los derechos reservados.</p>\n</footer>',
        "css": ".pie { text-align: center; padding: 2rem 5%; background: var(--superficie);"
               " border-top: 1px solid var(--borde); font-size: .9rem; }",
    },
}
ORDEN = ["cabecera", "portada", "sobre", "tarjetas", "lista", "galeria", "tabla", "precios", "testimonios",
         "preguntas", "formulario", "pie"]
SIEMPRE = ["cabecera", "portada", "pie"]          # salvo que se aprenda lo contrario
NOMBRES_MENU = {"portada": "Inicio", "sobre": "Nosotros", "tarjetas": "Servicios", "galeria": "Galería",
                "lista": "Puntos", "tabla": "Horario", "precios": "Precios", "testimonios": "Opiniones",
                "preguntas": "Preguntas", "formulario": "Contacto"}

COLORES = {"rojo": "#c62828", "roja": "#c62828", "azul": "#1565c0", "verde": "#2e7d32", "naranja": "#ef6c00",
           "morado": "#6a1b9a", "morada": "#6a1b9a", "violeta": "#7b1fa2", "rosa": "#d81b60", "amarillo": "#f9a825",
           "amarilla": "#f9a825", "negro": "#111111", "negra": "#111111", "blanco": "#ffffff", "blanca": "#ffffff",
           "gris": "#616161", "turquesa": "#00897b", "celeste": "#0288d1", "dorado": "#b8860b", "marron": "#6d4c41",
           "beige": "#f5f0e6", "crema": "#fbf6ec", "cafe": "#6f4e37", "granate": "#7f1d1d", "lila": "#9575cd"}
TEMA_CLARO = {"fondo": "#ffffff", "texto": "#1f2933", "superficie": "#f5f7fa", "borde": "#dde3ea"}
TEMA_OSCURO = {"fondo": "#0f1720", "texto": "#e6edf3", "superficie": "#17212b", "borde": "#2a3846"}
FUENTES = {"sans": "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif",
           "serif": "Georgia, 'Times New Roman', serif", "mono": "'DejaVu Sans Mono', Consolas, monospace"}

# Las operaciones que ARIS sabe aplicar (las usan Groq y Fabián): son todo lo que se le puede corregir.
OPERACIONES = """- {"op":"anadir","pieza":NOMBRE}  añadir una sección
- {"op":"quitar","pieza":NOMBRE}
- {"op":"cantidad","pieza":NOMBRE,"n":NUMERO}  cuántos elementos (tarjetas, fotos, planes…)
- {"op":"orden","piezas":[NOMBRES en el orden bueno]}
- {"op":"color","que":"acento|fondo|texto","valor":"#rrggbb"}
- {"op":"modo","valor":"claro|oscuro"}
- {"op":"fuente","valor":"sans|serif|mono"}
- {"op":"titulo","valor":TEXTO}
- {"op":"texto","pieza":NOMBRE,"valor":TEXTO}  el texto principal de esa sección
- {"op":"css","selector":SELECTOR,"propiedad":PROPIEDAD,"valor":VALOR}  un ajuste de estilo concreto
- {"op":"pieza_nueva","nombre":NOMBRE,"palabras":[palabras que la piden],"html":HTML,"css":CSS}  solo si hace
  falta una sección que no existe; HTML semántico y accesible, puede usar {titulo} {tema} {texto}"""


def plano(t):
    t = unicodedata.normalize("NFD", t.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _leer(ruta, defecto):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return defecto


def _guardar(ruta, datos):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
    os.replace(tmp, ruta)


def piezas():
    """Las de base y las aprendidas (las aprendidas mandan si se llaman igual)."""
    todas = {k: dict(v, origen="base") for k, v in BASE.items()}
    for k, v in _leer(PIEZAS_APRENDIDAS, {}).items():
        todas[k] = v
    for k, ajustes in _leer(AJUSTES_CSS, {}).items():      # ajustes de estilo que se ganaron a fuerza de repetirse
        if k in todas:
            extra = "\n".join(f"{a['selector']} {{ {a['propiedad']}: {a['valor']}; }}"
                              for a in ajustes.values() if a.get("fijo"))
            if extra:
                todas[k] = dict(todas[k], css=todas[k].get("css", "") + "\n" + extra)
    return todas


def aprender_pieza(nombre, pieza, origen):
    """Guarda una pieza nueva (de Groq, de Fabián o de Claude). Debe pasar el validador."""
    nombre = re.sub(r"[^a-z0-9_-]", "", plano(nombre).replace(" ", "-"))[:30] or "pieza"
    html_ = pieza.get("html") or ""
    problemas = revisar_html(html_, fragmento=True) + revisar_css(pieza.get("css") or "")
    if problemas:
        raise ValueError("la pieza tiene problemas: " + "; ".join(problemas[:3]))
    with _cerrojo:
        datos = _leer(PIEZAS_APRENDIDAS, {})
        datos[nombre] = {"palabras": sorted({plano(p) for p in pieza.get("palabras") or [] if p})[:20] or [nombre],
                         "html": html_, "css": pieza.get("css") or "", "item": pieza.get("item"),
                         "n": pieza.get("n"), "origen": origen, "fecha": datetime.now().isoformat(timespec="seconds")}
        _guardar(PIEZAS_APRENDIDAS, datos)
    return nombre


# --- entender el pedido ---------------------------------------------------------------------------------------------
_NUMEROS = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7,
            "ocho": 8, "nueve": 9, "diez": 10, "doce": 12}
_VACIAS = {"de", "la", "el", "los", "las", "un", "una", "y", "con", "para", "que", "en", "mi", "me", "a", "por",
           "hazme", "haz", "crea", "creame", "pagina", "web", "sitio", "quiero", "sobre", "del", "al", "lo", "le"}


def _numero(t):
    return int(t) if t.isdigit() else _NUMEROS.get(t)


def palabras(texto):
    return [w for w in re.findall(r"[a-zñ0-9]+", plano(texto)) if w not in _VACIAS and len(w) > 1]


def entender(pedido):
    """Del pedido en palabras al modelo de página. Sin LLM: palabras clave + pesos aprendidos."""
    p = plano(pedido)
    todas = piezas()
    pesos = _leer(PESOS, {})
    ws = palabras(pedido)
    tema = ""
    m = re.search(r"(?:pagina|web|sitio|landing|portafolio|portfolio)(?: web)?(?: (?:de|para|sobre|del) "
                  r"(?:una? |la |el |mi )?)(?P<tema>.+?)(?:,| con | que | y (?:una?|la|el|que) |$)", p)
    if m:
        tema = re.sub(r"\s*(?:llamad[oa]|que se llam[ae]|de nombre|titulad[oa])\b.*$", "", m.group("tema")).strip(" .")
    nombre = re.search(r"(?:llamad[oa]|que se llame|de nombre|titulad[oa]) [«\"']?(?P<n>[^,«»\"']+?)[»\"']?"
                       r"(?:,| con | y |$)", pedido, re.I)
    titulo = nombre.group("n").strip() if nombre else (tema[:1].upper() + tema[1:] if tema else "Mi página")
    elegidas = []
    for k, v in todas.items():
        puntos = sum(1.0 for w in ws if w in v.get("palabras", []) or (len(w) > 4 and any(
            w.startswith(x[:5]) for x in v.get("palabras", []) if len(x) > 4)))
        puntos += sum(pesos.get(w, {}).get(k, 0) for w in ws)
        if k in SIEMPRE:
            puntos += 1 + pesos.get("*", {}).get(k, 0)
        if puntos >= 1:
            elegidas.append(k)
    if "menu" in ws and any(w in ws for w in ("restaurante", "cafeteria", "bar", "comida", "platos", "carta")):
        elegidas = [e for e in elegidas if e != "cabecera"] + ["cabecera", "tarjetas"]   # el «menú» de un bar
    pagina = {"titulo": titulo, "tema": tema or titulo.lower(), "pedido": pedido, "modo": "claro", "fuente": "sans",
              "colores": {"acento": "#1565c0"}, "secciones": [], "css_extra": []}
    for k in sorted(dict.fromkeys(elegidas), key=lambda x: ORDEN.index(x) if x in ORDEN else len(ORDEN) - 1.5):
        pagina["secciones"].append({"pieza": k, "n": todas[k].get("n"), "texto": None})
    # cantidades: «4 tarjetas», «seis fotos»
    for m in re.finditer(r"\b(\d+|una?|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|doce) ([a-zñ]+)", p):
        n, cosa = _numero(m.group(1)), m.group(2)
        for s in pagina["secciones"]:
            if n and n > 1 and any(cosa.startswith(x[:5]) for x in todas[s["pieza"]].get("palabras", [])
                                   if len(x) > 3) and todas[s["pieza"]].get("item"):
                s["n"] = n
    _colores_de(p, pagina)
    if re.search(r"\b(oscur[oa]|modo noche|dark|negro de fondo|fondo negro)\b", p):
        pagina["modo"] = "oscuro"
    if re.search(r"\b(serif|elegante|clasic[oa]|romantic[oa]|boda)\b", p):
        pagina["fuente"] = "serif"
    elif re.search(r"\b(mono|monoespaciad[oa]|programador|hacker|terminal)\b", p):
        pagina["fuente"] = "mono"
    return pagina


def _colores_de(p, pagina):
    for m in re.finditer(r"\b(?:(fondo|letras?|texto) (?:en |de color |color )?)?(" + "|".join(COLORES) + r")\b", p):
        que = {"fondo": "fondo", "letra": "texto", "letras": "texto", "texto": "texto"}.get(m.group(1) or "", "acento")
        pagina["colores"][que] = COLORES[m.group(2)]


# --- escribir el código ---------------------------------------------------------------------------------------------
def _textos(pagina, pieza):
    tema = pagina["tema"]
    return {"portada": f"Bienvenido a {pagina['titulo']}: todo lo que necesitas sobre {tema}, en un solo lugar.",
            "sobre": f"Somos un equipo apasionado por {tema}. Trabajamos cada día para ofrecerte lo mejor, con"
                     " cercanía y calidad.",
            }.get(pieza, f"Descripción breve sobre {tema}.")


def _ancla(pieza_html, nombre):
    m = re.search(r'\bid="([^"]+)"', pieza_html)
    return m.group(1) if m else nombre


def _rellenar(plantilla, datos):
    return re.sub(r"\{(\w+)\}", lambda m: str(datos.get(m.group(1), m.group(0))), plantilla)


def escribir(pagina):
    """El modelo → (index.html, estilos.css)."""
    todas = piezas()
    secciones = [s for s in pagina["secciones"] if s["pieza"] in todas]
    cuerpo, css = [], []
    anio = datetime.now().year
    base = {"titulo": html.escape(pagina["titulo"]), "tema": html.escape(pagina["tema"]), "anio": anio}
    for s in secciones:
        pz = todas[s["pieza"]]
        datos = dict(base, texto=html.escape(s.get("texto") or _textos(pagina, s["pieza"])))
        items = ""
        if pz.get("item"):
            n = s.get("n") or pz.get("n") or 3
            if s["pieza"] == "cabecera":
                for o in secciones:
                    if o["pieza"] in ("cabecera", "pie"):
                        continue
                    nom = NOMBRES_MENU.get(o["pieza"], o["pieza"].replace("-", " ").capitalize())
                    items += _rellenar(pz["item"], {"nombre": nom, "ancla": _ancla(todas[o["pieza"]]["html"],
                                                                                    o["pieza"])})
            else:
                nombres = pz.get("nombres") or []
                singular = {"tarjetas": "Servicio", "lista": "Punto"}.get(s["pieza"], "Elemento")
                for i in range(1, n + 1):
                    items += _rellenar(pz["item"], dict(datos, i=i, precio=[9, 19, 49, 99][min(i - 1, 3)],
                                                        nombre=html.escape(nombres[(i - 1) % len(nombres)])
                                                        if nombres else singular,
                                                        texto=html.escape(s.get("texto") or
                                                                          f"Una breve descripción del {singular.lower()}"
                                                                          f" {i}.")))
        cuerpo.append(_rellenar(pz["html"], dict(datos, items=items)))
        if pz.get("css") and pz["css"] not in css:
            css.append(pz["css"])
    claro = pagina.get("modo") != "oscuro"
    col = dict(TEMA_CLARO if claro else TEMA_OSCURO)
    col.update({k: v for k, v in pagina["colores"].items() if k in ("fondo", "texto")})
    acento = pagina["colores"].get("acento", "#1565c0")
    raiz = (f":root {{\n  --fondo: {col['fondo']};\n  --texto: {col['texto']};\n  --superficie: {col['superficie']};\n"
            f"  --borde: {col['borde']};\n  --acento: {acento};\n  --acento2: {_oscurecer(acento)};\n}}\n\n"
            "*, *::before, *::after { box-sizing: border-box; }\n"
            f"body {{ margin: 0; font-family: {FUENTES.get(pagina.get('fuente'), FUENTES['sans'])};"
            " line-height: 1.6; background: var(--fondo); color: var(--texto); }\n"
            "img { max-width: 100%; }\nh2 { font-size: 1.8rem; }\n"
            "a:focus-visible, button:focus-visible { outline: 3px solid var(--acento); outline-offset: 2px; }\n"
            "@media (max-width: 600px) {\n  .cabecera { flex-direction: column; }\n}\n")
    extra = "".join(f"\n{c['selector']} {{ {c['propiedad']}: {c['valor']}; }}" for c in pagina.get("css_extra", []))
    hoja = raiz + "\n" + "\n\n".join(css) + ("\n\n/* ajustes */" + extra if extra else "") + "\n"
    titulo = html.escape(pagina["titulo"])
    documento = ('<!DOCTYPE html>\n<html lang="es">\n<head>\n  <meta charset="utf-8">\n'
                 '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
                 f'  <title>{titulo}</title>\n  <meta name="description" content="{titulo}: {base["tema"]}">\n'
                 '  <link rel="stylesheet" href="estilos.css">\n</head>\n<body>\n')
    principal = [c for c in cuerpo if not c.startswith(("<header", "<footer"))]
    cab = [c for c in cuerpo if c.startswith("<header")]
    pie = [c for c in cuerpo if c.startswith("<footer")]
    documento += "\n".join(cab) + ("\n" if cab else "") + "<main>\n" + "\n\n".join(principal) + "\n</main>\n" + \
        "\n".join(pie) + ("\n" if pie else "") + "</body>\n</html>\n"
    return documento, hoja


def _oscurecer(hexa, f=0.7):
    try:
        r, g, b = (int(hexa[i:i + 2], 16) for i in (1, 3, 5))
        return "#%02x%02x%02x" % (int(r * f), int(g * f), int(b * f))
    except (ValueError, IndexError):
        return hexa


# --- su propio validador ----------------------------------------------------------------------------------------------
_VACIOS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class _Revisor(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.pila, self.problemas, self.ids, self.etiquetas = [], [], {}, []
        self.labels, self.campos, self.titulo_html = set(), [], False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.etiquetas.append((tag, a))
        linea = self.getpos()[0]
        if "id" in a:
            if a["id"] in self.ids:
                self.problemas.append(f"el id «{a['id']}» está repetido (línea {linea})")
            self.ids[a["id"]] = linea
        if tag == "img" and "alt" not in a:
            self.problemas.append(f"una imagen sin texto alternativo (alt) en la línea {linea}")
        if tag == "label" and a.get("for"):
            self.labels.add(a["for"])
        if tag in ("input", "textarea", "select") and a.get("type") not in ("hidden", "submit", "button"):
            self.campos.append((a.get("id"), a.get("aria-label"), linea))
        if tag == "title":
            self.titulo_html = True
        if tag not in _VACIOS:
            self.pila.append((tag, linea))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in _VACIOS and self.pila and self.pila[-1][0] == tag:
            self.pila.pop()

    def handle_endtag(self, tag):
        if tag in _VACIOS:
            return
        if self.pila and self.pila[-1][0] == tag:
            self.pila.pop()
            return
        if any(t == tag for t, _ in self.pila):
            while self.pila and self.pila[-1][0] != tag:
                t, l = self.pila.pop()
                if t not in ("p", "li", "td", "th", "tr", "option", "dt", "dd"):
                    self.problemas.append(f"<{t}> de la línea {l} no está cerrada")
            self.pila.pop()
        else:
            self.problemas.append(f"</{tag}> de la línea {self.getpos()[0]} cierra algo que no estaba abierto")


def revisar_html(codigo, fragmento=False):
    r = _Revisor()
    try:
        r.feed(_rellenar(codigo, {"titulo": "T", "tema": "t", "texto": "x", "items": "", "anio": "2026"}))
        r.close()
    except Exception as e:                       # noqa: BLE001 — html.parser casi nunca falla, pero por si acaso
        return [f"no se puede leer el HTML: {e}"]
    problemas = list(r.problemas)
    for t, l in r.pila:
        if t not in ("p", "li", "td", "th", "tr", "html", "body", "head", "option"):
            problemas.append(f"<{t}> de la línea {l} no está cerrada")
    for id_, aria, l in r.campos:
        if not aria and (not id_ or id_ not in r.labels):
            problemas.append(f"un campo de formulario sin <label> en la línea {l}")
    if not fragmento:
        tags = [t for t, _ in r.etiquetas]
        attrs = {t: a for t, a in r.etiquetas}
        if not attrs.get("html", {}).get("lang"):
            problemas.append("falta el idioma en <html lang=\"es\">")
        if not any(t == "meta" and "charset" in a for t, a in r.etiquetas):
            problemas.append("falta <meta charset=\"utf-8\">")
        if not any(t == "meta" and a.get("name") == "viewport" for t, a in r.etiquetas):
            problemas.append("falta la etiqueta meta viewport (se vería mal en el móvil)")
        if not r.titulo_html:
            problemas.append("falta el <title>")
        if tags.count("h1") != 1:
            problemas.append(f"debe haber un solo <h1> y hay {tags.count('h1')}")
        if "main" not in tags:
            problemas.append("falta <main> (el contenido principal)")
    return problemas


def revisar_css(codigo):
    problemas = []
    sin_comentarios = re.sub(r"/\*.*?\*/", "", codigo, flags=re.S)
    if sin_comentarios.count("{") != sin_comentarios.count("}"):
        problemas.append("en el CSS no cuadran las llaves { }")
    for m in re.finditer(r"\{([^{}]*)\}", sin_comentarios):
        for decl in m.group(1).split(";"):
            if decl.strip() and ":" not in decl:
                problemas.append(f"una declaración CSS sin «:» ({decl.strip()[:40]})")
    return problemas


def revisar(documento, hoja):
    return revisar_html(documento) + revisar_css(hoja)


# --- aplicar correcciones -----------------------------------------------------------------------------------------
def aplicar(pagina, op):
    """Aplica una operación al modelo. Devuelve una frase de lo que hizo, o lanza ValueError si no sabe."""
    todas = piezas()
    tipo = op.get("op")
    secciones = pagina["secciones"]
    nombres = [s["pieza"] for s in secciones]

    def pieza_de(n):
        n = plano(str(n or "")).strip()
        if n in todas:
            return n
        for k, v in todas.items():
            if n in v.get("palabras", []) or n.rstrip("s") == k.rstrip("s"):
                return k
        raise ValueError(f"no tengo la pieza «{n}»")
    if tipo == "anadir":
        k = pieza_de(op.get("pieza"))
        if k in nombres:
            return f"«{k}» ya estaba"
        secciones.append({"pieza": k, "n": todas[k].get("n"), "texto": None})
        secciones.sort(key=lambda s: ORDEN.index(s["pieza"]) if s["pieza"] in ORDEN else len(ORDEN) - 1.5)
        return f"añadí «{k}»"
    if tipo == "quitar":
        k = pieza_de(op.get("pieza"))
        pagina["secciones"] = [s for s in secciones if s["pieza"] != k]
        return f"quité «{k}»"
    if tipo == "cantidad":
        k = pieza_de(op.get("pieza"))
        n = int(op.get("n"))
        if not 1 <= n <= 24:
            raise ValueError("cantidad fuera de rango")
        for s in secciones:
            if s["pieza"] == k:
                s["n"] = n
                return f"puse {n} en «{k}»"
        secciones.append({"pieza": k, "n": n, "texto": None})
        return f"añadí «{k}» con {n}"
    if tipo == "orden":
        orden = [pieza_de(x) for x in op.get("piezas") or []]
        pagina["secciones"] = sorted(secciones, key=lambda s: orden.index(s["pieza"]) if s["pieza"] in orden
                                     else len(orden))
        return "cambié el orden"
    if tipo == "color":
        que = op.get("que") if op.get("que") in ("acento", "fondo", "texto") else "acento"
        valor = COLORES.get(plano(str(op.get("valor"))), op.get("valor"))
        if not re.fullmatch(r"#[0-9a-fA-F]{3,8}|[a-z]+|rgba?\([\d., %]+\)|hsla?\([\d., %]+\)", str(valor)):
            raise ValueError("color no válido")
        pagina["colores"][que] = valor
        return f"puse el {que} en {valor}"
    if tipo == "modo":
        pagina["modo"] = "oscuro" if "oscur" in plano(str(op.get("valor"))) else "claro"
        if pagina["modo"] == "oscuro":
            pagina["colores"].pop("fondo", None)
            pagina["colores"].pop("texto", None)
        return f"modo {pagina['modo']}"
    if tipo == "fuente":
        v = plano(str(op.get("valor")))
        pagina["fuente"] = "serif" if "serif" in v and "sans" not in v else "mono" if "mono" in v else "sans"
        return f"letra {pagina['fuente']}"
    if tipo == "titulo":
        pagina["titulo"] = str(op.get("valor"))[:80]
        return "cambié el título"
    if tipo == "texto":
        k = pieza_de(op.get("pieza"))
        for s in secciones:
            if s["pieza"] == k:
                s["texto"] = str(op.get("valor"))[:600]
                return f"cambié el texto de «{k}»"
        raise ValueError(f"no hay sección «{k}»")
    if tipo == "css":
        sel, prop, val = (str(op.get(x) or "").strip() for x in ("selector", "propiedad", "valor"))
        if not (sel and re.fullmatch(r"[a-z-]+", prop) and val) or re.search(r"[{};<>]", sel + val):
            raise ValueError("ajuste CSS no válido")
        pagina.setdefault("css_extra", [])
        pagina["css_extra"] = [c for c in pagina["css_extra"] if (c["selector"], c["propiedad"]) != (sel, prop)]
        pagina["css_extra"].append({"selector": sel, "propiedad": prop, "valor": val})
        return f"{sel} {{ {prop}: {val} }}"
    if tipo == "pieza_nueva":
        nombre = aprender_pieza(op.get("nombre") or "pieza", op, origen=op.get("_origen") or "IA (Groq)")
        if nombre not in nombres:
            secciones.append({"pieza": nombre, "n": op.get("n"), "texto": None})
            secciones.sort(key=lambda s: ORDEN.index(s["pieza"]) if s["pieza"] in ORDEN else len(ORDEN) - 1.5)
        return f"aprendí la pieza «{nombre}»"
    raise ValueError(f"no sé hacer «{tipo}»")


# --- correcciones en palabras (Fabián) -----------------------------------------------------------------------------
def ops_de_frase(frase):
    """«ponle el fondo oscuro y quita la galería» → operaciones. [] si no entiende nada."""
    p = plano(frase)
    todas = piezas()
    ops = []
    for trozo in re.split(r",| y (?=pon|quita|anade|agrega|cambia|haz|mete|usa|elimina|borra|que)|\.", p):
        t = trozo.strip()
        if not t:
            continue
        m = re.search(r"\b(\d+|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|doce) ([a-zñ]+)", t)
        if m and re.search(r"\b(pon|ponle|que (?:haya|sean)|quiero|haz|cambia|mete|usa|deja)\b", t):
            n = _numero(m.group(1))
            k = _pieza_en(m.group(2), todas)
            if n and k:
                ops.append({"op": "cantidad", "pieza": k, "n": n})
                continue
        if re.search(r"\b(oscur[oa]|modo noche|dark)\b", t) and not re.search(r"\b(color|acento)\b", t):
            ops.append({"op": "modo", "valor": "oscuro"})
            continue
        if re.search(r"\b(clar[oa]|modo dia|light)\b", t) and not re.search(r"\bcolor\b", t):
            ops.append({"op": "modo", "valor": "claro"})
            continue
        m = re.search(r"\b(?:(fondo|letras?|texto|acento|botones|color(?: principal)?) (?:en |de |a |color |"
                      r"de color )*)?(" + "|".join(COLORES) + r"|#[0-9a-f]{3,6})\b", t)
        if m and re.search(r"\b(pon|ponle|cambia|haz|quiero|usa|color|fondo|letra|texto|que sea|en)\b", t):
            que = {"fondo": "fondo", "letra": "texto", "letras": "texto", "texto": "texto"}.get(m.group(1) or "",
                                                                                                "acento")
            ops.append({"op": "color", "que": que, "valor": COLORES.get(m.group(2), m.group(2))})
            continue
        if re.search(r"\b(letra|fuente|tipografia)\b", t):
            v = "serif" if re.search(r"\b(serif|elegante|clasica)\b", t) else "mono" if re.search(
                r"\b(mono|codigo|programador)\b", t) else "sans" if re.search(r"\b(moderna|sans|normal|simple)\b",
                                                                             t) else None
            if v:
                ops.append({"op": "fuente", "valor": v})
                continue
        m = re.search(r"\b(?:titulo|nombre)\b.*?\b(?:por|a|sea|:) [«\"']?(?P<v>.+?)[»\"']?$", frase if len(
            frase.split()) < 12 else t)
        if m and re.search(r"\b(titulo|nombre)\b", t):
            ops.append({"op": "titulo", "valor": m.group("v").strip()})
            continue
        m = re.search(r"\b(?:quita|quitale|elimina|borra|saca|sin)\b(?: la| el| las| los| una| un)? ([a-zñ ]+)", t)
        if m:
            k = _pieza_en(m.group(1), todas)
            if k:
                ops.append({"op": "quitar", "pieza": k})
                continue
        m = re.search(r"\b(?:anade|anadele|agrega|agregale|pon|ponle|mete|metele|falta|faltan|incluye|con)\b"
                      r"(?: la| el| las| los| una| un| unos| unas)? ([a-zñ ]+)", t)
        if m:
            k = _pieza_en(m.group(1), todas)
            if k:
                ops.append({"op": "anadir", "pieza": k})
                continue
    return ops


def _pieza_en(texto, todas):
    ws = [w for w in re.findall(r"[a-zñ]+", texto) if w not in _VACIAS]
    for w in ws:
        if w in todas:
            return w
        for k, v in todas.items():
            if w in v.get("palabras", []) or (len(w) > 4 and any(x.startswith(w[:5]) for x in v.get("palabras", [])
                                                                   if len(x) > 4)):
                return k
    return None


# --- recompensas y aprendizaje ---------------------------------------------------------------------------------------
def recompensa(nota, intentos):
    return round(max(0.0, nota - 1.5 * (intentos - 1)), 1)


def premiar(pedido, inicial, final, valor, peso=1.0, ops=()):
    """Sube o baja los pesos palabra → pieza según lo que se corrigió y la recompensa (0..10).
    Lo que tuvieron que añadirle sube fuerte (debió saberlo); lo que le quitaron baja; lo que se quedó, sube un
    poco según la recompensa. Los ajustes de CSS que se repiten 2 veces en la misma pieza pasan a ser parte de ella."""
    ws = set(palabras(pedido)) or {"*"}
    antes = {s["pieza"] for s in inicial["secciones"]}
    despues = {s["pieza"] for s in final["secciones"]}
    with _cerrojo:
        pesos = _leer(PESOS, {})
        for w in ws:
            fila = pesos.setdefault(w, {})
            for k in despues - antes:
                fila[k] = round(min(3.0, fila.get(k, 0) + 1.0 * peso), 3)
            for k in antes - despues:
                fila[k] = round(max(-3.0, fila.get(k, 0) - 1.0 * peso), 3)
            for k in despues & antes:
                fila[k] = round(min(3.0, fila.get(k, 0) + 0.1 * peso * valor / 10), 3)
        _guardar(PESOS, pesos)
        ajustes = _leer(AJUSTES_CSS, {})
        for op in ops:
            if op.get("op") != "css":
                continue
            sel = op["selector"]
            k = next((s["pieza"] for s in final["secciones"] if s["pieza"] in sel or
                      sel.lstrip(".#").split()[0].split(":")[0] in (piezas().get(s["pieza"], {}).get("css") or "")),
                     None)
            if not k:
                continue
            clave_ = f"{sel}|{op['propiedad']}"
            a = ajustes.setdefault(k, {}).setdefault(clave_, {"selector": sel, "propiedad": op["propiedad"],
                                                               "valor": op["valor"], "veces": 0})
            a["veces"] = a["veces"] + 1 if a["valor"] == op["valor"] else 1
            a["valor"] = op["valor"]
            a["fijo"] = a["veces"] >= 2
        _guardar(AJUSTES_CSS, ajustes)


def apuntar(registro):
    os.makedirs(CARPETA, exist_ok=True)
    with open(HISTORIAL, "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(registro, ts=time.time()), ensure_ascii=False) + "\n")


def historial(n=200):
    try:
        with open(HISTORIAL, encoding="utf-8") as f:
            lineas = f.readlines()[-n:]
    except OSError:
        return []
    salida = []
    for l in lineas:
        try:
            salida.append(json.loads(l))
        except ValueError:
            pass
    return salida


# --- la profesora (Groq) ----------------------------------------------------------------------------------------------
_SISTEMA = (
    "Eres profesora de HTML y CSS y supervisas a ARIS, una alumna que no tiene modelo de lenguaje: arma páginas web "
    "estáticas uniendo piezas y solo puede corregirse con estas operaciones:\n" + OPERACIONES + "\n"
    "Evalúa si la página cumple el ENCARGO y si es HTML/CSS correcto, semántico, accesible y adaptable al móvil. "
    "Responde SOLO con JSON: {\"nota\": 0-10, \"aprobado\": true|false, \"comentario\": \"una frase en español\", "
    "\"correcciones\": [operaciones]}. Aprueba (nota >= 8) si cumple el encargo aunque se pueda mejorar en detalles. "
    "No pidas imágenes reales ni JavaScript. Máximo 5 correcciones, las más importantes. Las piezas disponibles son: ")


def _compacto(documento, hoja):
    d = re.sub(r"\n\s*", "\n", documento)
    h = re.sub(r"\n\s*", "\n", hoja)
    return d[:6000], h[:4000]


def evaluar(pagina, documento, hoja, preguntar=None):
    """Una nota de la profesora: {"nota", "aprobado", "comentario", "correcciones"}."""
    from . import ia
    preguntar = preguntar or ia.preguntar
    d, h = _compacto(documento, hoja)
    mensajes = [{"role": "system", "content": _SISTEMA + ", ".join(sorted(piezas())) + "."},
                {"role": "user", "content": f"ENCARGO: {pagina['pedido']}\n\nindex.html:\n{d}\n\nestilos.css:\n{h}"}]
    texto = preguntar(mensajes, temperatura=0.2, maximo=700, json_pedido=True)
    m = re.search(r"\{.*\}", texto, re.S)
    datos = json.loads(m.group(0) if m else texto)
    nota = float(datos.get("nota") or 0)
    return {"nota": max(0.0, min(10.0, nota)), "aprobado": bool(datos.get("aprobado")) and nota >= APROBADO,
            "comentario": str(datos.get("comentario") or "")[:300],
            "correcciones": [c for c in datos.get("correcciones") or [] if isinstance(c, dict)][:6]}


def supervisar(pagina, al_avanzar=None, preguntar=None, pausa=20, max_intentos=MAX_INTENTOS, guardar=None):
    """El bucle de recompensa: escribir → revisarse → la profesora la evalúa → corregir → otra vez, hasta aprobar.
    Devuelve el resumen (notas por intento, recompensa, aprobado)."""
    import copy
    inicial = copy.deepcopy(pagina)
    notas, hechas, comentarios = [], [], []
    aprobado, documento, hoja = False, "", ""
    for intento in range(1, max_intentos + 1):
        documento, hoja = escribir(pagina)
        if guardar:
            guardar(documento, hoja)
        propios = revisar(documento, hoja)
        ev = evaluar(pagina, documento, hoja, preguntar=preguntar)
        nota = max(0.0, ev["nota"] - min(3, len(propios)))      # sus propios fallos también restan
        notas.append(nota)
        comentarios.append(ev["comentario"])
        aprobado = ev["aprobado"] and not propios and nota >= APROBADO
        if al_avanzar:
            al_avanzar(intento, nota, ev["comentario"])
        if aprobado:
            break
        aplicadas = 0
        for op in ev["correcciones"]:
            try:
                hechas.append({"op": op, "hecho": aplicar(pagina, op)})
                aplicadas += 1
            except (ValueError, TypeError, KeyError) as e:
                hechas.append({"op": op, "error": str(e)[:120]})
        if not aplicadas and not propios:
            break                                    # no sabe aplicar nada de lo que le piden: no da más vueltas
        if intento < max_intentos and pausa:
            time.sleep(pausa)                        # la capa gratuita de Groq: ~1000 tokens de salida por minuto
    valor = recompensa(notas[-1], len(notas)) if aprobado else 0.0
    premiar(pagina["pedido"], inicial, pagina, valor, 1.0, [h["op"] for h in hechas if "hecho" in h])
    r = {"pedido": pagina["pedido"], "intentos": len(notas), "notas": notas, "aprobado": aprobado,
         "recompensa": valor, "correcciones": hechas, "comentario": comentarios[-1] if comentarios else "",
         "supervisor": "groq"}
    apuntar(r)
    return r, documento, hoja


def encargos(n=5, preguntar=None):
    """La profesora le pone deberes: encargos cortos de páginas estáticas, como los pediría un cliente."""
    from . import ia
    preguntar = preguntar or ia.preguntar
    hechos = [h["pedido"] for h in historial(40)]
    mensajes = [{"role": "system", "content": "Eres profesora de HTML y CSS. Respondes solo JSON."},
                {"role": "user", "content": (
                    f"Dame {n} encargos distintos y cortos (una frase cada uno, en español, como los diría un cliente) "
                    "de páginas web estáticas sencillas: negocio, portafolio, evento, producto… Cada uno debe pedir "
                    "2 o 3 secciones concretas (por ejemplo galería, precios, formulario de contacto, horario, "
                    "preguntas frecuentes, opiniones) y a veces un color o un estilo. Varía la dificultad. "
                    + ("No repitas estos: " + " | ".join(hechos[-15:]) + ". " if hechos else "") +
                    'Formato: {"encargos": ["...", "..."]}')}]
    texto = preguntar(mensajes, temperatura=0.9, maximo=600, json_pedido=True)
    m = re.search(r"\{.*\}", texto, re.S)
    lista = json.loads(m.group(0) if m else texto).get("encargos") or []
    return [str(e).strip() for e in lista if str(e).strip()][:n]


def resumen_progreso():
    h = historial(500)
    if not h:
        return None
    ultimos = h[-10:]
    a_la_primera = sum(1 for x in h if x.get("aprobado") and x.get("intentos") == 1)
    return {"total": len(h), "aprobados": sum(1 for x in h if x.get("aprobado")), "a_la_primera": a_la_primera,
            "media": round(sum(x.get("recompensa", 0) for x in ultimos) / len(ultimos), 1),
            "media_antes": round(sum(x.get("recompensa", 0) for x in h[-20:-10]) / len(h[-20:-10]), 1)
            if len(h) > 10 else None,
            "piezas": len(_leer(PIEZAS_APRENDIDAS, {})), "de_fabian": sum(1 for x in h if x.get("supervisor") == "fabian"),
            "ultimos": ultimos}


def ordenes_edicion(documento, encargo, n=2, preguntar=None):
    """La profesora pide cambios en palabras, como Fabián («copia la primera tarjeta debajo de la portada»)."""
    from . import ia
    preguntar = preguntar or ia.preguntar
    d = re.sub(r"\n\s*", "\n", documento)[:5000]
    mensajes = [{"role": "system", "content": "Eres profesora de HTML y CSS. Respondes solo JSON."},
                {"role": "user", "content": (
                    f"Esta es la página «{encargo}» de tu alumna:\n{d}\n\nDale {n} órdenes cortas de edición en español,"
                    " como las diría un cliente, sobre elementos que SÍ existen en esa página. Una de cada tipo: copiar "
                    "o mover una sección o elemento («copia la primera tarjeta debajo de la portada», «mueve el "
                    "formulario encima de los precios»), reescribir un texto («cambia el título por \"…\"») o un estilo"
                    " («pon el fondo de la cabecera en rojo», «centra el pie», «pon la letra de las tarjetas más "
                    "grande»). Nombra los elementos como un cliente (cabecera, portada, título, tarjetas, galería, "
                    "formulario, pie, botón…), no por su clase. Formato: {\"ordenes\": [\"...\"]}")}]
    texto = preguntar(mensajes, temperatura=0.8, maximo=300, json_pedido=True)
    m = re.search(r"\{.*\}", texto, re.S)
    return [str(o).strip() for o in json.loads(m.group(0) if m else texto).get("ordenes") or [] if str(o).strip()][:n]


def juzgar_edicion(orden, html_antes, css_antes, html_despues, css_despues, preguntar=None):
    """¿Hizo lo que se pedía? La profesora ve solo las diferencias. {"correcto": bool, "motivo": str}."""
    import difflib
    from . import ia
    preguntar = preguntar or ia.preguntar
    dif = "\n".join(list(difflib.unified_diff(html_antes.splitlines(), html_despues.splitlines(), lineterm="", n=2))
                    [2:80] + list(difflib.unified_diff(css_antes.splitlines(), css_despues.splitlines(), lineterm="",
                                                       n=1))[2:30])
    mensajes = [{"role": "system", "content": "Eres profesora de HTML y CSS. Respondes solo JSON."},
                {"role": "user", "content": (
                    f"Orden a la alumna: «{orden}»\nCambios que hizo (diff de index.html y estilos.css):\n{dif[:5000]}\n\n"
                    "¿Hizo exactamente lo que pedía la orden, sobre el elemento correcto? "
                    'Formato: {"correcto": true|false, "motivo": "una frase"}')}]
    texto = preguntar(mensajes, temperatura=0.1, maximo=150, json_pedido=True)
    m = re.search(r"\{.*\}", texto, re.S)
    d = json.loads(m.group(0) if m else texto)
    return {"correcto": bool(d.get("correcto")), "motivo": str(d.get("motivo") or "")[:200]}
