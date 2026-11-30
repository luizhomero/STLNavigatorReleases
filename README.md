# STL Navigator

Navegador local para organizar, ver em 3D, fatiar e precificar sua biblioteca de modelos 3D (STL / 3MF / ZIP / RAR).
Roda no seu computador (servidor em `127.0.0.1` + página no navegador); seus arquivos não saem da sua máquina.

**Versão atual: 0.1.4** · Licença MIT · macOS e Windows

## Baixar e instalar

1. Em **[Releases](https://github.com/luizhomero/STLNavigatorReleases/releases)**, baixe o zip do seu sistema:
   `STLNavigator-0.1.4-macOS.zip` ou `STLNavigator-0.1.4-Windows.zip` (ou "Code › Download ZIP" aqui em cima).
2. Descompacte numa pasta sua (ex.: Documentos/STLNavigator) — **fora** da pasta dos seus modelos.
3. Rode o instalador:
   - **macOS:** `instalar/Instalar STL Navigator.command` — se o Mac bloquear, clique com o botão direito › **Abrir**.
   - **Windows:** `instalar\Instalar STL Navigator.bat` — se aparecer "O Windows protegeu o computador", clique em
     **Mais informações › Executar assim mesmo**.
4. O instalador confere as ferramentas (Python 3.10+, internet, git, fatiador, OpenSCAD), oferece instalar o que faltar,
   cria o app (Mac) ou os atalhos (Windows) e abre o **assistente**: pasta dos modelos, fatiador e perfil, custos.

Para conferir as ferramentas a qualquer momento: `instalar/Verificar ferramentas`.
Para atualizar: o programa avisa quando há versão nova (**⬆** no topo) — Painel › Tarefas › Sistema › Atualizar.
Para remover: `instalar/Desinstalar STL Navigator` (não apaga seus modelos nem seus dados).

## Novidades da 0.1.4

- Primeira versão publicada no repositório público de releases (luizhomero/STLNavigatorReleases), com zips de
  instalação para macOS e Windows.
- Atualizador (instalação por zip) verifica e baixa do repositório público.
- Tarefas do kit Central3D só aparecem quando o módulo `kits/central3d` existe (o pacote público não o traz).

Histórico completo: [CHANGELOG.md](CHANGELOG.md).

## Créditos

[three.js](https://threejs.org) (MIT) no visualizador 3D. Ideias inspiradas no [Manyfold](https://github.com/manyfold3d/manyfold)
(sem código dele).
