# Implantação em infraestrutura própria

Use uma cópia limpa, separada da demonstração. Faça tudo primeiro em laboratório. Os modelos foram derivados da configuração interna, mas não foram executados em um FreeRADIUS nesta revisão. Não substitua configurações de um servidor existente sem backup e revisão de diferenças.

## Pré-requisitos e preparação

- Windows 11, Python 3.12+ (referência validada: 3.13), pip, OpenSSH Client, VirtualBox e acesso administrativo.
- VM Ubuntu 24.04 LTS, referência de 1 vCPU, 2 GB RAM e 20 GB de disco; ajuste conforme carga e retenção. FreeRADIUS 3.2.x, REST, driver SQLite, OpenSSH Server, Python 3 e OpenSSL.
- Controladora UniFi, APs dual-band com SSH e hostapd compatíveis, VLAN, DHCP, roteamento e firewall configuráveis.
- Acesso de manutenção independente da rede de descanso, contas de teste, política de certificados e autorização para mudanças.

Use uma cópia limpa do repositório. Os comandos Windows são PowerShell na raiz do projeto; os comandos Linux são executados na VM. Substitua todos os marcadores por valores do seu laboratório. Não use endereços ou segredos de terceiros.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
Copy-Item config.example.json config.local.json
```

Edite o JSON antes de iniciar qualquer serviço. Verifique `ssh -V`, a disponibilidade do VBoxManage e o nome da VM. Use a mesma conta Windows para preparar as chaves, keyring e tarefas. Não utilize bancos gerados pela demo.

## 1. Rede e configuração Windows

Crie uma VM Ubuntu 24.04 LTS com adaptador bridged para receber RADIUS dos APs e adaptador host-only para comunicação privada com Windows. Reserve o IP corporativo da VM; configure IPs host-only fixos, sem gateway nessa interface. Sincronize relógios; Ubuntu em UTC e Windows em Brasília. Crie `config.local.json` copiando `config.example.json`. Preencha IP host-only Windows (`api_host`), IP host-only Ubuntu (`radius_host`), usuário SSH Ubuntu, usuário SSH dos APs, IPs dos APs, nome da VM e caminho VBoxManage. Mantenha `modo` como `producao`. O SSID deve ser exatamente INTERVALO. Se alterar a porta API, altere também o módulo REST e firewall.

Instale Python e dependências conforme README. Restrinja ACL da pasta ao usuário de serviço, administradores e SYSTEM. Configure firewall Windows para permitir TCP 8765 somente do IP host-only Ubuntu, na interface host-only e no IP da API. Não exponha 8080.

## 2. Ubuntu / FreeRADIUS

```bash
sudo apt update
sudo apt install freeradius freeradius-rest freeradius-utils openssh-server ufw sqlite3 openssl python3 curl
sudo install -d -o freerad -g freerad -m 750 /var/lib/freeradius/sql
sudo install -d -m 700 /var/backups/unify-radius/diarios /var/backups/unify-radius/funcionarios
```

Confirme `rlm_sql_sqlite.so` em `/usr/lib/freeradius/`. Se ausente, instale o pacote que fornece o driver na sua distribuição. Em uma instalação nova, inicialize o banco uma única vez:

```bash
sudo -u freerad sqlite3 /var/lib/freeradius/sql/radius.db < /etc/freeradius/3.0/mods-config/sql/main/sqlite/schema.sql
sudo chmod 600 /var/lib/freeradius/sql/radius.db
```

Copie a pasta `freeradius/` pública para uma área de trabalho da VM. Compare `mods-available/sql`, `mods-available/eap`, `sites-available/default`, `sites-available/inner-tunnel` com os arquivos da versão instalada. Use os modelos fornecidos em servidor dedicado; mantenha os symlinks em `mods-enabled` e `sites-enabled`. Edite `controle_wifi` substituindo IP_DA_API e porta pelo endereço host-only Windows. Os links abaixo podem ser preparados antes da instalação dos modelos na subseção seguinte:

```bash
sudo ln -s ../mods-available/sql /etc/freeradius/3.0/mods-enabled/sql
sudo ln -s ../mods-available/controle_wifi /etc/freeradius/3.0/mods-enabled/controle_wifi
```

Se já existirem, confira o destino em vez de sobrescrever. Configure clients.conf com o modelo `clients.conf.example`, IP real de origem de cada AP e segredo aleatório distinto por AP quando suportado pelo perfil UniFi; caso contrário, segredo exclusivo do perfil, idêntico nos clientes correspondentes. O endereço corporativo da VM é o destino RADIUS, não o host-only. Restrinja arquivos sensíveis a root/freerad conforme necessário. Gere CA e certificado servidor próprios, com SAN correspondente ao nome escolhido, chave privada protegida e senha configurada em `mods-available/eap` (substitua SUA_SENHA_DA_CHAVE_AQUI). Use os procedimentos de PKI da sua organização; não reutilize certificados de exemplo em produção. Distribua a CA e configure clientes para validar CA e nome do servidor. Verifique validade e renovação.

### Instalação dos modelos (servidor dedicado)

Na pasta `freeradius/` copiada para a VM, preserve a configuração original e compare os modelos com os arquivos instalados. Pare o serviço somente em laboratório ou janela autorizada.

```bash
sudo systemctl stop freeradius
sudo cp -a /etc/freeradius/3.0 "/root/freeradius-antes-$(date +%Y%m%d-%H%M%S)"
for f in mods-available/sql mods-available/eap sites-available/default sites-available/inner-tunnel; do
  sudo diff -u "/etc/freeradius/3.0/$f" "$f"
