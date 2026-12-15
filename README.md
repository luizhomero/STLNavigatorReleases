# STL Navigator

**Sua biblioteca de modelos 3D organizada, em 3D, fatiada e com preço — no seu computador.**

![versão](https://img.shields.io/badge/versão-0.1.20-2f9e6e) ![licença](https://img.shields.io/badge/licença-MIT-blue) ![macOS](https://img.shields.io/badge/macOS-11%2B-black) ![Windows](https://img.shields.io/badge/Windows-10%2F11-0078d4)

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
   - `STLNavigator-0.1.20-macOS.zip`
   - `STLNavigator-0.1.20-Windows.zip`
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

## Novidades da 0.1.20

Calculadora de custos e preços, topo com faixa de ferramentas, moeda de baioneta v4 e gerador de capas de celular (em teste).

- **Topo em duas linhas:** busca e informações em cima; embaixo, uma faixa de ferramentas (ribbon) com grupos — **Criar** (geradores, como 📱 Criar capa), **Vender e produzir** (🧮 Calculadora, ⚙ Custos, 📊 Painel) e **Sistema** (🛠 Tarefas, ✨ Novidades, aviso de versão nova). Botões com ícone em cima e texto embaixo; no celular a faixa rola na horizontal e os rótulos dos grupos somem.
- **Calculadora de custos e preços:** botão **🧮 Calculadora** no topo (gramas, horas, quantidade, preço e embalagem), com as mesmas contas da aba Custo e venda, e **🧮 Simular na calculadora** no modelo. Taxas das lojas de 12/2026 editáveis faixa por faixa em ⚙ Custos: Mercado Livre com o fixo por faixa ou valor manual, Shopee com a opção vendedor CPF (+R$ 3), novo canal **TikTok Shop** com o Programa de Taxas de Envio. Preço de anúncio exato por faixa. Preço de **lojista** e **desconto por quantidade**. Seção **📦 Embalagem** em cada modelo, com sugestão de caixa conforme a quantidade do pedido, extras e etiqueta. **📋 Copiar orçamento** (para o cliente) e **📋 Copiar resumo** de custos. Taxas: conferir na central do vendedor.
- **Moeda de baioneta para a capa Moto G82 v4:** as moedas agora têm 1,6 mm (fundo de 1,2 + desenho de 0,4), a aba 0,8 mm e o ressalto da trava 0,30 mm, porque a v3 impressa não girava. As moedas antigas, de 1,4 mm, não servem na capa v4: o **🪙 Refazer** de uma delas volta as medidas do Encaixe ao padrão novo e avisa.
- **Gerador de capas de celular (em construção):** motor `capa_celular` com a geometria da capa Moto G82 v4 (bumper ou de deslizar, peça de teste, encaixe da moeda), agora com as medidas do aparelho como parâmetros. Os geradores podem rodar sem arquivo de entrada. Cadastro de telefones (Moto G82/G52 e Galaxy A37 5G, cada medida com a origem: oficial, medido ou estimado), com os seus aparelhos salvos à parte e **🔎 Buscar medidas** pelo Gemini, que só sugere. Botão **📱 Criar capa** no topo do navegador: a página mostra de onde vem cada medida (oficial, medida, estimada, alterada), prévia de frente, verso e lado, 3D e Salvar em Pessoais › Capas. Traseira com 14 padrões (hexágonos, ondas, células irregulares, painéis, kumiko, anéis…), girar e arredondar, em baixo-relevo, vazado, colorido (2ª cor) ou trama do fatiador (modificador no 3MF); proteção da câmera e fendas de alívio nos cantos. Desenho na traseira: texto, SVG, PNG/JPG ou STL (enviado pela página ou do modelo), em negativo, positivo, vazado com pontes ou colorido. Botões dos dois lados, 2ª janela (Camera Control), bolsão do platô da câmera e rebaixo para anel MagSafe; cadastro com iPhone 18/17 Pro Max, 18/17 Pro, iPhone 13 e Galaxy S25+ (estimados, a testar). Estilos das capas xt2205: traseira aberta (com ilha para a moeda), nervuras de pegada nas laterais e ranhuras finas na traseira. Depois da impressão de 13/12: aba em degrau (segura o aparelho), linguetas do volume mais macias e ajustáveis, botões do Moto G82 reposicionados. Buscar medidas: escolher os campos e aplicar ao aparelho atual ou criar um cadastro já preenchido; botão 💾 Salvar / editar nos aparelhos do usuário. Volume em botões (linguetas) ou vazado (janela como a do power).

Histórico completo: [CHANGELOG.md](CHANGELOG.md).

## Licença

**MIT** — use, modifique e compartilhe à vontade, mantendo o aviso de copyright. Texto completo em [LICENSE](LICENSE).
Componentes de terceiros (three.js, fflate, bibliotecas Python) e as licenças deles: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Créditos

[three.js](https://threejs.org) no visualizador 3D. Ideias de interface inspiradas no
[Manyfold](https://github.com/manyfold3d/manyfold) (sem código dele). Feito por [@luizhomero](https://github.com/luizhomero).
