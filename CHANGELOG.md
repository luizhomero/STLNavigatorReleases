# Changelog

Resumo por versão. Notas completas (o que mudou, onde fica cada coisa, o que foi testado) em
[docs/versoes/](docs/versoes/) — roteiro em [COMO-LANCAR.md](docs/versoes/COMO-LANCAR.md).

## Em desenvolvimento (próximo pacote: 0.2.0 — sai só com os bugs corrigidos e os instaladores .exe/.dmg testados)

(nada ainda)

## 0.1.27 — 18/12/2026 · [nota completa](docs/versoes/0.1.27.md)

Escolha entre só catalogar a pasta, catalogar + importar de Downloads ou biblioteca central.

- **Só catalogar, sem importar:** o passo 2 do assistente (/setup) virou **Como organizar seus modelos?**, com 3 opções: **Só catalogar esta pasta** (nada é copiado; o “Importar Downloads” some), **Catalogar esta pasta e importar só de Downloads** e **Biblioteca central** (o comportamento de antes). O assistente conta os modelos que já estão na pasta e sugere a opção; a primeira importação só vem marcada na biblioteca central. Dá para trocar depois em Sistema › Importações › **Organização**, e cada troca fica no Registro. Quem já usa continua em Biblioteca central.

## 0.1.26 — 18/12/2026 · [nota completa](docs/versoes/0.1.26.md)

Painel › Tarefas abre na hora e atalho para as pastas de importação.

- **Atalho para as pastas de importação:** o quadro Sistema › Importações ganhou o botão destacado **📂 Alterar ou adicionar pastas de importação ↓**, que desce até o campo “Pastas para importar” e já deixa o cursor nele.
- **Painel › Tarefas abre na hora:** a aba desenha com o que já sabe e a contagem de “Importar capas dos projetos originais” chega depois (“contando os projetos…”), em vez de deixar a tela vazia por ~14 s. O servidor responde na hora, recalcula em segundo plano e já deixa a conta pronta ao ligar.
- **Contagem de capas 14 s → 0,2 s:** o que cada 3MF traz (nomes e sha1 das imagens) fica guardado em `_stlnavigator/cache_capas_inventario.json` por arquivo, tamanho e data; só 3MF novo ou alterado é aberto de novo. A galeria e as opções continuam valendo na hora. Pode apagar o arquivo sem risco.

## 0.1.25 — 18/12/2026 · [nota completa](docs/versoes/0.1.25.md)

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

## 0.1.24 — 17/12/2026 · [nota completa](docs/versoes/0.1.24.md)

Correção do fatiador no Windows (fatiador não encontrado) e limites editáveis a qualquer hora.

- **Fatiador não encontrado (Windows):** o fatiamento sempre rodava o caminho padrão do Snapmaker Orca e ignorava o fatiador escolhido em Sistema; quem usa OrcaSlicer ou Bambu Studio via um erro `[WinError 2]` com traceback. Agora usa o caminho do `config.json` se existir, depois o fatiador escolhido em Sistema e, por fim, qualquer fatiador instalado com linha de comando. O log mostra `Fatiador: <caminho> (<origem>)`.
- **Parada limpa:** sem nenhum fatiador (ou se ele falhar ao iniciar), o fatiamento para com uma mensagem clara dizendo o que fazer, em vez de traceback, e o arquivo **não** fica mais marcado como erro/“suspeito”.
- **Limites do fatiamento no quadro “Esta máquina”:** o editor de limites (RAM do Orca, RAM livre mínima, tempo por arquivo) saiu da caixa “Em andamento”, que só existe com o fatiador rodando, e passou para **💻 Esta máquina** (Tarefas › Executar). Dá para deixar os limites prontos antes de começar a fatiar. Na caixa de controle ficou o resumo dos limites e o botão “Ajustar em Esta máquina”.

## 0.1.23 — 17/12/2026 · [nota completa](docs/versoes/0.1.23.md)

Controles do fatiamento no painel e dados da máquina, a partir do feedback de um computador simples no Windows.

