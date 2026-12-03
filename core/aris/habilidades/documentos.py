"""Documentos: redactar uno (Word y PDF) con lo que dicen tus libros, resumir un documento y bajar libros libres.

Sin LLM: el documento se arma con frases literales de la biblioteca (citadas), ordenadas en secciones
(qué es, para qué sirve, cómo se usa, ejemplo, fuentes). El resumen elige las frases que más hablan de lo que más
se repite en el documento. Los libros libres vienen de Wikilibros (CC BY-SA) y se leen como uno más.
"""
import html
import logging
import os
import zipfile
import re
import threading
from collections import Counter
from datetime import date

from ..biblioteca import LECTORES, VACIAS, es_ingles, frases, palabras, raiz
from ..texto import clave
from . import ErrorHabilidad, Respuesta, habilidad, seguir_en_fondo
from .archivos import resolver_ruta
from .libros import bib, cita, singular

log = logging.getLogger("aris")
SECCIONES = [("Qué es", "qué es {t}"), ("Para qué sirve", "para qué sirve {t}"),
             ("Cómo se usa", "cómo se usa {t}")]


def carpeta_documentos(ctx):
    from .equipo import carpetas_usuario
    docs = carpetas_usuario(os.path.expanduser("~")).get("documentos") or os.path.expanduser("~/Documentos")
    return ctx.memoria.ajuste("carpeta_documentos") or os.path.join(docs, "Documentos de ARIS")


def _nombre(titulo):
    return re.sub(r'[\\/:*?"<>|#]+', " ", titulo).strip()[:80] or "documento"


def _codigo_de(texto):
    """El primer bloque de código de un pasaje (líneas sangradas, como las guarda la biblioteca)."""
    bloque = []
    for linea in texto.split("\n"):
        if linea.startswith("   ") and linea.strip():
            bloque.append(linea[3:])
        elif bloque:
            if len(bloque) >= 2:
                break
            bloque = []
    return "\n".join(bloque) if len(bloque) >= 2 else None


def _completa(f):
    """Una frase que se sostiene sola: empieza como una frase y no anuncia algo que no está («por ejemplo:»)."""
    f = f.strip()
    return bool(re.match(r"^[«\"¿¡(]?[A-ZÁÉÍÓÚÑ0-9]", f)) and not f.endswith((":", ",", ";")) and ")" not in f[:12]


def contenido(b, tema):
    """Secciones [(título, [frases], código o None)] y las fuentes, solo con frases que hablan del tema."""
    termino = singular(tema)
    k = re.escape(raiz(clave(termino).split()[-1])) if clave(termino) else ""
    vistas, fuentes, secciones = set(), [], []
    for titulo, pregunta in SECCIONES:
        elegidas = []
        for c in b.responder(pregunta.format(t=tema), tema=termino, limite=10):
            f = c["frase"] + (" " + c["extra"] if c.get("extra") else "")
            if f in vistas or es_ingles(f) or not _completa(f) or (k and not re.search(k, clave(f))) \
                    or c.get("cobertura_frase", 1) < 0.5:
                continue
            vistas.add(f)
            elegidas.append(f)
            if cita(c) not in fuentes:
                fuentes.append(cita(c))
            if len(elegidas) == 3:
                break
        if elegidas:
            secciones.append((titulo, elegidas, None))
    for d in b.buscar(f"ejemplo de {tema}", limite=10):
        codigo = _codigo_de(d.get("texto", ""))
        if codigo and (not k or re.search(k, clave(d.get("texto", "")))):
            secciones.append(("Ejemplo", [], codigo))
            if cita(d) not in fuentes:
                fuentes.append(cita(d))
            break
    return secciones, fuentes


def escribir_docx(ruta, titulo, secciones, fuentes):
    from docx import Document
    from docx.shared import Pt
    doc = Document()
    doc.add_heading(titulo, 0)
    doc.add_paragraph(f"Redactado por ARIS el {date.today().strftime('%d/%m/%Y')} con frases de tus libros.")
    for nombre, lista, codigo in secciones:
        doc.add_heading(nombre, 1)
        for f in lista:
            doc.add_paragraph(f)
        if codigo:
            p = doc.add_paragraph()
            r = p.add_run(codigo)
            r.font.name = "Courier New"
            r.font.size = Pt(9)
    if fuentes:
        doc.add_heading("Fuentes", 1)
        for f in fuentes:
            doc.add_paragraph(f, style="List Bullet")
    doc.save(ruta)


