"""Panel local: consulta Kubernetes y ejecuta acciones mediante el CLI oficial.
No simula estados ni porcentajes. Solo expone operaciones fijas del laboratorio.
"""
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import json
import os
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
CONTEXT = 'argo-grupo'
NS = 'argo-demo-grupo'
BASE = ['--context', CONTEXT, '-n', NS, '--request-timeout=12s']
PLUGIN = ROOT / '.tools' / ('kubectl-argo-rollouts.exe' if os.name == 'nt' else 'kubectl-argo-rollouts')
ROLLOUTS = {'canary': 'tienda-canary', 'bluegreen': 'tienda-bluegreen'}
SERVICES = {'canary': 'tienda-canary', 'active': 'tienda-activa', 'preview': 'tienda-preview'}
HOSTS = {'localhost:8088', '127.0.0.1:8088'}
ORIGINS = {'http://' + host for host in HOSTS}


def cmd(args):
    result = subprocess.run([str(x) for x in args], cwd=ROOT, capture_output=True,
                            text=True, encoding='utf-8', errors='replace', timeout=25)
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout).strip() or 'Comando fallido')
    return result.stdout.strip()


def kube(*args):
    return cmd(['kubectl', *BASE, *args])


def argo(*args):
    return cmd([PLUGIN, *BASE, *args])


def state():
    data = json.loads(kube('get', 'rollouts,pods,replicasets,analysisruns,services', '-o', 'json'))['items']
    rolls, pods, runs, services, rs = {}, [], [], {}, []
    for item in data:
        kind, m, spec, st = item['kind'], item['metadata'], item.get('spec', {}), item.get('status', {})
        name = m['name']
        if kind == 'Rollout' and name in ROLLOUTS.values():
            rolls[name] = {'phase': st.get('phase', 'Pendiente'), 'message': st.get('message', ''),
                           'step': st.get('currentStepIndex'), 'stable': st.get('stableRS'),
                           'current': st.get('currentPodHash'), 'aborted': st.get('abort', False),
                           'desired': spec.get('replicas'), 'ready': st.get('readyReplicas', 0),
                           'image': spec['template']['spec']['containers'][0]['image']}
        elif kind == 'Pod' and m.get('labels', {}).get('app') in ROLLOUTS.values():
            pods.append({'name': name, 'app': m['labels']['app'], 'image': spec['containers'][0]['image'],
                         'hash': m['labels'].get('rollouts-pod-template-hash', ''),
                         'ready': any(c['type'] == 'Ready' and c['status'] == 'True' for c in st.get('conditions', [])),
                         'phase': 'Terminating' if m.get('deletionTimestamp') else st.get('phase', 'Pending')})
        elif kind == 'ReplicaSet' and m.get('labels', {}).get('app') in ROLLOUTS.values():
            rs.append({'name': name, 'app': m['labels']['app'], 'image': spec['template']['spec']['containers'][0]['image'],
                       'replicas': spec.get('replicas', 0), 'ready': st.get('readyReplicas', 0)})
        elif kind == 'AnalysisRun':
            runs.append({'name': name, 'phase': st.get('phase', 'Pending'), 'time': m.get('creationTimestamp', ''),
                         'message': st.get('message', ''), 'metrics': [{'name': a.get('name'), 'phase': a.get('phase'),
                         'message': a.get('message', ''), 'measurements': [{'phase': b.get('phase'), 'value': b.get('value', '')} for b in a.get('measurements', [])]} for a in st.get('metricResults', [])]})
        elif kind == 'Service' and name in SERVICES.values():
            services[name] = spec.get('selector', {})
    return {'rollouts': rolls, 'pods': sorted(pods, key=lambda p: p['name']), 'replicasets': rs,
            'analyses': sorted(runs, key=lambda r: r['time'], reverse=True), 'services': services}


def probe(service, endpoint='check'):
    path = f'/api/v1/namespaces/{NS}/services/{SERVICES[service]}:http/proxy/api/{endpoint}'
    try:
        return json.loads(kube('get', '--raw', path))
    except (RuntimeError, ValueError, subprocess.TimeoutExpired) as e:
        return {'error': str(e)}


class Panel(BaseHTTPRequestHandler):
    def send_data(self, status, data, content_type='application/json; charset=utf-8'):
        body = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get('Host') not in HOSTS:
            self.send_data(403, {'error': 'Solo localhost'}); return
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        try:
            if parsed.path == '/':
                self.send_data(200, (ROOT / 'panel' / 'index.html').read_bytes(), 'text/html; charset=utf-8')
            elif parsed.path == '/api/state':
                self.send_data(200, state())
            elif parsed.path == '/api/probe':
                service = query.get('service', [''])[0]
                if service not in SERVICES: raise ValueError('Servicio no permitido')
                self.send_data(200, probe(service))
            elif parsed.path == '/api/payment':
                service = query.get('service', [''])[0]
                if service not in SERVICES: raise ValueError('Servicio no permitido')
                self.send_data(200, probe(service, 'payment'))
            elif parsed.path == '/api/pod-payment':
                name = query.get('name', [''])[0]
                if not re.fullmatch(r'tienda-(canary|bluegreen)-[a-z0-9-]+', name) or len(name) > 253:
                    raise ValueError('Pod no permitido')
                base = f'/api/v1/namespaces/{NS}/pods/{name}:8080/proxy/api/'
                check = json.loads(kube('get', '--raw', base + 'check'))
                try:
                    payment = json.loads(kube('get', '--raw', base + 'payment'))
                except RuntimeError as e:
                    payment = {'error': str(e)}
                self.send_data(200, {'check': check, 'payment': payment})
            elif parsed.path == '/api/sample':
                with ThreadPoolExecutor(max_workers=4) as pool:
                    samples = list(pool.map(lambda _: probe('canary'), range(16)))
                self.send_data(200, {'samples': samples})
            else:
                self.send_data(404, {'error': 'Ruta no encontrada'})
        except Exception as e:
            self.send_data(500, {'error': str(e)})

    def do_POST(self):
        if self.headers.get('Host') not in HOSTS or self.headers.get('Origin') not in ORIGINS:
            self.send_data(403, {'error': 'Solo se admiten acciones desde el panel local'}); return
        if self.path != '/api/action' or self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
            self.send_data(400, {'error': 'Solicitud no permitida'}); return
        try:
            size = int(self.headers.get('Content-Length', 0))
            if not 0 < size <= 2048: raise ValueError('Solicitud demasiado grande o vacía')
            d = json.loads(self.rfile.read(size))
            name = ROLLOUTS[d['rollout']]
            action = d['action']
            if action == 'update' and d.get('version') in ('v1', 'v2', 'v3'):
                output = argo('set', 'image', name, 'tienda=tienda-argo:' + d['version'])
            elif action in ('promote', 'abort'):
                output = argo(action, name)
            else:
                raise ValueError('Acción no permitida')
            self.send_data(200, {'output': output or 'Orden aceptada; espere la reconciliación del controlador.'})
        except Exception as e:
            self.send_data(400, {'error': str(e)})


if __name__ == '__main__':
    if not PLUGIN.is_file():
        raise SystemExit('No se encontró el CLI de Argo Rollouts. Ejecute iniciar.ps1 primero.')
    print('Panel de demostración: http://localhost:8088 (Ctrl+C para cerrar)', flush=True)
    try:
        ThreadingHTTPServer(('127.0.0.1', 8088), Panel).serve_forever()
    except KeyboardInterrupt:
        print('\nPanel detenido.')
