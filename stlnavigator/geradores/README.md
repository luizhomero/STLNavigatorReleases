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
- `grupos`: lista de `{id, titulo, avancado?, aviso?, campos}`. A página desenha os grupos na ordem e deixa
  fechados os que têm `avancado: true`.
- Campo: `{id, rotulo, tipo, padrao, min?, max?, passo?, unidade?, escolhas?, ajuda?, mostrar_se?, atalhos?}`. Os tipos
  estão em `esquema.py`.
  - `mostrar_se`: o campo só aparece quando outro campo (bool) está ligado. Exemplo: a cor do anel só com o anel.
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

## Geradores

| id | O que faz |
|---|---|
| `moeda_baioneta` | Copia a arte de um STL ou 3MF para uma moeda de Ø50 × 1,4 mm com encaixe de baioneta (capa Moto G82 v3), com até 4 cores. Usa os perfis da Snapmaker U1 de `modelo.3mf`, onde só os perfis ficam, sem malhas. |
