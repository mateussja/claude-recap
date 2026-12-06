# claude-recap

[![tests](https://github.com/mateussja/claude-recap/actions/workflows/test.yml/badge.svg)](https://github.com/mateussja/claude-recap/actions/workflows/test.yml)

[English](README.md)

Retrospectiva do seu uso do Claude em cartões prontos para compartilhar. É uma skill para o Claude: você manda o link, o Claude lê os dados de uso que já estão no seu computador e devolve até 14 imagens em formato de story (1080 × 1920) e uma página interativa.

![Cartões de exemplo feitos com dados sintéticos](docs/example-pt.png)

Cartões acima usam dados inventados. Os seus saem do seu computador.

## Uso

Cole no Claude Code (terminal, app de desktop ou extensão de IDE):

```text
Faz minha retrospectiva do Claude com https://github.com/mateussja/claude-recap
```

Claude instala a skill, monta a primeira versão em cerca de um minuto, mostra os cartões e faz uma rodada de perguntas: nome que vai impresso, nomes de projeto que você prefere esconder e quais das suas palavras favoritas entram. Depois informa a pasta das imagens.

Requisitos: Python 3.8 ou mais novo (já vem no macOS e na maioria dos Linux) e Chrome, Edge, Brave ou Chromium para gerar as imagens. Opcional: GitHub CLI (`gh`) para o cartão de pull requests.

## Instruções para o Claude que recebeu este link

Uma pessoa mandou este link e quer a retrospectiva dela. Faça assim:

1. Coloque a skill na pasta de skills pessoais, para valer também nas próximas sessões.

   macOS e Linux:

   ```bash
   git clone --depth 1 https://github.com/mateussja/claude-recap ~/.claude/skills/claude-recap
   ```

   Windows (PowerShell):

   ```powershell
   git clone --depth 1 https://github.com/mateussja/claude-recap "$env:USERPROFILE\.claude\skills\claude-recap"
   ```

   Pasta já existe: `git -C <pasta> pull --ff-only`. Sem git: baixe `https://github.com/mateussja/claude-recap/archive/refs/heads/main.zip` e descompacte nessa pasta. Fora do Claude Code: clone em qualquer pasta que você consiga ler.

2. Leia `SKILL.md` nessa pasta e siga a partir do passo 1. Procedimento completo está lá.

Código é Python puro, só biblioteca padrão, em `scripts/` (cerca de 1.900 linhas), mais um template HTML. Vale passar o olho antes de rodar para confirmar o que ele faz: lê arquivos locais, grava contagens em uma pasta de saída e só usa a rede pelo `gh`, para ler os pull requests da própria pessoa.

## Cartões

| Cartão | Conteúdo | Depende de |
|---|---|---|
| Capa | Período, dias, dias com atividade | Qualquer fonte |
| Tokens | Total de tokens, curva diária, parcela de cache | Claude Code |
| Conversas | Sessões e chats por produto, prompts por mês | Claude Code ou export do claude.ai |
| Projetos | Projeto com mais tokens e ranking | Claude Code |
| Calendário | Cada dia do período por intensidade, sequências | Qualquer fonte |
| Horário | Relógio de 24 horas dos seus prompts | Claude Code ou export do claude.ai |
| Horas | Horas ativas de trabalho do Claude, sessões em paralelo | Claude Code |
| Modelos | Parcela de cada modelo | Claude Code |
| Ferramentas | Ações executadas pelo Claude, por tipo | Claude Code |
| Pull requests | PRs abertos e mergeados, linhas, repositórios | `gh` |
| Recordes | Sessão mais longa, melhor dia, maior sequência | Qualquer fonte |
| Palavras | Palavras trocadas e as suas mais frequentes | Claude Code ou export do claude.ai |
| Valor na API | Quanto o mesmo uso custaria no preço de tabela da API | Claude Code |
| Resumo | Ano inteiro em um cartão | Qualquer fonte |

Cartão sem fonte fica de fora. O conjunto se ajusta ao que existe.

## Origem dos números

| Fonte | Local | Alcance |
|---|---|---|
| Transcripts do Claude Code | `~/.claude/projects` | O que ainda está no disco. Claude Code apaga transcripts com mais de 30 dias, salvo ajuste em `cleanupPeriodDays` |
| Export do claude.ai | Pedido em Configurações > Privacidade > Exportar dados | Todos os chats desde a criação da conta |
| GitHub | CLI `gh` | Todos os pull requests que você abriu |

Export do claude.ai é o que dá o ano inteiro para a maioria das pessoas. Claude conduz o processo: você clica em "Exportar dados" uma vez e ele assume a partir do link do e-mail. Só as duas categorias do export que a retrospectiva usa são baixadas.

Cada execução também guarda os totais diários em um registro pequeno, então dias já contados continuam contados depois que o Claude Code limpa os transcripts. Rodar a retrospectiva de novo a cada poucas semanas preserva seu histórico para o ano seguinte.

Definição de cada número: [references/metrics.md](references/metrics.md).

## Privacidade

- Tudo roda no seu computador. Nada é enviado para fora.
- Scripts gravam contagens: números, datas, nomes de projeto, ids de modelo, nomes de ferramenta e contagem de palavras isoladas. Nenhum prompt, resposta ou conteúdo de arquivo é guardado ou exibido.
- Zips do export são lidos no lugar, sem extração.
- Nomes que vão para os cartões (projetos, repositórios, palavras) são listados para sua revisão antes de qualquer versão final. Dá para esconder ou renomear qualquer um.
- Página carrega as duas fontes tipográficas do Google Fonts. Nada mais usa a rede.

## Uso manual

```bash
python3 scripts/recap.py doctor   # quais dados e ferramentas existem, e próximos passos
python3 scripts/recap.py run      # coleta, monta a página, gera as imagens
python3 scripts/recap.py build    # refaz depois de editar config.json
```

Saída vai para `~/claude-recap` (`--out` muda): `stories/` tem os PNGs, `site/index.html` a página, `config.json` as suas escolhas. `run --help` lista as opções (período, idioma, nome, pastas extras).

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
| `lang` | `pt-BR`, `en` ou `auto` |
| `hide_projects` | Nomes de projeto fora de todos os cartões |
| `rename_projects` | `{"pasta": "Nome no cartão"}`; destinos iguais são somados |
| `hide_repo_names` | `true` tira os nomes de repositório do cartão de pull requests |
| `words` | Palavras da lista "mais frequentes"; vazio usa a seleção automática |
| `paid` | `{"amount": 1200, "currency": "R$", "note": "em 12 faturas"}` para o cartão de valor na API |
| `skip_cards` | Ids de cartão a deixar de fora |
| `extra_dirs` | Outras pastas com transcripts do Claude Code, como a cópia de um computador antigo |
| `export_paths` | Arquivos ou pastas do export fora de Downloads |
| `github` | `false` pula a consulta de pull requests |

## Limites

- Números do Claude Code alcançam só os transcripts que ainda estão no disco. Tokens, modelos e ferramentas de antes disso não têm como ser recuperados.
- Formato dos transcripts é interno ao Claude Code e pode mudar. Testado com Claude Code 2.1.
- Valor na API é estimativa pelo preço público de tabela (`assets/pricing.json`), e ninguém pagou esse valor.
- Pull requests são todos os que você abriu no GitHub no período, com contagem separada dos assinados pelo Claude Code.
- Membros de planos Team e Enterprise só exportam dados do claude.ai quando a organização permite.
- Cartões existem em português e inglês.

## Desenvolvimento

```bash
python3 -m unittest discover -s tests -v
```

Suíte cria transcripts, exports e pull requests sintéticos, roda a linha de comando real em cinco cenários (tudo, só Claude Code, só export, um único dia, nada) e confere os números, o layout de cada cartão e o tamanho de cada imagem. Roda em Linux, macOS e Windows no CI.

## Licença e aviso

MIT. Ver [LICENSE](LICENSE).

claude-recap é um projeto independente, sem vínculo, endosso ou patrocínio da Anthropic. "Claude" é marca da Anthropic.
