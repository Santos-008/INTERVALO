
import sys
import sqlite3
from pathlib import Path
from datetime import datetime, date, timedelta, time as hora

from flask import Flask, jsonify, render_template, request, send_file
from io import BytesIO
from waitress import serve

BASE = Path(__file__).resolve().parent.parent
BANCO = BASE / "controle_radius.db"

sys.path.insert(0, str(BASE))

from banco_radius import (
    calcular_consumo,
    LIMITE_DIARIO,
    FUSO_BRASIL
)

from config import RADIUS_SSH, APS, AP_USER, DEMO
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 65536

import secrets
import time
import getpass
from contextlib import closing
from flask import session, redirect, url_for, render_template_string
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import timedelta

ADMIN_DB = BASE / 'painel_admin.db'

def admin_db():
    return sqlite3.connect(ADMIN_DB, timeout=5)

def preparar_admin():
    with closing(admin_db()) as c, c:
        c.execute('CREATE TABLE IF NOT EXISTS admin (id INTEGER PRIMARY KEY CHECK(id=1), senha TEXT NOT NULL, chave TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS reconhecimentos (incidente INTEGER PRIMARY KEY, instante INTEGER NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS tentativas (id INTEGER PRIMARY KEY CHECK(id=1), quantidade INTEGER NOT NULL, ate INTEGER NOT NULL)')
        if not c.execute('SELECT 1 FROM admin').fetchone():
            senha = getpass.getpass('Crie a senha do administrador (minimo 12 caracteres): ')
            if len(senha) < 12 or senha != getpass.getpass('Confirme a senha: '):
                raise SystemExit('Senha curta ou confirmacao diferente. Execute novamente.')
            c.execute('INSERT INTO admin VALUES (1,?,?)', (generate_password_hash(senha), secrets.token_hex(32)))
        app.secret_key = c.execute('SELECT chave FROM admin WHERE id=1').fetchone()[0]
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Strict', PERMANENT_SESSION_LIFETIME=timedelta(hours=8), SESSION_REFRESH_EACH_REQUEST=False)

@app.before_request
def exigir_login():
    if request.endpoint in ('login', 'static'):
        return
    if session.get('admin'):
        with closing(admin_db()) as c:
            versao = c.execute('SELECT senha FROM admin WHERE id=1').fetchone()[0]
        if session.get('versao') != __import__('hashlib').sha256(versao.encode()).hexdigest():
            session.clear()
    if not session.get('admin'):
        if request.path.startswith('/api/'):
            return jsonify(erro='Autenticacao necessaria'), 401
        return redirect(url_for('login'))
    if request.method not in ('GET','HEAD','OPTIONS'):
        token = request.headers.get('X-CSRF-Token') or request.form.get('csrf','')
        if not secrets.compare_digest(token, session.get('csrf','')):
            return jsonify(erro='CSRF invalido'), 403

@app.route('/login', methods=['GET','POST'])
def login():
    if session.get('admin'):
        with closing(admin_db()) as c:
            versao = c.execute('SELECT senha FROM admin WHERE id=1').fetchone()[0]
        if session.get('versao') == __import__('hashlib').sha256(versao.encode()).hexdigest():
            return redirect('/')
        session.clear()
    erro = ''
    if not session.get('csrf'):
        session['csrf'] = secrets.token_hex(32)
    if request.method == 'POST':
        if not secrets.compare_digest(request.form.get('csrf',''), session['csrf']):
            return 'Solicitacao invalida', 403
        with closing(admin_db()) as c, c:
            c.execute('BEGIN IMMEDIATE')
            agora = int(time.time())
            tentativa = c.execute('SELECT quantidade, ate FROM tentativas WHERE id=1').fetchone()
            n, ate = tentativa or (0,0)
            if agora >= ate: n = 0
            if n >= 5:
                erro = 'Aguarde cinco minutos antes de tentar novamente.'
            elif request.form.get('usuario') == 'admin' and check_password_hash(c.execute('SELECT senha FROM admin WHERE id=1').fetchone()[0], request.form.get('senha','')[:1024]):
                c.execute('DELETE FROM tentativas')
                session.clear(); session['admin'] = True; session['csrf'] = secrets.token_hex(32); session.permanent = True
                session['versao'] = __import__('hashlib').sha256(c.execute('SELECT senha FROM admin WHERE id=1').fetchone()[0].encode()).hexdigest()
                return redirect('/')
            else:
                c.execute('INSERT OR REPLACE INTO tentativas VALUES (1,?,?)',(n+1,agora+300))
                erro = 'Credenciais invalidas.'
    return render_template_string(LOGIN_HTML, erro=erro, csrf=session['csrf'])