- **Controles do fatiamento no painel (Tarefas):** durante o fatiamento aparece uma caixa com **⏸ Pausar / ▶ Retomar** (suspende o Orca na hora e libera a CPU), **⏩ Continuar mesmo assim** (ignora a pausa por pouca RAM livre) e **⏭ Pular arquivo atual** (fica como erro “pulado pelo usuário”). **⚙ Limites** de RAM do Orca, RAM livre mínima e tempo por arquivo mudam sem reiniciar. Funciona também com o fatiador aberto pelo Terminal.
- **Limites automáticos pela RAM da máquina:** antes eram fixos (Orca até 4 GB; pausa com menos de 3 GB livres), e num computador de 8 GB o fatiador ficava parado em “RAM livre abaixo de 3 GB: pausado até liberar” sem nenhum controle. Agora vêm da RAM total (8 GB: Orca até 2 GB, mínimo 1,2 GB livres); 16 GB ou mais fica quase como antes.
- **💻 Esta máquina (Tarefas › Executar):** sistema, CPU, núcleos, RAM livre e total, CPU em uso, disco livre da biblioteca e bateria, mais **📋 Copiar diagnóstico** (versão, máquina, limites, estado do fatiamento e fim do log) para anexar a um pedido de ajuda. O log do fatiador passa a começar com uma linha “Máquina: …”, e a pausa por RAM mostra os números e avisa de novo a cada 5 minutos.
- **Parar de verdade:** parar o fatiador pelo painel encerra também o Orca (mesmo suspenso) e não marca mais o arquivo aberto como “suspeito”.

## 0.1.22 — 17/12/2026 · [nota completa](docs/versoes/0.1.22.md)

O fatiador só fatia o que falta de verdade, e o tempo de cada mesa aparece no modelo.

- **“Fatiar o que falta” não refaz mais tudo ao trocar o perfil:** a tarefa agora fatia só o que **nunca** foi fatiado (arquivos novos ou modificados). O que foi fatiado com um perfil antigo continua valendo e fica “desatualizado”; para recalcular existe a tarefa nova **Refazer com o perfil atual** (`--refazer-perfil`). Em Tarefas, cada botão mostra antes quantos arquivos vai fatiar (novos · com perfil antigo · com erro). O fatiador em loop segue a mesma regra. Antes, uma troca de perfil colocava toda a biblioteca (≈4,4 mil arquivos, horas de trabalho) na fila de “o que falta”.
- **Tempo por mesa no fatiamento:** a caixa "✓ Fatiado" e a aba Custo e venda mostram tempo, filamento, camadas e custo de cada mesa (3MF com várias placas, ou vários arquivos). O fatiador passa a ler as mesas em ordem numérica (a mesa 10 vinha antes da 2) e guarda o número de cada uma.

## 0.1.21 — 16/12/2026 · [nota completa](docs/versoes/0.1.21.md)

Janela do modelo nova: resumo ao lado da foto, abas, ampliar, nova aba e tela cheia na foto/3D.

- **Janela do modelo nova (layout de página):** barra fixa com categoria, ‹ N de M ›, **⤢ Ampliar** e **↗ Abrir em nova aba**; foto grande com um **resumo** ao lado (nome, avaliação, descrição, tempo, filamento, custo e preço sugerido); 3 botões principais e o resto em **⋯ Mais**; abas Resumo · Arquivos · Custo e venda · **Detalhes** (dados do 3MF e o caminho da cópia, que saiu da descrição). No celular vira uma coluna.
- **Foto e 3D do modelo:** botões **⤢ Ampliar a imagem** (ocupa a largura da janela, resumo desce; lembra a escolha) e **⛶ Tela cheia** (duplo clique na foto também; setas passam as fotos; Esc sai). Caixa de progresso do "Fatiar este modelo" com espaçamento melhor.

## 0.1.20 — 15/12/2026 · [nota completa](docs/versoes/0.1.20.md)

