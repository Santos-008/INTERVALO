
import sqlite3
from pathlib import Path
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from banco_radius import (
    calcular_consumo,
    inicio_dia,
    LIMITE_DIARIO,
    FUSO_BRASIL
)

BASE = Path(__file__).resolve().parent
BANCO = BASE / "controle_radius.db"
RELATORIOS = BASE / "relatorios"


def formatar_tempo(segundos):
    horas, resto = divmod(int(segundos), 3600)
    minutos, segundos = divmod(resto, 60)

    return f"{horas:02d}:{minutos:02d}:{segundos:02d}"


def consultar_funcionarios():
    conexao = sqlite3.connect(
        BANCO.as_uri() + "?mode=ro",
        uri=True,
        timeout=10
    )

    relatorio = []

    try:
        conexao.execute("BEGIN")

        funcionarios = conexao.execute("""
            SELECT nome, usuario, setor
            FROM funcionarios
            WHERE ativo = 1
            ORDER BY nome
        """).fetchall()

        for nome, usuario, setor in funcionarios:

            utilizado = calcular_consumo(conexao, usuario)

            saldo = max(0, LIMITE_DIARIO - utilizado)

            percentual = utilizado / LIMITE_DIARIO

            sessoes = conexao.execute("""
                SELECT COUNT(*)
                FROM sessoes_radius
                WHERE usuario = ?
                  AND inicio >= ?
            """, (usuario, inicio_dia())).fetchone()[0]

            conectado = conexao.execute("""
                SELECT COUNT(*)
                FROM sessoes_radius
                WHERE usuario = ?
                  AND fim IS NULL
            """, (usuario,)).fetchone()[0]

            if saldo == 0:
                situacao = "ESGOTADO"
            elif utilizado == 0:
                situacao = "NAO UTILIZADO"
            else:
                situacao = "DISPONIVEL"

            relatorio.append({
                "nome": nome,
                "usuario": usuario,
                "setor": setor,
                "utilizado": utilizado,
                "saldo": saldo,
                "percentual": percentual,
                "sessoes": sessoes,
                "conexao": "ABERTA" if conectado else "ENCERRADA",
                "situacao": situacao
            })

    finally:
        conexao.close()

    return relatorio


def exibir_relatorio(dados):
    print("=" * 90)
    print("RELATORIO DIARIO - REDE INTERVALO")
    print(datetime.now(FUSO_BRASIL).strftime("%d/%m/%Y %H:%M:%S"))
    print("=" * 90)

    for f in dados:
        print(
            f"{f['usuario']:<28} | "
            f"Uso: {formatar_tempo(f['utilizado'])} | "
            f"Saldo: {formatar_tempo(f['saldo'])} | "
            f"{f['situacao']}"
        )

    utilizados = sum(
        f["utilizado"] > 0 for f in dados
    )

    esgotados = sum(
        f["saldo"] == 0 for f in dados
    )

    conectados = sum(
        f["conexao"] == "ABERTA" for f in dados
    )

    print("=" * 90)
    print(f"Funcionarios ativos: {len(dados)}")
    print(f"Utilizaram a rede hoje: {utilizados}")
    print(f"Sem utilizacao hoje: {len(dados) - utilizados}")
    print(f"Com sessao aberta: {conectados}")
    print(f"Saldo esgotado: {esgotados}")
    print("=" * 90)


def exportar_excel(dados):
    RELATORIOS.mkdir(exist_ok=True)

    agora = datetime.now(FUSO_BRASIL)

    destino = RELATORIOS / (
        agora.strftime("utilizacao_%Y-%m-%d_%H-%M-%S")
        + ".xlsx"
    )

    arquivo = Workbook()
    aba = arquivo.active
    aba.title = "Utilizacao diaria"

    aba.append([
        "Nome",
        "Usuario",
        "Setor",
        "Tempo utilizado",
        "Saldo restante",
        "Percentual utilizado",
        "Sessoes iniciadas",
        "Sessao registrada",
        "Situacao"
    ])

    for f in dados:
        aba.append([
            f["nome"],
            f["usuario"],
            f["setor"],
            f["utilizado"] / 86400,
            f["saldo"] / 86400,
            f["percentual"],
            f["sessoes"],
            f["conexao"],
            f["situacao"]
        ])

        linha = aba.max_row

        for coluna in (1, 2, 3):
            aba.cell(linha, coluna).data_type = "s"

        aba.cell(linha, 4).number_format = "[hh]:mm:ss"
        aba.cell(linha, 5).number_format = "[hh]:mm:ss"
        aba.cell(linha, 6).number_format = "0.0%"

        cores = {
            "ESGOTADO": "F4CCCC",
            "DISPONIVEL": "D9EAD3",
            "NAO UTILIZADO": "EEEEEE"
        }

        aba.cell(linha, 9).fill = PatternFill(
            "solid",
            fgColor=cores[f["situacao"]]
        )

    for celula in aba[1]:
        celula.fill = PatternFill(
            "solid",
            fgColor="1F4E78"
        )

        celula.font = Font(
            bold=True,
            color="FFFFFF"
        )

        celula.alignment = Alignment(
            horizontal="center"
        )

    larguras = [40, 28, 25, 20, 20, 24, 20, 22, 22]

    for coluna, largura in enumerate(larguras, start=1):
        aba.column_dimensions[
            get_column_letter(coluna)
        ].width = largura

    aba.freeze_panes = "D2"
    aba.auto_filter.ref = aba.dimensions

    arquivo.save(destino)
    arquivo.close()

    print(f"\nRelatorio exportado: {destino}")


if __name__ == "__main__":
    dados = consultar_funcionarios()
    exibir_relatorio(dados)
    exportar_excel(dados)
