# STL Navigator

**Sua biblioteca de modelos 3D organizada, em 3D, fatiada e com preço — no seu computador.**

![versão](https://img.shields.io/badge/versão-0.1.25-2f9e6e) ![licença](https://img.shields.io/badge/licença-MIT-blue) ![macOS](https://img.shields.io/badge/macOS-11%2B-black) ![Windows](https://img.shields.io/badge/Windows-10%2F11-0078d4)

O STL Navigator transforma uma pasta cheia de STL, 3MF, ZIP e RAR num catálogo navegável: miniaturas, busca, categorias,
visualização em 3D, tempo e peso reais de impressão (fatiando com o seu fatiador) e preço sugerido para vender em
venda direta, Mercado Livre, Shopee e AliExpress.

Tudo roda **no seu computador**: um pequeno servidor local (`127.0.0.1`) + uma página no seu navegador. Seus arquivos e
seus dados não vão para nenhum servidor.

---

## Recursos

**Organizar e encontrar**
- Catálogo de qualquer pasta: `Categoria/Modelo/…`, arquivos soltos, ZIP/RAR/7Z (lê o conteúdo sem extrair).
- Busca avançada: `caneca time`, `"frase exata"`, `-funko`, `a ou b`, `tag="presente"`, `h<2`, `g<50`, `lucro>15`.
- Áreas e categorias no menu, com editor e **organizador automático**.
- Avaliações (estrelas, favoritos, etiquetas, anotações), renomear para exibição, seleção e edição em massa.
- Painel de problemas: arquivos duplicados, STL em texto (ASCII), malhas com furos, modelos sem miniatura.

**Ver e preparar**
- **Visualizador 3D** de STL/3MF no navegador (inclusive dentro de ZIP/RAR), com medidas e "cabe na mesa?".
- Capas geradas em 3D para modelos sem foto.
- **Abrir no seu fatiador** (Snapmaker Orca, OrcaSlicer, Bambu Studio, Creality Print, PrusaSlicer, Cura…) com um clique.
- **Split3MF**: abre o site de dividir modelos (por cor, em peças, com conectores) com o arquivo pronto para arrastar.

**Fatiar e precificar**
- Fatiamento real em lote (família Orca) com o perfil que você escolhe: fatiador › fabricante › impressora › bico ›
  processo › filamento — inclusive os seus presets personalizados.
- Custo por peça: filamento, energia, depreciação da impressora, margem de falhas.
- **Preço sugerido por loja** já com as taxas de cada uma; tabela de preços em CSV.
- Vendas, fila de produção e estoque de filamento com painel de lucro.

**Manter**
- Tarefas pelo painel (importar downloads, atualizar a biblioteca, fatiar, analisar) com progresso e histórico.
- **Atualização com um clique** quando sai versão nova.
- Backup automático dos seus dados.

---

## Requisitos

| | macOS | Windows |
|---|---|---|
| Sistema | macOS 11 ou mais novo (Apple Silicon ou Intel) | Windows 10 (1803+) ou 11 |
| Obrigatório | Python 3.10+ e internet na instalação | Python 3.10+ e internet na instalação |
| Recomendado | git, um fatiador (ex.: Snapmaker Orca, OrcaSlicer) | git, winget, um fatiador |
| Opcional | OpenSCAD (miniaturas de STL sem foto) | OpenSCAD |

Não sabe se tem? O instalador **confere tudo e oferece instalar** o que faltar (Mac: Homebrew ou páginas oficiais;
Windows: `winget`).

---

## Instalação

1. Baixe o zip do seu sistema na página de **[Releases](https://github.com/luizhomero/STLNavigatorReleases/releases/latest)**:
   - `STLNavigator-0.1.25-macOS.zip`
   - `STLNavigator-0.1.25-Windows.zip`
2. Descompacte numa pasta sua (ex.: `Documentos/STLNavigator`) — **fora** da pasta dos seus modelos.
3. Rode o instalador:

### macOS
- Duplo clique em `instalar/Instalar STL Navigator.command`.
- Se o macOS bloquear ("não é possível abrir porque é de um desenvolvedor não identificado"): clique com o
  **botão direito › Abrir › Abrir**. Isso só é preciso na primeira vez.
- No fim, o app **STL Navigator** fica em *Aplicativos* (Launchpad/Spotlight). O instalador pergunta se deve iniciar
  junto com o Mac.

### Windows
- Duplo clique em `instalar\Instalar STL Navigator.bat`.
- Se aparecer "O Windows protegeu o computador": **Mais informações › Executar assim mesmo**.
- No fim, os atalhos **STL Navigator** ficam no Menu Iniciar e na Área de Trabalho. O instalador pergunta se deve
  iniciar junto com o Windows.

---

## Primeiro uso

Na primeira vez abre um **assistente** no navegador:

1. **Pasta da biblioteca** — escolha a pasta onde estão seus modelos (ou crie uma nova).
2. **Importar de** — pastas de onde copiar arquivos novos (padrão: Downloads).
3. **Fatiador e perfil** — o fatiador que você usa e o perfil do cálculo automático.
4. **Custos** — preço do filamento, energia, preço e vida útil da impressora, margem de lucro.

Pronto: o catálogo abre com a sua biblioteca. Para mudar depois: **📊 Painel › 🛠 Tarefas › ⚙ Sistema › Abrir assistente**.

## No dia a dia

- **Baixou modelos novos?** Painel › Tarefas › *Importar Downloads* (ou `launchers/Importar Downloads`).
- **Clique num modelo** para ver fotos, 3D, arquivos, custo e preço por loja; *Abrir no fatiador* ou *Split3MF*.
- **Tempo e peso reais:** Painel › Tarefas › *Fatiar o que falta* (roda em segundo plano, um arquivo por vez).
- **Preços para anunciar:** Painel › Tarefas › *Recalcular preços* › *Tabela (CSV)*.

## Atualizar

O programa verifica uma vez por dia. Quando há versão nova aparece **⬆ Versão X.Y.Z** no topo — clique e depois em
**Atualizar agora**. Seus dados não mudam.

## Desinstalar

`instalar/Desinstalar STL Navigator` (`.command` no Mac, `.bat` no Windows). Remove app/atalhos, início automático e o
ambiente Python. **Não apaga** seus modelos nem seus dados.

## Onde ficam seus dados

| O quê | Onde |
|---|---|
| Seus modelos | na pasta da biblioteca — o STL Navigator **não altera** seus arquivos |
| Avaliações, vendas, custos, menu, preços, capas | `<biblioteca>/_meus_dados/` (com backups) |
| Dados gerados (caches, perfis, histórico) | `<biblioteca>/_stlnavigator/` (pode apagar; é refeito) |
| Configuração do computador | `stlnavigator/config.json` na pasta do programa |

---

## Problemas comuns

- **"Python 3.10 ou mais novo não encontrado"** — rode `instalar/Verificar ferramentas` e aceite instalar, ou instale
  pelo [python.org](https://www.python.org/downloads/) (no Windows marque *Add python.exe to PATH*).
- **A página não abre / porta ocupada** — o STL Navigator usa a porta 8765. Feche outra cópia que esteja rodando ou
  mude `porta` em `stlnavigator/config.json`.
- **Biblioteca aparece vazia** — confira a pasta em ⚙ Sistema › Abrir assistente; depois Painel › Tarefas › *Atualizar navegador*.
- **Fatiador não aparece** — instale-o e reabra; ou informe o caminho em Painel › Tarefas › ⚙ Sistema › *Fatiador que você usa*.
- **Tempo/peso não calculados** — o cálculo automático usa fatiadores da família Orca; escolha o perfil em
  Painel › Tarefas › 🎛 Perfil de fatiamento e rode *Fatiar o que falta*.

---

## Novidades da 0.1.25

Galeria de fotos, capas melhores, 3D colorido e animações opcionais na interface.

- **Preferência “Animações” (A1):** em Painel › Tarefas › Sistema › Estilo (e no passo 5 do assistente), Automático / Reduzidas / Desligadas e um interruptor para o contador animado. O padrão é Automático (segue o pedido de “reduzir movimento” do sistema) ([TODO](docs/todo/2026-12-17-animacoes-ui.md)).
- **Passo 0 das animações (CSS puro):** anel de pontos (Dot Ring) nos carregamentos sem percentual e no Personalizar, “✓ Copiado” nos botões de copiar e “✓ Baixado” nos de exportar/CSV; o Personalizar agora respeita a preferência de animações. Corrigido: “Copiado” aparecia mesmo quando a cópia falhava.
- **Passo 1 das animações (calculadora):** os valores grandes (preço, custo, lucro, pedido) sobem até o número novo e a quantidade ganhou botões − e +. Respeita Animações e o interruptor “Contador animado”. Novo componente de terceiros: Anime.js 5.1.0 (MIT, 40 KB) em `vendor/anime`.
- **Passo 2 das animações (catálogo):** o botão ❤ Favorito, na janela do modelo, ganha uma mola curta ao favoritar (só com animações completas).
- **Passo 3 das animações (janela do modelo):** os botões de status (Quero imprimir, Já imprimi, Falhou) ganham a mesma mola curta ao serem ativados.
- **Galeria de fotos do modelo:** a aba Fotos virou galeria. Dá para **colar** uma imagem da área de transferência (⌘V / Ctrl+V), **escolher arquivos**, arrastar e **importar as fotos que vêm dentro do 3MF** (a do designer; o print do perfil só se pedir). A foto do 3MF passa a ser a capa preferida (antes era o print da placa). Recorte quadrado com arrastar e zoom ao usar como capa, e ⭐ numa foto a torna capa. A vista do 3D pode ser guardada na galeria (🖼 Salvar vista).
- **Painel › Tarefas › Importar capas dos projetos originais:** mostra quantos modelos podem melhorar e roda em lote, em segundo plano, trocando só capas automáticas ou antigas (as suas ficam) e importando as fotos extras dos 3MF. Registra o que mudou e **desfaz** (a capa anterior fica guardada).
- **🎨 3D Colorido ⚠:** novo botão ao lado de 🧊 Ver em 3D, que mostra o 3MF com as cores dos filamentos do projeto (leitor próprio num Web Worker: o Goku, com 2,6 milhões de triângulos, abre em ~1,5 s com a janela livre). Pede confirmação em arquivo grande, tem Cancelar, legenda clicável (esconde uma cor), seletor de placa (confere se cabe na mesa) e cai no 3D verde se o arquivo não trouxer cores. “Usar como capa” e “Salvar vista” saem coloridos.
- **Painel › Tarefas › Refazer capas 3D com as cores:** refaz, coloridas, só as capas que o navegador gerou sozinho em verde (3MF até 60 MB); nunca as suas, de fotos ou do 3MF.

Histórico completo: [CHANGELOG.md](CHANGELOG.md).

## Licença

**MIT** — use, modifique e compartilhe à vontade, mantendo o aviso de copyright. Texto completo em [LICENSE](LICENSE).
Componentes de terceiros (three.js, fflate, bibliotecas Python) e as licenças deles: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Créditos

[three.js](https://threejs.org) no visualizador 3D. Ideias de interface inspiradas no
[Manyfold](https://github.com/manyfold3d/manyfold) (sem código dele). Feito por [@luizhomero](https://github.com/luizhomero).
