
import sqlite3
import time
import re
from pathlib import Path
from datetime import datetime, timedelta, timezone

BANCO = Path(__file__).resolve().parent / "controle_radius.db"

LIMITE_DIARIO = 90 * 60
RESERVA_SEGUNDOS = 30
FUSO_BRASIL = timezone(timedelta(hours=-3))


class ConexaoSQLite(sqlite3.Connection):

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(
                exc_type, exc_value, traceback
            )
        finally:
            self.close()


def conectar():
    return sqlite3.connect(
        BANCO,
        timeout=10,
        factory=ConexaoSQLite
    )


def normalizar_mac(mac):
    mac = mac.replace("-", ":").strip().lower()

    if not re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", mac):
        raise ValueError("MAC invalido")

    return mac


def inicializar():
    with conectar() as conexao:
        conexao.execute("PRAGMA journal_mode=WAL")
        conexao.execute("CREATE TABLE IF NOT EXISTS funcionarios (matricula TEXT PRIMARY KEY, nome TEXT NOT NULL, setor TEXT NOT NULL, usuario TEXT UNIQUE NOT NULL, ativo INTEGER NOT NULL DEFAULT 1, data_cadastro INTEGER NOT NULL)")

        conexao.execute("""
            CREATE TABLE IF NOT EXISTS sessoes_radius (
                id_sessao TEXT PRIMARY KEY,
                usuario TEXT NOT NULL,
                mac TEXT NOT NULL,
                nas_ip TEXT NOT NULL,
                inicio INTEGER NOT NULL,
                fim INTEGER,
                segundos INTEGER NOT NULL DEFAULT 0,
                ultima_atualizacao INTEGER NOT NULL,
                motivo_encerramento TEXT
            )
        """)

        colunas = {
            r[1] for r in conexao.execute(
                "PRAGMA table_info(sessoes_radius)"
            )
        }

        if "acct_session_id" not in colunas:
            conexao.execute(
                "ALTER TABLE sessoes_radius "
                "ADD COLUMN acct_session_id TEXT"
            )

        if "ultimo_visto_ap" not in colunas:
            conexao.execute(
                "ALTER TABLE sessoes_radius "
                "ADD COLUMN ultimo_visto_ap INTEGER"
            )

        conexao.execute("""
            CREATE INDEX IF NOT EXISTS idx_radius_usuario
            ON sessoes_radius (usuario, inicio)
        """)

        conexao.execute("""
            CREATE TABLE IF NOT EXISTS reservas_radius (
                usuario TEXT PRIMARY KEY,
                mac TEXT NOT NULL,
                expira INTEGER NOT NULL
            )
        """)


