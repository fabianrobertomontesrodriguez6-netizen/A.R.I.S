"""«qué son las tuplas»: el plural se lleva al singular para buscar la definición."""
import unittest

from aris.habilidades.libros import singular


class TestSingular(unittest.TestCase):
    def test_reglas_del_plural(self):
        casos = {"tuplas": "tupla", "listas enlazadas": "lista enlazada", "funciones": "función",
                 "colores": "color", "redes": "red", "luces": "luz", "clases": "clase"}
        for plural, uno in casos.items():
            self.assertEqual(singular(plural), uno, plural)

    def test_deja_igual_lo_que_no_es_plural(self):
        for t in ("tupla", "análisis", "virus", "git", "python", "más"):
            self.assertEqual(singular(t), t)


if __name__ == "__main__":
    unittest.main()
