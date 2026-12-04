
import time
import os
import json
from pathlib import Path
import re
import keyring
import paramiko

from logs_radius import configurar_logs

from banco_radius import (
    saldo_disponivel,
    funcionario_inativo,
    inicializar,
    normalizar_mac,
    listar_sessoes_abertas,
    marcar_presenca,
    encerrar_sessao_inconsistente
)

INTERVALO = 15
MODO_SIMULACAO = False

SSID = "INTERVALO"
from config import AP_USER as USUARIO_SSH, APS, exigir_producao

PADRAO_MAC = re.compile(
    r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}"
)


def conectar_ap(ip, senha):
    ssh = paramiko.SSHClient()
    ssh.load_system_host_keys()
    ssh.set_missing_host_key_policy(paramiko.RejectPolicy())

    try:
        ssh.connect(
            hostname=ip,
            username=USUARIO_SSH,
            password=senha,
            timeout=5,
            banner_timeout=5,
            auth_timeout=5,
            look_for_keys=False,
            allow_agent=False
        )

        return ssh

    except Exception:
        ssh.close()
        raise


def executar(ssh, comando):
    stdin, stdout, stderr = ssh.exec_command(
        comando,
        timeout=10
    )

    saida = stdout.read().decode().strip()
    erro = stderr.read().decode().strip()
    codigo = stdout.channel.recv_exit_status()

    if codigo != 0:
        raise RuntimeError(erro or saida)

    return saida


def interfaces_intervalo(ssh):
    interfaces = executar(
        ssh,
        "ls /var/run/hostapd/"
    ).split()

    resultado = []

    for interface in interfaces:
        if not re.fullmatch(r"wifi\d+ap\d+", interface):
            continue

        config = executar(
            ssh,
            f"hostapd_cli -i {interface} get_config"
        )

        if not any(
            linha.startswith("ssid=")
            for linha in config.splitlines()
        ):
            raise RuntimeError(
                f"Configuracao ilegivel: {interface}"
            )

        if f"ssid={SSID}" in config.splitlines():
            resultado.append(interface)

    return resultado


def interpretar_dispositivos(saida):
    dispositivos = []
    atual = None

    if not saida:
        return dispositivos

    for linha in saida.splitlines():
        linha = linha.strip()

        if PADRAO_MAC.fullmatch(linha):
            if atual is not None:
                dispositivos.append(atual)

            atual = {
                "mac": normalizar_mac(linha)
            }

        elif "=" in linha and atual is not None:
            chave, valor = linha.split("=", 1)
            atual[chave] = valor

        elif linha:
            raise RuntimeError(
                f"Resposta all_sta inesperada: {linha}"
            )

    if atual is not None:
        dispositivos.append(atual)

    for dispositivo in dispositivos:
        if "flags" not in dispositivo:
            raise RuntimeError(
                "Dispositivo retornado sem flags"
            )

    return dispositivos


def consultar_ap(ip, nome, senha):
    encontrados = []
    ssh = conectar_ap(ip, senha)
    try:
        interfaces = interfaces_intervalo(ssh)

        if len(interfaces) != 2:
            raise RuntimeError(
                f"Esperadas duas interfaces INTERVALO em {nome}"
            )

        for interface in interfaces:
            if executar(
                ssh,
                f"hostapd_cli -i {interface} ping"
            ) != "PONG":
                raise RuntimeError(
                    f"Interface indisponivel: {interface}"
                )

            saida = executar(
                ssh,
                f"hostapd_cli -i {interface} all_sta"
            )

            for dispositivo in interpretar_dispositivos(saida):
                flags = dispositivo["flags"]

                if "[ASSOC]" not in flags:
                    continue

                dispositivo["ip"] = ip
                dispositivo["ap"] = nome
                dispositivo["interface"] = interface

                dispositivo["usuario"] = dispositivo.get(
                    "dot1xAuthSessionUserName", ""
                )

                dispositivo["acct"] = dispositivo.get(
                    "dot1xAuthSessionId", ""
                )

                dispositivo["autorizado"] = (
                    "[AUTHORIZED]" in flags
                )

                try:
                    dispositivo["tempo"] = int(
                        dispositivo.get("connected_time", "0")
                    )
                except ValueError:
                    dispositivo["tempo"] = 0

                encontrados.append(dispositivo)

    finally:
        ssh.close()
    return encontrados


