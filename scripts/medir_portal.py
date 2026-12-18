import argparse
import json
import time
import math
from urllib.request import urlopen

parser = argparse.ArgumentParser()
parser.add_argument("--url", required=True)
parser.add_argument("--version", required=True)
args = parser.parse_args()

errores = 0
latencias = []

for i in range(20):
    ruta = "/salud" if i % 2 == 0 else "/"
    inicio = time.perf_counter()

    try:
        with urlopen(args.url.rstrip("/") + ruta, timeout=3) as r:
            datos = json.load(r)

            if (
                r.status != 200
                or datos["version"] != args.version
                or datos["estado"] != "activo"
                or datos["entorno"] != "test"
            ):
                raise ValueError("Respuesta inesperada")

    except Exception as e:
        errores += 1
        print(f"Error en {ruta}: {e}")

    latencias.append((time.perf_counter() - inicio) * 1000)

latencias.sort()
p90 = latencias[math.ceil(len(latencias) * 0.9) - 1]
tasa = errores / len(latencias) * 100

aceptada = tasa <= 1 and p90 <= 500

print(json.dumps({
    "solicitudes": len(latencias),
    "errores": errores,
    "tasa_errores_pct": tasa,
    "latencia_p90_ms": round(p90, 2),
    "decision": "ACEPTADA" if aceptada else "RECHAZADA"
}, indent=2))

exit(0 if aceptada else 1)