LOGIN_HTML = """<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>INTERVALO - Login</title><style>body{background:#111827;font:16px Arial;display:grid;place-items:center;min-height:95vh;color:#111827}form{background:white;padding:32px;border-radius:14px;width:min(340px,80vw)}input,button{box-sizing:border-box;width:100%;padding:12px;margin:8px 0 16px;border:1px solid #cbd5e1;border-radius:6px}button{background:#2563eb;color:white;border:0}p{color:#b91c1c}</style><form method="post"><h1>INTERVALO</h1><h3>Acesso administrativo</h3><p>{{ erro }}</p><input type="hidden" name="csrf" value="{{ csrf }}"><label>Usuário<input name="usuario" required autocomplete="username"></label><label>Senha<input name="senha" type="password" required autocomplete="current-password"></label><button>Entrar</button></form></html>"""

@app.post('/logout')
def logout():
    session.clear()
    return redirect('/login')

@app.post('/api/alertas/<int:incidente>/reconhecer')
def reconhecer(incidente):
    if not any(i['id']==incidente for i in dados_alertas()['incidentes']):
        return jsonify(erro='Incidente inexistente'), 404
    with closing(admin_db()) as c, c:
        c.execute('INSERT OR IGNORE INTO reconhecimentos VALUES (?,?)',(incidente,int(time.time())))
    return jsonify(ok=True)



def conectar_banco():
    conexao = sqlite3.connect(
        BANCO.as_uri() + "?mode=ro",
        uri=True,
        timeout=5
    )

    conexao.row_factory = sqlite3.Row

    return conexao


def formatar_tempo(segundos):
    horas, resto = divmod(int(segundos), 3600)
    minutos, segundos = divmod(resto, 60)

    return f"{horas:02d}:{minutos:02d}:{segundos:02d}"


def consultar_funcionarios():
    conexao = conectar_banco()

    try:
        conexao.execute("BEGIN")

        funcionarios = conexao.execute("""
            SELECT nome, usuario, setor, ativo
            FROM funcionarios
            ORDER BY nome
        """).fetchall()

        sessoes_abertas = conexao.execute("""
            SELECT DISTINCT usuario
            FROM sessoes_radius
            WHERE fim IS NULL
        """).fetchall()

        usuarios_conectados = {
            sessao["usuario"]
            for sessao in sessoes_abertas
        }

        resultado = []

        for funcionario in funcionarios:

            usuario = funcionario["usuario"]

            utilizado = calcular_consumo(
                conexao,
                usuario
            )

            saldo = max(
                0,
                LIMITE_DIARIO - utilizado
            )

            conectado = usuario in usuarios_conectados

            percentual = round(
                utilizado / LIMITE_DIARIO * 100,
                2
            )

            if not funcionario["ativo"]:
                situacao = "Inativo"
            elif saldo == 0:
                situacao = "Esgotado"
            elif conectado:
                situacao = "Sessao aberta"
            elif utilizado > 0:
                situacao = "Disponivel"
            else:
                situacao = "Nao utilizado"

            resultado.append({
                "nome": funcionario["nome"],
                "usuario": usuario,
                "setor": funcionario["setor"],
                "ativo": bool(funcionario["ativo"]),
                "conectado": conectado,
                "utilizado_segundos": utilizado,
                "saldo_segundos": saldo,
                "utilizado": formatar_tempo(utilizado),
                "saldo": formatar_tempo(saldo),
                "percentual": percentual,
                "situacao": situacao
            })

        return resultado

    finally:
        conexao.close()


@app.after_request
def proteger_resposta(resposta):
    resposta.headers["Cache-Control"] = "no-store"
    resposta.headers["X-Content-Type-Options"] = "nosniff"
    resposta.headers["X-Frame-Options"] = "DENY"
    return resposta


@app.route("/")
def index():
    return render_template("index.html", demo=DEMO)


@app.route("/api/funcionarios")
def api_funcionarios():
    return jsonify(consultar_funcionarios())