Calculadora de custos e preços, topo com faixa de ferramentas, moeda de baioneta v4 e gerador de capas de celular (em teste).

- **Topo em duas linhas:** busca e informações em cima; embaixo, uma faixa de ferramentas (ribbon) com grupos — **Criar** (geradores, como 📱 Criar capa), **Vender e produzir** (🧮 Calculadora, ⚙ Custos, 📊 Painel) e **Sistema** (🛠 Tarefas, ✨ Novidades, aviso de versão nova). Botões com ícone em cima e texto embaixo; no celular a faixa rola na horizontal e os rótulos dos grupos somem.
- **Calculadora de custos e preços:** botão **🧮 Calculadora** no topo (gramas, horas, quantidade, preço e embalagem), com as mesmas contas da aba Custo e venda, e **🧮 Simular na calculadora** no modelo. Taxas das lojas de 12/2026 editáveis faixa por faixa em ⚙ Custos: Mercado Livre com o fixo por faixa ou valor manual, Shopee com a opção vendedor CPF (+R$ 3), novo canal **TikTok Shop** com o Programa de Taxas de Envio. Preço de anúncio exato por faixa. Preço de **lojista** e **desconto por quantidade**. Seção **📦 Embalagem** em cada modelo, com sugestão de caixa conforme a quantidade do pedido, extras e etiqueta. **📋 Copiar orçamento** (para o cliente) e **📋 Copiar resumo** de custos. Taxas: conferir na central do vendedor.
- **Moeda de baioneta para a capa Moto G82 v4:** as moedas agora têm 1,6 mm (fundo de 1,2 + desenho de 0,4), a aba 0,8 mm e o ressalto da trava 0,30 mm, porque a v3 impressa não girava. As moedas antigas, de 1,4 mm, não servem na capa v4: o **🪙 Refazer** de uma delas volta as medidas do Encaixe ao padrão novo e avisa.
- **Gerador de capas de celular (em construção):** motor `capa_celular` com a geometria da capa Moto G82 v4 (bumper ou de deslizar, peça de teste, encaixe da moeda), agora com as medidas do aparelho como parâmetros. Os geradores podem rodar sem arquivo de entrada. Cadastro de telefones (Moto G82/G52 e Galaxy A37 5G, cada medida com a origem: oficial, medido ou estimado), com os seus aparelhos salvos à parte e **🔎 Buscar medidas** pelo Gemini, que só sugere. Botão **📱 Criar capa** no topo do navegador: a página mostra de onde vem cada medida (oficial, medida, estimada, alterada), prévia de frente, verso e lado, 3D e Salvar em Pessoais › Capas. Traseira com 14 padrões (hexágonos, ondas, células irregulares, painéis, kumiko, anéis…), girar e arredondar, em baixo-relevo, vazado, colorido (2ª cor) ou trama do fatiador (modificador no 3MF); proteção da câmera e fendas de alívio nos cantos. Desenho na traseira: texto, SVG, PNG/JPG ou STL (enviado pela página ou do modelo), em negativo, positivo, vazado com pontes ou colorido. Botões dos dois lados, 2ª janela (Camera Control), bolsão do platô da câmera e rebaixo para anel MagSafe; cadastro com iPhone 18/17 Pro Max, 18/17 Pro, iPhone 13 e Galaxy S25+ (estimados, a testar). Estilos das capas xt2205: traseira aberta (com ilha para a moeda), nervuras de pegada nas laterais e ranhuras finas na traseira. Depois da impressão de 13/12: aba em degrau (segura o aparelho), linguetas do volume mais macias e ajustáveis, botões do Moto G82 reposicionados. Buscar medidas: escolher os campos e aplicar ao aparelho atual ou criar um cadastro já preenchido; botão 💾 Salvar / editar nos aparelhos do usuário. Volume em botões (linguetas) ou vazado (janela como a do power).

## 0.1.19 — 06/12/2026 · [nota completa](docs/versoes/0.1.19.md)

