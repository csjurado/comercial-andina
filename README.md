# Comercial Andina — Portal de Pedidos

Portal didáctico de pedidos en Python (sin dependencias externas) con infraestructura Bicep, pruebas unitarias, imagen Docker y pipeline de GitHub Actions (`.github/workflows/ci.yml`).

| Ruta | Respuesta |
| --- | --- |
| `/` y `/salud` | Estado del portal: `aplicacion`, `estado`, `version`, `entorno` |
| `/pedidos/limite` | Límite de pedidos: `limite_pedidos` y `origen` (`predeterminado` o `variable`) |

| Variable de entorno | Efecto |
| --- | --- |
| `APP_ENV` | Nombre del entorno que reporta la app (por defecto `local`) |
| `MAINTENANCE_MODE` | `true` pone `/salud` en HTTP 503 `mantenimiento`; `false` o sin definir, HTTP 200 `activo` |
| `LIMITE_PEDIDOS` | Límite de pedidos; tiene prioridad sobre el predeterminado de la versión |
| `PORT` | Puerto de escucha (por defecto `8080`) |

```powershell
python -m unittest discover -s tests -v
python -m app.main
```

---

## Tarea 2 — Pipeline de integración y entrega continua verificable

### Requerimiento: modo mantenimiento

| `MAINTENANCE_MODE` | HTTP de `/salud` | `estado` |
| --- | --- | --- |
| `false` o no definida | 200 | `activo` |
| `true` | 503 | `mantenimiento` |

- Lógica en `app/main.py` (`modo_mantenimiento()` y `estado_salud()`).
- Pruebas nuevas en `tests/test_mantenimiento.py`: 4 de la lógica y 3 contra un servidor HTTP real. Se conservan las 5 pruebas de `tests/test_main.py`.

### Pipeline

1. `probar_app` ejecuta las pruebas unitarias y publica el artefacto `aplicacion-validada` (`portal-pedidos.tgz`, `commit.txt`, `SHA256SUMS`).
2. `comprobar_entrega` **no descarga el repositorio**: recupera ese mismo artefacto, verifica commit y SHA256, ejecuta la aplicación con el `MAINTENANCE_MODE` de la ejecución y exige que `/salud` devuelva HTTP 200 y `estado: activo`.
3. `preparar_artefacto` y, por encadenamiento, `publicar_imagen` dependen de `comprobar_entrega`: si la comprobación falla, no hay entrega.

El modo de cada ejecución se elige en **Actions → Run workflow → `mantenimiento`**. En los push se usa la variable de repositorio `MAINTENANCE_MODE`; si no existe, queda en `false`.

### Ejecuciones

