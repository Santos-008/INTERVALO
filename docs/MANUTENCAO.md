# Manutenção, backups e recuperação

[Voltar ao README](../README.md) · [Instalação](INSTALACAO.md)

Procedimentos de referência para a edição pública. Execute recuperações primeiro em laboratório isolado; não são uma homologação de recuperação integral. Não use bancos demo em produção.

## Rotina operacional

| Frequência | Verificação |
|---|---|
| Diária | Painel, VM, FreeRADIUS, API, monitor, heartbeat, incidentes e backups dos dois hosts |
| Semanal | Sessões abertas anormais, divergências cadastrais, logs, espaço em disco |
| Mensal | Restauração isolada, cópia externa protegida, teste de autenticação e contabilização |
| Trimestral | Atualizações, permissões, certificados, chaves, firewall e política de retenção |

No Windows, na raiz do projeto:

```powershell
Get-ScheduledTask -TaskName 'FreeRADIUS - *'
Get-ScheduledTaskInfo -TaskName 'FreeRADIUS - Backup Diario'
Get-Content .\heartbeat_monitor.json
Get-ChildItem .\logs, .\backups
Get-NetTCPConnection -LocalPort 8765,8080 -State Listen
```

Na VM:

```bash
sudo systemctl status freeradius --no-pager
sudo systemctl list-timers backup-radius-diario.timer
sudo journalctl -u freeradius -n 100 --no-pager
sudo journalctl -u backup-radius-diario.service -n 50 --no-pager
sudo /usr/local/sbin/verificar-backup-radius
```

O verificador retorna JSON com estado e detalhe. Investigue atraso, integridade ou timer inativo. Um serviço oneshot de backup pode estar inativo após execução bem-sucedida. Logs Python rotativos têm limite de 5 MiB por arquivo e cinco arquivos anteriores por logger configurado. Logs e relatórios podem conter dados pessoais; restrinja acesso e não publique.

## Inventário de dados e cobertura

| Item | Cobertura existente |
|---|---|
| Windows `controle_radius.db` | Backup diário por `backup_radius.py`, manual pelo painel, retenção diária de 30 dias |
| Windows `painel_admin.db` | Não incluído no backup diário; preservar separadamente (hash, segredo de sessão, auditoria) |
| Windows `supervisor_radius.db` | Não incluído no backup diário; preservar separadamente se histórico necessário |
| Ubuntu `/var/lib/freeradius/sql/radius.db` | Backup diário online em `/var/backups/unify-radius/diarios`, retenção 30 dias; backups adicionais de gestão em `funcionarios` |
| Configurações, certificados, chaves SSH, keyring, tarefas e VM | Não incluídos nos backups SQLite; plano de recuperação separado |

O agendamento de referência é 23:55 em Brasília. Windows usa relógio local; Ubuntu usa timer com America/Sao_Paulo. Backups independentes não garantem consistência entre bancos. Preserve um conjunto coordenado em janela sem alterações administrativas. Defina RPO/RTO conforme necessidade; não há garantia de perda zero.

## Executar e verificar backups

Windows:

```powershell
.\.venv\Scripts\python.exe backup_radius.py
Get-ChildItem .\backups -Filter *.db | Sort-Object LastWriteTime -Descending
```

Ubuntu:

```bash
sudo systemctl start backup-radius-diario.service
sudo /usr/local/sbin/verificar-backup-radius
sudo ls -lt /var/backups/unify-radius/diarios
```

Para preservar bancos adicionais Windows, use a API de backup SQLite em vez de copiar bancos ativos. Exemplo manual na raiz, para uma pasta de recuperação protegida e vazia:

```powershell
@'
import sqlite3
from pathlib import Path
from contextlib import closing
from datetime import datetime
p = Path('recuperacao') / datetime.now().strftime('%Y%m%d-%H%M%S-%f')
p.mkdir(parents=True, exist_ok=False)
for nome in ('controle_radius.db', 'painel_admin.db', 'supervisor_radius.db'):
    origem = Path(nome).resolve()
    if not origem.is_file():
        raise FileNotFoundError(origem)
    with closing(sqlite3.connect(origem.as_uri() + '?mode=ro', uri=True)) as a:
        with closing(sqlite3.connect(p / nome)) as b:
            a.backup(b)
            if b.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                raise RuntimeError(nome)
    print(nome, 'OK')
'@ | .\.venv\Scripts\python.exe -
```

Este exemplo não é um novo recurso automático do projeto. Restrinja ACL antes de executar. Se falhar, considere o conjunto incompleto. Mantenha cópia externa criptografada, acesso restrito e retenção definida; os bancos RADIUS podem conter credenciais recuperáveis. Não confunda hash de arquivo com verificação de integridade SQLite.

## Recuperação isolada

1. Registre incidente, horário, versões e último backup íntegro. Impeça novas conexões de teste e alterações administrativas durante a recuperação.
2. Em VM e pasta separadas, sem acesso aos APs reais, valide cópias dos backups. No Windows, use Python; no Ubuntu, `sudo sqlite3 -readonly CAMINHO_DO_BACKUP 'PRAGMA integrity_check;'`. Resultado esperado: `ok`.
3. Compare esquema, contagens e estados cadastrais sem imprimir senhas. Preserve evidências do estado atual. Não restaure apenas um banco sem avaliar a divergência temporal.
4. Recrie configuração, permissões, certificados, chaves, known_hosts, keyring, rede e tarefas conforme instalação. Não copie credenciais para a demo.
5. Para substituir bancos, desabilite tarefas que possam reiniciar processos e encerre todos os escritores (API, monitor, painel, supervisor, backups e FreeRADIUS). Confirme ausência de processos/handles ativos. Preserve banco original e seus arquivos WAL/SHM juntos em diretório protegido; nunca apague sidecars de banco ativo. Só então copie o backup verificado para o nome esperado, sem misturar sidecars antigos com a cópia restaurada.
6. Na VM isolada, para o banco RADIUS restaurado, aplique proprietário `freerad:freerad` e modo `600`; confira diretório e configuração. Execute `sudo freeradius -XC` antes de iniciar. No Windows, confira ACL e configuração de produção. Se restaurar `painel_admin.db`, trate sessões antigas como potencialmente válidas e altere a senha administrativa após recuperação.
7. Inicie API, FreeRADIUS, painel e depois monitor/supervisor somente em rede de laboratório. Compare funcionários e estados com a consulta SSH de gestão (`acao: status` e `acao: consultar`), valide senha de teste, accounting, saldo e relatórios. Não altere radcheck diretamente para corrigir divergências sem procedimento específico revisado.
8. Execute a matriz de homologação da instalação. Registre perdas de dados, divergências e resultado. Só então planeje retorno à produção com autorização, rollback e reativação das tarefas.

Se não houver backup íntegro, não inicialize um banco vazio sobre o original. Preserve arquivos e procure recuperação especializada. A restauração integral da VM não é automatizada; snapshots não substituem backups independentes.

## Atualizações e rollback

Registre versões do Python, dependências, FreeRADIUS, Ubuntu, UniFi e firmware. Faça backup coordenado, teste alterações em cópia isolada, execute testes unitários e `freeradius -XC`. Valide hostapd após mudanças de firmware. Preserve código e configuração anteriores e restaure o conjunto compatível se necessário; não faça downgrade de banco sem verificar esquema. Renove certificados antes de expirar e distribua a CA confiável antes da troca. Rotacione segredos e chaves de forma coordenada.
