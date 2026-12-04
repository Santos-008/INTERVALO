# Segurança

## Escopo

A edição pública v1.0 oferece demonstração local e modelos de implantação. Não há garantia de segurança, SLA de correção ou homologação externa. A API HTTP depende de restrição por IP em rede host-only; o painel é local. Não exponha esses serviços à internet.

## Reporte responsável

Se o recurso de reporte privado de vulnerabilidades estiver habilitado no GitHub, utilize **Security → Report a vulnerability**. Caso contrário, solicite ao mantenedor um canal privado sem publicar detalhes exploráveis. Informe versão, impacto, passos mínimos de reprodução em laboratório e mitigação sugerida. Não envie credenciais, bancos, chaves, logs brutos ou dados pessoais. Não teste infraestrutura de terceiros sem autorização.

## Operação segura

Use contas individuais, CA confiável, segredos fortes, SSH com verificação de host, comandos restritos, firewall e backups protegidos. Mantenha os dois cadastros consistentes: a API de saldo não rejeita automaticamente identidades ausentes do cadastro local. A demonstração não comprova segurança de produção. Consulte [instalação](docs/INSTALACAO.md) e [manutenção](docs/MANUTENCAO.md).
