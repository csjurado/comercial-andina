"""Aplicación didáctica: portal sencillo de pedidos, sin dependencias externas."""
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

APP_VERSION = "1.0"
LIMITE_PREDETERMINADO = 10


def estado_por_tiempo(milisegundos):
    """Decide si el tiempo de respuesta es aceptable para este ejemplo."""
    if milisegundos < 0:
        raise ValueError("El tiempo no puede ser negativo")
    return "saludable" if milisegundos <= 500 else "revisar"


def modo_mantenimiento():
    """True solo si MAINTENANCE_MODE vale 'true' (sin distinguir mayúsculas)."""
    return os.environ.get("MAINTENANCE_MODE", "false").strip().lower() == "true"


def estado_salud():
    """Código HTTP y estado que debe devolver /salud según MAINTENANCE_MODE."""
    if modo_mantenimiento():
        return 503, "mantenimiento"
    return 200, "activo"



def limite_pedidos():
    """Límite de pedidos y su origen: LIMITE_PEDIDOS tiene prioridad sobre el predeterminado."""
    valor = os.environ.get("LIMITE_PEDIDOS", "").strip()
    if not valor:
        return LIMITE_PREDETERMINADO, "predeterminado"
    limite = int(valor)
    if limite < 0:
        raise ValueError("LIMITE_PEDIDOS no puede ser negativo")
    return limite, "variable"


class Manejador(BaseHTTPRequestHandler):
    def _responder(self, codigo, cuerpo):
        datos = json.dumps(cuerpo).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)

    def do_GET(self):
        if self.path == "/pedidos/limite":
            try:
                limite, origen = limite_pedidos()
            except ValueError:
                self._responder(500, {"error": "LIMITE_PEDIDOS debe ser un entero no negativo"})
                return
            self._responder(200, {
                "aplicacion": "portal-pedidos",
                "version": APP_VERSION,
                "entorno": os.environ.get("APP_ENV", "local"),
                "limite_pedidos": limite,
                "origen": origen,
            })
            return
        if self.path not in ("/", "/salud"):
            self.send_error(404, "Ruta no encontrada")
            return
        codigo, estado = estado_salud()
        self._responder(codigo, {
            "aplicacion": "portal-pedidos",
            "estado": estado,
            "version": APP_VERSION,
            "entorno": os.environ.get("APP_ENV", "local"),
        })

    def log_message(self, formato, *args):
        if os.environ.get("PORTAL_SILENCIOSO") != "1":
            super().log_message(formato, *args)


if __name__ == "__main__":
    puerto = int(os.environ.get("PORT", "8080"))
    print(f"Portal de ejemplo disponible en http://localhost:{puerto}", flush=True)
    HTTPServer(("0.0.0.0", puerto), Manejador).serve_forever()