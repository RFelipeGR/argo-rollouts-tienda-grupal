# Argo Rollouts — Mini tienda

Taller grupal de Procesos de Software. Una aplicación HTTP mínima muestra tres versiones y permite demostrar las estrategias Canary y Blue-Green utilizando el controlador real de Argo Rollouts en Kubernetes.

## Arquitectura

```text
Dockerfile -> tienda-argo:v1 / v2 / v3 -> Minikube (Docker)
                                           |
                        Argo Rollouts -> Rollouts -> ReplicaSets -> Pods
                                           |
                           Services + AnalysisTemplate / AnalysisRun
                                           |
                      Dashboard oficial :3100 + panel local :8088
```

- V1 (azul): pago correcto, HTTP 200.
- V2 (verde): actualización correcta, HTTP 200.
- V3 (rojo): fallo funcional intencional, HTTP 503. La sonda `/health` sigue respondiendo 200 para mostrar que una aplicación puede estar Ready pero presentar errores de negocio.
- `/api/check` devuelve el resultado de la lógica de pago como JSON con `ok`, `paymentStatus`, `version` y `pod`; `/api/payment` ejecuta la misma lógica y devuelve el estado HTTP real. No hay pagos reales.

El panel ejecuta el CLI oficial para publicar imágenes, promover y abortar; consulta estados reales mediante `kubectl`. Las solicitudes de prueba se realizan con el proxy del API server a los Services o a un Pod elegido. No existen porcentajes, Pods ni análisis inventados en el panel. El dashboard oficial es independiente del panel.

## Requisitos (Windows x64)

- Docker Desktop iniciado, modo Linux containers.
- Minikube, kubectl, Python 3.9+ en PATH y PowerShell.
- Internet durante la primera preparación (descarga del controlador, CLI e imágenes).
- Al menos 4 GB disponibles para Minikube, además de la memoria del sistema anfitrión.

El script crea un perfil independiente `argo-grupo` y el namespace `argo-demo-grupo`. No reutiliza ni elimina el perfil del taller individual. Instala Argo Rollouts v1.10.2 y descarga el CLI de la misma versión en `.tools/` (no altera el PATH). Si ya se usa otro clúster Minikube, conviene detenerlo antes para liberar RAM.

## Preparación

Abrir la carpeta extraída en VS Code. En PowerShell:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\iniciar.ps1
```

Si el script termina con error, resolverlo antes de continuar. La preparación construye las tres imágenes, las carga en Minikube y aplica los manifiestos. La primera ejecución de cada Rollout inicia directamente en V1 (no recorre las pausas de una actualización). Para ver el estado:

```powershell
kubectl --context argo-grupo -n argo-rollouts get pods
kubectl --context argo-grupo -n argo-demo-grupo get rollouts,pods,svc
```

En una segunda terminal PowerShell:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\dashboard.ps1
```

Dashboard oficial: http://localhost:3100 (deje la terminal abierta).

En una tercera terminal:

```powershell
python panel/servidor.py
```

Panel de tienda: http://localhost:8088 (deje la terminal abierta). Espere a que ambos Rollouts estén Healthy antes de la demostración. Los botones de actualización solo solicitan el cambio; el controlador reconcilia de manera asíncrona. Espere a que se estabilice el estado antes de continuar. Las acciones Promote/Abort son las mismas que ejecuta el CLI; puede utilizar el dashboard oficial en su lugar. No use Promote Full, porque omite pausas y análisis.

## Demostración 1 — Canary correcto

1. Seleccionar Canary en el panel. Verificar 4 Pods V1 Ready y la imagen inicial. Pulsar Probar pago.
2. Publicar V2. Esperar a Paused con 3 V1 y 1 V2. Verificar la revisión en el dashboard. El botón Enviar 16 solicitudes consulta el Service; las respuestas pueden variar.
3. Pulsar Promote una sola vez (panel o dashboard oficial). Esperar a Paused con 2 V1 y 2 V2.
4. Pulsar Promote otra vez. Esperar Healthy y 4 V2. Enviar otra muestra: debe devolver V2 una vez estabilizado.

Se usa Canary básico, sin NGINX ni Istio: los pesos se aproximan por la cantidad de réplicas, no garantizan un porcentaje HTTP exacto. Los cambios pueden crear un Pod adicional temporalmente (`maxSurge: 1`). La prueba mediante proxy es una muestra de endpoints, no una medición de tráfico de producción. Si el muestreo no muestra ambas versiones, los Pods y ReplicaSets constituyen evidencia determinista.

## Demostración 2 — Canary con fallo y abort manual

1. Partir de V2 Healthy. Publicar V3 y esperar Paused con 3 V2 y 1 V3.
2. Pulsar directamente el Pod rojo Ready en la lista (prueba por Pod) para comprobar que el pago falla. También puede enviar 16 solicitudes al Service para observar resultados de V2 y V3.
3. Pulsar Abort. Esperar que queden 4 V2 Ready y ninguna V3 sirviendo. El Rollout puede quedar Degraded: la imagen deseada sigue siendo V3, aunque el servicio volvió a V2.
4. Pulsar V2 para reconciliar la especificación con la versión estable. Esperar Healthy. Esto completa la restauración de la configuración, no solo del servicio.

