from config import RADIUS_SSH, VBOX, VM_NAME, exigir_producao
import time
import json
import math
import sqlite3
import subprocess
import http.client
from pathlib import Path
from contextlib import closing
from datetime import datetime, timedelta
import psutil
import keyring
from monitor_radius import APS, USUARIO_SSH, consultar_ap
from api_radius import IP, PORTA
from logs_radius import configurar_logs

BASE = Path(__file__).resolve().parent
BANCO = BASE / 'supervisor_radius.db'
INTERVALO = 60
OK, FALHA, INCERTO = 'Operacional', 'Indisponivel', 'Nao verificado'


def comando(args):
    return subprocess.run(args, capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)


def vm():
    r = comando([VBOX, 'list', 'runningvms'])
    if r.returncode: return INCERTO, 'Falha ao consultar VirtualBox'
    return (OK, 'VM em execucao') if f'"{VM_NAME}"' in r.stdout else (FALHA, 'VM nao listada como ativa')


def radius():
    r = comando(['ssh', '-T', '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=5', '-i', str(BASE/'supervisor_ssh'), RADIUS_SSH])
    estado = r.stdout.strip()
    if r.returncode == 0 and estado == 'active': return OK, 'systemctl: active'
    if estado in ('inactive', 'failed', 'deactivating'): return FALHA, estado
    return INCERTO, 'Nao foi possivel confirmar systemctl'


def api():
    # A rota inexistente nao cria reservas. HTTP 403 e esperado do Windows.
    c = http.client.HTTPConnection(IP, PORTA, timeout=5)
    try:
        c.request('GET', '/supervisor-check')
        r = c.getresponse()
        return (OK, 'HTTP respondeu; autenticacao nao testada') if r.status in (403,404) else (INCERTO, f'HTTP {r.status}')
    except OSError:
        return FALHA, 'Sem resposta HTTP'
    finally:
        c.close()


def monitor():
    r = comando(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
                 "(Get-ScheduledTask -TaskName 'FreeRADIUS - Monitor Python' -ErrorAction Stop).State.ToString()"])
    if r.returncode:
        return INCERTO, 'Consulta da tarefa do monitor falhou'
    estado = r.stdout.strip()
    if estado in ('Ready', 'Disabled'):
        return FALHA, f'Tarefa do monitor: {estado}'
    if estado != 'Running':
        return INCERTO, f'Estado da tarefa: {estado}'
    try:
        dados = json.loads((BASE / 'heartbeat_monitor.json').read_text(encoding='utf-8'))
        idade = time.time() - float(dados['instante'])
        pid = int(dados['pid'])
        if not math.isfinite(idade) or idade < 0 or pid <= 0:
            return INCERTO, 'Heartbeat invalido'
        if idade > 120:
            return 'Sem resposta', f'Ultimo ciclo ha {idade:.0f}s'
        if not psutil.pid_exists(pid):
            return INCERTO, 'PID do heartbeat nao esta ativo; aguardando novo ciclo'
        aps = set(dados['aps_disponiveis'])
        if aps != set(APS):
            return INCERTO, f'Ciclo recente ({idade:.0f}s); cobertura parcial dos APs'
        return OK, f'Ciclo concluido ha {idade:.0f}s; PID {pid}'
    except (OSError, ValueError, KeyError, TypeError):
        return INCERTO, 'Heartbeat ausente ou invalido; aguardando ciclo'


def ap(ip, nome):
    senha = keyring.get_password('INTERVALO', USUARIO_SSH)
    if not senha: return INCERTO, 'Credencial SSH ausente'
    try:
        dispositivos = consultar_ap(ip, nome, senha)
        return OK, f'hostapd respondeu; {sum(d["autorizado"] for d in dispositivos)} associacoes autorizadas'
    except Exception as e:
        return FALHA, f'Consulta SSH/hostapd falhou: {type(e).__name__}'


def banco():
    with closing(sqlite3.connect((BASE/'controle_radius.db').as_uri()+'?mode=ro', uri=True, timeout=5)) as c:
        c.execute('BEGIN')
        integridade = c.execute('PRAGMA quick_check').fetchall()
        if integridade != [('ok',)]: return FALHA, 'quick_check encontrou inconsistencias'
        n = c.execute('SELECT COUNT(*) FROM sessoes_radius').fetchone()[0]
        c.execute('SELECT usuario FROM funcionarios LIMIT 1').fetchone()
        return OK, f'quick_check OK; {n} sessoes; {(BASE/"controle_radius.db").stat().st_size/1048576:.2f} MiB (arquivo principal)'


def backup():
    arquivos = list((BASE/'backups').glob('controle_radius_*.db'))
    if not arquivos: return FALHA, 'Nenhum backup localizado'
    ultimo = max(arquivos, key=lambda p:p.stat().st_mtime)

    agora = datetime.now()
    referencia = agora - timedelta(minutes=65)
    prazo = referencia.replace(hour=23, minute=55, second=0, microsecond=0)

    if referencia < prazo:
        prazo -= timedelta(days=1)

    m = datetime.fromtimestamp(ultimo.stat().st_mtime)
    detalhe = f'{m:%d/%m/%Y %H:%M:%S}; {ultimo.stat().st_size/1048576:.2f} MiB'
    return (OK if m >= prazo else FALHA), detalhe


