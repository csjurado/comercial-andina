import json
import os
import threading
import unittest
from http.server import HTTPServer
from unittest import mock
from urllib.error import HTTPError
from urllib.request import urlopen

from app.main import Manejador, estado_salud


def sin_mantenimiento():
    """Entorno sin la variable MAINTENANCE_MODE."""
    entorno = {k: v for k, v in os.environ.items() if k != "MAINTENANCE_MODE"}
    return mock.patch.dict(os.environ, entorno, clear=True)


class PruebasEstadoSalud(unittest.TestCase):
    """Lógica de estado_salud() según MAINTENANCE_MODE."""

    def test_variable_no_definida(self):
        with sin_mantenimiento():
            self.assertEqual(estado_salud(), (200, "activo"))

    def test_mantenimiento_desactivado(self):
        with mock.patch.dict(os.environ, {"MAINTENANCE_MODE": "false"}):
            self.assertEqual(estado_salud(), (200, "activo"))

    def test_mantenimiento_activado(self):
        with mock.patch.dict(os.environ, {"MAINTENANCE_MODE": "true"}):
            self.assertEqual(estado_salud(), (503, "mantenimiento"))

    def test_mantenimiento_sin_distinguir_mayusculas(self):
        with mock.patch.dict(os.environ, {"MAINTENANCE_MODE": " TRUE "}):
            self.assertEqual(estado_salud(), (503, "mantenimiento"))


class PruebasRutaSalud(unittest.TestCase):
    """Respuesta HTTP real de /salud con un servidor local en un puerto libre."""

    @classmethod
    def setUpClass(cls):
        cls.servidor = HTTPServer(("127.0.0.1", 0), Manejador)
        cls.url = f"http://127.0.0.1:{cls.servidor.server_port}/salud"
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()

    def consultar(self):
        try:
            with urlopen(self.url, timeout=3) as respuesta:
                return respuesta.status, json.load(respuesta)
        except HTTPError as error:
            return error.code, json.load(error)

    def test_salud_activo_sin_variable(self):
        with sin_mantenimiento(), mock.patch.dict(os.environ, {"PORTAL_SILENCIOSO": "1"}):
            codigo, cuerpo = self.consultar()
        self.assertEqual(codigo, 200)
        self.assertEqual(cuerpo["estado"], "activo")

    def test_salud_activo_con_false(self):
        with mock.patch.dict(os.environ, {"MAINTENANCE_MODE": "false", "PORTAL_SILENCIOSO": "1"}):
            codigo, cuerpo = self.consultar()
        self.assertEqual(codigo, 200)
        self.assertEqual(cuerpo["estado"], "activo")

    def test_salud_mantenimiento_con_true(self):
        with mock.patch.dict(os.environ, {"MAINTENANCE_MODE": "true", "PORTAL_SILENCIOSO": "1"}):
            codigo, cuerpo = self.consultar()
        self.assertEqual(codigo, 503)
        self.assertEqual(cuerpo["estado"], "mantenimiento")


if __name__ == "__main__":
    unittest.main()