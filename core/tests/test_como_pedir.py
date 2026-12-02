"""Preguntas SOBRE una orden («cómo te pongo a X») se explican, no se ejecutan (plan, tarea 0)."""
import unittest

from aris.intenciones import interpretar
from aris.texto import limpiar


def i(frase):
    r = interpretar(limpiar(frase))
    return r[0] if r else None


class ComoPedir(unittest.TestCase):
    def test_pregunta_sobre_una_orden(self):
        for f in ("como te pongo a estudiar", "que te digo para que cierres el navegador",
                  "como hago para que me avises mañana", "que orden uso para que me leas el correo"):
            self.assertEqual(i(f), "como_pedir", f)

    def test_no_roba_preguntas_de_programacion(self):
        self.assertEqual(i("como hago un commit en git"), "libros_buscar")
        self.assertNotEqual(i("cual es el comando para listar archivos en linux"), "como_pedir")

    def test_lista_de_comandos(self):
        self.assertEqual(interpretar(limpiar("ensename tus comandos")), ("ayuda", {"tema": "todo"}))

    def test_la_orden_sigue_funcionando(self):
        self.assertEqual(i("entrenate"), "entrenarse")


if __name__ == "__main__":
    unittest.main()
