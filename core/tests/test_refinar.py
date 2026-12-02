"""Refinar lo que ARIS recibe: tirar artículos de otro tema, frases que no dicen nada y lo de otro lenguaje."""
import unittest

from aris import refinar


class Refinar(unittest.TestCase):
    def test_titulo_de_otro_tema(self):
        self.assertFalse(refinar.titulo_pertinente("por qué el cielo es azul",
                                                   "Día Internacional del Aire Limpio por un cielo azul"))
        self.assertTrue(refinar.titulo_pertinente("por qué el cielo es azul", "Cielo"))
        self.assertTrue(refinar.titulo_pertinente("las tuplas", "Tupla"))
        self.assertTrue(refinar.titulo_pertinente("Marte", "Marte (planeta)"))
        self.assertTrue(refinar.titulo_pertinente("agujeros negros", "Agujero negro"))
        self.assertFalse(refinar.titulo_pertinente("cocina vasca", "Tupla"))

    def test_frases_que_no_responden(self):
        self.assertTrue(refinar.frase_basura("Así que, ¿cómo y por qué elegir uno u otro?"))
        self.assertTrue(refinar.frase_basura("En este capítulo veremos las listas."))
        self.assertTrue(refinar.frase_basura("Las tuplas se explican en el capítulo 12."))
        self.assertIsNone(refinar.frase_basura("Una tupla es una secuencia inmutable de valores."))

    def test_otro_lenguaje_y_tipo_de_pregunta(self):
        q = "qué diferencia hay entre for y while en python"
        self.assertLess(refinar.puntos("Los bucles foreach pueden iterar por arrays en PHP.", q), 0)
        self.assertGreater(refinar.puntos("El for recorre una secuencia, mientras que el while repite "
                                          "mientras se cumpla la condición.", q), 0)

    def test_por_que_sin_causa_no_responde(self):
        sin = {"titulo": "Cielo", "fuente": "Wikipedia", "parrafos": ["El cielo es la atmósfera vista desde la Tierra."],
               "texto": "El cielo es la atmósfera vista desde la Tierra."}
        con = dict(sin, parrafos=sin["parrafos"] + ["El cielo es azul debido a la dispersión de la luz del Sol."])
        self.assertFalse(refinar.documento_util("por qué el cielo es azul", sin)[0])
        self.assertTrue(refinar.documento_util("por qué el cielo es azul", con)[0])
        resumen, encaja = refinar.mejores_frases(con["parrafos"], "por qué el cielo es azul")
        self.assertTrue(encaja)
        self.assertIn("debido a la dispersión", resumen)


if __name__ == "__main__":
    unittest.main()