def registrar_evento(evento):

    def atributo(nome, padrao=None):
        valores = evento.get(nome, {}).get("value", [])
        return valores[0] if valores else padrao

    usuario = atributo("User-Name")
    id_sessao = atributo("Acct-Unique-Session-Id")
    acct_session_id = atributo("Acct-Session-Id")
    tipo = atributo("Acct-Status-Type")
    mac = atributo("Calling-Station-Id", "")
    nas_ip = atributo("NAS-IP-Address", "")
    ssid = atributo("Called-Station-Id", "")
    segundos = int(atributo("Acct-Session-Time", 0))
    motivo = atributo("Acct-Terminate-Cause")
    data_evento = atributo("Event-Timestamp")

    if not ssid.upper().endswith(":INTERVALO"):
        return

    if not usuario or not id_sessao or not data_evento:
        raise ValueError("Evento Accounting incompleto")

    if tipo not in ("Start", "Interim-Update", "Stop"):
        return

    if segundos < 0:
        raise ValueError("Tempo de sessao invalido")

    mac = normalizar_mac(mac)

    instante = int(
        datetime.strptime(
            data_evento,
            "%b %d %Y %H:%M:%S UTC"
        ).replace(tzinfo=timezone.utc).timestamp()
    )

    inicio = instante - segundos
    fim = instante if tipo == "Stop" else None

    with conectar() as conexao:
        conexao.execute("""
            INSERT INTO sessoes_radius (
                id_sessao,
                usuario,
                mac,
                nas_ip,
                inicio,
                fim,
                segundos,
                ultima_atualizacao,
                motivo_encerramento,
                acct_session_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

            ON CONFLICT(id_sessao) DO UPDATE SET

                inicio = MIN(
                    sessoes_radius.inicio,
                    excluded.inicio
                ),

                fim = CASE
                    WHEN sessoes_radius.motivo_encerramento = 'Reconciliacao'
                         AND excluded.fim IS NOT NULL THEN excluded.fim
                    WHEN sessoes_radius.motivo_encerramento = 'Reconciliacao'
                         AND excluded.ultima_atualizacao > sessoes_radius.fim THEN NULL
                    ELSE COALESCE(sessoes_radius.fim, excluded.fim)
                END,

                segundos = CASE
                    WHEN sessoes_radius.motivo_encerramento = 'Reconciliacao'
                         AND excluded.fim IS NOT NULL THEN excluded.segundos
                    ELSE MAX(sessoes_radius.segundos, excluded.segundos)
                END,

                ultima_atualizacao = MAX(
                    sessoes_radius.ultima_atualizacao,
                    excluded.ultima_atualizacao
                ),

                acct_session_id = COALESCE(
                    sessoes_radius.acct_session_id,
                    excluded.acct_session_id
                ),

                motivo_encerramento = CASE
                    WHEN sessoes_radius.motivo_encerramento = 'Reconciliacao'
                         AND excluded.fim IS NOT NULL THEN COALESCE(
                             excluded.motivo_encerramento,
                             'Accounting-Stop'
                         )
                    WHEN sessoes_radius.motivo_encerramento = 'Reconciliacao'
                         AND excluded.ultima_atualizacao > sessoes_radius.fim THEN NULL
                    ELSE COALESCE(
                        sessoes_radius.motivo_encerramento,
                        excluded.motivo_encerramento
                    )
                END
        """, (
            id_sessao,
            usuario,
            mac,
            nas_ip,
            inicio,
            fim,
            segundos,
            instante,
            motivo,
            acct_session_id
        ))

        if tipo in ("Start", "Interim-Update"):
            ativa = conexao.execute("""
                SELECT 1
                FROM sessoes_radius
                WHERE id_sessao = ?
                  AND fim IS NULL
            """, (id_sessao,)).fetchone()

            if ativa:
                conexao.execute("""
                    DELETE FROM reservas_radius
                    WHERE usuario = ?
                      AND mac = ?
                """, (usuario, mac))

    print(
        f"[ACCOUNTING] {usuario} | {tipo} | "
        f"{segundos}s | {id_sessao}",
        flush=True
    )


def inicio_dia():
    agora = datetime.now(FUSO_BRASIL)

    meia_noite = agora.replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0
    )

    return int(meia_noite.timestamp())


def calcular_consumo(conexao, usuario):
    agora = int(time.time())
    inicio_hoje = inicio_dia()

    sessoes = conexao.execute("""
        SELECT inicio, fim
        FROM sessoes_radius
        WHERE usuario = ?
          AND (fim IS NULL OR fim > ?)
          AND inicio < ?
        ORDER BY inicio
    """, (
        usuario,
        inicio_hoje,
        agora
    )).fetchall()

    intervalos = []

    for inicio, fim in sessoes:
        inicio = max(inicio, inicio_hoje)
        fim = min(fim if fim is not None else agora, agora)

        if fim <= inicio:
            continue

        if intervalos and inicio <= intervalos[-1][1]:
            intervalos[-1][1] = max(
                intervalos[-1][1],
                fim
            )
        else:
            intervalos.append([inicio, fim])

    return sum(
        fim - inicio
        for inicio, fim in intervalos
    )


