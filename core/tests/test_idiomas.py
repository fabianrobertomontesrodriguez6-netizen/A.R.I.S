"""Idiomas: aprender el diccionario (TEI de FreeDict) y traducir sin internet."""
import os
import time
from unittest import mock

from aris import diccionario
from test_nucleo import Base

ENG_SPA = """<?xml version="1.0" encoding="UTF-8"?>
<TEI xmlns="http://www.tei-c.org/ns/1.0"><text><body>
<entry><form><orth>window</orth><pron>/ˈwɪndoʊ/</pron></form><gramGrp><pos>n</pos></gramGrp>
 <sense><cit type="trans" xml:lang="es"><quote>ventana</quote></cit><sense><def>opening for light and air</def></sense></sense>
 <sense><cit type="trans" xml:lang="es"><quote>ventana</quote><quote>plazo</quote></cit><sense><def>period of time</def></sense></sense></entry>
<entry><form><orth>pane</orth></form><gramGrp><pos>n</pos></gramGrp>
 <sense><cit type="trans" xml:lang="es"><quote>cristal</quote><quote>ventana</quote></cit></sense></entry>
<entry><form><orth>dog</orth><pron>/dɒɡ/</pron></form><gramGrp><pos>n</pos></gramGrp>
 <sense><cit type="trans" xml:lang="es"><quote>perro</quote></cit></sense></entry>
<entry><form><orth>run</orth></form><gramGrp><pos>v</pos></gramGrp>
 <sense><cit type="trans" xml:lang="es"><quote>correr</quote></cit></sense></entry>
<entry><form><orth>though</orth></form><gramGrp><pos>conj</pos></gramGrp>
 <sense><cit type="trans" xml:lang="es"><quote>aunque</quote></cit></sense></entry>
<entry><form><orth>big</orth></form><gramGrp><pos>adj</pos></gramGrp>
 <sense><cit type="trans" xml:lang="es"><quote>grande</quote></cit></sense></entry>
</body></text></TEI>"""
SPA_ENG = """<?xml version="1.0" encoding="UTF-8"?>
<TEI xmlns="http://www.tei-c.org/ns/1.0"><text><body>
<entry><form><orth>gato</orth></form><sense><cit type="trans"><quote>cat</quote></cit></sense></entry>
</body></text></TEI>"""


class Idiomas(Base):
    def setUp(self):
        super().setUp()
        carpeta = os.path.join(self.tmp.name, "diccionarios")
        for nombre, texto in (("eng-spa", ENG_SPA), ("spa-eng", SPA_ENG)):
            os.makedirs(os.path.join(carpeta, nombre, nombre))
            with open(os.path.join(carpeta, nombre, nombre, f"{nombre}.tei"), "w", encoding="utf-8") as f:
                f.write(texto)
        for p in (mock.patch.object(diccionario, "CARPETA", carpeta),
                  mock.patch.object(diccionario, "BASE", os.path.join(carpeta, "diccionario.db")),
                  mock.patch.object(diccionario, "_compartido", None)):
            p.start()
            self.addCleanup(p.stop)
        # construir() usa BASE como valor por defecto: que use la ruta de la prueba
        original = diccionario.construir
        p = mock.patch.object(diccionario, "construir", lambda ruta=None, **k: original(ruta or diccionario.BASE, **k))
        p.start()
        self.addCleanup(p.stop)
        diccionario.Diccionario.__init__.__defaults__ = (os.path.join(carpeta, "diccionario.db"),)
        self.addCleanup(setattr, diccionario.Diccionario.__init__, "__defaults__", (diccionario.BASE,))

    def _aprender(self):
        r = self.di("aprende inglés con el diccionario")
        self.assertIn("Me pongo a estudiar el diccionario", r)
        fin = time.time() + 15
        while time.time() < fin and not any(t == "aviso" and "Ya me sé" in d["texto"] for t, d in self.eventos):
            time.sleep(0.1)
        self.assertTrue(any(t == "aviso" and "Ya me sé el diccionario: 10 parejas" in d["texto"] for t, d in self.eventos))

    def test_sin_aprender_lo_dice(self):
        self.assertIn("aprende inglés con el diccionario", self.di("cómo se dice ventana en inglés"))

    def test_aprende_y_traduce_en_los_dos_sentidos(self):
        self._aprender()
        r = self.di("¿cómo se dice ventana en inglés?")
        self.assertIn("«ventana» en inglés: window (sustantivo", r)    # la más común, primero
        self.assertIn("pane", r)
        self.assertIn("/ˈwɪndoʊ/", r)
        self.assertEqual(r.voz, "ventana, en inglés, se dice window.")
        self.assertIn("en español: ventana", self.di("traduce window"))
        self.assertIn("aunque", self.di("¿qué significa though en inglés?"))
        self.assertIn("cat", self.di("cómo se dice gato en inglés"))     # del español→inglés
        self.assertIn("Ya me sé el diccionario", self.di("aprende inglés con el diccionario"))

    def test_plurales_y_formas(self):
        self._aprender()
        r = self.di("traduce perros al inglés")
        self.assertIn("dog", r)
        self.assertIn("Lo busqué como «perro»", r)
        r = self.di("traduce running")
        self.assertIn("correr", r)

    def test_frase_palabra_a_palabra(self):
        self._aprender()
        r = self.di("traduce big dog")
        self.assertIn("Palabra a palabra", r)
        self.assertIn("grande perro", r)