## Demostración 3 — Blue-Green y análisis automático

1. Cambiar a Blue-Green; el Rollout es independiente y empieza en V1. El servicio activo y preview pueden apuntar a V1 al inicio.
2. Publicar V2. Esperar a que el análisis aparezca como Successful y el Rollout quede Paused. Comparar las dos tarjetas: activo V1 y preview V2. Probar ambos pagos.
3. Pulsar Promote una sola vez. Esperar que el activo y preview sirvan V2; los Pods antiguos se eliminan después del retraso de 30 s.
4. Publicar V3. NO promover. El controlador crea la vista previa, ejecuta el `AnalysisTemplate` y, al obtener `ok: false`, marca Failed y aborta la actualización. Revisar el AnalysisRun en el panel y el dashboard. El servicio activo continúa en V2. El preview puede dejar de responder después del aborto al escalarse la revisión defectuosa.
5. Pulsar V2 para restaurar la imagen deseada. Esperar Healthy. El historial de análisis queda disponible hasta su limpieza por el controlador o el reinicio del namespace.

El análisis web de Argo Rollouts consulta el endpoint `/api/check` del servicio `tienda-preview`. No necesita Prometheus. El primer despliegue no necesariamente genera AnalysisRun; estos se observan en las actualizaciones. Las integraciones Git, NGINX/Istio, Prometheus y Argo CD se explican en la exposición, pero no se instalan para mantener pequeña la demo.

## Evidencia técnica

En PowerShell:

```powershell
kubectl --context argo-grupo -n argo-demo-grupo get rollouts
kubectl --context argo-grupo -n argo-demo-grupo get pods -L rollouts-pod-template-hash
kubectl --context argo-grupo -n argo-demo-grupo get rs
kubectl --context argo-grupo -n argo-demo-grupo get analysisruns
kubectl --context argo-grupo -n argo-demo-grupo get svc tienda-activa tienda-preview -o yaml
.\.tools\kubectl-argo-rollouts.exe get rollout tienda-canary --context argo-grupo -n argo-demo-grupo
.\.tools\kubectl-argo-rollouts.exe get rollout tienda-bluegreen --context argo-grupo -n argo-demo-grupo
```

Ver `k8s/03-canary.yaml` (`kind: Rollout`, `setWeight`, `pause`), `k8s/04-bluegreen.yaml` (`activeService`, `previewService`, `prePromotionAnalysis`) y `k8s/02-analysis.yaml` (`successCondition`, `failureCondition`).

## Reiniciar o cerrar

Para volver ambos Rollouts a V1 y borrar únicamente el namespace de la demo:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\reiniciar-demo.ps1
```

Espere a Healthy; refresque el dashboard y el panel. Para cerrar, Ctrl+C en las terminales de panel y dashboard; luego:

```powershell
.\detener.ps1
minikube -p argo-grupo status
```

Cerrar Docker Desktop después de detener Minikube. Si desea eliminar permanentemente solo este perfil (opcional): `minikube delete -p argo-grupo`.

## Solución de problemas

- Docker no disponible: iniciar Docker Desktop y verificar `docker info`.
- `ErrImageNeverPull`: ejecutar nuevamente el script de preparación; comprobar `minikube -p argo-grupo image ls`. Las imágenes son locales, no se descargan de Docker Hub.
- `Paused`: esperado durante las pausas de la estrategia; usar Promote después de verificar.
- `Degraded` tras Abort: esperado mientras la imagen solicitada siga siendo defectuosa. Volver a la imagen estable con el botón correspondiente.
- Puerto ocupado: cerrar otra instancia de dashboard/panel o proceso que use 3100/8088. El panel solo escucha en localhost; no exponerlo a la red.
- Si el análisis da Error (diferente de Failed), comprobar DNS y endpoints: `kubectl --context argo-grupo -n argo-demo-grupo get endpointslices`; revisar el AnalysisRun y repetir desde V2. Failed corresponde a la condición funcional falsa.

## Prueba local sin Kubernetes

`python -m unittest discover -s tests -v` verifica las respuestas HTTP de las tres versiones y la integración del panel con comandos CLI sustituidos por dobles de prueba. La validación del clúster requiere Docker y Minikube en el equipo de presentación.

## Referencias

- https://argo-rollouts.readthedocs.io/en/stable/dashboard/
- https://argo-rollouts.readthedocs.io/en/stable/features/canary/
- https://argo-rollouts.readthedocs.io/en/stable/features/bluegreen/
- https://argo-rollouts.readthedocs.io/en/stable/analysis/web/
- https://github.com/argoproj/argo-rollouts/releases/tag/v1.10.2
