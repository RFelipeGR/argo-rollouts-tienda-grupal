import importlib.util
import json
import pathlib
import threading
import unittest
from unittest.mock import patch
from urllib.request import urlopen
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parents[1]
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
app = load('store_app', 'app/server.py')
panel = load('panel_app', 'panel/servidor.py')

class StoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), app.Store)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f'http://127.0.0.1:{cls.server.server_port}'
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close(); cls.thread.join()
    def read(self, path):
        try:
            with urlopen(self.base + path) as r: return r.status, json.load(r)
        except HTTPError as e: return e.code, json.load(e)
    def test_all_versions(self):
        for ver, expected in [('v1', 200), ('v2', 200), ('v3', 503)]:
            with self.subTest(version=ver), patch.object(app, 'VERSION', ver):
                self.assertEqual(self.read('/health')[0], 200)
                status, check = self.read('/api/check')
                self.assertEqual(status, 200)
                self.assertEqual(check['ok'], expected == 200)
                self.assertEqual(check['version'], ver)
                self.assertEqual(check['paymentStatus'], expected)
                status, data = self.read('/api/payment')
                self.assertEqual(status, expected)
                self.assertEqual(data['ok'], check['ok'])

class PanelTests(unittest.TestCase):
    def test_commands_scoped(self):
        with patch.object(panel, 'cmd', return_value='accepted') as call:
            panel.argo('promote', 'tienda-canary')
            self.assertEqual(call.call_args.args[0][1:], [*panel.BASE, 'promote', 'tienda-canary'])
    def test_service_proxy(self):
        with patch.object(panel, 'kube', return_value='{"version":"v2"}') as call:
            self.assertEqual(panel.probe('active'), {'version':'v2'})
            self.assertEqual(call.call_args.args, ('get', '--raw', '/api/v1/namespaces/argo-demo-grupo/services/tienda-activa:http/proxy/api/check'))
    def test_error_not_fabricated(self):
        with patch.object(panel, 'kube', side_effect=RuntimeError('unavailable')):
            self.assertEqual(panel.probe('preview'), {'error':'unavailable'})
    def test_parse_real_resource_shape(self):
        items=[{'kind':'Rollout','metadata':{'name':'tienda-canary'},'spec':{'replicas':4,'template':{'spec':{'containers':[{'image':'tienda-argo:v2'}]}}},'status':{'phase':'Paused','readyReplicas':4,'currentStepIndex':1}}, {'kind':'Pod','metadata':{'name':'tienda-canary-abc-xyz','labels':{'app':'tienda-canary'}},'spec':{'containers':[{'image':'tienda-argo:v1'}]},'status':{'phase':'Running','conditions':[{'type':'Ready','status':'True'}]}}]
        with patch.object(panel, 'kube', return_value=json.dumps({'items':items})):
            result=panel.state()
            self.assertEqual(result['rollouts']['tienda-canary']['phase'],'Paused')
            self.assertTrue(result['pods'][0]['ready'])

if __name__ == '__main__': unittest.main()
