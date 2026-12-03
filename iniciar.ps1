# Ejecutar desde PowerShell en la carpeta del proyecto. Perfil aislado del taller anterior.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$ProfileName = 'argo-grupo'
$Namespace = 'argo-demo-grupo'
$Release = 'v1.10.2'
function Run {
    $Program = $args[0]
    $Arguments = $args[1..($args.Count - 1)]
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Fallo: $Program $Arguments" }
}
foreach ($cmd in @('docker','minikube','kubectl')) { if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { throw "Instale $cmd antes de continuar." } }
if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw 'Instale Python 3 y agreguelo al PATH.' }
Run python --version
Run docker info --format '{{.ServerVersion}}'
# No se reutiliza el cluster del trabajo individual.
Run minikube -p $ProfileName start --driver=docker --cpus=2 --memory=4096
Run kubectl --context $ProfileName wait --for=condition=Ready nodes --all --timeout=180s
Run kubectl --context $ProfileName get nodes
New-Item -ItemType Directory -Path '.tools' -Force | Out-Null
$Plugin = Join-Path $PSScriptRoot '.tools\kubectl-argo-rollouts.exe'
if (-not (Test-Path $Plugin)) {
    Write-Host "Descargando CLI oficial de Argo Rollouts $Release ..."
    Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/argoproj/argo-rollouts/releases/download/$Release/kubectl-argo-rollouts-windows-amd64" -OutFile $Plugin
}
Run $Plugin version
# Creacion idempotente de namespaces.
foreach ($ns in @('argo-rollouts',$Namespace)) {
    $existing = & kubectl --context $ProfileName get namespace $ns --ignore-not-found -o name
    if ($LASTEXITCODE -ne 0) { throw "No se pudo consultar el namespace $ns" }
    if (-not $existing) { Run kubectl --context $ProfileName create namespace $ns }
}
# Server-side apply evita superar el limite de anotaciones de las CRD.
Run kubectl --context $ProfileName -n argo-rollouts apply --server-side -f "https://github.com/argoproj/argo-rollouts/releases/download/$Release/install.yaml"
Run kubectl --context $ProfileName wait --for=condition=Established crd/rollouts.argoproj.io crd/analysistemplates.argoproj.io crd/analysisruns.argoproj.io --timeout=120s
Run kubectl --context $ProfileName -n argo-rollouts rollout status deployment/argo-rollouts --timeout=240s
foreach ($version in @('v1','v2','v3')) {
    $image = "tienda-argo:$version"
    Run docker build --build-arg "APP_VERSION=$version" -t $image .
    Run minikube -p $ProfileName image load $image
}
# No reaplicar los Rollouts existentes: evitar resetear una demo en curso.
Run kubectl --context $ProfileName apply -f k8s/01-services.yaml -f k8s/02-analysis.yaml
$Rollouts = @{'tienda-canary'='k8s/03-canary.yaml'; 'tienda-bluegreen'='k8s/04-bluegreen.yaml'}
foreach ($name in $Rollouts.Keys) {
    $existing = & kubectl --context $ProfileName -n $Namespace get rollout $name --ignore-not-found -o name
    if ($LASTEXITCODE -ne 0) { throw "No se pudo consultar el Rollout $name" }
    if (-not $existing) { Run kubectl --context $ProfileName apply -f $Rollouts[$name] }
}
# Consultas separadas para evitar que PowerShell interprete la coma como un array.
Run kubectl --context $ProfileName -n $Namespace get rollouts
Run kubectl --context $ProfileName -n $Namespace get pods
Write-Host 'Preparacion completa. Abra dos terminales: .\dashboard.ps1 y python panel/servidor.py'
Write-Host 'Espere a Healthy en ambos Rollouts antes de iniciar la demostracion.'