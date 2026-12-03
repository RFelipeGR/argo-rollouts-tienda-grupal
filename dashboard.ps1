$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
& '.\.tools\kubectl-argo-rollouts.exe' dashboard --context argo-grupo -n argo-demo-grupo --address 127.0.0.1 --port 3100