| Escenario | Resultado | Ejecución |
| --- | --- | --- |
| Mantenimiento activado | Pruebas unitarias OK, comprobación de entrega **fallida** | [Ejecución 50691479776](https://github.com/csjurado/comercial-andina/actions/runs/50691479776) |
| Mantenimiento desactivado | Pipeline **satisfactorio** | [Ejecución 50691715600](https://github.com/csjurado/comercial-andina/actions/runs/50691715600) |

El modo mantenimiento queda **desactivado**.

### ¿Por qué las pruebas unitarias pasan y la comprobación de entrega falla?

Responden preguntas distintas. Las pruebas unitarias verifican que el **código se comporta como se especificó**: cada prueba fija su propio `MAINTENANCE_MODE`, así que comprueban que con `true` la app responde 503 y con `false` responde 200, y ese comportamiento es correcto aunque la ejecución tenga el mantenimiento activado. La comprobación de entrega verifica algo operativo: si **esa versión, con la configuración real de la ejecución, está disponible** para los usuarios. Con el mantenimiento activado el código es correcto, pero el servicio responde 503, así que no se debe autorizar la entrega. Un código sin defectos no garantiza un despliegue utilizable: la configuración también forma parte de lo que se entrega.

---

## Tarea 3 — Imagen de contenedor y despliegue controlado

### Requerimiento: límite de pedidos

| Versión | Límite predeterminado | Con `LIMITE_PEDIDOS` |
| --- | --- | --- |
| 1.0 | 10 | El valor de la variable |
| 2.0 | 20 | El valor de la variable |

- Lógica en `app/main.py` (`limite_pedidos()` y la ruta `/pedidos/limite`). Un valor no entero o negativo responde HTTP 500.
- Pruebas en `tests/test_limite.py`: el predeterminado debe corresponder a la versión, la variable tiene prioridad y la ruta HTTP responde lo esperado.
- El modo mantenimiento sigue desactivado y se conservan las rutas y pruebas anteriores.

### Construcción, comprobación y publicación

El job `comprobar_imagen` construye la imagen una vez y la comprueba arrancándola: `/salud` y además `/pedidos/limite`, sin variable (predeterminado de la versión) y en un segundo contenedor de **la misma imagen** con `LIMITE_PEDIDOS=5`. `publicar_imagen` recupera ese mismo archivo, verifica SHA256 e ID y lo publica en GHCR. Cada versión se publicó al integrarse en `main`.

| Versión | Imagen (digest) | Ejecución de publicación |
| --- | --- | --- |
| 1.0 | `ghcr.io/csjurado/comercial-andina@sha256:8c5b109baaa398e8236b60514cf21bf8096bff8c3afb25f4325758feff83bff9`<br>Etiqueta: `stable-1.0-c48bff75c8f2-50716979169-1` | [Ejecución 50716979169](https://github.com/csjurado/comercial-andina/actions/runs/50716979169) |
| 2.0 | `ghcr.io/csjurado/comercial-andina@sha256:1dedd712d921ff31cd263a97a4d776f64f4117d01146f3f400a6a45020782443`<br>Etiqueta: `stable-2.0-a092138d2341-50717600026-1` | [Ejecución 50717600026](https://github.com/csjurado/comercial-andina/actions/runs/50717600026) |

### Ejecución y recuperación

Dos contenedores simultáneos desde GHCR, por digest: `dev` en el puerto 8081 y `test` en el 8082. La recuperación reemplaza solo el contenedor de `test` por la imagen 1.0 publicada, sin reconstruir nada y sin tocar `dev`. Se automatizó en `scripts/escenarios_limite.ps1`:

```powershell
.\scripts\escenarios_limite.ps1 `
    -ImagenV1 "ghcr.io/csjurado/comercial-andina@sha256:8c5b109baaa398e8236b60514cf21bf8096bff8c3afb25f4325758feff83bff9" `
    -ImagenV2 "ghcr.io/csjurado/comercial-andina@sha256:1dedd712d921ff31cd263a97a4d776f64f4117d01146f3f400a6a45020782443"
```

| Escenario | Contenedor (puerto) | Versión | Límite | Origen | Imagen |
| --- | --- | --- | --- | --- | --- |
| Inicial | dev (8081) | 2.0 | 5 | variable (`LIMITE_PEDIDOS=5`) | v2.0 `sha256:1dedd712…` |
| Inicial | test (8082) | 2.0 | 20 | predeterminado | v2.0 `sha256:1dedd712…` |
| Recuperación | dev (8081) | 2.0 | 5 | variable (`LIMITE_PEDIDOS=5`) | v2.0 `sha256:1dedd712…` (mismo contenedor) |
| Recuperación | test (8082) | 1.0 | 10 | predeterminado | v1.0 `sha256:8c5b109b…` |

Resultados verificados con solicitudes HTTP a `/pedidos/limite`. El script comprobó que el contenedor `dev` es el mismo antes y después de la recuperación (ID `2926d098aaaf`): solo se reemplazó `test`, sin reconstruir ninguna imagen.

---

## Infraestructura (Semana 1)

Ejemplo didáctico original de apoyo a los **tres materiales propios** y la **Tarea 1** de la asignatura *Automatización y Entrega Continua en la Nube*. Mantiene el código en GitHub gratuito y utiliza **exclusivamente el entorno autorizado del laboratorio AZ-400** para operaciones de Azure.

## Estructura

- `main.bicep`: parámetros, validación de entornos, nombre estable, etiquetas y módulo reutilizable.
- `modules/storage.bicep`: cuenta StorageV2 de ejemplo con HTTPS y TLS mínimo.
- `params/dev.bicepparam` y `params/test.bicepparam`: dos configuraciones de entorno.

## Prerrequisitos

1. Git y cuenta gratuita GitHub para versionar el código.
2. VS Code con extensión Bicep y Azure CLI con Bicep habilitado (o las herramientas disponibles en el laboratorio).
3. Acceso **asignado por la UDLA** al laboratorio AZ-400 «Deployments using Azure Bicep templates». Los estudiantes no necesitan una suscripción personal.

## Comprobación local (sin crear recursos)

```bash
az bicep version
az bicep build --file main.bicep
az bicep lint --file main.bicep
az bicep build-params --file params/dev.bicepparam
```

> `build` y `lint` son comprobaciones locales. No prueban permisos ni existencia del grupo de recursos.

## Comprobación y ejecución en laboratorio autorizado

Reemplazar **`<RG_LAB>`** por el grupo de recursos asignado. Ejecutar solo cuando el laboratorio esté disponible y según sus instrucciones.

```bash
az account show --output table
az deployment group validate --resource-group <RG_LAB> --parameters params/dev.bicepparam
az deployment group what-if --resource-group <RG_LAB> --parameters params/dev.bicepparam
az deployment group create --resource-group <RG_LAB> --parameters params/dev.bicepparam
```

Para pruebas repetir con `params/test.bicepparam`, únicamente si el entorno de laboratorio lo permite. Guardar evidencias de compilación, linter, `what-if`, despliegue y nombre final del recurso. Repetir `what-if` para observar si existen cambios previstos.

**Precauciones:** `what-if` presenta una predicción y puede generar falsos positivos; no sustituye la validación final. El despliegue consume recursos del laboratorio. Eliminar recursos **solo** siguiendo la política/instrucciones del laboratorio, nunca borrar el grupo de recursos completo sin autorización.

## Referencias

- Qué es Bicep: https://learn.microsoft.com/es-es/azure/azure-resource-manager/bicep/overview
- Módulos: https://learn.microsoft.com/es-es/azure/azure-resource-manager/bicep/modules
- Parámetros: https://learn.microsoft.com/es-es/azure/azure-resource-manager/bicep/parameter-files
- CLI: https://learn.microsoft.com/es-es/azure/azure-resource-manager/bicep/bicep-cli
- What-if: https://learn.microsoft.com/es-es/azure/azure-resource-manager/bicep/deploy-what-if
