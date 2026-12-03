# Elimina solamente los recursos de esta demostracion (no el cluster ni el taller individual).
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
& kubectl --context argo-grupo delete namespace argo-demo-grupo --wait=true --timeout=180s
if ($LASTEXITCODE -ne 0) { throw 'No se pudo eliminar el namespace.' }
& kubectl --context argo-grupo create namespace argo-demo-grupo
if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear el namespace.' }
& kubectl --context argo-grupo apply -f k8s/
if ($LASTEXITCODE -ne 0) { throw 'No se pudieron desplegar los recursos.' }