Gerador de moedas: botão 🪙 Criar moeda e página Personalizar, no estilo do MakerWorld.

- **🪙 Criar moeda** no detalhe dos modelos com STL/3MF. Abre a página **Personalizar**, que copia a arte para uma moeda de baioneta (Ø50 × 1,4 mm, até 4 cores), com prévia PNG e 3D, campos por grupo, regerar sozinho, histórico e dicas "Não ficou bom?".
- **Baixar, abrir no fatiador ou salvar na biblioteca.** As moedas salvas vão para Pessoais › Moedas com o selo **GERADA**, o link para o modelo original e o botão **🪙 Refazer**.
- **Novas dependências:** manifold3d e shapely, instaladas pelo Atualizar.
- **Para desenvolvedores:** formato genérico `stlnavigator/geradores/<id>/gerador.json`, rotas `/api/gerador*` e `ferramentas/testar_gerador.py`.

## 0.1.18 — 06/12/2026 · [nota completa](docs/versoes/0.1.18.md)

Importações: mover em vez de só copiar, copiar sem gastar espaço, liberar espaço sob demanda e registro de tudo.

- **Importações** (Painel › Tarefas › Sistema): modo por pasta — Copiar (padrão), Mover (confere a cópia e tira o original) ou Copiar sem gastar espaço (Mac, mesmo disco); original para a Lixeira (padrão) ou apagado; zips mantidos (padrão) ou movidos para o Kit.
- **🧹 Liberar espaço:** revisa, por pasta, o que já está no Kit e os zips; você marca e escolhe Lixeira, apagar ou mover o zip para o Kit.
- **📜 Registro:** toda mudança de configuração e toda remoção, com data, hora, usuário e quem fez.
- **Correção:** 3MF corrompido nas pastas de importação interrompia o Importar.

## 0.1.17 — 06/12/2026 · [nota completa](docs/versoes/0.1.17.md)

Controle do servidor: quadro Servidor na página, launcher de duplo clique e link do MakerWorld no detalhe.

- **Quadro Servidor** (Painel › Tarefas › Sistema): endereço, porta, PID, tempo ligado, biblioteca, versão e log; **Reiniciar**, **Desligar** e **Abrir pasta de logs**.
- **Controle STL Navigator** (pasta `launchers`, duplo clique): iniciar em segundo plano, ver se está ligado, parar e ver o log (`.command` no Mac, `.bat` no Windows).
- **Link do MakerWorld no detalhe:** botão a partir do `DesignModelId` dos 3MF baixados do MakerWorld, com link exato editável (✎).

## 0.1.16 — 02/12/2026 · [nota completa](docs/versoes/0.1.16.md)

Correção da tradução em Revisar nomes.

- **Revisar nomes › 🌐 A traduzir:** nova aba com a lista dos nomes que vão para a tradução (e o motivo, se a última tentativa falhar).
- **Correção:** "Traduzir N nome(s)" podia contar um modelo que já tinha nome aceito e não enviar nada, mostrando "Nenhum serviço de tradução respondeu" (bug da 0.1.15).

## 0.1.15 — 02/12/2026 · [nota completa](docs/versoes/0.1.15.md)

Nomes automáticos e revisáveis (do 3MF, com tradução opcional), categoria editável e caixas de mensagem no estilo da página.