@app.route("/api/dashboard")
def api_dashboard():
    funcionarios = consultar_funcionarios()

    ativos = [
        f for f in funcionarios
        if f["ativo"]
    ]

    consumo_total = sum(
        f["utilizado_segundos"]
        for f in ativos
    )

    return jsonify({
        "total_funcionarios": len(funcionarios),

        "funcionarios_ativos": len(ativos),

        "funcionarios_inativos": (
            len(funcionarios) - len(ativos)
        ),

        "conectados": sum(
            f["conectado"] for f in funcionarios
        ),

        "utilizaram_hoje": sum(
            f["utilizado_segundos"] > 0
            for f in ativos
        ),

        "saldo_esgotado": sum(
            f["saldo_segundos"] == 0
            for f in ativos
        ),

        "consumo_total": formatar_tempo(
            consumo_total
        ),

        "limite_diario": formatar_tempo(
            LIMITE_DIARIO
        ),

        "atualizado_em": datetime.now(
            FUSO_BRASIL
        ).strftime("%d/%m/%Y %H:%M:%S")
    })


@app.route("/api/status")
def api_status():
    try:
        conexao = conectar_banco()

        try:
            conexao.execute("SELECT 1").fetchone()
        finally:
            conexao.close()

        return jsonify({
            "painel": "Operacional",
            "banco": "Disponivel"
        })

    except sqlite3.Error:
        return jsonify({
            "painel": "Operacional",
            "banco": "Indisponivel"
        }), 503



def relatorio():
    hoje = datetime.now(FUSO_BRASIL).date()
    inicio = date.fromisoformat(request.args.get("inicio", hoje.isoformat()))
    fim = date.fromisoformat(request.args.get("fim", hoje.isoformat()))
    if inicio > fim or fim > hoje or (fim - inicio).days > 365:
        raise ValueError("Selecione um periodo valido de ate 366 dias, sem datas futuras.")
    agora = int(datetime.now(FUSO_BRASIL).timestamp())
    dias = [inicio + timedelta(days=i) for i in range((fim-inicio).days+1)]
    limites = [(int(datetime.combine(d, hora.min, FUSO_BRASIL).timestamp()),
                min(agora, int(datetime.combine(d+timedelta(days=1), hora.min, FUSO_BRASIL).timestamp()))) for d in dias]
    setor = request.args.get("setor", "")
    usuario = request.args.get("usuario", "")
    c = conectar_banco()
    try:
        c.execute("BEGIN")
        pessoas = c.execute("SELECT nome, usuario, setor FROM funcionarios WHERE (? = '' OR setor = ?) AND (? = '' OR usuario = ?) ORDER BY nome", (setor,setor,usuario,usuario)).fetchall()
        linhas = []
        diario = [dict(data=d.isoformat(), segundos=0, funcionarios=0) for d in dias]
        for f in pessoas:
            sessoes = c.execute("SELECT inicio, fim FROM sessoes_radius WHERE usuario=? AND inicio < ? AND (fim IS NULL OR fim > ?) ORDER BY inicio", (f['usuario'],limites[-1][1],limites[0][0])).fetchall()
            total = atingidos = 0
            validas = [(s, min(e if e is not None else agora, agora)) for s,e in sessoes if min(e if e is not None else agora, agora) > max(s,limites[0][0])]
            for i,(a,b) in enumerate(limites):
                intervalos = []
                for s,e in validas:
                    s,e = max(s,a),min(e,b)
                    if e <= s: continue
                    if intervalos and s <= intervalos[-1][1]:
                        intervalos[-1][1] = max(e,intervalos[-1][1])
                    else: intervalos.append([s,e])
                consumo = sum(e-s for s,e in intervalos)
                total += consumo
                atingidos += int(consumo >= LIMITE_DIARIO)
                diario[i]['segundos'] += consumo
                diario[i]['funcionarios'] += int(consumo > 0)
            linhas.append(dict(nome=f['nome'], usuario=f['usuario'], setor=f['setor'], segundos=total, consumo=formatar_tempo(total), sessoes=len(validas), limites=atingidos))
        return dict(inicio=inicio.isoformat(), fim=fim.isoformat(), linhas=linhas, diario=diario, funcionarios=sum(f['segundos']>0 for f in linhas), sessoes=sum(f['sessoes'] for f in linhas), consumo=formatar_tempo(sum(f['segundos'] for f in linhas)), limites=sum(f['limites'] for f in linhas))
    finally:
        c.close()

@app.route("/api/relatorios")
def api_relatorios():
    try:
        return jsonify(relatorio())
    except (ValueError, OverflowError):
        return jsonify(erro="Periodo invalido: selecione ate 366 dias, sem datas futuras."), 400

