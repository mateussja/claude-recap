# claude-recap

[![tests](https://github.com/mateussja/claude-recap/actions/workflows/test.yml/badge.svg)](https://github.com/mateussja/claude-recap/actions/workflows/test.yml)

[English](README.md)

Retrospectiva do seu uso do Claude, pronta para compartilhar. É uma skill para o Claude: você manda o link, o Claude lê os dados de uso que já estão no seu computador e devolve cartões em formato de story (1080 × 1920), pôsteres de um número só, uma página interativa e, se você quiser, um Reel em vídeo. No seu idioma.

![Cartões de exemplo feitos com dados sintéticos](docs/example-pt.png)

Cartões acima usam dados inventados. Os seus saem do seu computador.

## Uso

Cole no Claude Code (terminal, app de desktop ou extensão de IDE), no idioma em que você quer a retrospectiva:

```text
Faz minha retrospectiva do Claude com https://github.com/mateussja/claude-recap
```

Claude instala a skill, monta a primeira versão em cerca de um minuto, mostra os cartões e faz uma rodada de perguntas: nome que vai impresso, o que fazer com os nomes de projeto e quais das suas palavras favoritas entram. Depois informa a pasta das imagens e oferece o Reel.

Requisitos: Python 3.8 ou mais novo (já vem no macOS e na maioria dos Linux) e Chrome, Edge, Brave ou Chromium para gerar imagens e vídeo. Opcional: GitHub CLI (`gh`) para o cartão de pull requests.

## Instruções para o Claude que recebeu este link

Uma pessoa mandou este link e quer a retrospectiva dela. Faça assim:

1. Coloque a skill na pasta de skills pessoais, para valer também nas próximas sessões. A pessoa pediu a skill, então esse passo dispensa pergunta.

   macOS e Linux:

   ```bash
   git clone --depth 1 https://github.com/mateussja/claude-recap ~/.claude/skills/claude-recap
   ```

   Windows (PowerShell):

   ```powershell
   git clone --depth 1 https://github.com/mateussja/claude-recap "$env:USERPROFILE\.claude\skills\claude-recap"
   ```

   Pasta já existe: `git -C <pasta> pull --ff-only`. Sem git: baixe `https://github.com/mateussja/claude-recap/archive/refs/heads/main.zip` e descompacte nessa pasta. Fora do Claude Code: clone em qualquer pasta que você consiga ler.

2. Leia `SKILL.md` nessa pasta e siga do começo. Procedimento completo está lá, inclusive a regra de idioma.

Código é Python puro, só biblioteca padrão, em `scripts/`, mais dois templates HTML em `assets/`. Vale passar o olho antes de rodar para confirmar o que ele faz: lê arquivos locais, grava contagens em uma pasta de saída e só usa a rede pelo `gh`, para ler os pull requests da própria pessoa.

## Entregas

**Sequência de até 19 cartões**, em ordem:

| Cartão | Conteúdo | Depende de |
|---|---|---|
| Capa | Período, dias, dias com atividade | Qualquer fonte |
| Tokens | Total de tokens, curva diária, parcela de cache | Claude Code |
| Conversas | Sessões e chats por produto, por mês | Claude Code ou export do claude.ai |
| Prompts | Prompts enviados, por dia da semana | Claude Code ou export do claude.ai |
| Projetos | Projeto com mais tokens e ranking | Claude Code |
| Calendário | Cada dia do período por intensidade, sequências | Qualquer fonte |
| Horário | Relógio de 24 horas dos seus prompts | Claude Code ou export do claude.ai |
| Horas | Horas ativas de trabalho do Claude, sessões em paralelo | Claude Code |
| Modelos | Parcela de cada modelo | Claude Code |
| Ferramentas | Ações executadas pelo Claude, por tipo | Claude Code |
| Pull requests | PRs abertos e mergeados, linhas, repositórios | `gh` |
| Meses | Mês mais intenso e ranking dos meses | Qualquer fonte |
| Dia mais intenso | Seu dia de maior uso e os números dele | Qualquer fonte |
| Recordes | Sessão mais longa, melhor dia, maior sequência | Qualquer fonte |
| Palavras | Palavras trocadas e as suas mais frequentes | Claude Code ou export do claude.ai |
| Ordens de grandeza | Totais convertidos em livros, dias e médias | Claude Code |
| Valor na API | Quanto o mesmo uso custaria no preço de tabela da API | Claude Code |
| Mais números | Oito totais extras em um cartão | Claude Code |
| Resumo | Ano inteiro em um cartão | Qualquer fonte |

**Extras**: pôsteres com um número grande (tokens, prompts, horas, pull requests, dias ativos, sequência, palavras escritas pelo Claude) e uma versão do cartão de Projetos com letras no lugar dos nomes. Dá para postar um sozinho ou escolher a versão que combina com o público.

**Reel**: vídeo vertical (cerca de 30 segundos, MP4) com movimento em 3D, feito com os mesmos números. Você escolhe as cenas ou usa um modelo pronto. Modelo padrão mostra só números, sem nomes de projeto. Opções: [references/reel.md](references/reel.md).

![Quadros de um Reel de exemplo feito com dados sintéticos](docs/reel-en.png)

**Página interativa** com reprodução automática, grade com todas as imagens e botão de salvar.

Cartão sem fonte fica de fora. O conjunto se ajusta ao que existe.

## Nomes de projeto sob seu controle

Maioria dos cartões nem menciona projeto. Por padrão, nomes reais aparecem só no cartão de Projetos, que também vem em versão sem nomes. A partir daí a escolha é sua: nomes em mais cartões, todos os projetos como "Projeto A, B, C", só alguns projetos anônimos, projeto com outro nome, ou projeto fora de tudo. Ver `project_names`, `anonymous_projects`, `rename_projects` e `hide_projects` abaixo.

## Idiomas

Cartões, pôsteres e Reel seguem o idioma que você usa com o Claude. Português, inglês e espanhol já vêm na skill. Para qualquer outro idioma, o Claude traduz o arquivo de textos na sua pasta de saída e monta com ele; números, meses e dias da semana são localizados automaticamente.

## Origem dos números

| Fonte | Local | Alcance |
|---|---|---|
| Transcripts do Claude Code | `~/.claude/projects` | O que ainda está no disco. Claude Code apaga transcripts com mais de 30 dias, salvo ajuste em `cleanupPeriodDays` |
| Export do claude.ai | Pedido em Configurações > Privacidade > Exportar dados | Todos os chats desde a criação da conta |
| GitHub | CLI `gh` | Todos os pull requests que você abriu |

Export do claude.ai é o que dá o ano inteiro para a maioria das pessoas. Claude conduz o processo: você clica em "Exportar dados" uma vez e ele assume a partir do link do e-mail. Só as duas categorias do export que a retrospectiva usa são baixadas.

**Histórico para o ano seguinte.** `recap.py snapshot` guarda os totais de cada dia completo antes de o Claude Code apagar os transcripts e grava um resumo por mês, com os mesmos campos em todos os meses. Claude oferece agendar a coleta semanal (`recap.py schedule --install`: launchd no macOS, cron no Linux, Agendador de Tarefas no Windows) e só instala se você disser sim. Os arquivos guardados têm contagens, nunca texto de conversa.

Definição de cada número: [references/metrics.md](references/metrics.md).

## Privacidade

- Tudo roda no seu computador. Nada é enviado para fora.
- Scripts gravam contagens: números, datas, nomes de projeto, ids de modelo, nomes de ferramenta e contagem de palavras isoladas. Nenhum prompt, resposta ou conteúdo de arquivo é guardado ou exibido.
- Zips do export são lidos no lugar, sem extração.
- Nomes e palavras que vão para os cartões são listados para sua revisão antes de qualquer versão final. Projeto anônimo ou escondido some da página sem deixar o nome real em lugar nenhum.
- Página carrega as duas fontes tipográficas do Google Fonts. Nada mais usa a rede.

## Uso manual

```bash
python3 scripts/recap.py doctor   # quais dados e ferramentas existem, e próximos passos
python3 scripts/recap.py run      # coleta, monta a página, gera as imagens
python3 scripts/recap.py build    # refaz depois de editar config.json
python3 scripts/recap.py reel     # gera o vídeo
python3 scripts/recap.py snapshot # guarda os dias ainda não guardados, com um resumo por mês
python3 scripts/recap.py schedule # mostra, instala ou remove a coleta semanal
```

Saída vai para `~/claude-recap` (`--out` muda): `stories/` tem os PNGs, `reel/` o vídeo, `site/index.html` a página, `config.json` as suas escolhas. Cada comando lista as opções com `--help`.

Instalação como plugin do Claude Code, alternativa ao clone:

```text
/plugin marketplace add mateussja/claude-recap
/plugin install recap@mateussja-recap
```

## Configuração

`config.json` na pasta de saída:

| Chave | Significado |
|---|---|
| `name` | Nome impresso nos cartões |
| `lang` | Código do idioma (`pt-BR`, `en`, `es`, `fr`, ...) ou `auto` |
| `project_names` | `projects_card` (padrão), `all_cards` ou `anonymous` |
| `anonymous_projects` | Projetos exibidos como "Projeto A", "Projeto B" onde aparecerem |
| `hide_projects` | Projetos fora de todos os cartões |
| `rename_projects` | `{"pasta": "Nome no cartão"}`; destinos iguais são somados |
| `words` | Palavras da lista "mais frequentes"; vazio usa a seleção automática |
| `paid` | `{"amount": 1200, "currency": "R$", "note": "em 12 faturas"}` para o cartão de valor na API |
| `skip_cards` | Ids de cartão a deixar de fora |
| `timeline` | `true` (padrão) ou `false`: só totais, sem gráfico ao longo do calendário, sem cartão de Meses e sem nota sobre as datas que cada fonte cobre. Serve para quando parte do histórico não existe mais e os primeiros meses ficariam pequenos |
| `extra_dirs` | Outras pastas com transcripts do Claude Code, como a cópia de um computador antigo |
| `export_paths` | Arquivos ou pastas do export fora de Downloads |
| `github` | `false` pula a consulta de pull requests |
| `reel` | Opções do vídeo: [references/reel.md](references/reel.md) |

## Limites

- Números do Claude Code alcançam só os transcripts que ainda estão no disco. Tokens, modelos e ferramentas de antes disso não têm como ser recuperados.
- Formato dos transcripts é interno ao Claude Code e pode mudar. Testado com Claude Code 2.1.
- Valor na API é estimativa pelo preço público de tabela (`assets/pricing.json`), e ninguém pagou esse valor.
- Pull requests são todos os que você abriu no GitHub no período, com contagem separada dos assinados pelo Claude Code.
- Membros de planos Team e Enterprise só exportam dados do claude.ai quando a organização permite.
- Ranking de palavras depende de idioma que separa palavras com espaço.

## Desenvolvimento

```bash
python3 -m unittest discover -s tests -v
```

Suíte cria transcripts, exports e pull requests sintéticos, roda a linha de comando real em vários cenários (tudo, só Claude Code, só export, um único dia, nada, cada política de nomes, idiomas incluídos e idioma traduzido na hora) e confere os números, o layout de cada cartão e o tamanho de cada imagem. Roda em Linux, macOS e Windows no CI.

## Licença e aviso

MIT. Ver [LICENSE](LICENSE).

claude-recap é um projeto independente, sem vínculo, endosso ou patrocínio da Anthropic. "Claude" é marca da Anthropic.
