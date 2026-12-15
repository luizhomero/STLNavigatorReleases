# Geradores

Um gerador cria um modelo novo a partir de um modelo da biblioteca e de parâmetros, como o "Personalizar" do
MakerWorld. Cada um fica numa pasta própria:

```
geradores/
  esquema.py              validação dos parâmetros (servidor e gerador usam o mesmo)
  <id>/
    gerador.json          esquema: título, botão, entradas aceitas, grupos e campos
    gerar.py              motor
    ...                   o que mais o motor precisar (ex.: modelo.3mf com os perfis)
```

## gerador.json

- `id`, `versao`, `titulo`, `botao` (texto do botão no detalhe), `descricao` e `entradas` (extensões aceitas).
- `entrada_opcional` (opcional): `true` = o gerador roda sem arquivo (a página não pede modelo; `gerar.py` recebe
  `--entrada` só quando houver um). A página então deixa enviar o arquivo do computador (`acao: enviar_arte`:
  vai para `_stlnavigator/geradores/<id>/artes/`, guarda os 40 mais recentes, até 20 MB).
- `catalogo` (opcional): `{arquivo, padrao, titulo, campos}`. Itens prontos em `geradores/<id>/<arquivo>` e os do
  usuário em `_stlnavigator/geradores/<id>/<arquivo>`; cada item traz `valores` (só dos `campos`), `origens`
  (oficial / medido / estimado), `fontes`, `notas` e `aprovado`. Código em `stlnavigator/catalogo.py`.
- `grupos`: lista de `{id, titulo, avancado?, aviso?, arquivo?, campos}`. A página desenha os grupos na ordem e deixa
  fechados os que têm `avancado: true`. `arquivo` põe o seletor/envio de arquivo dentro desse grupo: `true` no fim, ou o id do campo depois do qual ele entra.
- Campo: `{id, rotulo, tipo, padrao, min?, max?, passo?, unidade?, escolhas?, ajuda?, mostrar_se?, atalhos?}`. Os tipos
  estão em `esquema.py`.
  - `mostrar_se`: o campo só aparece quando outro campo (bool) está ligado, ou com `campo=valor` quando uma escolha
    tem aquele valor; várias condições com `&`. Exemplo: a cor do anel só com o anel; `bot_modo=flex&vol_estilo=janela`.
  - `atalhos`: botões que somam um valor, `[[delta, rótulo], ...]`. Exemplo: girar ↺ 90° / 180° / ↻ 90°.
- `dicas` (opcional): a caixa "Não ficou bom?" da página, `[{problema, rotulo, params? | somar? | alternar? | foco?}]`.
  - `params` aplica valores e gera de novo;
  - `somar` soma ao valor atual;
  - `alternar` inverte um bool;
  - `foco` só leva até o campo.
- `instrucoes` (opcional): a lista da caixa "Impressão e encaixe".

## Página

`/Navegador/gerador.html?g=<id>&m=<id do modelo>[&run=<execução>][&t=<título>]`, servida pelo servidor direto do código
(`stlnavigator/gerador.html`). Ela desenha o esquema, roda pelo `POST /api/gerador` e mostra a prévia PNG ou o 3D.
Com `run=`, abre aquela geração com os parâmetros dela ("refazer").

## gerar.py

```
gerar.py gerar    --entrada ARQ --params params.json --pasta SAIDA
gerar.py analisar --entrada ARQ --params params.json --pasta SAIDA   # sem o arquivo final; só prévia e dados
gerar.py autoteste --pasta SAIDA                                       # sem arquivos do usuário
```

- Sempre grava `SAIDA/resultado.json`, com `{"ok": true, ...}` ou `{"ok": false, "erro": "..."}`. Sai com o código 2
  quando dá erro.
- Os parâmetros que faltarem usam o padrão. Cada valor é conferido de novo por `esquema.validar`.
- Roda com `python -I` (o motor põe a própria pasta e `geradores/` no `sys.path`).

## Módulos comuns

- `esquema.py`: o formato do `gerador.json` e a validação dos parâmetros.
- `saida3mf.py`: grava o 3MF do Snapmaker Orca (vários objetos, uma parte por filamento) usando os perfis de um
  `modelo.3mf` do gerador; troca as cores e o tipo dos filamentos.
- `render.py`: prévia PNG com pillow (z-buffer, sombreamento, várias vistas lado a lado na mesma escala) e miniatura.

## Geradores

| id | O que faz |
|---|---|
| `capa_celular` | Capa de celular paramétrica (veio da capa Moto G82 v4) com cadastro de aparelhos: bumper ou de deslizar, peça de teste, botões com linguetas, cantos reforçados; traseira com 14 padrões (baixo-relevo, vazado, colorido ou trama do fatiador), moeda de baioneta ou emblema e desenho de texto, SVG, PNG/JPG ou STL (negativo, positivo, vazado com pontes ou colorido). Arquivo de entrada opcional (só para o desenho). `arte.py` lê os desenhos. |
| `moeda_baioneta` | Copia a arte de um STL ou 3MF para uma moeda de Ø50 × 1,6 mm com encaixe de baioneta (capa Moto G82 v4), com até 4 cores. Usa os perfis da Snapmaker U1 de `modelo.3mf`, onde só os perfis ficam, sem malhas. |