def tempo_consumido(usuario):
    with conectar() as conexao:
        return calcular_consumo(conexao, usuario)


def saldo_disponivel(usuario):
    return max(
        0,
        LIMITE_DIARIO - tempo_consumido(usuario)
    )


def funcionario_inativo(usuario, conexao=None):
    if conexao is None:
        with conectar() as c:
            return funcionario_inativo(usuario, c)
    registro = conexao.execute(
        "SELECT ativo FROM funcionarios WHERE usuario=?", (usuario,)
    ).fetchone()
    return registro is not None and not bool(registro[0])


def autorizar_conexao(usuario, mac):
    mac = normalizar_mac(mac)

    conexao = conectar()

    try:
        conexao.execute("BEGIN IMMEDIATE")

        if funcionario_inativo(usuario, conexao):
            conexao.commit()
            return 0, "Funcionario inativo"

        agora = int(time.time())

        conexao.execute("""
            DELETE FROM reservas_radius
            WHERE expira <= ?
        """, (agora,))

        saldo = max(
            0,
            LIMITE_DIARIO - calcular_consumo(conexao, usuario)
        )

        if saldo <= 0:
            conexao.commit()
            return 0, "Saldo esgotado"

        sessoes = conexao.execute("""
            SELECT DISTINCT mac
            FROM sessoes_radius
            WHERE usuario = ?
              AND fim IS NULL
        """, (usuario,)).fetchall()

        for (mac_ativo,) in sessoes:
            if normalizar_mac(mac_ativo) != mac:
                conexao.commit()
                return 0, "Outro dispositivo conectado"

        reserva = conexao.execute("""
            SELECT mac
            FROM reservas_radius
            WHERE usuario = ?
        """, (usuario,)).fetchone()

        if reserva and reserva[0] != mac:
            conexao.commit()
            return 0, "Outra autenticacao em andamento"

        conexao.execute("""
            INSERT INTO reservas_radius (
                usuario,
                mac,
                expira
            )
            VALUES (?, ?, ?)

            ON CONFLICT(usuario) DO UPDATE SET
                mac = excluded.mac,
                expira = excluded.expira
        """, (
            usuario,
            mac,
            agora + RESERVA_SEGUNDOS
        ))

        conexao.commit()

        return saldo, "Autorizado"

    except Exception:
        conexao.rollback()
        raise

    finally:
        conexao.close()


def listar_sessoes_abertas():
    with conectar() as c:
        return c.execute("""
            SELECT id_sessao, usuario, mac, nas_ip, inicio,
                   ultima_atualizacao, acct_session_id,
                   ultimo_visto_ap
            FROM sessoes_radius
            WHERE fim IS NULL
        """).fetchall()


def marcar_presenca(id_sessao, instante):
    with conectar() as c:
        c.execute("""
            UPDATE sessoes_radius
            SET ultimo_visto_ap = ?
            WHERE id_sessao = ?
              AND fim IS NULL
        """, (instante, id_sessao))


def encerrar_sessao_inconsistente(
    id_sessao,
    instante,
    ultima_atualizacao,
    ultimo_visto
):
    with conectar() as c:
        r = c.execute("""
            UPDATE sessoes_radius
            SET fim = MAX(inicio, ?),
                segundos = MAX(0, ? - inicio),
                motivo_encerramento = 'Reconciliacao'
            WHERE id_sessao = ?
              AND fim IS NULL
              AND ultima_atualizacao = ?
              AND ultimo_visto_ap IS ?
        """, (
            instante,
            instante,
            id_sessao,
            ultima_atualizacao,
            ultimo_visto
        ))

        return r.rowcount > 0


if __name__ == "__main__":
    inicializar()

    usuario = "teste01"

    print("Banco de dados RADIUS inicializado.")
    print(f"Usuario: {usuario}")
    print(f"Consumido: {tempo_consumido(usuario)} segundos")
    print(f"Saldo: {saldo_disponivel(usuario)} segundos")
