"""Cenario sintetico local, sem conexoes externas. Gerado uma vez por banco."""
import sqlite3
import time
from contextlib import closing
from banco_radius import BANCO, inicializar, inicio_dia
from supervisor_radius import BANCO as BANCO_SUPERVISOR, salvar, OK, FALHA, INCERTO
from config import APS, DEMO
from werkzeug.security import generate_password_hash

SETORES = ('Administrativo', 'Operações', 'Logística', 'Financeiro', 'TI', 'Comercial')


def exigir_demo():
    if not DEMO:
        raise RuntimeError('Dados sinteticos permitidos apenas em modo demo')


def preparar_demo():
    exigir_demo()
    inicializar()
    agora = int(time.time())
    hoje = inicio_dia()
    with closing(sqlite3.connect(BANCO, timeout=10)) as c, c:
        c.execute('CREATE TABLE IF NOT EXISTS demo_credenciais (usuario TEXT PRIMARY KEY, ativo INTEGER, senha TEXT)')
        c.execute('CREATE TABLE IF NOT EXISTS demo_seed (id INTEGER PRIMARY KEY)')
        if not c.execute('SELECT 1 FROM demo_seed').fetchone():
            if c.execute('SELECT 1 FROM funcionarios').fetchone() or c.execute('SELECT 1 FROM sessoes_radius').fetchone():
                raise RuntimeError('Use uma pasta vazia para demonstracao')
            for i in range(1, 31):
                u = f'demo.{i:02d}'
                ativo = int(i <= 27)
                c.execute('INSERT INTO funcionarios VALUES (?,?,?,?,?,?)', (f'DEMO{i:03d}', f'Pessoa Exemplo {i:02d}', SETORES[(i-1)%6], u, ativo, hoje-30*86400))
                c.execute('INSERT INTO demo_credenciais VALUES (?,?,?)', (u, ativo, ''))
                def sessao(dia, inicio, fim, aberta=False):
                    identificador = f'demo-{i}-{dia}'
                    c.execute('INSERT INTO sessoes_radius (id_sessao,usuario,mac,nas_ip,inicio,fim,segundos,ultima_atualizacao,acct_session_id,ultimo_visto_ap) VALUES (?,?,?,?,?,?,?,?,?,?)', (identificador,u,f'02:00:00:00:00:{i:02x}', '192.0.2.11' if i%2 else '192.0.2.12', inicio, None if aberta else fim, fim-inicio, fim, identificador, fim if aberta else None))
                for dia in range(1,7):
                    if (i+dia)%5 == 0:
                        continue
                    minutos = 10 + ((i*13+dia*17)%81)
                    inicio = hoje-dia*86400+12*3600
                    sessao(dia,inicio,inicio+minutos*60)
                if i <= 4:
                    inicio = max(hoje, agora-(5+i*7)*60)
                    sessao(0,inicio,agora,True)
                elif i <= 21:
                    minutos = 90 if i <= 7 else 8+(i*11)%72
                    fim = agora-60
                    inicio = max(hoje,fim-minutos*60)
                    if fim > inicio:
                        sessao(0,inicio,fim)
            c.execute('INSERT INTO demo_seed VALUES (1)')
    atualizar_demo()
    with closing(sqlite3.connect(BANCO_SUPERVISOR, timeout=10)) as c, c:
        c.execute('CREATE TABLE IF NOT EXISTS demo_incidentes_seed (id INTEGER PRIMARY KEY)')
        if not c.execute('SELECT 1 FROM demo_incidentes_seed').fetchone():
            if not c.execute("SELECT 1 FROM eventos WHERE componente IN ('API Python','Backup')").fetchone():
                for nome, estado, detalhe, instante in [
                    ('API Python', FALHA, 'SIMULADO - API indisponivel', agora-2*86400),
                    ('API Python', OK, 'SIMULADO - servico recuperado', agora-2*86400+480),
                    ('Backup', INCERTO, 'SIMULADO - verificacao atrasada', agora-86400),
                    ('Backup', OK, 'SIMULADO - backup verificado', agora-86400+1200),
                ]:
                    c.execute('INSERT INTO eventos(componente,anterior,estado,detalhe,instante) VALUES (?,?,?,?,?)', (nome, OK if estado!=OK else (FALHA if nome=='API Python' else INCERTO), estado, detalhe, instante))
            c.execute('INSERT INTO demo_incidentes_seed VALUES (1)')


def atualizar_demo():
    exigir_demo()
    resultados = {n:(OK,'SIMULADO - sem consulta externa') for n in ['Maquina virtual','FreeRADIUS','API Python','Monitor Python','Banco SQLite','Backup','Tarefa de backup','Backup RADIUS (Ubuntu)',*APS.values()]}
    resultados.update({'CPU':(OK,'24% - SIMULADO'), 'RAM':(OK,'48% - SIMULADO'), 'Disco':(OK,'36% - SIMULADO'), 'Uptime':(OK,'3d 8h - SIMULADO')})
    resultados['Backup RADIUS (Ubuntu)'] = (INCERTO,'SIMULADO - verificacao pendente')
    salvar(resultados)


def remoto_demo(d):
    exigir_demo()
    u,a=d['usuario'],d['acao']
    with closing(sqlite3.connect(BANCO)) as c,c:
        r=c.execute('SELECT ativo FROM demo_credenciais WHERE usuario=?',(u,)).fetchone()
        if a=='consultar': return {'ok':True,'existe':r is not None,'ativo':bool(r[0]) if r else None}
        if a=='cadastrar': c.execute('INSERT INTO demo_credenciais VALUES (?,?,?)',(u,1,generate_password_hash(d['senha'])))
        elif not r: raise ValueError('Usuario inexistente')
        elif a in ('reativar','desativar'): c.execute('UPDATE demo_credenciais SET ativo=? WHERE usuario=?',(int(a=='reativar'),u))
        elif a=='redefinir': c.execute('UPDATE demo_credenciais SET senha=? WHERE usuario=?',(generate_password_hash(d['senha']),u))
        else: raise ValueError('Acao invalida')
    return {'ok':True}
