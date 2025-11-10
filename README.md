# lvgl-mcp

Servidor MCP para explorar **LVGL** (docs e exemplos) de forma versionada, integrado com hosts como Claude Code e Roo Coder.

## Visão geral

Este servidor expõe tools MCP para:

- Buscar exemplos oficiais do LVGL (`search_examples` / `get_example`)
- Navegar pela documentação HTML indexada (`search_docs` / `get_doc`)
- Listar widgets conhecidos (`list_widgets`)
- Ajustar a versão alvo (`set_default_version`)

Toda a indexação é feita em cima de uma árvore local do LVGL (`repo/`) e da documentação HTML (`docs/`), organizada por versão (`v9.2`, etc).

## Estrutura de cache

Controlada por `LVGL_CACHE_DIR` (default: `~/.cache/lvgl-mcp`):

- `repo/<versão>/` – clone do repositório LVGL nessa versão
- `docs/<versão>/` – HTML da documentação LVGL nessa versão
- `index/docs_<versão>.sqlite` – índice FTS da doc
- `index/repo_<versão>.sqlite` – índice FTS dos exemplos/demos

## Dependências

Dentro de um venv Python (3.10+):

```bash
pip install "mcp[cli]" beautifulsoup4 lxml
```

## Indexação (exemplo v9.2)

```bash
export LVGL_CACHE_DIR=~/.cache/lvgl-mcp

# Repo LVGL clonado em: ~/.cache/lvgl-mcp/repo/v9.2
python index_repo.py --version v9.2 --repo-root "$LVGL_CACHE_DIR/repo/v9.2"

# Docs HTML em: ~/.cache/lvgl-mcp/docs/v9.2
python index_docs.py --version v9.2 --docs-root "$LVGL_CACHE_DIR/docs/v9.2"
```

## Rodando o servidor MCP

```bash
export LVGL_CACHE_DIR=~/.cache/lvgl-mcp
export LVGL_DEFAULT_VERSION=v9.2

python server.py
```

O processo roda em **stdio** e deve ser chamado por um host MCP (Claude, Roo, etc.).

## Exemplo de registro no Claude (WSL)

```bash
claude mcp add --transport stdio lvgl-docs   --scope user   --env LVGL_CACHE_DIR=/home/SEU_USUARIO/.cache/lvgl-mcp   --env LVGL_DEFAULT_VERSION=v9.2   -- /home/SEU_USUARIO/dev/lvgl-mcp/.venv/bin/python /home/SEU_USUARIO/dev/lvgl-mcp/server.py
```