def consultar_dispositivos(senha):
    encontrados = []
    disponiveis = set()
    for ip, nome in APS.items():
        try:
            locais = consultar_ap(ip, nome, senha)
        except Exception as erro:
            print(f"[ERRO AP] {nome} | {erro}", flush=True)
            continue
        encontrados.extend(locais)
        disponiveis.add(ip)
    return encontrados, disponiveis


def bloquear_dispositivo(dispositivo, senha, motivo):
    mac = normalizar_mac(dispositivo["mac"])
    usuario = dispositivo["usuario"]

    print(
        f"[BLOQUEIO] {usuario or 'IDENTIDADE AUSENTE'} | "
        f"{mac} | {dispositivo['ap']} | {motivo}",
        flush=True
    )

    if MODO_SIMULACAO:
        print(
            f"[SIMULACAO] {mac} seria desconectado",
            flush=True
        )
        return

    ip = dispositivo["ip"]
    interface = dispositivo["interface"]

    def confirmar(ssh):
        config = executar(ssh, f"hostapd_cli -i {interface} get_config")
        if f"ssid={SSID}" not in config.splitlines():
            raise RuntimeError("SSID incorreto")
        estado = executar(ssh, f"hostapd_cli -i {interface} sta {mac}")
        linhas = estado.splitlines()
        if not linhas or linhas[0].lower() != mac:
            return False
        campos = dict(linha.split("=", 1) for linha in linhas[1:] if "=" in linha)
        return (
            "[AUTHORIZED]" in campos.get("flags", "")
            and campos.get("dot1xAuthSessionUserName", "") == usuario
            and campos.get("dot1xAuthSessionId", "") == dispositivo["acct"]
        )

    def limpar(ssh, iface):
        config = executar(ssh, f"hostapd_cli -i {iface} get_config")
        if f"ssid={SSID}" not in config.splitlines():
            raise RuntimeError("SSID incorreto")
        if executar(ssh, f"hostapd_cli -i {iface} pmksa_flush") != "OK":
            raise RuntimeError("Falha ao limpar cache")

    ssh = conectar_ap(ip, senha)
    try:
        if not confirmar(ssh):
            print(f"[AVISO] {mac} nao localizado ou sessao alterada", flush=True)
            return
        # O cache da interface alvo deve ser limpo antes da desconexao.
        limpar(ssh, interface)
        if not confirmar(ssh):
            return
        if motivo == "Funcionario inativo" and not funcionario_inativo(usuario):
            return
        resposta = executar(ssh, f"hostapd_cli -i {interface} deauthenticate {mac}")
        if resposta != "OK":
            raise RuntimeError(f"Falha na desconexao: {resposta}")
        print(f"[DESCONEXAO SOLICITADA] {usuario} | {mac} | {APS[ip]} | {motivo}", flush=True)
        # Demais interfaces: melhor esforco, sem impedir o bloqueio local.
        try:
            for iface in interfaces_intervalo(ssh):
                if iface != interface:
                    limpar(ssh, iface)
        except Exception as erro:
            print(f"[ERRO CACHE] {APS[ip]} | {erro}", flush=True)
    finally:
        ssh.close()

    for outro_ip, nome in APS.items():
        if outro_ip == ip:
            continue
        try:
            outro = conectar_ap(outro_ip, senha)
            try:
                for iface in interfaces_intervalo(outro):
                    limpar(outro, iface)
            finally:
                outro.close()
        except Exception as erro:
            print(f"[ERRO CACHE] {nome} | {erro}", flush=True)