@app.route("/api/relatorios/excel")
def exportar_relatorios():
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    try:
        dados = relatorio()
    except (ValueError, OverflowError):
        return jsonify(erro="Periodo invalido."), 400
    wb = Workbook()
    ws = wb.active
    ws.title = "Funcionarios"
    ws.append(["Nome", "Usuario", "Setor", "Sessoes", "Consumo", "Dias com limite atingido"])
    for f in dados['linhas']:
        ws.append([f['nome'],f['usuario'],f['setor'],f['sessoes'],f['segundos']/86400,f['limites']])
        for cell in ws[ws.max_row][:3]: cell.data_type = 's'
        ws.cell(ws.max_row,5).number_format = '[hh]:mm:ss'
    diario = wb.create_sheet("Por dia")
    diario.append(["Data", "Funcionarios", "Consumo"])
    for d in dados['diario']:
        diario.append([d['data'],d['funcionarios'],d['segundos']/86400])
        diario.cell(diario.max_row,3).number_format = '[hh]:mm:ss'
    resumo = wb.create_sheet("Periodo")
    resumo.append(["Inicio", "Fim", "Limite diario em segundos"])
    resumo.append([dados['inicio'],dados['fim'],LIMITE_DIARIO])
    for plan in wb:
        plan.freeze_panes = 'A2'
        plan.auto_filter.ref = plan.dimensions
        for cell in plan[1]:
            cell.font = Font(bold=True,color='FFFFFF')
            cell.fill = PatternFill('solid',fgColor='2563EB')
        for col in plan.columns:
            plan.column_dimensions[col[0].column_letter].width = min(55,max(16,max(len(str(c.value or '')) for c in col)+3))
    arquivo = BytesIO()
    wb.save(arquivo)
    arquivo.seek(0)
    return send_file(arquivo, as_attachment=True, download_name=f"intervalo_{dados['inicio']}_{dados['fim']}.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/api/infraestrutura")
def api_infraestrutura():
    if DEMO:
        from demo import atualizar_demo
        atualizar_demo()
    from contextlib import closing
    import time
    nomes = ["Maquina virtual", "FreeRADIUS", "API Python", "Monitor Python", "Banco SQLite", "Backup", "Tarefa de backup", "Backup RADIUS (Ubuntu)", *APS.values(), "CPU", "RAM", "Disco", "Uptime"]
    try:
        with closing(sqlite3.connect((BASE / "supervisor_radius.db").as_uri() + "?mode=ro", uri=True, timeout=3)) as c:
            registros = {r[0]: r[1:] for r in c.execute("SELECT componente, estado, detalhe, atualizado FROM status")}
    except sqlite3.Error:
        registros = {}
    agora = time.time()
    dados = []
    for nome in nomes:
        estado, detalhe, instante = registros.get(nome, ("Nao verificado", "Sem registro", 0))
        recente = 0 <= agora - instante <= 180
        dados.append(dict(nome=nome, estado=estado if recente else "Nao verificado", detalhe=detalhe if recente else "Dados ausentes ou desatualizados. Ultimo registro: " + detalhe, atualizado=datetime.fromtimestamp(instante, FUSO_BRASIL).strftime("%d/%m/%Y %H:%M:%S") if instante else None, recente=recente))
    return jsonify(componentes=dados)

@app.route("/api/infraestrutura/logs")
def api_infra_logs():
    arquivos = {"api": "api_radius.log", "monitor": "monitor_radius.log", "supervisor": "supervisor_radius.log"}
    nome = arquivos.get(request.args.get("servico", ""))
    if nome is None:
        return jsonify(erro="Servico invalido"), 400
    try:
        with (BASE / "logs" / nome).open("rb") as f:
            f.seek(0, 2)
            tamanho = f.tell()
            f.seek(max(0, tamanho - 65536))
            if tamanho > 65536:
                f.readline()
            linhas = f.read(65536).decode("utf-8", errors="replace").splitlines()[-100:]
        return jsonify(linhas=linhas)
    except OSError:
        return jsonify(erro="Log indisponivel"), 503


