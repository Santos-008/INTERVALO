# INTERVALO — Public Edition v1.0

Controle de acesso e tempo de utilização de Wi-Fi corporativo por identidade, com Python, FreeRADIUS, SQLite e UniFi. Projeto desenvolvido com assistência de IA generativa a partir de uma necessidade real de operação empresarial. Esta edição é uma adaptação independente da versão interna 1.0, sem dados da organização original.

**Demonstração local validada · Python 3.13 / Windows · 3 testes unitários aprovados na revisão pública**

[Executar demonstração](#demonstração-local-sem-unifi-ou-ubuntu) · [Arquitetura](#arquitetura) · [Instalação real](docs/INSTALACAO.md) · [Testes](#testes) · [Manutenção](docs/MANUTENCAO.md)

![Visão geral do painel demonstrativo](docs/imagens/dashboard.png)

## Problema e solução

Uma rede de descanso precisa oferecer internet sem expor a infraestrutura corporativa e sem permitir uso ilimitado. O INTERVALO atribui 90 minutos diários por identidade, contabiliza sessões, restringe dispositivos simultâneos e oferece uma interface administrativa para acompanhar a operação. O desenvolvimento envolveu levantamento de requisitos, geração e revisão iterativa de código com IA, integração, diagnóstico, testes e implantação. A IA foi ferramenta de desenvolvimento, não um componente necessário para executar o sistema.

## Funcionalidades

- WPA2-Enterprise com PEAP/MSCHAPv2 e FreeRADIUS externo.
- Saldo diário de 90 minutos (dia contábil UTC-3), união de intervalos sobrepostos e reservas de 30 segundos para reduzir corridas de autenticação.
- Accounting Start, Interim-Update e Stop; reconciliação de sessões ausentes em ciclos consecutivos.
- Monitor SSH dos APs, identificação de estações autorizadas e desconexão via hostapd; tratamento de cache PMKSA.
- Painel Flask/Waitress com login, proteção CSRF, limitação de tentativas, cadastro, edição, ativação, desativação e redefinição de senha.
- Relatórios históricos, exportação Excel, auditoria administrativa, incidentes e reconhecimento de alertas.
- Supervisor de infraestrutura, heartbeat, backups SQLite online e retenção de 30 dias.

## Arquitetura

```mermaid
flowchart LR
 C[Cliente Wi-Fi] --> A[AP UniFi]
 A -->|UDP 1812 e 1813| R[FreeRADIUS Ubuntu]
 R --> Q[(SQLite credenciais)]
 R -->|REST saldo e accounting| P[API Python Windows]
 P --> D[(SQLite sessões)]
 M[Monitor Python] -->|SSH hostapd| A
 M --> D
 W[Painel Flask] --> D
 W -->|SSH restrito| R
 S[Supervisor] --> H[(SQLite status e incidentes)]
 H --> W
 D --> B[Backup local]
```

A autenticação valida primeiro as credenciais no RADIUS. O inner-tunnel consulta `/saldo` e exige Session-Timeout positivo. O accounting encaminha eventos JSON para `/accounting`. O monitor verifica associações reais a cada ciclo de aproximadamente 15 segundos, reconcilia registros e solicita desconexões quando necessário. O painel administra credenciais por um comando SSH restrito, com compensação de falhas entre os bancos. Não há transação distribuída atômica.

## Demonstração local (sem UniFi ou Ubuntu)

Requisitos: Python 3.12 ou superior recomendado, pip e navegador. Baixe o ZIP pelo menu **Code → Download ZIP** do repositório, extraia e abra o PowerShell na pasta que contém `requirements.txt`. Alternativamente, copie a URL HTTPS exibida em **Code** e execute `git clone URL_DO_REPOSITORIO` (substitua o marcador), depois entre na pasta clonada. Em uma pasta nova, execute:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe painel/app.py
```

Se `py` não estiver disponível, utilize `python -m venv .venv` com Python instalado e configurado no PATH.

Linux/macOS: utilize `python3 -m venv .venv` e substitua `.\.venv\Scripts\python.exe` por `.venv/bin/python` (compatibilidade do painel ainda não validada nessas plataformas). Não crie `config.local.json` para a demonstração. Na primeira execução, escolha uma senha administrativa de pelo menos 12 caracteres e confirme. Abra http://127.0.0.1:8080 e entre como `admin`.

Em uma instalação demonstrativa nova, são gerados 30 funcionários fictícios (27 ativos e 3 inativos), sessões históricas de sete dias e estados de infraestrutura explicitamente simulados. O cenário inicial apresentado nas capturas inclui quatro sessões abertas, três usuários com saldo esgotado e três incidentes (um ativo e dois resolvidos). Os valores de consumo variam com o tempo e as operações realizadas. É possível explorar relatórios e operações administrativas simuladas. Não existe autenticação Wi-Fi real, nem desconexão física, nem monitoramento real nesse modo. Não execute os serviços externos em modo demo. Para recomeçar, use uma nova cópia limpa. Nunca reutilize bancos de demonstração em produção.

## Interface administrativa

Capturas da Public Edition com dados fictícios, sem ocultação artificial de elementos. Os indicadores de infraestrutura são simulados. As capturas foram realizadas em momentos distintos, portanto os contadores podem variar.

### Visão geral

Indicadores diários, distribuição do consumo dos funcionários ativos e acompanhamento das sessões abertas.

A visão geral dos indicadores está na imagem de abertura deste README.

**Distribuição de consumo e sessões abertas**

![Distribuição de consumo e sessões abertas](docs/imagens/dashboard-sessoes.png)

### Funcionários

Cadastro, pesquisa, filtros, saldo individual e gestão de contas.

**Gestão de funcionários**

![Gestão de funcionários](docs/imagens/funcionarios.png)

### Relatórios

Consulta por período, setor e funcionário, exportação Excel, gráfico diário e consumo individual.

**Indicadores e filtros**

![Indicadores e filtros](docs/imagens/relatorios.png)

**Consumo por dia**

![Consumo por dia](docs/imagens/consumo-diario.png)

**Consumo individual**

![Consumo individual](docs/imagens/consumo-individual.png)

### Infraestrutura

Recursos do servidor, serviços, equipamentos e interface de consulta de logs. Os estados e métricas exibidos são simulados.

**Recursos do servidor**

![Recursos do servidor](docs/imagens/infraestrutura.png)

**Serviços e equipamentos**

![Serviços e equipamentos](docs/imagens/servicos.png)

**Consulta de logs**

![Consulta de logs](docs/imagens/servicos-logs.png)

### Alertas

Central de incidentes, filtros, reconhecimento e exportação. O cenário mostra um incidente ativo e dois resolvidos.

**Central de alertas**

![Central de alertas](docs/imagens/alertas.png)

### Configurações e auditoria

Limites, periodicidade, backup manual, alteração de senha administrativa e histórico de operações. A auditoria está vazia nesta captura inicial.

**Configurações do sistema**

![Configurações do sistema](docs/imagens/configuracoes.png)

**Senha administrativa e auditoria**

![Senha administrativa e auditoria](docs/imagens/auditoria.png)

## Instalação real

Consulte [o guia de implantação](docs/INSTALACAO.md). A configuração requer Windows com Python, VirtualBox, OpenSSH e uma VM Ubuntu 24.04 LTS com FreeRADIUS 3.2.x, módulo REST e SQLite; APs UniFi com SSH e hostapd compatíveis, controladora UniFi e uma rede isolada. A arquitetura de referência utiliza dois APs dual-band, VM com 2 GB de RAM, 1 vCPU e 20 GB de disco; dimensione para sua carga. Não é um instalador universal. A edição pública precisa de homologação própria.

## Organização

```text
INTERVALO/
  api_radius.py          API de autorização e accounting
  banco_radius.py        esquema, sessões, saldo e reservas
  monitor_radius.py      fiscalização e reconciliação via SSH
  supervisor_radius.py   verificações e incidentes
  backup_radius.py       backup local de sessões
  relatorio_radius.py    relatório diário Excel
  logs_radius.py         logs rotativos
  config.py              carregamento da configuração
  config.example.json    modelo sem credenciais
  demo.py                dados e gestão simulados
  painel/                Flask, HTML, CSS e JavaScript
  freeradius/            modelos e scripts Ubuntu
  docs/                  guia de instalação e capturas demonstrativas
  tests/                 testes unitários
  requirements.txt       dependências
  .gitignore             exclusões de dados locais
```

Os bancos são criados localmente: `controle_radius.db` contém funcionários, sessões e reservas; `painel_admin.db` contém hash administrativo, segredo de sessão, tentativas e auditoria; `supervisor_radius.db` contém estados e eventos. O banco Ubuntu contém radcheck/radreply e demais tabelas do esquema SQL nativo. Não confunda os bancos. Nenhum banco original acompanha este repositório.

## Testes

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -W error::ResourceWarning -m unittest discover -s tests -v
```

Os testes unitários cobrem saldo inicial, conta inativa e reserva por MAC. Em 03/12/2026, a edição pública foi validada localmente no Windows com Python 3.13:

| Verificação | Resultado |
| --- | --- |
| Instalação e compatibilidade das dependências | Aprovada |
| Checklist funcional demonstrativo | 16/16 aprovados pelo operador |
| Testes unitários de banco | 3/3 aprovados após correção do fechamento de conexões SQLite |
| Dashboard após a correção | Aprovado |
| Cenário demonstrativo ampliado (04/12/2026) | 8/8 verificações aprovadas pelo operador |
| Reexecução dos testes unitários após ampliação (04/12/2026, Linux) | 3/3 aprovados |
| Integração externa da edição pública | Não homologada |

A versão interna foi homologada em infraestrutura real. A demonstração pública não comprova a integração externa. A auditoria por padrões conhecidos e a revisão dos arquivos candidatos ao Git não equivalem a uma garantia absoluta de ausência de segredos.

## Documentação

- [Instalação e homologação](docs/INSTALACAO.md)
- [Manutenção, backups e recuperação](docs/MANUTENCAO.md)
- [Diagnóstico de problemas](docs/TROUBLESHOOTING.md)
- [Política de segurança](SECURITY.md)
- [Histórico de versões](CHANGELOG.md)

## Segurança e manutenção

Não publique `config.local.json`, bancos, logs, chaves SSH, certificados privados ou relatórios. O segredo compartilhado RADIUS deve ser forte e distinto por AP quando a controladora permitir; caso contrário, use um segredo exclusivo do perfil e restrinja os clientes por IP; a senha SSH é armazenada no keyring do sistema. Use senhas individuais fortes, nunca matrícula. PEAP/MSCHAPv2 requer proteção rigorosa das credenciais recuperáveis no RADIUS e validação do certificado pelos clientes. A API HTTP usa restrição de IP, não autenticação criptográfica: mantenha-a em segmento host-only protegido. Painel local apenas; acesso remoto exige TLS e revisão de segurança. Não exponha portas administrativas à internet.

Verifique diariamente estados e backups, semanalmente incidentes e sessões, mensalmente restauração isolada e trimestralmente permissões e atualizações. Backups locais não protegem contra perda física; mantenha cópias externas protegidas conforme sua política. Não exclua WAL/SHM nem substitua bancos ativos.

## Limitações

Bloqueio não instantâneo: depende do polling, SSH, AP e accounting. A perda de conectividade com AP pode atrasar fiscalização. O monitor espera duas interfaces do SSID por AP e comandos hostapd específicos; firmware diferente pode exigir adaptação. O isolamento de VLAN e filtros de conteúdo são configurados na UniFi, não implementados pelo Python. O supervisor Windows depende de nomes de tarefas e VirtualBox. Horários são fixos em UTC-3/23:55 Brasília. Não há garantia de alta disponibilidade, consistência distribuída ou recuperação integral automatizada. O modo demo não substitui testes reais.

## Autoria e licença

Projeto de iniciativa própria, desenvolvido por um profissional de suporte interno de TI para auxiliar a operação e o controle de um ambiente empresarial. O trabalho foi conduzido com assistência de IA generativa, incluindo levantamento de requisitos, integração, diagnóstico, testes e implantação. A publicação desta edição descaracterizada foi autorizada.

A disponibilidade pública do código não implica domínio público nem concessão automática de licença de código aberto. A licença de distribuição ainda não foi definida. Componentes e modelos derivados de terceiros permanecem sujeitos às respectivas licenças; a revisão de proveniência dos modelos FreeRADIUS deve ser concluída antes da distribuição.
