# Changelog

Resumo por versão. Notas completas (o que mudou, onde fica cada coisa, o que foi testado) em
[docs/versoes/](docs/versoes/) — roteiro em [COMO-LANCAR.md](docs/versoes/COMO-LANCAR.md).

## 0.1.4 — 30/11/2026 · [nota completa](docs/versoes/0.1.4.md)

- Primeira versão publicada no repositório público de releases (luizhomero/STLNavigatorReleases), com zips de
  instalação para macOS e Windows.
- Atualizador (instalação por zip) verifica e baixa do repositório público.
- Tarefas do kit Central3D só aparecem quando o módulo `kits/central3d` existe (o pacote público não o traz).

## 0.1.3 — 30/11/2026 · [nota completa](docs/versoes/0.1.3.md)

- Verificador de ferramentas no começo dos instaladores (Mac `.sh`, Windows `.ps1`): Python, venv, internet, git,
  winget/Homebrew, fatiador, OpenSCAD; oferece instalar o que falta (Homebrew/winget ou página oficial).
- `instalar/Verificar ferramentas.command` / `.bat` para conferir a qualquer momento.
- Docs: distribuição futura por repositório público só de releases, separado do privado.

## 0.1.2 — 30/11/2026 · [nota completa](docs/versoes/0.1.2.md)

- Botão ⬆ Atualizar (Painel › Tarefas › Sistema): verifica no GitHub, mostra o que muda e atualiza com um clique
  (git pull ou zip, preservando config/.venv); dependências novas, histórico e reinício automáticos.
- Verificação diária em segundo plano e aviso "⬆ Versão X.Y.Z" no topo quando há versão nova.

## 0.1.1 — 30/11/2026 · [nota completa](docs/versoes/0.1.1.md)

- Botão ✂ Split3MF (topo da janela e em cada STL/3MF): abre o site e mostra o arquivo no Finder/Explorer para arrastar;
  extrai de ZIP/RAR quando preciso; aviso acima de 10 MB. Lista `WEB` para adicionar outros sites.

## 0.1.0 — 30/11/2026 · [nota completa](docs/versoes/0.1.0.md)

- Instaladores: macOS (`instalar/Instalar STL Navigator.command`: Python, .venv, ícone, app em ~/Aplicativos, início
  automático opcional) e Windows (`.bat` + `instalar.ps1`: Python via winget, atalhos, início com o Windows); desinstaladores.
- Assistente de primeiro uso (`/setup`): pasta da biblioteca (janela nativa ou digitar), importar de, fatiador e perfil,
  custos; prepara a biblioteca e reinicia o servidor nela. Reabrível em Painel › Tarefas › Sistema.
- Biblioteca de qualquer formato: pastas Categoria › Modelo, arquivos soltos e ZIP/RAR viram modelos (com miniatura do 3MF).
- Servidor sem biblioteca abre o assistente (não cria nada até salvar); roda sem console (pythonw/LaunchAgent).
- Atalhos usam o Python do `.venv` quando existe.

## 0.0.2 — 30/11/2026 · [nota completa](docs/versoes/0.0.2.md)

- O navegador passa a rodar direto do repositório, apontando para a biblioteca (`config.json` › `biblioteca`
  ou argumento do servidor). Os atalhos da biblioteca chamam `launchers/`.
- Tudo o que é gerado (caches de fatiamento/malhas/compactados/duplicatas, perfis gerados, logs, histórico de tarefas,
  arquivos temporários) fica em `<biblioteca>/_stlnavigator/` — o código fica limpo para atualizar com `git pull`.
- Migração sem perda: lê também os caches da instalação antiga (`<biblioteca>/_ferramentas`), ficando com o registro
  mais novo de cada arquivo; progresso do fatiador antigo continua aparecendo em Tarefas.
- `plataforma.dados()` / `plataforma.legado()`; backup diário inclui os caches da pasta nova.

## 0.0.1 — 30/11/2026 · [nota completa](docs/versoes/0.0.1.md)

Primeira versão publicada (extraída da pasta de ferramentas da biblioteca pessoal).

- Navegador local: miniaturas, busca avançada, áreas/categorias com editor e organizador automático, filtros, ordenações
  (inclui "Fatiados e precificados"), janela do modelo em abas, renomear, navegação com ← →, seleção em massa.
- Visualizador 3D (three.js) de STL/3MF, inclusive dentro de ZIP/RAR/7Z; capas 3D para modelos sem imagem.
- Fatiamento real em lote (Snapmaker Orca CLI) com vigia de memória, correções para 3MF de outras impressoras e relevo SVG.
- Perfil de fatiamento pelo painel (Fatiador › Fabricante › Impressora › Bico › Processo › Filamento).
- Custos, preço por loja (venda direta, ML, Shopee, AliExpress), tabela de preços em CSV, vendas, produção, filamentos.
- Servidor local com dados em `_meus_dados/`, backups, tarefas com progresso e histórico, fatiador configurável.
- Camada Mac/Windows/Linux (`plataforma.py` + `config.json`); Windows ainda não testado.