def agrupar_incidentes(eventos, agora):
    criticos = {'Maquina virtual', 'FreeRADIUS', 'API Python', 'Monitor Python', 'Banco SQLite'}
    abertos = {}
    incidentes = []
    for id_evento, componente, anterior, estado, detalhe, instante in eventos:
        if estado == 'Operacional':
            incidente = abertos.pop(componente, None)
            if incidente is not None:
                incidente.update(fim=instante, situacao='Resolvido', recuperacao=detalhe)
            continue
        gravidade = 'Critico' if componente in criticos and estado == 'Indisponivel' else 'Atencao'
        if componente not in abertos:
            incidente = dict(id=id_evento, componente=componente, inicio=instante, fim=None,
                             situacao='Ativo', gravidade=gravidade, motivo=detalhe, recuperacao=None)
            abertos[componente] = incidente
            incidentes.append(incidente)
        incidente = abertos[componente]
        if gravidade == 'Critico':
            incidente['gravidade'] = gravidade
        incidente.update(estado=estado, ultimo_detalhe=detalhe)
    for i in incidentes:
        i['duracao_segundos'] = max(0, (i['fim'] if i['fim'] is not None else agora) - i['inicio'])
        i['duracao'] = formatar_tempo(i['duracao_segundos'])
        for campo in ('inicio', 'fim'):
            i[campo + '_texto'] = datetime.fromtimestamp(i[campo], FUSO_BRASIL).strftime('%d/%m/%Y %H:%M:%S') if i[campo] is not None else None
    return sorted(incidentes, key=lambda i: i['id'], reverse=True)


def dados_alertas():
    if DEMO:
        from demo import atualizar_demo
        atualizar_demo()
    from contextlib import closing
    import time
    agora = int(time.time())
    try:
        with closing(sqlite3.connect((BASE / 'supervisor_radius.db').as_uri() + '?mode=ro', uri=True, timeout=3)) as c:
            c.execute('BEGIN')
            eventos = c.execute('SELECT id, componente, anterior, estado, detalhe, instante FROM eventos ORDER BY id').fetchall()
            status = c.execute('SELECT componente, atualizado FROM status').fetchall()
    except sqlite3.Error:
        raise
    nomes = {'Maquina virtual', 'FreeRADIUS', 'API Python', 'Monitor Python', 'Banco SQLite', 'Backup', 'Tarefa de backup', 'Backup RADIUS (Ubuntu)', *APS.values(), 'CPU', 'RAM', 'Disco', 'Uptime'}
    recente = nomes.issubset({nome for nome, instante in status if 0 <= agora - instante <= 180})
    incidentes = agrupar_incidentes(eventos, agora)
    with closing(admin_db()) as c:
        reconhecidos = dict(c.execute('SELECT incidente, instante FROM reconhecimentos'))
    for i in incidentes:
        i['reconhecido'] = datetime.fromtimestamp(reconhecidos[i['id']], FUSO_BRASIL).strftime('%d/%m/%Y %H:%M:%S') if i['id'] in reconhecidos else None
    return dict(supervisor_recente=recente, incidentes=incidentes,
                   ativos=sum(i['situacao']=='Ativo' for i in incidentes),
                   criticos_ativos=sum(i['situacao']=='Ativo' and i['gravidade']=='Critico' for i in incidentes),
                   resolvidos=sum(i['situacao']=='Resolvido' for i in incidentes),
                   eventos_registrados=len(eventos))


@app.route('/api/alertas')
def api_alertas():
    try:
        return jsonify(dados_alertas())
    except sqlite3.Error:
        return jsonify(erro='Historico do supervisor indisponivel'), 503

