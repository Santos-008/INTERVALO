import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from contextlib import closing

BASE = Path(__file__).resolve().parent
BANCO = BASE / "controle_radius.db"
BACKUPS = BASE / "backups"
RETENCAO_DIAS = 30


def realizar_backup():
    BACKUPS.mkdir(exist_ok=True)

    if not BANCO.is_file():
        raise FileNotFoundError("Banco de dados nao encontrado.")

    agora = datetime.now()
    nome = agora.strftime("controle_radius_%Y-%m-%d_%H-%M-%S.db")

    destino = BACKUPS / nome
    temporario = destino.with_suffix(".tmp")

    try:
        with closing(sqlite3.connect(BANCO.as_uri() + "?mode=ro", uri=True, timeout=10)) as origem:
            with closing(sqlite3.connect(temporario)) as copia:
                origem.backup(copia)

                integridade = copia.execute(
                    "PRAGMA integrity_check"
                ).fetchall()

                if integridade != [("ok",)]:
                    raise RuntimeError("Backup com falha de integridade.")

        temporario.replace(destino)

    except Exception:
        temporario.unlink(missing_ok=True)
        raise

    print(f"Backup concluido: {destino.name}")
    print("Integridade: OK")

    limite = agora - timedelta(days=RETENCAO_DIAS)

    for arquivo in BACKUPS.glob("controle_radius_*.db"):
        modificacao = datetime.fromtimestamp(
            arquivo.stat().st_mtime
        )

        if modificacao < limite:
            arquivo.unlink()
            print(f"Backup antigo removido: {arquivo.name}")


if __name__ == "__main__":
    realizar_backup()