def corresponde(sessao, dispositivo):
    sid, usuario, mac, ip, inicio, atualizacao, acct, visto = sessao

    return (
        normalizar_mac(mac) == dispositivo["mac"]
        and usuario == dispositivo["usuario"]
        and ip == dispositivo["ip"]
        and (
            not acct
            or (
                dispositivo["acct"]
                and acct == dispositivo["acct"]
            )
        )
    )


def reconciliar(sessoes, dispositivos, ausencias, disponiveis):
    agora = int(time.time())

    ids = {sessao[0] for sessao in sessoes}

    ausencias = {
        chave: valor
        for chave, valor in ausencias.items()
        if chave in ids
    }

    for sessao in sessoes:
        sid, usuario, mac, ip, inicio, atualizacao, acct, visto = sessao

        if ip not in disponiveis:
            ausencias.pop(sid, None)
            continue

        mac = normalizar_mac(mac)

        locais = [
            dispositivo
            for dispositivo in dispositivos
            if dispositivo["mac"] == mac
        ]

        presente = any(
            corresponde(sessao, dispositivo)
            for dispositivo in locais
        )

        if presente:
            ausencias.pop(sid, None)

            if not MODO_SIMULACAO:
                marcar_presenca(sid, agora)

            continue

        if locais and any(
            not dispositivo["acct"]
            or not dispositivo["usuario"]
            for dispositivo in locais
        ):
            ausencias.pop(sid, None)
            continue

        chave = (atualizacao, visto)

        if ausencias.get(sid) == chave:
            instante = max(
                inicio,
                atualizacao,
                visto or inicio
            )

            if MODO_SIMULACAO:
                print(
                    f"[SIMULACAO RECONCILIACAO] {usuario} | {sid}",
                    flush=True
                )

            elif encerrar_sessao_inconsistente(
                sid,
                instante,
                atualizacao,
                visto
            ):
                print(
                    f"[RECONCILIADO] {usuario} | {sid}",
                    flush=True
                )

            ausencias.pop(sid, None)

        else:
            ausencias[sid] = chave

            print(
                f"[AUSENCIA 1/2] {usuario} | {sid}",
                flush=True
            )

    return ausencias


