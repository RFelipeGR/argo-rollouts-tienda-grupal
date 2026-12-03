# Primero detener panel y dashboard con Ctrl+C en sus respectivas terminales.
minikube -p argo-grupo stop
if ($LASTEXITCODE -ne 0) { throw 'No se pudo detener el cluster.' }