- **Nomes automáticos (revisáveis):** o navegador lê dos 3MF o nome do projeto e o designer (os campos da aba Projeto do Snapmaker Orca: `Title`, `Designer`, licença; cache em `_stlnavigator/cache_meta3mf.json`). Nome genérico ou de arquivo ("MODELO 2395998", "Mani_Dock_Max_3MF_optimized", "Body1", nomes em chinês) ganha sugestão — do 3MF, do .zip, da pasta de origem ou do nome limpo; sem fonte boa, fica como "precisa de nome". Nada muda sozinho: **✨ Revisar nome** no modelo e **Painel › Tarefas › Revisar nomes** (filtros, aceitar marcados, "Aceitar todos do 3MF", manter original). Arquivo no disco não é renomeado; o original fica guardado ("voltar ao original"). Nomes bons (como os do kit) não recebem sugestão. Nomes em outro idioma (chinês, japonês, russo…): sugere a parte em letras latinas (ex.: "XBOX Series X") e oferece **🌐 Traduzir (online)** — envia só o texto do nome; Google Tradutor e, se não responder, MyMemory, Google (endereço alternativo) e Lingva; cache em `_stlnavigator/cache_traducoes.json`. Em Painel › Tarefas › Sistema dá para ligar a tradução automática ao abrir Revisar nomes (desligada por padrão). **Chave do Gemini (opcional)**, em Sistema: última tentativa da tradução, em lotes, com limite fixo de 500 nomes por dia; a chave fica no cofre do sistema (Chaves do macOS / criptografada pelo Windows), nunca no config.json, e só o final dela aparece na tela. Quando o nome do projeto no 3MF também está em outro idioma, é ele que é traduzido (ex.: "Mac Mini M4支架" → "Suporte Mac Mini M4", em vez do nome do arquivo); designer sem nome ("user_2188327847") não aparece na grade.
- **Caixas de mensagem no estilo da página:** avisos, confirmações (apagar, parar, aplicar perfil, aceitar do 3MF…) e pedidos de nome (nova categoria/área) usam uma janela própria com os botões do STL Navigator; o botão principal diz a ação ("Apagar", "Fatiar") e fica vermelho quando apaga ou para algo.
- **Categoria editável:** linha "Categoria › Subcategoria ✎" abaixo do nome no detalhe — escolhe entre as existentes ou cria nova; também em lote (Selecionar › Mudar categoria). Fica em `_meus_dados` (a pasta não muda), com "voltar à da pasta"; menu lateral, filtros e busca usam a nova.
- **Criado por:** no detalhe (do 3MF) e na grade ("por …", só quando o título do 3MF combina com o modelo). Busca: `designer="…"`, `sem-nome`, `com-sugestao`.

## 0.1.14 — 02/12/2026 · [nota completa](docs/versoes/0.1.14.md)

Visual novo: botões em relevo, ícones coloridos por função, estilo (claro/escuro e cores) e Novidades da versão.

- **Botões em relevo clássico** (navegador e assistente): fundo cinza com borda clara em cima e escura embaixo, afundam ao clicar; destacam-se melhor no tema escuro. Botões pequenos das listas de arquivos (3D, Orca) no mesmo estilo.
- **Ícones nos botões** no lugar dos emojis (impressora, pasta, engrenagem, download…): traço uniforme, legíveis no claro e no escuro. Vêm embutidos na página (Tabler Icons, licença MIT), funcionam sem internet. Os emojis das categorias da barra lateral continuam. Ícones maiores e com traço mais forte, **coloridos por função** nos botões cinza (imprimir/buscar/baixar em azul, fatiar/ajustes em roxo, sites/capa/favorito em rosa, preço/vendas/pastas em âmbar); no botão principal e na aba ativa seguem a cor do texto.
- **Painel › Tarefas › Sistema › Estilo:** modo **Automático / Claro / Escuro**; **cor de destaque** (Verde, Azul, Roxo, Rosa, Vermelho, Laranja, Âmbar, Grafite — como no macOS); **botões** Sóbrio (cinza + destaque), Tingido (leve tom da cor de destaque) ou Por função (imprimir azul, fatiar/ajustes roxo, sites/capa/favorito rosa, preço/vendas âmbar, pasta/arquivos cinza). Aplica na hora, fica salvo na biblioteca (`_meus_dados`, chave `estilo`) e vale também no assistente; "Voltar ao padrão" desfaz.
- **Novidades** (botão no topo, ao lado de Painel): mostra o que mudou em cada versão, lido deste CHANGELOG; um ponto avisa enquanto a versão atual não foi vista, e depois de atualizar a janela abre sozinha uma vez.
- **Assistente (/setup): novo passo "Estilo"** antes de Concluir — modo, cor de destaque e botões, com amostra ao vivo; grava em `_meus_dados` junto com os custos.

