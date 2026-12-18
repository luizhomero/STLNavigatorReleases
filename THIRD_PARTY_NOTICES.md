# Licenças de terceiros

O STL Navigator é distribuído sob a licença **MIT** (ver [LICENSE](LICENSE)). Ele usa os componentes abaixo, de
outros autores, cada um com a sua própria licença.

## Incluído no pacote

| Componente | Versão | Licença | Onde |
|---|---|---|---|
| [three.js](https://threejs.org) (núcleo, STLLoader, 3MFLoader, OrbitControls, BufferGeometryUtils) | r187 | MIT | `stlnavigator/vendor/three/` (texto completo em `stlnavigator/vendor/three/LICENSE`) |
| [fflate](https://github.com/101arrowz/fflate) (descompactação de 3MF, junto com o three.js) | — | MIT | `stlnavigator/vendor/three/examples/jsm/libs/fflate.module.js` |
| [Anime.js](https://animejs.com) (animações: `animate` e `spring`, build enxuto em ESM; gerado por `ferramentas/construir_vendor_anime.sh`) | 5.1.0 | MIT | `stlnavigator/vendor/anime/` (texto completo em `stlnavigator/vendor/anime/LICENSE`) |

## Instalado pelo instalador (não vem no pacote; baixado do PyPI)

| Pacote | Licença | Para quê |
|---|---|---|
| [psutil](https://github.com/giampaolo/psutil) | BSD-3-Clause | vigia de memória no fatiamento e na análise de malhas |
| [NumPy](https://numpy.org) | BSD-3-Clause (e componentes 0BSD, MIT, Zlib, CC0) | análise de malhas |
| [trimesh](https://github.com/mikedh/trimesh) | MIT | medidas e verificação de malha fechada |
| [manifold3d](https://github.com/elalish/manifold) | Apache-2.0 | geradores: sólidos, booleanas e extrusão |
| [Shapely](https://github.com/shapely/shapely) | BSD-3-Clause | geradores: geometria 2D |
| [Pillow](https://python-pillow.org) | MIT-CMU (HPND) | miniaturas fora do macOS e geração do ícone |
| [gdown](https://github.com/wkentaro/gdown) | MIT | opcional: downloads do Google Drive |

## Programas externos (não incluídos; usados se estiverem instalados)

Python, git, Snapmaker Orca / OrcaSlicer / Bambu Studio e outros fatiadores, OpenSCAD — cada um com a sua licença,
instalados pelo próprio usuário (o verificador de ferramentas só aponta para as páginas oficiais ou para o Homebrew/winget).

## Inspiração

Algumas ideias de interface vieram do [Manyfold](https://github.com/manyfold3d/manyfold) (AGPL-3.0).
**Nenhum código do Manyfold foi copiado**; o STL Navigator é uma implementação independente.
