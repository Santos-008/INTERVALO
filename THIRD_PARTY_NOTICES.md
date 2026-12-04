# Avisos de terceiros / Third-party notices

INTERVALO — Public Edition v1.0

## Escopo da licença

A licença MIT do arquivo `LICENSE` aplica-se ao material original do INTERVALO sobre o qual seus autores possuem direitos de licenciamento. Componentes de terceiros e suas adaptações permanecem sujeitos às respectivas licenças. Nenhuma autorização adicional sobre esses componentes é concedida pela licença MIT do INTERVALO.

## Dependências Python

As dependências diretas abaixo são declaradas em `requirements.txt` e instaladas separadamente via pip; seus pacotes não integram a distribuição de código-fonte examinada.

| Dependência | Faixa declarada | Licença de referência | Fonte |
| --- | --- | --- | --- |
| Flask | `>=3.1,<4` | BSD-3-Clause | [PyPI](https://pypi.org/project/Flask/) |
| Werkzeug | `>=3.1,<4` | BSD-3-Clause | [PyPI](https://pypi.org/project/Werkzeug/) |
| waitress | `>=3,<4` | ZPL-2.1 | [PyPI](https://pypi.org/project/waitress/) |
| paramiko | `>=3.5,<6` | LGPL 2.1 | [PyPI](https://pypi.org/project/paramiko/) |
| keyring | `>=25,<26` | MIT | [PyPI](https://pypi.org/project/keyring/) |
| psutil | `>=6,<8` | BSD-3-Clause | [PyPI](https://pypi.org/project/psutil/) |
| openpyxl | `>=3.1,<4` | MIT | [PyPI](https://pypi.org/project/openpyxl/) |

Os direitos autorais pertencem aos respectivos autores e contribuidores. As licenças acima são referências dos projetos, não uma certificação de todas as versões admitidas pelas faixas. As versões efetivamente instaladas e suas dependências transitivas devem ser verificadas antes de redistribuir pacotes, ambientes virtuais ou executáveis. Preserve os avisos e textos de licença fornecidos pelos respectivos pacotes.

## FreeRADIUS

O INTERVALO integra-se a uma instalação externa do FreeRADIUS. O projeto FreeRADIUS declara a GNU General Public License versão 2 para seu código e documentação em geral, com exceções descritas em seu arquivo COPYRIGHT.

Os seguintes modelos de configuração apresentam estrutura compatível com as configurações distribuídas pelo FreeRADIUS e são tratados conservadoramente como adaptações sujeitas à GPL versão 2, não à MIT:

- `freeradius/mods-available/eap`
- `freeradius/mods-available/sql`
- `freeradius/sites-available/default`
- `freeradius/sites-available/inner-tunnel`

As adaptações incluem configuração EAP/PEAP e certificados, SQLite, integração REST para autorização e accounting e regras de controle de tempo. Os direitos sobre o material original permanecem com The FreeRADIUS Server Project e seus contribuidores.

Referências upstream (versão de referência 3.2.5):

- [Código-fonte e configurações originais](https://github.com/FreeRADIUS/freeradius-server/tree/release_3_2_5/raddb)
- [COPYRIGHT](https://github.com/FreeRADIUS/freeradius-server/blob/release_3_2_5/COPYRIGHT)
- [LICENSE — GNU GPL v2](https://github.com/FreeRADIUS/freeradius-server/blob/release_3_2_5/LICENSE)

A comparação com os modelos upstream 3.2.5 identificou correspondências estruturais e de diretivas nos quatro arquivos. A versão exata utilizada originalmente não está comprovada. Os modelos são distribuídos conservadoramente sob GPL-2.0-only, com avisos de modificação datados de 2026-12-04 (data da revisão pública), referências upstream e texto integral da licença em `freeradius/LICENSE`. O arquivo `freeradius/COPYRIGHT` identifica a atribuição geral upstream e a fonte oficial. A MIT não se aplica a esses quatro modelos. Antes de redistribuir, confirme se a versão originalmente utilizada contém avisos adicionais que precisem ser preservados.

Os demais scripts e modelos de integração da pasta `freeradius/` seguem a MIT na medida em que sejam material original do INTERVALO.

## Plataformas externas

Python ([licença](https://docs.python.org/3/license.html)), SQLite ([domínio público](https://www.sqlite.org/copyright.html)), Ubuntu, OpenSSH, OpenSSL, VirtualBox, Windows e UniFi são componentes ou plataformas externas mencionadas na documentação de implantação. Não são redistribuídos neste repositório de código-fonte. Seus próprios termos e licenças continuam aplicáveis. A menção a marcas não implica afiliação ou endosso.

## Redistribuição

Este inventário cobre as dependências diretas e os modelos identificados na edição examinada. Não é uma auditoria exaustiva de dependências transitivas nem uma certificação jurídica. Distribuições que incluam componentes adicionais devem incorporar os respectivos avisos, licenças e demais materiais exigidos.