done
```

Após revisar as diferenças, editar os placeholders e confirmar a compatibilidade, instale os modelos:

```bash
for f in mods-available/sql mods-available/eap sites-available/default sites-available/inner-tunnel; do
  sudo install -o root -g freerad -m 640 "$f" "/etc/freeradius/3.0/$f"
done
sudo install -o root -g freerad -m 640 controle_wifi /etc/freeradius/3.0/mods-available/controle_wifi
sudo install -o root -g freerad -m 640 clients.conf.example /etc/freeradius/3.0/clients.conf
sudo ls -l /etc/freeradius/3.0/{mods-enabled,sites-enabled}
```

O comando de instalação de clients.conf substitui a lista de clientes: use apenas em servidor dedicado, após editar o modelo. Preserve clientes necessários se houver. Confira os links SQL, controle_wifi, EAP, default e inner-tunnel; crie somente os ausentes conforme o padrão de links relativos mostrado acima. Verifique o driver com `find /usr/lib -name rlm_sql_sqlite.so` e confirme os caminhos do esquema. Não reinicialize um banco existente.

### Certificados: exemplo para laboratório com CA própria

Em produção siga a PKI da organização. Gere a CA em ambiente protegido, preferencialmente fora do servidor RADIUS. O exemplo abaixo é um procedimento proposto, não homologado nesta edição. Use um nome DNS sob seu controle no lugar de `radius.example.test`. OpenSSL solicitará senhas interativamente.

```bash
umask 077
mkdir -p ~/intervalo-pki
cd ~/intervalo-pki
openssl genrsa -aes256 -out ca.key 4096
openssl req -new -x509 -sha256 -days 3650 -key ca.key -out ca.pem -subj '/CN=INTERVALO Lab CA' -addext 'basicConstraints=critical,CA:TRUE' -addext 'keyUsage=critical,keyCertSign,cRLSign'
openssl genrsa -aes256 -out server.key 3072
openssl req -new -key server.key -out server.csr -subj '/CN=radius.example.test'
cat > server.ext <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=DNS:radius.example.test
EOF
openssl x509 -req -in server.csr -CA ca.pem -CAkey ca.key -CAcreateserial -out server.crt -days 365 -sha256 -extfile server.ext
openssl verify -CAfile ca.pem server.crt
sudo install -o root -g freerad -m 640 server.key server.crt ca.pem /etc/freeradius/3.0/certs/
```

Confirme que `${certdir}` e `${cadir}` apontam para os destinos usados. Configure a senha da chave do servidor no módulo EAP protegido; não coloque a senha em comandos ou no Git. Guarde a chave da CA separadamente e nunca a distribua aos clientes. Distribua somente a CA pública por canal confiável, configure PEAP/MSCHAPv2 e validação do nome DNS do certificado. Não aceite certificados desconhecidos. Confira expiração com `openssl x509 -in server.crt -noout -dates` e planeje renovação. Revise a confiança do diretório CA para não aceitar certificados de laboratório indevidos.

## 3. Scripts Linux e SSH restrito

A partir da pasta de modelos, instale:

```bash
sudo install -o root -g root -m 750 gerenciar-radius backup-radius-diario verificar-backup-radius /usr/local/sbin/
sudo install -o root -g root -m 644 backup-radius-diario.service backup-radius-diario.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now backup-radius-diario.timer
```

Crie usuário administrativo dedicado (exemplo `adminradius`), com acesso de manutenção separado. Exemplo para uma conta nova:

```bash
sudo adduser --disabled-password --gecos "" adminradius
sudo install -d -o adminradius -g adminradius -m 700 /home/adminradius/.ssh
sudo touch /home/adminradius/.ssh/authorized_keys
sudo chown adminradius:adminradius /home/adminradius/.ssh/authorized_keys
sudo chmod 600 /home/adminradius/.ssh/authorized_keys
sudoedit /home/adminradius/.ssh/authorized_keys
```

Não conceda sudo geral à conta de integração. Confira que a política SSH permite autenticação por chave para essa conta. No Windows, sob a conta que executará as tarefas, gere três chaves ed25519 distintas na raiz do projeto:

```powershell
ssh-keygen -t ed25519 -f gerenciamento_ssh
ssh-keygen -t ed25519 -f supervisor_ssh
ssh-keygen -t ed25519 -f backup_supervisor_ssh
```

Para execução automática, use chaves sem passphrase apenas com ACL restrita e comandos forçados. No Ubuntu, instale as três chaves públicas em `~/.ssh/authorized_keys`, uma por linha, com os prefixos respectivos (substitua IP_WINDOWS e acrescente a chave pública inteira após o espaço):

```text
restrict,from="IP_WINDOWS",command="/usr/bin/sudo -n /usr/local/sbin/gerenciar-radius" CHAVE_PUBLICA_GESTAO
restrict,from="IP_WINDOWS",command="/usr/bin/systemctl is-active freeradius" CHAVE_PUBLICA_SUPERVISOR
restrict,from="IP_WINDOWS",command="/usr/bin/sudo -n /usr/local/sbin/verificar-backup-radius" CHAVE_PUBLICA_BACKUP
```

Use chmod 700 em .ssh e 600 em authorized_keys. Com `sudo visudo -f /etc/sudoers.d/intervalo`, adicione (ajuste usuário):

```text
adminradius ALL=(root) NOPASSWD: /usr/local/sbin/gerenciar-radius ""
adminradius ALL=(root) NOPASSWD: /usr/local/sbin/verificar-backup-radius ""
```

Valide `sudo visudo -c`. Verifique fingerprints do servidor Ubuntu e APs por canal confiável e registre-os no known_hosts da conta Windows. Não desative StrictHostKeyChecking. Para senha SSH dos APs, use o keyring (prompt sem eco):

```powershell
.\.venv\Scripts\python.exe -c "import getpass,keyring; from config import AP_USER; keyring.set_password('INTERVALO', AP_USER, getpass.getpass('Senha SSH dos APs: '))"
```

O código usa a mesma credencial SSH para todos os APs. Configure o firewall Ubuntu para permitir TCP 22 apenas do host-only Windows e UDP 1812:1813 apenas dos IPs dos APs na interface corporativa. Preserve acesso de manutenção antes de ativar UFW; valide as regras e o acesso. Desabilite login root SSH e forwarding se não necessários.

### Firewall e validação SSH

Exemplos de regras, substituindo os marcadores e preservando o acesso de manutenção existente. No Windows, PowerShell elevado:

```powershell
New-NetFirewallRule -DisplayName "INTERVALO API" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8765 -LocalAddress IP_WINDOWS_HOST_ONLY -RemoteAddress IP_UBUNTU_HOST_ONLY -InterfaceAlias "NOME_INTERFACE_HOST_ONLY"
```

Na VM:

```bash
sudo ufw allow in on INTERFACE_HOST_ONLY from IP_WINDOWS_HOST_ONLY to any port 22 proto tcp
sudo ufw allow in on INTERFACE_BRIDGE from IP_AP to any port 1812:1813 proto udp
sudo ufw status verbose
```

Repita a regra UDP para cada origem real. Revise regras amplas existentes e política padrão antes de habilitar o firewall. Confirme fingerprints antes de registrar hosts. Teste a partir do Windows, usando o usuário e IP configurados:

```powershell
ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o IdentitiesOnly=yes -i supervisor_ssh adminradius@IP_UBUNTU_HOST_ONLY
ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o IdentitiesOnly=yes -i backup_supervisor_ssh adminradius@IP_UBUNTU_HOST_ONLY
'{"acao":"status"}' | ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o IdentitiesOnly=yes -i gerenciamento_ssh adminradius@IP_UBUNTU_HOST_ONLY
```

Espere `active` para o serviço iniciado e JSON para as demais consultas. O backup pode indicar indisponibilidade até a primeira execução. Não compartilhe as respostas administrativas.

## 4. UniFi

Crie VLAN/rede exclusiva de descanso com isolamento de outras redes internas, DHCP e internet. Crie perfil RADIUS externo com IP corporativo Ubuntu, UDP 1812 autenticação e 1813 accounting, segredos correspondentes aos clients. Configure SSID INTERVALO WPA2-Enterprise, PEAP/MSCHAPv2, accounting habilitado, nos APs cadastrados, duas bandas/interfaces por AP. Configure filtros de conteúdo conforme política local. Valide interfaces hostapd e campos de identidade antes de habilitar fiscalização. O código não configura a controladora automaticamente.

### Verificação do accounting e dos APs

Habilite Interim-Update no perfil RADIUS; em laboratório comece com 60 segundos se suportado e confirme a periodicidade real nos logs (valor sugerido, não requisito fixo do código). Ajuste a carga e a tolerância operacional. Verifique a origem dos pacotes RADIUS e a correspondência dos segredos; se o perfil não suportar segredos por AP, use o segredo do perfil nos clientes correspondentes. A interface da controladora varia conforme versão.

Por SSH no AP, execute apenas consultas inicialmente:

```bash
ls /var/run/hostapd/
hostapd_cli -i INTERFACE get_config
hostapd_cli -i INTERFACE ping
hostapd_cli -i INTERFACE all_sta
```

O monitor aceita interfaces no formato `wifi<N>ap<N>`, exige exatamente duas com SSID INTERVALO por AP e espera `PONG`, MAC, `flags`, `dot1xAuthSessionUserName`, `dot1xAuthSessionId` e `connected_time` conforme disponíveis. Confira com uma estação de teste autorizada. Se o firmware não atender, não inicie a fiscalização até adaptar e homologar o código. A limpeza de cache PMKSA pode afetar outras estações do SSID.

## 5. Inicialização

No Windows, execute `.\.venv\Scripts\python.exe banco_radius.py`, depois `.\.venv\Scripts\python.exe api_radius.py` em terminal separado. No Ubuntu execute `sudo freeradius -XC`; corrija qualquer erro antes de `sudo systemctl restart freeradius` (somente laboratório ou janela de manutenção). Inicie `.\.venv\Scripts\python.exe painel/app.py`, crie senha administrativa, cadastre um usuário de teste pelo painel (senha forte, não matrícula). Verifique cadastro remoto e local. Inicie `.\.venv\Scripts\python.exe monitor_radius.py` somente após validar SSH e SSID; este script pode desconectar dispositivos reais. Inicie `.\.venv\Scripts\python.exe supervisor_radius.py`.

Configure tarefas Windows sob a mesma conta, diretório de trabalho raiz do projeto, executável Python do ambiente virtual e argumentos abaixo. Use execução mesmo sem login, reinício em falha, sem instâncias paralelas. Configure credenciais pelo Agendador, não em arquivos.

| Nome | Argumentos | Gatilho |
|---|---|---|
| FreeRADIUS - Inicializar VM | VBoxManage: startvm INTERVALO-RADIUS --type headless | boot + 30 s |
| FreeRADIUS - API Python | -u api_radius.py | boot + 1 min |
| FreeRADIUS - Monitor Python | -u monitor_radius.py | boot + 1 min |
| FreeRADIUS - Painel Web | painel/app.py | boot + 2 min |
| FreeRADIUS - Supervisor | supervisor_radius.py | boot + 3 min |
| FreeRADIUS - Backup Diario | backup_radius.py | diário 23:55 |

Para a primeira tarefa use VBoxManage como executável e o nome real da VM. Inicialize o painel interativamente antes de agendar. Execute `.\.venv\Scripts\python.exe backup_radius.py` para testar backup; Ubuntu `sudo systemctl start backup-radius-diario.service` e `sudo /usr/local/sbin/verificar-backup-radius`. O supervisor depende dos nomes exatos das tarefas.

### Verificação inicial

```powershell
Get-NetTCPConnection -LocalPort 8765 -State Listen
Get-NetTCPConnection -LocalPort 8080 -State Listen
Get-ScheduledTask -TaskName 'FreeRADIUS - *'
```

Na VM, com uma identidade de teste já cadastrada e MAC fictício exclusivo, consulte a API (a consulta cria reserva temporária; não use uma identidade em uso):

```bash
curl -i 'http://IP_WINDOWS_HOST_ONLY:8765/saldo?usuario=lab.01&mac=02:00:00:00:00:01'
sudo systemctl status freeradius --no-pager
sudo journalctl -u freeradius -n 50 --no-pager
sudo systemctl list-timers backup-radius-diario.timer
```

Espere HTTP 200 e `reply:Session-Timeout` positivo para saldo disponível, 403 para conta inativa ou saldo esgotado. A consulta não valida senha RADIUS; a autenticação PEAP real deve ser testada em dispositivo cliente. Aguarde a reserva expirar antes de testar outro MAC. A API deve escutar apenas no IP configurado e o painel em 127.0.0.1:8080. Instale curl se necessário. O código não rejeita por si só identidade ausente do cadastro local; mantenha os dois bancos consistentes e não cadastre contas fora do painel.

## 6. Homologação local

Teste autenticação válida/inválida, conta desativada, saldo, duas estações simultâneas, desconexão, reconexão, renovação diária, isolamento de rede, gestão administrativa, relatórios, perda e recuperação de AP, backup e restauração isolada. Use apenas contas de teste e ambiente controlado. Confirme a correspondência dos estados dos bancos. Não faça testes de falha em produção sem autorização. A restauração integral da VM requer reconstruir rede, certificados, permissões, chaves e tarefas; não é automatizada.


| Teste | Procedimento | Critério de aprovação |
|---|---|---|
| Certificado e autenticação | Conectar com CA/nome válidos e senha correta; repetir com senha incorreta e certificado não confiável | Somente a conexão válida é aceita |
| Accounting | Conectar, aguardar Interim-Update e desconectar | Start, atualizações e Stop coerentes com o painel |
| Limite diário | Consumir saldo com conta de laboratório até 90 min | Desconexão e nova autenticação rejeitada; conferir atraso real |
| Simultaneidade | Tentar conectar dois MACs com a mesma identidade | Não manter duas estações autorizadas simultaneamente; verificar reserva e monitor |
| Reconexão | Desconectar e reconectar antes do limite | Saldo restante preservado |
| Virada do dia | Observar sessão na passagem de 00:00 UTC-3 | Consumo diário recortado corretamente; novo saldo disponível |
| Gestão | Cadastrar, editar, redefinir senha, desativar e reativar | Estados coerentes nos dois bancos, auditoria e acesso esperado |
| Isolamento | Testar internet e acesso a redes internas com estação de descanso | Internet permitida conforme política; redes internas protegidas |
| Falha da API | Interromper API em laboratório e tentar autenticar | Nova autenticação rejeitada; recuperação após retorno |
| Falha de AP | Interromper e recuperar SSH em laboratório | Incidente detectado, fiscalização retomada sem encerramento indevido |
| Reinício | Reiniciar host e VM em laboratório | Tarefas, serviço, painel e accounting retomados |
| Backup | Executar backup e restaurar em cópia isolada | Integridade OK e estados coerentes; seguir manual de manutenção |

Registre data, versões, resultado, evidência sanitizada e responsável. Não declare a implantação homologada até concluir os testes. Consulte [manutenção](MANUTENCAO.md) e [diagnóstico](TROUBLESHOOTING.md).