def escribir_pdf(ruta, titulo, secciones, fuentes):
    import pymupdf
    e = html.escape
    partes = [f"<h1>{e(titulo)}</h1>",
              f"<p class='nota'>Redactado por ARIS el {date.today().strftime('%d/%m/%Y')} con frases de tus libros.</p>"]
    for nombre, lista, codigo in secciones:
        partes.append(f"<h2>{e(nombre)}</h2>")
        partes += [f"<p>{e(f)}</p>" for f in lista]
        if codigo:
            partes.append(f"<pre>{e(codigo)}</pre>")
    if fuentes:
        partes.append("<h2>Fuentes</h2><ul>" + "".join(f"<li>{e(f)}</li>" for f in fuentes) + "</ul>")
    css = ("body{font-family:sans-serif;font-size:11pt;line-height:1.4} h1{color:#16365c;font-size:20pt} "
           "h2{color:#16365c;font-size:14pt;margin-top:14pt} .nota{color:#666;font-size:9pt} "
           "pre{font-family:monospace;font-size:9pt;background:#f2f2f2}")
    story = pymupdf.Story(html="".join(partes), user_css=css)
    escritor = pymupdf.DocumentWriter(ruta)
    pagina = pymupdf.paper_rect("a4")
    hueco = pagina + (56, 56, -56, -56)
    mas = True
    while mas:
        dispositivo = escritor.begin_page(pagina)
        mas, _ = story.place(hueco)
        story.draw(dispositivo)
        escritor.end_page()
    escritor.close()


@habilidad("documento_crear", "redactarte un documento en Word y PDF con lo que dicen tus libros",
           "hazme un documento sobre las tuplas", requiere=True)
def documento_crear(ctx, tema, formato=None):
    b = bib(ctx)
    tema = re.sub(r"^(?:el|la|los|las|un|una)\s+", "", tema.strip(" .,¿?"), flags=re.I)
    secciones, fuentes = contenido(b, tema)
    if sum(len(s[1]) for s in secciones) < 2:
        ctx.sin_saber = tema
        raise ErrorHabilidad(f"En tus libros no hay bastante sobre «{tema}» para un documento. Dime «documéntate "
                             f"sobre {tema}» o «busca un libro de {tema}» y luego lo redacto.")
    titulo = tema[:1].upper() + tema[1:]
    carpeta = carpeta_documentos(ctx)
    os.makedirs(carpeta, exist_ok=True)
    base = os.path.join(carpeta, _nombre(titulo))
    formato = (formato or "").lower()
    hechos = []
    if "pdf" not in formato:
        escribir_docx(base + ".docx", titulo, secciones, fuentes)
        hechos.append(base + ".docx")
    if not re.search(r"word|docx", formato):
        escribir_pdf(base + ".pdf", titulo, secciones, fuentes)
        hechos.append(base + ".pdf")
    ctx.ultimo_abierto = hechos[-1]
    nombres = " y ".join(os.path.basename(h) for h in hechos)
    partes = ", ".join(s[0].lower() for s in secciones)
    return Respuesta(f"Listo: «{nombres}» en {carpeta}. Tiene {partes} y {len(fuentes)} fuentes de tus libros. "
                     "Di «ábrelo» para verlo.",
                     voz=f"Listo, te dejé el documento sobre {tema} en tu carpeta de documentos.")


# --- resumir -------------------------------------------------------------------------------------------

def resumen(texto, n=5):
    """Las n frases que más hablan de lo que más se repite en el texto, en su orden original."""
    lista = [f for f in frases(texto) if 6 <= len(f.split()) <= 45]
    if not lista:
        return []
    cuenta = Counter(raiz(p) for p in palabras(texto) if len(p) > 3 and p not in VACIAS)
    if not cuenta:
        return lista[:n]
    tope = cuenta.most_common(1)[0][1]

    def puntos(i, f):
        rs = [raiz(p) for p in palabras(f) if len(p) > 3 and p not in VACIAS]
        base = sum(cuenta[r] / tope for r in set(rs)) / (len(rs) ** 0.5 or 1)
        return base * (1.15 if i < len(lista) * 0.1 else 1.0)       # lo del principio suele presentar el tema
    mejores = sorted(sorted(enumerate(lista), key=lambda x: -puntos(*x))[:n])
    return [f for _, f in mejores]


def _hasta(trozos, maximo):
    """Los trozos de un lector hasta `maximo` caracteres (un libro entero: con el principio basta)."""
    total = 0
    for x in trozos:
        yield x
        total += len(x[3])
        if total > maximo:
            return


