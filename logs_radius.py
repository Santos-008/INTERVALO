
import sys
import logging

from pathlib import Path
from logging.handlers import RotatingFileHandler

PASTA_LOGS = Path(__file__).resolve().parent / "logs"


class SaidaLog:

    def __init__(self, logger, nivel, original):
        self.logger = logger
        self.nivel = nivel
        self.original = original

    def write(self, mensagem):
        if mensagem.strip():
            self.logger.log(
                self.nivel,
                mensagem.rstrip()
            )

        return self.original.write(mensagem)

    def flush(self):
        self.original.flush()


def configurar_logs(nome):
    PASTA_LOGS.mkdir(exist_ok=True)

    logger = logging.getLogger(nome)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    handler = RotatingFileHandler(
        PASTA_LOGS / f"{nome}.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8"
    )

    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s | %(levelname)s | %(message)s"
        )
    )

    logger.addHandler(handler)

    sys.stdout = SaidaLog(
        logger, logging.INFO, sys.stdout
    )

    sys.stderr = SaidaLog(
        logger, logging.ERROR, sys.stderr
    )
