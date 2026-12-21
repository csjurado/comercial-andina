"""Control operativo del portal de pedidos (adaptado de medir_portal.py).

Envia N solicitudes alternando /salud y /pedidos/limite y evalua:

  Indicador                      Criterio
  Disponibilidad /salud          HTTP 200 en todas las solicitudes
  Funcionalidad /pedidos/limite  limite_pedidos igual al esperado
  Tasa de errores                <= 1 %
  Latencia p90                   <= 500 ms

Es error cualquier HTTP distinto de 200, una respuesta no valida o un
resultado funcional distinto del esperado. Siempre registra los valores
reales (aunque no cumplan) y termina con codigo 1 si la entrega se rechaza.
"""
import argparse
import json
import math
import os
import time
from urllib.error import HTTPError
from urllib.request import urlopen

UMBRAL_ERRORES_PCT = 1.0
UMBRAL_P90_MS = 500.0


def solicitar(url):
    """Devuelve (codigo_http, cuerpo_json_o_None, latencia_ms, detalle_error)."""
    inicio = time.perf_counter()
    try:
        with urlopen(url, timeout=3) as respuesta:
            codigo, texto = respuesta.status, respuesta.read()
    except HTTPError as error:
        with error:
            codigo, texto = error.code, error.read()
    except Exception as error:  # conexion rechazada, timeout, etc.
        return None, None, (time.perf_counter() - inicio) * 1000, f"sin respuesta: {error}"
    latencia = (time.perf_counter() - inicio) * 1000
    try:
        return codigo, json.loads(texto), latencia, None
    except ValueError:
        return codigo, None, latencia, "respuesta no es JSON"


def evaluar(ruta, codigo, cuerpo, detalle, limite_esperado):
    """Devuelve None si la respuesta es correcta, o el motivo del error."""
    if detalle:
        return detalle
    if codigo != 200:
        return f"HTTP {codigo}"
    if ruta == "/salud" and cuerpo.get("estado") != "activo":
        return f"estado {cuerpo.get('estado')!r}"
    if ruta == "/pedidos/limite" and cuerpo.get("limite_pedidos") != limite_esperado:
        return f"limite {cuerpo.get('limite_pedidos')} (esperado {limite_esperado})"
    return None


def percentil(valores, p):
    """Percentil por rango mas cercano, igual que medir_portal.py."""
    ordenados = sorted(valores)
    return ordenados[math.ceil(len(ordenados) * p / 100) - 1]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", required=True)
    parser.add_argument("--limite-esperado", type=int, default=5)
    parser.add_argument("--solicitudes", type=int, default=40)
    parser.add_argument("--escenario", default="manual")
    parser.add_argument("--limite-configurado", default=os.environ.get("LIMITE_PEDIDOS", ""))
    parser.add_argument("--imagen", default="")
    parser.add_argument("--salida", help="Ruta del JSON de evidencia")
    args = parser.parse_args()

    if args.solicitudes < 20:
        parser.error("se requieren al menos 20 solicitudes")

    base = args.url.rstrip("/")
    rutas = {"/salud": {"total": 0, "ok": 0}, "/pedidos/limite": {"total": 0, "ok": 0}}
    latencias, errores = [], []
    limites_observados = set()

    for i in range(args.solicitudes):
        ruta = "/salud" if i % 2 == 0 else "/pedidos/limite"
        codigo, cuerpo, latencia, detalle = solicitar(base + ruta)
        latencias.append(latencia)
        rutas[ruta]["total"] += 1
        if ruta == "/pedidos/limite" and cuerpo:
            limites_observados.add(cuerpo.get("limite_pedidos"))
        motivo = evaluar(ruta, codigo, cuerpo, detalle, args.limite_esperado)
        if motivo:
            errores.append({"solicitud": i + 1, "ruta": ruta, "motivo": motivo})
        else:
            rutas[ruta]["ok"] += 1

    salud, limite = rutas["/salud"], rutas["/pedidos/limite"]
    tasa = round(len(errores) / len(latencias) * 100, 2)
    p90 = round(percentil(latencias, 90), 2)

    criterios = {
        "disponibilidad_salud": salud["ok"] == salud["total"],
        "funcionalidad_limite": limite["ok"] == limite["total"],
        "tasa_errores": tasa <= UMBRAL_ERRORES_PCT,
        "latencia_p90": p90 <= UMBRAL_P90_MS,
    }
    aceptada = all(criterios.values())

    resultado = {
        "escenario": args.escenario,
        "imagen": args.imagen,
        "limite_configurado": args.limite_configurado,
        "limite_esperado": args.limite_esperado,
        "limites_observados": sorted(x for x in limites_observados if x is not None),
        "solicitudes": len(latencias),
        "salud_ok": f"{salud['ok']}/{salud['total']}",
        "limite_ok": f"{limite['ok']}/{limite['total']}",
        "errores": len(errores),
        "tasa_errores_pct": tasa,
        "latencia_p50_ms": round(percentil(latencias, 50), 2),
        "latencia_p90_ms": p90,
        "latencia_max_ms": round(max(latencias), 2),
        "criterios": criterios,
        "decision": "ACEPTADA" if aceptada else "RECHAZADA",
        "primeros_errores": errores[:5],
    }

    print(json.dumps(resultado, indent=2, ensure_ascii=False))

    if args.salida:
        os.makedirs(os.path.dirname(args.salida) or ".", exist_ok=True)
        with open(args.salida, "w", encoding="utf-8") as archivo:
            json.dump(resultado, archivo, indent=2, ensure_ascii=False)

    resumen = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumen:
        marca = lambda ok: "✅" if ok else "❌"
        with open(resumen, "a", encoding="utf-8") as archivo:
            archivo.write(
                f"### Control operativo — escenario `{args.escenario}`: **{resultado['decision']}**\n\n"
                f"Imagen: `{args.imagen}` · LIMITE_PEDIDOS configurado: `{args.limite_configurado}`\n\n"
                "| Indicador | Criterio | Valor real | Cumple |\n| --- | --- | --- | --- |\n"
                f"| Disponibilidad /salud | HTTP 200 | {resultado['salud_ok']} con 200 | {marca(criterios['disponibilidad_salud'])} |\n"
                f"| Funcionalidad /pedidos/limite | Límite {args.limite_esperado} | "
                f"{resultado['limite_ok']} correctas (observado: {resultado['limites_observados']}) | {marca(criterios['funcionalidad_limite'])} |\n"
                f"| Tasa de errores | ≤ 1 % | {tasa} % ({len(errores)}/{len(latencias)}) | {marca(criterios['tasa_errores'])} |\n"
                f"| Latencia p90 | ≤ 500 ms | {p90} ms | {marca(criterios['latencia_p90'])} |\n\n"
            )

    raise SystemExit(0 if aceptada else 1)


if __name__ == "__main__":
    main()