@app.route('/api/alertas/excel')
def exportar_alertas():
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    try:
        dados = dados_alertas()
    except sqlite3.Error:
        return jsonify(erro='Historico indisponivel'), 503
    try:
        inicio = date.fromisoformat(request.args['inicio']) if request.args.get('inicio') else None
        fim = date.fromisoformat(request.args['fim']) if request.args.get('fim') else None
        if inicio and fim and inicio > fim:
            raise ValueError()
    except ValueError:
        return jsonify(erro='Periodo invalido'), 400
    wb = Workbook()
    ws = wb.active
    ws.title = 'Incidentes'
    ws.append(['Componente','Gravidade','Situacao','Inicio','Recuperacao','Duracao','Motivo','Ultimo detalhe','Detalhe da recuperacao'])
    for i in dados['incidentes']:
        dia = datetime.fromtimestamp(i['inicio'], FUSO_BRASIL).date()
        if (inicio and dia < inicio) or (fim and dia > fim):
            continue
        if any(request.args.get(k) and request.args[k] != i[k] for k in ('componente','situacao','gravidade')):
            continue
        ws.append([i['componente'],i['gravidade'],i['situacao'],i['inicio_texto'],i['fim_texto'],i['duracao_segundos']/86400,i['motivo'],i['ultimo_detalhe'],i['recuperacao']])
        for c in ws[ws.max_row]:
            if isinstance(c.value,str): c.data_type='s'
        ws.cell(ws.max_row,6).number_format='[hh]:mm:ss'
    ws.freeze_panes='A2'
    ws.auto_filter.ref=ws.dimensions
    for c in ws[1]:
        c.font=Font(bold=True,color='FFFFFF')
        c.fill=PatternFill('solid',fgColor='2563EB')
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width=min(65,max(16,max(len(str(c.value or '')) for c in col)+3))
    resumo=wb.create_sheet('Consulta')
    resumo.append(['Supervisor recente', 'Sim' if dados['supervisor_recente'] else 'Nao - dados desatualizados'])
    resumo.append(['Data inicial',str(inicio or 'Todas')])
    resumo.append(['Data final',str(fim or 'Todas')])
    arquivo=BytesIO()
    wb.save(arquivo)
    arquivo.seek(0)
    return send_file(arquivo,as_attachment=True,download_name='incidentes_intervalo.xlsx',mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


import re
import subprocess
import threading

GESTAO_LOCK = threading.Lock()

def auditoria(usuario, acao, resultado):
    with closing(admin_db()) as c, c:
        c.execute('CREATE TABLE IF NOT EXISTS auditoria_func (id INTEGER PRIMARY KEY, usuario TEXT, acao TEXT, resultado TEXT, instante INTEGER)')
        c.execute('INSERT INTO auditoria_func(usuario,acao,resultado,instante) VALUES (?,?,?,?)',(usuario,acao,resultado,int(time.time())))

@app.get('/api/gestao/<usuario>/historico')
def historico_gestao(usuario):
    with closing(admin_db()) as c, c:
        c.execute('CREATE TABLE IF NOT EXISTS auditoria_func (id INTEGER PRIMARY KEY, usuario TEXT, acao TEXT, resultado TEXT, instante INTEGER)')
        linhas=c.execute('SELECT acao,resultado,instante FROM auditoria_func WHERE usuario=? ORDER BY id DESC LIMIT 100',(usuario,)).fetchall()
    return jsonify([{'acao':a,'resultado':r,'data':datetime.fromtimestamp(t,FUSO_BRASIL).isoformat()} for a,r,t in linhas])

def remoto(d):
    if DEMO:
        from demo import remoto_demo
        return remoto_demo(d)
    import json
    p=subprocess.run(['ssh','-T','-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','-i',str(BASE/'gerenciamento_ssh'),RADIUS_SSH],input=json.dumps(d)+'\n',text=True,encoding='utf-8',capture_output=True,timeout=210)
    r=json.loads(p.stdout)
    if p.returncode or not r.get('ok'): raise RuntimeError('Operacao remota falhou; verificar estado antes de repetir')
    return r

@app.post('/api/gestao')
def gerir():
    d=request.get_json(silent=True)
    if not isinstance(d,dict): return jsonify(erro='Dados invalidos'),400
    a=d.get('acao'); u=d.get('usuario','')
    if a not in ('cadastrar','editar','desativar','reativar','redefinir') or not isinstance(u,str) or not re.fullmatch(r'[a-z0-9]+(?:\.[a-z0-9]+)*',u) or len(u)>80 or u in ('teste01','teste02','teste.reservado','default'): return jsonify(erro='Operacao ou usuario invalido'),400
    if a!='editar' and d.get('confirmar') is not True: return jsonify(erro='Confirme a alteracao'),400
    n=d.get('nome',''); s=d.get('setor',''); m=d.get('matricula',''); p=d.get('senha','')
    if a in ('editar','cadastrar') and not all(isinstance(x,str) and 0<len(x.strip())<=150 for x in (n,s)): return jsonify(erro='Nome ou setor invalido'),400
    if a=='cadastrar' and (not isinstance(m,str) or not re.fullmatch(r'[0-9]{1,30}',m)): return jsonify(erro='Matricula invalida'),400
    if a in ('cadastrar','redefinir') and (not isinstance(p,str) or not re.fullmatch(r'[A-Za-z0-9!@#%&*()_+=.,:;?/-]{8,64}',p)): return jsonify(erro='Senha fora do formato permitido'),400
    if not GESTAO_LOCK.acquire(blocking=False): return jsonify(erro='Outra alteracao em andamento'),409
    try:
        with closing(sqlite3.connect(BANCO,timeout=5)) as c:
            f=c.execute('SELECT ativo FROM funcionarios WHERE usuario=?',(u,)).fetchone()
            if a=='cadastrar':
                if f or c.execute('SELECT 1 FROM funcionarios WHERE matricula=?',(m,)).fetchone(): return jsonify(erro='Cadastro existente'),409
            elif not f: return jsonify(erro='Funcionario inexistente'),404
            if a!='editar':
                estado=remoto({'acao':'consultar','usuario':u})
                if (a=='cadastrar' and estado['existe']) or (a!='cadastrar' and (not estado['existe'] or bool(f[0])!=estado['ativo'])): return jsonify(erro='Divergencia SQLite/FreeRADIUS; requer verificacao manual'),409
            auditoria(u,a,'Iniciada')
            if a!='editar':
                dados={'acao':a,'usuario':u}
                if a in ('cadastrar','redefinir'): dados['senha']=p
                try:
                    remoto(dados)
                except Exception:
                    if a not in ('desativar','reativar'):
                        raise
                    confirmado = remoto({'acao':'consultar','usuario':u})
                    if confirmado.get('existe') is not True or confirmado.get('ativo') is not (a=='reativar'):
                        raise RuntimeError('Estado remoto nao confirmado')
            try:
                with c:
                    if a=='cadastrar': c.execute('INSERT INTO funcionarios(matricula,nome,setor,usuario,ativo,data_cadastro) VALUES (?,?,?,?,1,?)',(m,n.strip(),s.strip(),u,int(time.time())))
                    elif a=='editar': c.execute('UPDATE funcionarios SET nome=?,setor=? WHERE usuario=?',(n.strip(),s.strip(),u))
                    elif a in ('desativar','reativar'): c.execute('UPDATE funcionarios SET ativo=? WHERE usuario=?',(int(a=='reativar'),u))
            except Exception:
                if a in ('cadastrar','desativar','reativar'):
                    original = bool(f[0]) if f else False
                    try:
                        remoto({'acao':'reativar' if original else 'desativar','usuario':u})
                    except Exception:
                        pass
                    try:
                        verificado = remoto({'acao':'consultar','usuario':u})
                        restaurado = verificado.get('existe') is True and verificado.get('ativo') is original
                    except Exception:
                        restaurado = False
                    mensagem = ('Cadastro remoto desativado; recuperacao manual necessaria' if a=='cadastrar' else 'Estado remoto original confirmado') if restaurado else 'INCONSISTENCIA POSSIVEL: reversao nao confirmada'
                    try: auditoria(u,a,mensagem)
                    except Exception: app.logger.error('Falha ao registrar reversao administrativa')
                    return jsonify(erro='Falha na gravacao local. '+mensagem),503
                raise
            mensagem = ('Conta desativada. O monitor desconectara eventuais dispositivos nos proximos ciclos. Confira a sessao no painel; AP indisponivel pode atrasar o bloqueio.' if a=='desativar' else '')
            try:
                auditoria(u,a,'Conta desativada; fiscalizacao de desconexao pelo monitor' if a=='desativar' else 'Concluida')
            except Exception:
                app.logger.error('Operacao administrativa concluida; falha no historico')
                mensagem = (mensagem + ' Operacao concluida, mas houve falha no historico administrativo.').strip()
            return jsonify(ok=True, mensagem=mensagem) if mensagem else jsonify(ok=True)
    except Exception:
        try: auditoria(u,a,'Falha ou resultado incerto; verificar ambos os sistemas')
        except Exception: pass
        return jsonify(erro='Falha ou resultado incerto. Verifique SQLite e FreeRADIUS antes de repetir.'),503
    finally: GESTAO_LOCK.release()


@app.post('/api/sessoes/desconectar')
def desconectar_sessao():
    if DEMO:
        return jsonify(erro="Desconexao fisica indisponivel no modo demonstracao"), 409
    from monitor_radius import APS, consultar_ap, bloquear_dispositivo, MODO_SIMULACAO
    import keyring
    d = request.get_json(silent=True)
    u = d.get('usuario') if isinstance(d, dict) else None
    if not isinstance(u, str) or not re.fullmatch(r'[a-z0-9.]{1,80}', u) or d.get('confirmar') is not True:
        return jsonify(erro='Solicitacao invalida'), 400
    if not GESTAO_LOCK.acquire(blocking=False):
        return jsonify(erro='Outra operacao em andamento'), 409
    try:
        with closing(conectar_banco()) as c:
            if not c.execute('SELECT 1 FROM funcionarios WHERE usuario=?', (u,)).fetchone():
                return jsonify(erro='Funcionario inexistente'), 404
        senha = keyring.get_password('INTERVALO', AP_USER)
        if not senha or MODO_SIMULACAO:
            return jsonify(erro='Credencial SSH ausente ou modo simulacao'), 503
        dispositivos = []
        for ip, nome in APS.items():
            dispositivos.extend(consultar_ap(ip, nome, senha))
        alvos = [x for x in dispositivos if x['autorizado'] and x['usuario'] == u and x['acct']]
        if not alvos:
            return jsonify(erro='Nenhuma associacao autorizada identificada'), 409
        auditoria(u, 'desconectar', 'Iniciada')
        for alvo in alvos:
            bloquear_dispositivo(alvo, senha, 'Solicitacao administrativa')
        auditoria(u, 'desconectar', 'Solicitacao processada; reconexao possivel')
        return jsonify(ok=True, mensagem='Solicitacao processada. O dispositivo pode reconectar se tiver saldo. Confira o estado no painel.')
    except Exception:
        try: auditoria(u, 'desconectar', 'Falha ou resultado incerto')
        except Exception: pass
        return jsonify(erro='Falha ou resultado incerto; confira os APs antes de repetir'), 503
    finally:
        GESTAO_LOCK.release()



@app.get('/api/configuracoes')
def configuracoes():
    with closing(admin_db()) as c, c:
        c.execute('CREATE TABLE IF NOT EXISTS auditoria_func (id INTEGER PRIMARY KEY, usuario TEXT, acao TEXT, resultado TEXT, instante INTEGER)')
        rows = c.execute('SELECT usuario,acao,resultado,instante FROM auditoria_func ORDER BY id DESC LIMIT 200').fetchall()
    return jsonify(limite=LIMITE_DIARIO//60, auditoria=[dict(usuario=u,acao=a,resultado=r,instante=datetime.fromtimestamp(t,FUSO_BRASIL).strftime('%d/%m/%Y %H:%M:%S')) for u,a,r,t in rows])

@app.post('/api/configuracoes/senha')
def alterar_senha_admin():
    d=request.get_json(silent=True)
    if not isinstance(d, dict):
        return jsonify(erro="Dados invalidos"), 400
    atual,nova,confirmacao=(d.get(k) for k in ('atual','nova','confirmacao'))
    if not all(isinstance(v,str) and len(v)<=128 for v in (atual,nova,confirmacao)) or len(nova)<12 or nova!=confirmacao or atual==nova:
        return jsonify(erro='Senha nova deve ter 12 a 128 caracteres, ser diferente e coincidir com a confirmacao'),400
    with closing(admin_db()) as c, c:
        c.execute('BEGIN IMMEDIATE')
        antiga=c.execute('SELECT senha FROM admin WHERE id=1').fetchone()[0]
        if not check_password_hash(antiga,atual):
            session.clear()
            return jsonify(erro='Senha atual incorreta; entre novamente'),401
        c.execute('UPDATE admin SET senha=? WHERE id=1',(generate_password_hash(nova),))
        c.execute('CREATE TABLE IF NOT EXISTS auditoria_func (id INTEGER PRIMARY KEY, usuario TEXT, acao TEXT, resultado TEXT, instante INTEGER)')
        c.execute('INSERT INTO auditoria_func(usuario,acao,resultado,instante) VALUES (?,?,?,?)',('admin','alterar senha administrativa','Concluida',int(time.time())))
    session.clear()
    return jsonify(ok=True)

@app.post('/api/configuracoes/backup')
def backup_manual():
    if not GESTAO_LOCK.acquire(blocking=False):
        return jsonify(erro='Outra operacao em andamento'),409
    try:
        pasta=BASE/'backups'; pasta.mkdir(exist_ok=True)
        nome='controle_radius_manual_'+datetime.now().strftime('%Y-%m-%d_%H-%M-%S')+'_'+secrets.token_hex(4)+'.db'
        destino=pasta/nome; temp=destino.with_suffix('.tmp')
        try:
            with closing(conectar_banco()) as origem, closing(sqlite3.connect(temp)) as copia:
                origem.backup(copia)
                if copia.execute('PRAGMA integrity_check').fetchone()[0]!='ok':
                    raise RuntimeError('Integridade')
            temp.replace(destino)
        finally:
            temp.unlink(missing_ok=True)
        auditoria('admin','backup manual','Concluida')
        return jsonify(ok=True,arquivo=nome)
    except Exception:
        return jsonify(erro='Falha ou resultado incerto; confira a pasta backups'),503
    finally:
        GESTAO_LOCK.release()


if __name__ == "__main__":
    print("Painel administrativo INTERVALO")
    print("Endereco: http://127.0.0.1:8080")

    from banco_radius import inicializar
    if not DEMO:
        from config import exigir_producao
        exigir_producao()
    inicializar()
    if DEMO:
        from demo import preparar_demo
        preparar_demo()
    preparar_admin()
    serve(
        app,
        host="127.0.0.1",
        port=8080,
        threads=4,
        max_request_body_size=65536
    )
