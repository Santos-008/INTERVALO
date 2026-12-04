# Diagnóstico de problemas

[Instalação](INSTALACAO.md) · [Manutenção](MANUTENCAO.md)

Comece por consultas de leitura; não reinicie serviços nem altere bancos em produção sem avaliar impacto. Use contas de laboratório e não compartilhe logs brutos.

| Sintoma | Verificação e ação |
|---|---|
| Demo não inicia | Confira Python, `pip check`, pasta raiz, ausência de config.local.json e porta 8080. Use nova cópia limpa, não apague bancos de produção. |
| Painel inacessível | Verifique processo e listener 127.0.0.1:8080; acesse no próprio host. Não exponha o painel como solução. |
| FreeRADIUS não inicia | `sudo freeradius -XC`; confira módulos, links, driver SQLite, certificados, senha da chave e permissões. |
| Cliente não autentica | Confira CA/nome do certificado, PEAP/MSCHAPv2, usuário ativo, segredo do perfil, origem AP e firewall UDP. Consulte journal. |
| API retorna 403 | Confira origem host-only, identidade, MAC, saldo, conta inativa e reserva. Não desative validações. |
| API retorna 503 | Confira logs, banco, permissões e disponibilidade. Não repita alterações administrativas sem verificar estados. |
| Accounting não aparece | Confira UDP 1813, perfil accounting, Interim-Update, módulo REST e relógios. Compare eventos com sessões no painel. |
| Monitor não fiscaliza | Confira tarefa, heartbeat, SSH, keyring da conta de serviço, fingerprints e exatamente duas interfaces INTERVALO por AP. Consulte get_config, ping e all_sta. |
| Saldo inesperado | Confira UTC-3, relógios, sessões abertas, sobreposição e eventos ausentes. Não zere consumo manualmente. |
| Gestão retorna divergência | Compare cadastro local e consulta remota; preserve backups e auditoria. Não repita cegamente a operação. |
| Supervisor acusa backup atrasado | Confira timer, última execução, espaço, permissões e verificador. Execute backup manual autorizado e investigue causa. |
| SQLite bloqueado | Identifique escritores, espaço e permissões; não exclua WAL/SHM. Use backup online e janela de manutenção. |

Para diagnóstico adicional em laboratório, `freeradius -X` exige parar a instância que ocupa as portas; pode exibir credenciais e dados pessoais. Nunca publique sua saída integral. Para problemas de SSH, verifique a chave correta, ACL, authorized_keys, sudoers e fingerprint por canal confiável; não use StrictHostKeyChecking=no.

Registre versão, horário, comportamento esperado/observado e passos de reprodução com dados fictícios. Para vulnerabilidades, consulte [SECURITY.md](../SECURITY.md).