def backup_radius_ubuntu():
    try:
        r = comando(['ssh', '-T', '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=5', '-i', str(BASE/'backup_supervisor_ssh'), RADIUS_SSH])
        if r.returncode != 0:
            return INCERTO, 'Falha na consulta SSH do backup RADIUS'
        dados = json.loads(r.stdout)
        estado, detalhe = dados['estado'], dados['detalhe']
        if estado not in (OK, FALHA, INCERTO) or not isinstance(detalhe, str) or not detalhe.strip() or len(detalhe) > 500:
            return INCERTO, 'Resposta invalida do verificador de backup'
        return estado, detalhe
    except (ValueError, KeyError, TypeError, OSError, subprocess.TimeoutExpired):
        return INCERTO, 'Consulta do backup RADIUS indisponivel ou invalida'


def tarefa_backup():
    r = comando(['powershell.exe','-NoProfile','-NonInteractive','-Command',"$t=Get-ScheduledTask -TaskName 'FreeRADIUS - Backup Diario' -ErrorAction Stop; $i=$t | Get-ScheduledTaskInfo; Write-Output ($t.State.ToString() + '|' + $i.LastTaskResult)"])
    if r.returncode: return INCERTO, 'Consulta da tarefa falhou'
    estado, _, codigo = r.stdout.strip().partition('|')
    if estado == 'Running': return INCERTO, 'Backup em execucao'
    if estado == 'Disabled': return FALHA, 'Tarefa desativada'
    if estado == 'Ready' and codigo == '0': return OK, 'Ultima execucao retornou 0'
    return INCERTO, f'Estado {estado}; resultado {codigo}'


def recursos():
    ram = psutil.virtual_memory()
    disco = psutil.disk_usage(str(BASE))
    cpu = psutil.cpu_percent(interval=1)
    return {'CPU': (OK, f'{cpu:.1f}% utilizado'), 'RAM': (OK, f'{ram.percent:.1f}% utilizado; {ram.available/2**30:.2f} GiB livres'), 'Disco': (FALHA if disco.percent >= 95 else OK, f'{disco.percent:.1f}% utilizado; {disco.free/2**30:.2f} GiB livres'), 'Uptime': (OK, str(timedelta(seconds=max(0,int(time.time()-psutil.boot_time())))))}


def salvar(resultados):
    agora = int(time.time())
    with closing(sqlite3.connect(BANCO, timeout=5)) as c, c:
        c.execute('CREATE TABLE IF NOT EXISTS status (componente TEXT PRIMARY KEY, estado TEXT NOT NULL, detalhe TEXT NOT NULL, atualizado INTEGER NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS eventos (id INTEGER PRIMARY KEY, componente TEXT NOT NULL, anterior TEXT, estado TEXT NOT NULL, detalhe TEXT NOT NULL, instante INTEGER NOT NULL)')
        for nome,(estado,detalhe) in resultados.items():
            anterior = c.execute('SELECT estado FROM status WHERE componente=?',(nome,)).fetchone()
            if (anterior and anterior[0] != estado) or (not anterior and estado != OK):
                c.execute('INSERT INTO eventos(componente,anterior,estado,detalhe,instante) VALUES(?,?,?,?,?)',(nome,anterior[0] if anterior else None,estado,detalhe,agora))
            c.execute('INSERT INTO status VALUES(?,?,?,?) ON CONFLICT(componente) DO UPDATE SET estado=excluded.estado, detalhe=excluded.detalhe, atualizado=excluded.atualizado',(nome,estado,detalhe,agora))


def ciclo():
    verificacoes = {'Maquina virtual':vm,'FreeRADIUS':radius,'API Python':api,'Monitor Python':monitor,'Banco SQLite':banco,'Backup':backup,'Tarefa de backup':tarefa_backup,'Backup RADIUS (Ubuntu)':backup_radius_ubuntu}
    for ip,nome in APS.items(): verificacoes[nome] = lambda ip=ip,nome=nome: ap(ip,nome)
    resultados = {}
    for nome,fn in verificacoes.items():
        try: resultados[nome] = fn()
        except Exception as e: resultados[nome] = (INCERTO, type(e).__name__)
    try: resultados.update(recursos())
    except Exception as e:
        for nome in ('CPU','RAM','Disco','Uptime'): resultados[nome] = (INCERTO,type(e).__name__)
    salvar(resultados)
    for nome,(estado,detalhe) in resultados.items(): print(f'[{estado}] {nome} | {detalhe}',flush=True)


if __name__ == '__main__':
    exigir_producao()
    configurar_logs('supervisor_radius')
    try:
        while True:
            try: ciclo()
            except Exception as e: print(f'[ERRO SUPERVISOR] {type(e).__name__}: {e}',flush=True)
            time.sleep(INTERVALO)
    except KeyboardInterrupt:
        print('Supervisor encerrado.')
