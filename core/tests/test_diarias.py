"""tareas-diarias.md: ARIS hace las órdenes que no ha hecho hoy y apunta el estado."""
import os
import tempfile
import unittest

from aris import diarias


class _Nucleo:
    tarea_actual = None

    def __init__(self, respuestas):
        self.respuestas, self.dichas = respuestas, []

    def procesar(self, texto, origen="texto"):
        self.dichas.append(texto)
        return self.respuestas.get(texto, "Hecho.")


class TestDiarias(unittest.TestCase):
    def setUp(self):
        self.ruta = os.path.join(tempfile.mkdtemp(), "tareas-diarias.md")
        diarias.crear_si_falta(self.ruta)
        with open(self.ruta, "a", encoding="utf-8") as f:
            f.write("- [ ] borra el archivo viejo\n- [ ] abre el programa que no existe\n")

    def test_hace_las_pendientes_y_apunta_el_estado(self):
        n = _Nucleo({"mídete": "Examen fijo: 88/90 (97.8 %).",
                     "borra el archivo viejo": "Necesito tu aprobación para borrar. Di «aprueba 3».",
                     "abre el programa que no existe": "No encontré ese programa."})
        diarias.hacer(n, self.ruta, hoy="2026-12-02")
        self.assertEqual(n.dichas, ["aprende de la ia", "mídete", "borra el archivo viejo", "abre el programa que no existe"])
        texto = open(self.ruta, encoding="utf-8").read()
        self.assertIn("- [x] mídete — hecha ", texto)
        self.assertIn("Examen fijo: 88/90", texto)
        self.assertIn("- [~] borra el archivo viejo — esperando tu aprobación", texto)
        self.assertIn("- [!] abre el programa que no existe — no pude", texto)
        self.assertIn("Una orden por línea", texto)                  # lo que escribió Fabián no se toca

    def test_no_repite_lo_hecho_hoy_pero_si_al_dia_siguiente(self):
        hoy = diarias.date.today().isoformat()
        diarias.hacer(_Nucleo({}), self.ruta, hoy=hoy)
        otra = _Nucleo({})
        diarias.hacer(otra, self.ruta, hoy=hoy)
        self.assertEqual([o for o in otra.dichas if o in ("aprende de la ia", "mídete")], [])
        manana = _Nucleo({})
        diarias.hacer(manana, self.ruta, hoy="2099-01-01")
        self.assertIn("mídete", manana.dichas)


if __name__ == "__main__":
    unittest.main()