def fiscalizar(dispositivos, sessoes, pendencias, senha):
    autorizados = [
        dispositivo
        for dispositivo in dispositivos
        if dispositivo["autorizado"]
    ]

    grupos = {}
    novas_pendencias = set()
    bloqueios = {}

    def chave_dispositivo(d):
        return (
            d["usuario"],
            d["mac"],
            d["ip"],
            d["interface"],
            d["acct"]
        )

    def solicitar_bloqueio(d, motivo):
        bloqueios.setdefault(
            chave_dispositivo(d),
            (d, motivo)
        )

    for dispositivo in autorizados:
        usuario = dispositivo["usuario"]
        chave = chave_dispositivo(dispositivo)

        if not usuario:
            print(
                f"[SEM IDENTIDADE] {dispositivo['mac']} | "
                f"{dispositivo['ap']}",
                flush=True
            )

            novas_pendencias.add(chave)

            if chave in pendencias:
                solicitar_bloqueio(
                    dispositivo,
                    "Identidade RADIUS ausente"
                )

            continue

        grupos.setdefault(usuario, []).append(dispositivo)

        registrada = any(
            corresponde(sessao, dispositivo)
            for sessao in sessoes
        )

        if not registrada:
            print(
                f"[SEM ACCOUNTING] {usuario} | "
                f"{dispositivo['mac']} | {dispositivo['ap']}",
                flush=True
            )

            novas_pendencias.add(chave)

            if chave in pendencias:
                solicitar_bloqueio(
                    dispositivo,
                    "Sessao sem Accounting"
                )

    for usuario, grupo in grupos.items():
        if funcionario_inativo(usuario):
            for dispositivo in grupo:
                bloqueios[chave_dispositivo(dispositivo)] = (dispositivo, "Funcionario inativo")
            continue
        saldo = saldo_disponivel(usuario)

        macs = {
            dispositivo["mac"]
            for dispositivo in grupo
        }

        print(
            f"[MONITOR] {usuario} | Saldo: {saldo}s | "
            f"Dispositivos: {len(macs)}",
            flush=True
        )

        if saldo <= 0:
            for dispositivo in grupo:
                solicitar_bloqueio(
                    dispositivo,
                    "Saldo esgotado"
                )

            continue

        if len(macs) <= 1:
            continue

        def prioridade(dispositivo):
            inicios = [
                sessao[4]
                for sessao in sessoes
                if corresponde(sessao, dispositivo)
            ]

            return (
                0 if inicios else 1,
                min(inicios) if inicios else 0,
                -dispositivo["tempo"],
                dispositivo["mac"]
            )

        principal = min(grupo, key=prioridade)

        print(
            f"[CONEXAO DUPLICADA] {usuario} | "
            f"Dispositivo mantido: {principal['mac']}",
            flush=True
        )

        for dispositivo in grupo:
            if dispositivo["mac"] != principal["mac"]:
                solicitar_bloqueio(
                    dispositivo,
                    "Conexao simultanea excedente"
                )

    for dispositivo, motivo in bloqueios.values():
        try:
            if motivo == "Funcionario inativo" and not funcionario_inativo(dispositivo["usuario"]):
                continue
            bloquear_dispositivo(
                dispositivo,
                senha,
                motivo
            )

        except Exception as erro:
            print(
                f"[ERRO BLOQUEIO] {dispositivo['mac']} | {erro}",
                flush=True
            )

    return novas_pendencias


def atualizar_heartbeat(disponiveis):
    arquivo = Path(__file__).resolve().parent / "heartbeat_monitor.json"
    temporario = arquivo.with_suffix(".tmp")
    try:
        temporario.write_text(json.dumps({
            "pid": os.getpid(),
            "instante": time.time(),
            "aps_disponiveis": sorted(disponiveis)
        }), encoding="utf-8")
        temporario.replace(arquivo)
    except OSError as erro:
        print(f"[ERRO HEARTBEAT] {erro}", flush=True)


def monitorar(senha):
    ausencias = {}
    pendencias = set()
    anteriores = set(APS)

    while True:
        try:
            dispositivos, disponiveis = consultar_dispositivos(senha)
            for ip in disponiveis - anteriores:
                print(f"[AP RECUPERADO] {APS[ip]}", flush=True)
            anteriores = disponiveis
            sessoes = listar_sessoes_abertas()

            ausencias = reconciliar(
                sessoes,
                dispositivos,
                ausencias,
                disponiveis
            )

            sessoes = listar_sessoes_abertas()

            pendencias = fiscalizar(
                dispositivos,
                sessoes,
                pendencias,
                senha
            )
            atualizar_heartbeat(disponiveis)

        except Exception as erro:
            ausencias.clear()
            pendencias.clear()

            print(
                f"[ERRO MONITOR] {erro}",
                flush=True
            )

        time.sleep(INTERVALO)


if __name__ == "__main__":
    exigir_producao()
    configurar_logs("monitor_radius")
    inicializar()

    print("Monitor RADIUS iniciado.")
    print(f"Modo simulacao: {MODO_SIMULACAO}")
    print(f"Intervalo: {INTERVALO} segundos")

    senha = keyring.get_password(
        "INTERVALO",
        USUARIO_SSH
    )

    if not senha:
        raise RuntimeError(
            "Credencial SSH nao encontrada"
        )

    try:
        monitorar(senha)

    except KeyboardInterrupt:
        print("\nMonitor encerrado.")