## 0.1.13 — 02/12/2026 · [nota completa](docs/versoes/0.1.13.md)

- **Fatiar este modelo** (detalhe do modelo, ao lado de "Abrir no fatiador"): fatia de novo só os arquivos daquele modelo (STL, 3MF e os de dentro de .zip) com o perfil atual, em segundo plano e com barra de progresso; pode rodar junto com o fatiador em loop. Ao terminar, a página recarrega com tempo, peso e preço novos e grava o preço do modelo na tabela de preços. Um modelo por vez; botão "Parar".
- **💲 Recalcular preço deste** (aba Custo e venda): grava na tabela de preços só o preço daquele modelo, sem rodar "Recalcular preços" para todos. A tabela mostra a data de cada item.

## 0.1.12 — 01/12/2026 · [nota completa](docs/versoes/0.1.12.md)

- **Abrir no fatiador** com o Snapmaker Orca (ou PrusaSlicer) já aberto agora abre o arquivo numa janela nova (`--no-single-instance`; no Mac, `open -n`), em vez de não fazer nada. Os outros fatiadores não aceitam essa opção e seguem como antes.
- **Importar Downloads mais rápido:** o SHA-1 de cada arquivo das pastas de origem fica guardado (`Pessoais/_pessoais_hash.json`, com tamanho e data); nas próximas importações só os arquivos novos ou alterados são lidos de novo (antes, ~3 min relendo ~1 GB a cada vez).
- **Importar Downloads:** um arquivo sem permissão de leitura (ou em uso) é pulado com aviso no log, em vez de interromper a importação inteira.
- **Painel › Tarefas › Sistema › Pastas para importar** agora vem preenchido com as pastas em uso (antes o padrão só aparecia em cinza e sumia ao digitar; salvar gravava só a pasta nova e as padrão deixavam de ser importadas). Dica no campo para pastas de outro disco (`/Volumes/…`, ⌥⌘C no Finder).

## 0.1.11 — 01/12/2026 · [nota completa](docs/versoes/0.1.11.md)

- **Instalador do Windows (.exe) com Python embutido** — `instalar/windows/Construir instalador.bat` gera
  `STL-Navigator-Setup-X.Y.Z.exe` (Inno Setup; instala o que faltar para o build). Instala por usuário, sem
  administrador; desinstalador em "Aplicativos instalados" com opção de remoção completa. Em teste.
- Instalado pelo instalador, a configuração fica na pasta do usuário (`%APPDATA%\STL Navigator`,
  `~/Library/Application Support/STL Navigator`); cópias de zip/git não mudam.
- Assistente: no último passo, **"Fazer a primeira importação ao concluir"** (marcado por padrão) copia os modelos
  das pastas de origem para a biblioteca antes de abrir, com o andamento na tela.
- Tarefas › Executar: barra de progresso também no card da tarefa em execução ("n de N", %, tempo restante); tarefas
  sem contagem no log (Importar, Atualizar navegador) mostram uma barra animada com a última linha.
- Importar: uma importação interrompida não duplica mais os arquivos na próxima (antes, os já copiados voltavam como
  "nome (hash)"; no reteste do Windows, 38 modelos viraram 76 arquivos para fatiar). O catálogo é gravado logo após
  as cópias, e um arquivo de mesmo nome e mesmo conteúdo é reaproveitado.

## 0.1.10 — 01/12/2026 · [nota completa](docs/versoes/0.1.10.md)

Correções do reteste da 0.1.9 no Windows (o update pelo navegador e o Importar funcionaram):
- **Fatiar dava "Perfil ausente … 3DPrime PLA Basic @U1"**: o perfil escolhido no assistente/Painel era gravado no
  config.json mas nunca lido (`perfil` ficava fora da configuração carregada), e o padrão embutido era um filamento
  pessoal. Agora o perfil configurado vale; o padrão é "Generic PLA" (aceita o nome da impressora, ex.:
  "Generic PLA @U1 0.4 nozzle"); e, se o perfil não tiver sido gerado, o fatiador gera sozinho antes de começar.
