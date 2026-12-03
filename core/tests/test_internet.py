"""Documentarse en internet: responde, y después se lo aprende (biblioteca) para saberlo sin conexión."""
import json
import os
import time
import urllib.error
import urllib.parse

from aris.internet import Internet, bloques_de, es_codigo, lenguaje_de, reintentar
from aris.texto import clave
from test_nucleo import Base

ARTICULOS = {
    "Tupla": ("En matemáticas, una tupla es una lista ordenada y finita de elementos. Una n-tupla es una secuencia "
              "de n elementos, donde n es un número entero no negativo.\n\n== En programación ==\nEn Python, una "
              "tupla es una secuencia inmutable de valores separados por comas."),
    "Nikola Tesla": ("Nikola Tesla fue un inventor, ingeniero eléctrico e ingeniero mecánico serbio-estadounidense. "
                     "Es conocido por sus contribuciones al diseño del sistema de corriente alterna."),
    "Marte (planeta)": ("Marte es el cuarto planeta en orden de distancia al Sol y el segundo más pequeño del sistema "
                        "solar, después de Mercurio. Recibió su nombre del dios romano de la guerra."),
}


class WikiFalsa:
    def __init__(self):
        self.conectado, self.pedidas = True, []

    def __call__(self, url):
        if not self.conectado:
            raise urllib.error.URLError("sin red")
        u = urllib.parse.urlparse(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        self.pedidas.append((u.netloc, q))
        if u.netloc == "developer.mozilla.org":
            if u.path.endswith("/search"):
                return json.dumps({"documents": [{"mdn_url": "/es/docs/Web/JavaScript/Array/map", "title": "map"}]}).encode()
            return json.dumps({"doc": {"title": "Array.prototype.map()", "body": [
                {"type": "prose", "value": {"content": "<p>El método <code>map()</code> crea un nuevo array con los "
                                                       "resultados de llamar a la función en cada elemento.</p>"}},
                {"type": "prose", "value": {"title": "Ejemplo", "content": "<pre>[1, 2].map(x => x * 2)</pre>"}}]}}).encode()
        if u.netloc == "api.stackexchange.com":
            if "/search/" in u.path:
                return json.dumps({"items": [{"title": "Cómo usar map en un array", "accepted_answer_id": 7,
                                              "link": "https://es.stackoverflow.com/q/1"}]}).encode()
            return json.dumps({"items": [{"body": "<p>Usa <code>map</code> y devuelve el valor:</p>"
                                                  "<pre><code>arr.map(x =&gt; x + 1)</code></pre>"}]}).encode()
        if u.netloc != "es.wikipedia.org":
            return b"{}"
        if q.get("list") == "search":
            raiz = lambda ws: {w[:5] for w in ws if len(w) > 3}         # como la de verdad: «tuplas» → «Tupla»
            busca = raiz(clave(q["srsearch"]).split())
            res = [{"title": t, "snippet": a[:120]} for t, a in ARTICULOS.items()
                   if busca & raiz(clave(t + " " + a).split())]
            res.sort(key=lambda r: -len(busca & raiz(clave(r["title"]).split())))
            return json.dumps({"query": {"search": res}}).encode()
        t = q["titles"]
        pagina = {"title": t, "extract": ARTICULOS[t], "fullurl": f"https://es.wikipedia.org/wiki/{t}"} \
            if t in ARTICULOS else {}
        return json.dumps({"query": {"pages": {"1": pagina}}}).encode()


class Documentarse(Base):
    def setUp(self):
        super().setUp()
        self.red = WikiFalsa()
        self.aris.internet = Internet(abrir=self.red)
        self.addCleanup(self._esperar_fondo)          # antes de cerrar la memoria: que termine de aprender

    def _esperar_fondo(self, segundos=15):
        fin = time.time() + segundos
        while time.time() < fin and self.aris.memoria._q(
                "SELECT 1 FROM tareas WHERE habilidad = 'documentarse' AND estado = 'en_curso'"):
            time.sleep(0.1)

    def _esperar_aprendido(self, titulo, segundos=10):
        fin = time.time() + segundos
        while time.time() < fin:
            if any(l["titulo"] == titulo for l in self.bib.libros()):
                return True
            time.sleep(0.1)
        return False

    def test_responde_y_despues_lo_aprende(self):
        r = self.di("documéntate sobre las tuplas")
        self.assertIn("una tupla es una lista ordenada", r)
        self.assertNotIn("Fuente", r)                          # no dice las fuentes (pedido de Fabián, 3 dic)
        self.assertIn("Wikipedia, «Tupla»", self.di("de dónde lo sacaste"))
        self.assertIn("la próxima vez lo sabré sin internet", r)
        self.assertTrue(self._esperar_aprendido("Tupla (Wikipedia)"))
        ruta = os.path.join(self.libros, "Internet", "Wikipedia", "Tupla.md")
        with open(ruta, encoding="utf-8") as f:
            doc = f.read()
        self.assertIn("CC BY-SA 4.0", doc)                    # con su fuente y su licencia
        self.assertIn("## En programación", doc)
        self.aris.internet = None                             # se va internet: ya lo sabe
        r = self.di("qué es una tupla")
        self.assertIn("una tupla es una lista ordenada", r)
        self.assertIn("Tupla (Wikipedia)", self.di("de dónde lo sacaste"))     # de lo que aprendió
        tareas = self.aris.memoria._q("SELECT estado, detalle FROM tareas WHERE habilidad = 'documentarse'")
        self.assertEqual(tareas[0]["estado"], "hecha")

    def test_lo_que_no_sabe_lo_busca_solo(self):
        r = self.di("quién fue Nikola Tesla")                 # no hay Wikipedia sin conexión en las pruebas
        self.assertIn("No lo tenía; lo busqué en internet", r)
        self.assertIn("inventor", r)
        self.assertTrue(self._esperar_aprendido("Nikola Tesla (Wikipedia)"))

    def test_sin_internet_lo_apunta_y_lo_hace_al_volver(self):
        self.red.conectado = False
        r = self.di("infórmate de Marte")
        self.assertIn("Ahora no tengo internet", r)
        self.assertIn("documentarme sobre «Marte»", self.di("qué quedó pendiente"))
        self.assertEqual(reintentar(self.aris), [])            # sigue sin red: no pasa nada
        self.red.conectado = True
        self.assertEqual(reintentar(self.aris), ["Marte (planeta)"])
        self.assertTrue(any("Volvió internet" in d["texto"] for t, d in self.eventos if t == "aviso"))
        self.assertTrue(self._esperar_aprendido("Marte (planeta) (Wikipedia)"))
        self.assertIn("No hay nada pendiente", self.di("qué quedó pendiente"))

    def test_no_dice_cosas_de_otro_tema(self):
        r = self.di("documéntate sobre la cocina vasca")
        self.assertIn("no encontré nada que hable de eso", r)

    def test_buscalo_usa_lo_que_no_supo(self):
        self.aris.sin_saber = "Nikola Tesla"
        self.assertIn("inventor", self.di("búscalo en internet"))

    def test_solo_manda_el_tema(self):
        self.di("documéntate sobre las tuplas")
        self.assertTrue(all(set(q) <= {"action", "list", "srsearch", "srlimit", "format", "utf8", "prop", "inprop",
                                       "explaintext", "exsectionformat", "redirects", "titles", "q", "kl", "no_html",
                                       "no_redirect", "order", "sort", "site", "pagesize", "accepted", "tagged",
                                       "filter"} for _, q in self.red.pedidas))
        self.assertTrue(all("tupla" in clave(json.dumps(q, ensure_ascii=False)) for _, q in self.red.pedidas
                            if "srsearch" in q or "q" in q))           # lo único que sale de aquí: el tema

    def test_codigo_va_a_la_documentacion_oficial_y_a_stackoverflow(self):
        r = self.di("documéntate sobre map en javascript")
        self.assertIn("crea un nuevo array", r)                          # MDN, primero
        self.assertIn("[1, 2].map(x => x * 2)", r)                       # con su ejemplo de código
        self.assertNotIn("Fuente", r)
        self.assertIn("MDN Web Docs", self.di("de dónde lo sacaste"))
        self.assertIn("Stack Overflow en español", self.di("de dónde lo sacaste"))
        self.assertNotIn("```", r.voz)                                   # el código no se lee en voz alta
        self.assertTrue(self._esperar_aprendido("Cómo usar map en un array (Stack Overflow en español)"))
        self.assertTrue(os.path.isfile(os.path.join(self.libros, "Internet", "MDN Web Docs", "Array.prototype.map().md")))

    def test_sin_acceso_a_internet(self):
        self.aris.internet = None
        self.assertIn("no tiene acceso a internet", self.di("documéntate sobre las tuplas"))


class Piezas(Base):
    def test_lenguaje_y_codigo(self):
        self.assertEqual(lenguaje_de("cómo ordeno una lista en Python"), "python")
        self.assertEqual(lenguaje_de("list sort en c#"), "csharp")
        self.assertEqual(lenguaje_de("flexbox en css"), "css")
        self.assertIsNone(lenguaje_de("quién fue Cervantes"))
        self.assertTrue(es_codigo("qué es una excepción"))
        self.assertFalse(es_codigo("los agujeros negros"))

    def test_lector_de_paginas(self):
        pagina = ("<html><nav><p>Menú que no interesa nada de nada de nada</p></nav><main>"
                  "<section id='a'><h2>Otra<a class='headerlink' href='#a'>¶</a></h2><p>No.</p></section>"
                  "<section id='tuplas'><h2>Tuplas<a class='headerlink' href='#tuplas'>¶</a></h2>"
                  "<p>Una tupla es una secuencia inmutable.</p><pre>t = (1, 2)\nt[0]</pre>"
                  "<h3>Detalle</h3><p>Más cosas.</p></section>"
                  "<section id='b'><h2>Listas</h2><p>Esto ya es otra sección.</p></section></main>"
                  "<footer><p>Pie</p></footer></html>")
        b = bloques_de(pagina, "tuplas")
        self.assertEqual(b[0], ("h2", "Tuplas"))                       # sin el «¶» y sin lo de antes
        self.assertIn(("pre", "t = (1, 2)\nt[0]"), b)                   # el código, con sus saltos de línea
        self.assertIn(("p", "Más cosas."), b)                           # las subsecciones, sí
        self.assertNotIn(("h2", "Listas"), b)                           # la siguiente sección, no
        self.assertFalse(any("Menú" in x or "Pie" in x for _, x in bloques_de(pagina)))