def _motivo(e):
    """El porqué de un fallo de lectura, en palabras de Fabián."""
    t = str(e)
    if "FileDataError" in type(e).__name__ or "Failed to open" in t or "cannot open broken" in t:
        return "el archivo está dañado o no es lo que dice su extensión"
    if "password" in t.lower() or "encrypted" in t.lower():
        return "está protegido con contraseña"
    if isinstance(e, (zipfile.BadZipFile, KeyError)):
        return "el archivo está dañado (no es un documento de Office válido)"
    return t[:150]


@habilidad("documento_resumir", "resumirte un documento (PDF, Word, texto)", "resume el documento informe.docx",
           requiere=True)
def documento_resumir(ctx, ruta):
    real = resolver_ruta(ctx, ruta)
    from ..biblioteca import lector_para
    lector, ext = lector_para(real)
    if not lector:
        raise ErrorHabilidad(f"No puedo resumir {os.path.basename(real)}: {ext}.")
    partes, capitulos, total = [], [], 0
    try:
        leidos = list(_hasta(lector(real), 400_000))
    except Exception as e:
        raise ErrorHabilidad(f"No pude leer {os.path.basename(real)}: {_motivo(e)}.") from None
    for capitulo, _, _, texto in leidos:
        if capitulo and capitulo not in capitulos:
            capitulos.append(capitulo)
        partes.append(texto)
        total += len(texto)
        if total > 400_000:          # un libro entero: con el principio basta para resumirlo
            break
    texto = "\n\n".join(partes)
    lista = resumen(texto)
    if not lista:
        raise ErrorHabilidad(f"No encontré texto que resumir en {os.path.basename(real)} (¿es un PDF escaneado?).")
    nombre = os.path.basename(real)
    indice = ("\n\nApartados: " + "; ".join(capitulos[:8]) + ("…" if len(capitulos) > 8 else "")) if capitulos else ""
    ctx.pasaje = {"titulo": nombre, "texto": texto[:20000], "fuente": nombre}
    return Respuesta(f"Resumen de «{nombre}»:\n" + "\n".join(f"- {f}" for f in lista) + indice +
                     f"\n\nDi «añade el libro {real}» si quieres que me lo aprenda.",
                     voz=f"Resumen de {os.path.splitext(nombre)[0]}: " + " ".join(lista[:3]))


# --- libros libres -------------------------------------------------------------------------------------

@habilidad("libro_descargar", "buscar en internet un libro libre (Wikilibros) y aprendérmelo",
           "busca un libro de python", requiere=True)
def libro_descargar(ctx, tema):
    from ..internet import ErrorWeb, SinInternet, aprender
    w = getattr(ctx, "internet", None)
    if not w or not ctx.biblioteca:
        raise ErrorHabilidad("Esta ARIS no tiene internet o biblioteca.")
    tema = re.sub(r"^(?:el|la|los|las|un|una)\s+", "", tema.strip(" .,¿?"), flags=re.I)
    cerrar = seguir_en_fondo(ctx)

    def trabajar():
        try:
            d = w.wikilibros(tema)
            if not d:
                ctx.emitir("aviso", {"habilidad": "libro_descargar", "texto":
                                     f"No encontré en Wikilibros un libro sobre «{tema}»."})
                cerrar("fallida", "no hay libro")
                return
            titulo, n = aprender(ctx.biblioteca, d)
            ctx.emitir("aviso", {"habilidad": "libro_descargar", "texto":
                                 f"Me he leído «{d['titulo']}» de Wikilibros ({n} pasajes, licencia CC BY-SA). "
                                 "Ya puedes preguntarme por él."})
            cerrar("hecha", f"{titulo}: {n} pasajes")
        except ErrorWeb as e:
            ctx.emitir("aviso", {"habilidad": "libro_descargar", "texto":
                                 f"Wikilibros no me dejó bajar el libro ahora: {e}. Tu internet va bien; lo intento más tarde."})
            cerrar("fallida", str(e))
        except SinInternet as e:
            ctx.emitir("aviso", {"habilidad": "libro_descargar", "texto": "Ahora no tengo conexión para bajar el libro."})
            cerrar("fallida", f"sin conexión: {e}")
        except Exception as e:
            log.exception("fallo al bajar un libro")
            cerrar("fallida", e)

    threading.Thread(target=trabajar, daemon=True, name="libro-descargar").start()
    return f"Busco en Wikilibros un libro libre sobre «{tema}» y me lo leo; te aviso cuando termine."
