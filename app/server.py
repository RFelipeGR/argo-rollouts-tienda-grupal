"""Mini tienda: tres imágenes, una aplicación sin dependencias externas."""
import json
import os
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = os.environ.get('APP_VERSION', 'v1')
COLORS = {'v1': '#3676b5', 'v2': '#25845a', 'v3': '#b64739'}
NAMES = {'v1': 'Versión inicial', 'v2': 'Versión mejorada', 'v3': 'Versión defectuosa'}


def check():
    ok = VERSION != 'v3'
    return {'version': VERSION, 'color': COLORS[VERSION], 'name': NAMES[VERSION],
            'pod': socket.gethostname(), 'ok': ok, 'paymentStatus': 200 if ok else 503,
            'message': 'Pago de prueba aprobado' if ok else 'Servicio de pagos no disponible'}


class Store(BaseHTTPRequestHandler):
    def reply(self, status, data, kind='application/json; charset=utf-8'):
        body = json.dumps(data, ensure_ascii=False).encode() if isinstance(data, dict) else data.encode()
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split('?')[0]
        if path == '/health':
            self.reply(200, {'ready': True})  # V3 arranca, pero falla funcionalmente.
        elif path == '/api/check':
            self.reply(200, check())  # Resultado funcional legible por AnalysisTemplate.
        elif path == '/api/payment':
            data = check()
            self.reply(data['paymentStatus'], data)
        elif path == '/':
            d = check()
            self.reply(200, f'''<!doctype html><html lang="es"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Mini tienda {VERSION}</title>
<style>body{{font:18px system-ui;background:#f4f7fa;color:#203343;margin:0}}main{{max-width:680px;margin:40px auto;padding:28px;background:white;border-radius:14px}}header{{padding:35px;background:{d['color']};color:white}}button{{padding:12px 24px;background:{d['color']};color:white;border:0;border-radius:8px;font:inherit}}</style>
<header><h1>Mini tienda · {VERSION.upper()}</h1>{d['name']}</header><main><h2>Producto de demostración</h2><p>Cuaderno universitario — $5.00</p><p>Pod: {d['pod']}</p><button id="pay">Probar pago</button><p id="result"></p></main>
<script>document.querySelector('#pay').onclick=async()=>{{try{{const r=await fetch('api/payment');const j=await r.json();document.querySelector('#result').textContent='HTTP '+r.status+' · '+j.message;}}catch(e){{document.querySelector('#result').textContent=e.message;}}}};</script></html>''', 'text/html; charset=utf-8')
        else:
            self.reply(404, {'error': 'Ruta inexistente'})


if __name__ == '__main__':
    ThreadingHTTPServer(('0.0.0.0', int(os.environ.get('PORT', '8080'))), Store).serve_forever()
