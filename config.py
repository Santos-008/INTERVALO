"""Configuração local: copie config.example.json para config.local.json."""
import json
from pathlib import Path
from ipaddress import ip_address
BASE = Path(__file__).resolve().parent
arquivo = BASE / 'config.local.json'
c = json.loads(arquivo.read_text(encoding='utf-8')) if arquivo.exists() else {}
DEMO = c.get('modo', 'demo') == 'demo'
API_HOST = c.get('api_host', '127.0.0.1')
API_PORT = int(c.get('api_port', 8765))
RADIUS_HOST = c.get('radius_host', '127.0.0.1')
RADIUS_SSH = c.get('radius_user', 'adminradius') + '@' + RADIUS_HOST
AP_USER = c.get('ap_user', 'admin')
APS = c.get('aps', {'192.0.2.11':'AP 1', '192.0.2.12':'AP 2'})
VBOX = c.get('vbox', r'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe')
VM_NAME = c.get('vm_name', 'INTERVALO-RADIUS')
def exigir_producao():
    if DEMO or c.get('modo') != 'producao':
        raise SystemExit('Servico externo permitido apenas no modo producao configurado.')
    import sqlite3
    banco = BASE / 'controle_radius.db'
    if banco.exists():
        with sqlite3.connect(banco.as_uri() + '?mode=ro', uri=True) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='demo_seed'").fetchone():
                raise RuntimeError('Use uma pasta nova para producao; banco demonstrativo detectado.')
    for ip in [API_HOST, RADIUS_HOST, *APS]:
        ip_address(ip)
    if not APS or len(set(APS.values())) != len(APS):
        raise ValueError('Configure APs com nomes distintos.')
