"""Redactar: ARIS escribe sus frases con los hechos de sus libros (gramática, ficha, diferencia, por qué)."""
import os
import unittest

from aris import gramatica as g
from aris import redactar
from aris.conceptos import Mapa, extraer_hechos
from test_nucleo import Base

LIBRO = """Curso de Python

Una lista es una secuencia de valores. Las listas son mutables, lo que significa que puedes cambiar sus elementos.

Una tupla es una secuencia de valores separados por comas. Las tuplas son inmutables y, por lo tanto, pueden usarse
como claves de diccionario.

Los números, las cadenas y las tuplas son inmutables, mientras que los diccionarios y las listas son mutables.

Una tupla es una secuencia ordenada. Las listas pueden modificarse con el método append. Las listas pueden
modificarse con la asignación por índice.
"""


class Gramatica(unittest.TestCase):
    def test_numero_y_genero(self):
        self.assertEqual(g.singular("bucles"), "bucle")
        self.assertEqual(g.singular("colores"), "color")
        self.assertEqual(g.singular("funciones"), "función")
        self.assertEqual(g.plural("función"), "funciones")
        self.assertEqual(g.plural("tupla"), "tuplas")
        self.assertEqual(g.con_articulo("tupla", pl=True), "las tuplas")
        self.assertEqual(g.con_articulo("diccionario", definido=False), "un diccionario")
        self.assertEqual(g.con_articulo("cadena de caracteres", pl=True), "las cadenas de caracteres")
        self.assertEqual(g.con_articulo("while"), "el bucle while")
        self.assertEqual(g.concordar("inmutables", "f", False), "inmutable")
        self.assertEqual(g.concordar("ordenados", "f", True), "ordenadas")
        self.assertTrue(g.opuestos("mutables", "inmutable"))
        self.assertFalse(g.opuestos("mutable", "ordenada"))

    def test_hechos(self):
        h = extraer_hechos("Los números, las cadenas y las tuplas son inmutables, mientras que los diccionarios son "
                           "mutables.")
        self.assertIn(("propiedad", "cadenas", "inmutables"), h)
        self.assertIn(("propiedad", "diccionarios", "mutables"), h)
        self.assertIn(("no_propiedad", "cadenas", "mutables"), extraer_hechos("Las cadenas no son mutables."))
        h = extraer_hechos("Las tuplas son inmutables y, por lo tanto, pueden usarse como claves de diccionario.")
        self.assertIn(("puede", "tuplas", "usarse como claves de diccionario"), h)
        self.assertTrue(any(r == "causa" for r, _, _ in h))

    def test_temas_de_la_pregunta(self):
        self.assertEqual(redactar.temas_diferencia("explícame la diferencia entre una lista y una tupla"),
                         ("lista", "tupla"))
        self.assertEqual(redactar.temas_diferencia("en qué se diferencia una lista de una tupla en python"),
                         ("lista", "tupla"))


class Redactar(Base):
    def setUp(self):
        super().setUp()
        with open(os.path.join(self.libros, "Curso de Python.txt"), "w", encoding="utf-8") as f:
            f.write(LIBRO)
        self.bib.sincronizar()
        self.aris.mapa = Mapa(self.bib)
        self.aris.mapa.construir()

    def test_diferencia_redactada(self):
        r = self.di("cuál es la diferencia entre una lista y una tupla")
        self.assertIn("Las listas y las tuplas son secuencias", r)
        self.assertIn("las listas son mutables y las tuplas, inmutables", r)
        self.assertIn("Por ser inmutables, las tuplas pueden usarse como claves de diccionario", r)
        self.assertNotIn("Curso de Python", r)                                 # sin fuentes…
        self.assertIn("lo redacté yo con lo que dicen «Curso de Python»", self.di("de dónde lo sacaste"))
        self.assertIn("Las tuplas son inmutables", self.di("léelo"))          # la frase original, a mano

    def test_que_es_redactado(self):
        texto, filas = redactar.que_es(self.aris.mapa, "tupla")
        self.assertTrue(texto.startswith("Una tupla es una secuencia. Es inmutable."))
        self.assertTrue(filas)

    def test_por_que(self):
        texto, _ = redactar.por_que(self.aris.mapa, "por qué las tuplas pueden ser claves de diccionario")
        self.assertEqual(texto, "Las tuplas pueden usarse como claves de diccionario porque son inmutables.")

    def test_sin_hechos_no_inventa(self):
        self.assertIsNone(redactar.diferencia(self.aris.mapa, "rama", "commit"))
        self.assertIsNone(redactar.por_que(self.aris.mapa, "por qué el cielo es azul"))


if __name__ == "__main__":
    unittest.main()
