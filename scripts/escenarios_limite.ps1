# Tarea 3: escenarios dev/test con imagenes publicadas en GHCR, identificadas por digest.
# Uso:
#   .\scripts\escenarios_limite.ps1 `
#       -ImagenV1 "ghcr.io/<usuario>/comercial-andina@sha256:<digest v1.0>" `
#       -ImagenV2 "ghcr.io/<usuario>/comercial-andina@sha256:<digest v2.0>"
param(
    [Parameter(Mandatory = $true)] [string] $ImagenV1,
    [Parameter(Mandatory = $true)] [string] $ImagenV2
)

foreach ($imagen in @($ImagenV1, $ImagenV2)) {
    if ($imagen -notmatch '@sha256:[a-f0-9]{64}$') {
        throw "Usa la referencia por digest (...@sha256:<64 hex>): $imagen"
    }
}

function Invocar-Docker {
    & docker @args
    if ($LASTEXITCODE -ne 0) { throw "Fallo: docker $($args -join ' ')" }
}

function Eliminar-Contenedor([string] $nombre) {
    if (docker ps -aq --filter "name=^$nombre$") { Invocar-Docker rm -f $nombre | Out-Null }
}

function Consultar-Limite([int] $puerto) {
    for ($i = 1; $i -le 20; $i++) {
        try {
            return Invoke-RestMethod "http://127.0.0.1:$puerto/pedidos/limite" -TimeoutSec 3
        } catch {
            Start-Sleep -Seconds 1
        }
    }
    throw "El contenedor del puerto $puerto no respondio en /pedidos/limite"
}

function Fila([string] $escenario, [string] $contenedor, $respuesta) {
    [pscustomobject]@{
        Escenario = $escenario
        Entorno   = $respuesta.entorno
        Version   = $respuesta.version
        Limite    = $respuesta.limite_pedidos
        Origen    = $respuesta.origen
        Imagen    = (docker inspect $contenedor --format '{{.Config.Image}}')
    }
}

Write-Host "Descargando imagenes publicadas..."
Invocar-Docker pull $ImagenV1 | Out-Null
Invocar-Docker pull $ImagenV2 | Out-Null

Eliminar-Contenedor "portal-dev"
Eliminar-Contenedor "portal-test"

# Escenario inicial: dev y test con v2.0; dev con 5 pedidos configurados
Invocar-Docker run -d --name portal-dev  -p 127.0.0.1:8081:8080 -e APP_ENV=dev -e LIMITE_PEDIDOS=5 $ImagenV2 | Out-Null
Invocar-Docker run -d --name portal-test -p 127.0.0.1:8082:8080 -e APP_ENV=test $ImagenV2 | Out-Null

$filas = @()
$filas += Fila "Inicial" "portal-dev"  (Consultar-Limite 8081)
$filas += Fila "Inicial" "portal-test" (Consultar-Limite 8082)
$idDevAntes = docker inspect portal-dev --format '{{.Id}}'

# Recuperacion: solo test vuelve a v1.0, sin reconstruir ni tocar dev
Eliminar-Contenedor "portal-test"
Invocar-Docker run -d --name portal-test -p 127.0.0.1:8082:8080 -e APP_ENV=test $ImagenV1 | Out-Null

$filas += Fila "Recuperacion" "portal-dev"  (Consultar-Limite 8081)
$filas += Fila "Recuperacion" "portal-test" (Consultar-Limite 8082)
$idDevDespues = docker inspect portal-dev --format '{{.Id}}'

if ($idDevAntes -ne $idDevDespues) { throw "El contenedor dev fue modificado" }

$filas | Format-Table -AutoSize
Write-Host "dev no se modifico: mismo contenedor ($($idDevAntes.Substring(0,12))) antes y despues."

Write-Host "`nTabla para el README:"
Write-Host "| Escenario | Entorno | Version | Limite | Origen |"
Write-Host "| --- | --- | --- | --- | --- |"
foreach ($f in $filas) {
    Write-Host "| $($f.Escenario) | $($f.Entorno) | $($f.Version) | $($f.Limite) | $($f.Origen) |"
}