- Painel › Perfil de fatiamento: "Aplicar" dava "perfil não encontrado: filament/3D Prime PETG Basic @U1" — o
  filamento extra do padrão antigo ficava guardado com a tela mostrando "— nenhum —". Agora o Painel usa o que a tela
  mostra (ou o preset de nome parecido), e "Em uso agora" vem do perfil aplicado quando não há perfil no config.
- Importar: sem o aviso "getdata is deprecated" do Pillow no log.

## 0.1.9 — 01/12/2026 · [nota completa](docs/versoes/0.1.9.md)

Correções do reteste da 0.1.8 no Windows:
- **Importar Downloads quebrava** com `UnicodeEncodeError` ao escrever "✓" no log (console do Windows em cp1252):
  todos os scripts agora rodam em modo UTF-8 (`python -X utf8`).
- Assistente, passo 3: o filamento mostrado (1º da lista, ex.: "Generic ASA") era diferente do salvo ("Generic PLA",
  que não existe com esse nome no Windows). Agora escolhe o preset parecido ("Generic PLA @U1 0.4 nozzle") e grava
  o que está na tela; vale também para o processo.
- Desinstalador (Windows): perguntava duas vezes pelo mesmo servidor (o `pythonw` do ambiente cria um processo filho);
  agora uma pergunta por servidor.

## 0.1.8 — 01/12/2026 · [nota completa](docs/versoes/0.1.8.md)

Correções para o reteste no Windows (junta tudo desde a 0.1.4 publicada: 0.1.5, 0.1.6, 0.1.7 e o abaixo):
- Desinstalador com **remoção completa** (Mac e Windows) para testar a instalação do zero: configuração, dados gerados,
  modelos importados, `_meus_dados` (só digitando APAGAR) e a pasta do programa; para também o servidor de outra cópia.

- Página sem textos fixos de uma instalação: impressora (nome, nome curto, tamanho da mesa, processo) vem do perfil de
  fatiamento; nome da biblioteca vem da pasta configurada ("Fatiado na U1", "cabe na mesa da U1 (270 × 270 mm)",
  "Dias de U1" só aparecem para quem usa a U1).
- Tarefas: grupo "Fatiamento" (sem "U1").

## 0.1.7 — 01/12/2026 · [nota completa](docs/versoes/0.1.7.md)

- Windows: "🖥 Terminal" não rodava o comando (usava o pythonw.exe do servidor); tarefas usam python.exe, as de segundo
  plano sem janela preta; título do terminal sem aspas.

## 0.1.6 — 01/12/2026 · [nota completa](docs/versoes/0.1.6.md)

Correções do primeiro teste num Windows real:
- "Rodar" tarefas no Windows dava erro (`creationflags` duplicado): prioridade e grupo de processos agora combinados.
- Snapmaker Orca no Windows é detectado (pasta real `C:\Program Files\Snapmaker_Orca\snapmaker-orca.exe`).
- Fatiador encerrado por tempo/memória também no Windows (`taskkill /T`).
- Importar ignora pastas do próprio STL Navigator e o zip de instalação (ex.: descompactado em Downloads).
- Instaladores avisam quando o programa está dentro de Downloads.

## 0.1.5 — 01/12/2026 · [nota completa](docs/versoes/0.1.5.md)

- Correção: "Parar fatiador" só encerra um Python executando o `fatiar_u1.py` (antes podia pegar um terminal que só
  tivesse o nome no comando).
- Atualizador consulta `refs/heads/main` (não fica preso em cache antigo do GitHub).
- Textos dos scripts sem referências à instalação antiga; backup diário padrão em "Documentos/STL Navigator - backup".
- Licenças de terceiros (`THIRD_PARTY_NOTICES.md`) incluídas no pacote.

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
