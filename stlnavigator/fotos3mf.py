"""Fotos que o 3MF traz dentro (lógica pura, sem servidor): os 3MF do MakerWorld / Bambu / Snapmaker Orca guardam a foto do
designer em Auxiliaries/. Aqui se decide quais imagens valem a pena e se leva para a galeria (galeria.py).

  Auxiliaries/Model Pictures/*        foto(s) do designer (a que interessa)
  Auxiliaries/Profile Pictures/*      print do perfil de impressão (ex.: as 16 placas); só se o usuário pedir
  Auxiliaries/.thumbnails/thumbnail_middle.png   versão reduzida da foto do designer; só quando NÃO há Model Pictures

Nada aqui abre o 3MF em app nenhum: só lê a lista de nomes e os bytes das imagens escolhidas.
"""
import hashlib, io, zipfile

import galeria as G

EXT = ('.jpg', '.jpeg', '.png', '.webp')
GRUPOS = ('modelo', 'perfil', 'miniatura')


def grupo(nome):
    """'modelo' | 'perfil' | 'miniatura' | None, pelo caminho dentro do 3MF (sem diferenciar maiúsculas)."""
    n = str(nome or '').replace('\\', '/').lower()
    if n.endswith('/') or not n.endswith(EXT) or '..' in n.split('/') or n.startswith('/'):
        return None
    if n.startswith('auxiliaries/model pictures/'):
        return 'modelo'
    if n.startswith('auxiliaries/profile pictures/'):
        return 'perfil'
    if n == 'auxiliaries/.thumbnails/thumbnail_middle.png':
        return 'miniatura'
    return None


def escolher(nomes, incluir_perfil=False):
    """Membros a importar, em ordem: fotos do designer; depois (se pedido) os prints do perfil. A miniatura só entra quando
    não há foto do designer (ela é a mesma foto, menor). Ordem estável pelo nome."""
    por = {g: sorted(n for n in nomes if grupo(n) == g) for g in GRUPOS}
    r = list(por['modelo'])
    if not r:
        r += por['miniatura']
    if incluir_perfil:
        r += por['perfil']
    return r


_PLACA_FORA = ('pick', 'top', 'no_light')


def ordem_capa(nomes):
    """Candidatas à miniatura do card, da melhor para a pior: foto do designer > a miniatura dele > a prévia da placa do
    fatiador (Metadata/plate_N.png; plate_1 primeiro; sem pick/top/no_light). O print do perfil nunca serve de capa."""
    nomes = list(nomes)
    por = {g: sorted(n for n in nomes if grupo(n) == g) for g in GRUPOS}
    placas = sorted((n for n in nomes if str(n).lower().startswith('metadata/') and str(n).lower().endswith('.png')
                     and not any(x in str(n).lower() for x in _PLACA_FORA)),
                    key=lambda n: ('plate_1' not in n.lower(), 'thumbnail' not in n.lower(), len(n)))
    return por['modelo'] + por['miniatura'] + placas


def capa_3mf(origem, so_auxiliar=False):
    """(nome, bytes) da melhor imagem do 3MF para ser a miniatura (a primeira de `ordem_capa` que é imagem de verdade), ou None.
    so_auxiliar: só a foto/miniatura do designer (Auxiliaries/), nunca a prévia da placa (Metadata/) — o lote de capas usa."""
    try:
        zf = _abrir(origem)
    except (zipfile.BadZipFile, OSError):
        return None
    with zf:
        for n in ordem_capa(zf.namelist()):
            if so_auxiliar and grupo(n) is None:
                continue
            try:
                if zf.getinfo(n).file_size > G.MAX_BYTES:
                    continue
                b = zf.read(n)
            except (KeyError, zipfile.BadZipFile, RuntimeError, OSError):
                continue
            if G.tipo_da_imagem(b[:16]):
                return n, b
    return None


def _abrir(origem):
    return zipfile.ZipFile(io.BytesIO(origem) if isinstance(origem, (bytes, bytearray)) else origem)


def ler(origem, incluir_perfil=False):
    """[(nome, grupo, bytes)] das imagens escolhidas que existem de verdade (assinatura JPEG/PNG/WebP, até 8 MiB).
    `origem` = caminho do .3mf ou os bytes dele. 3MF que não abre como zip = lista vazia."""
    try:
        zf = _abrir(origem)
    except (zipfile.BadZipFile, OSError):
        return []
    r = []
    with zf:
        for n in escolher(zf.namelist(), incluir_perfil):
            try:
                if zf.getinfo(n).file_size > G.MAX_BYTES:
                    continue
                b = zf.read(n)
            except (KeyError, zipfile.BadZipFile, RuntimeError, OSError):
                continue
            if G.tipo_da_imagem(b[:16]):
                r.append((n, grupo(n), b))
    return r


def inventario(origem, com_capa=False):
    """A parte cara de `avaliar`, que só depende do 3MF: {'imgs': [[nome, grupo, sha1]], 'capa': bytes da foto do designer ou None}.
    `com_capa` também mede a foto que o lote de capas usaria (capa_3mf, só Auxiliaries/). JSON puro: dá para guardar em disco."""
    r = {'imgs': [[n, g, hashlib.sha1(b).hexdigest()] for n, g, b in ler(origem, True)]}
    if com_capa:
        c = capa_3mf(origem, so_auxiliar=True)
        r['capa'] = len(c[1]) if c else None
    return r


def avaliar_inventario(inv, ja=(), incluir_perfil=False):
    """Mesma conta de `avaliar`, a partir do `inventario` (sem abrir o 3MF)."""
    ja = set(ja)
    todos = inv['imgs']
    pegar = set(escolher([n for n, _, _ in todos], incluir_perfil))
    hs, novas = set(), 0
    for n, _, h in todos:
        if n not in pegar or h in hs:
            continue
        hs.add(h)
        novas += h not in ja
    do_designer = {h for _, g, h in todos if g == 'modelo'}
    return {'total': len(hs), 'novas': novas, 'repetidas': len(hs) - novas,
            'perfil': len({h for _, g, h in todos if g == 'perfil'} - do_designer)}


def avaliar(origem, ja=(), incluir_perfil=False):
    """O que a importação faria, sem gravar: {'total', 'novas', 'repetidas', 'perfil'}. `ja` = sha1 das fotos que a galeria já tem.
    `perfil` = quantos prints do perfil, diferentes das fotos do designer, existem (mesmo com incluir_perfil=False), para a interface oferecer a caixa."""
    return avaliar_inventario(inventario(origem), ja, incluir_perfil)


def importar(gal, mid, origem, incluir_perfil=False):
    """Leva as fotos para a galeria do modelo. Devolve {'novas', 'repetidas', 'ignoradas', 'primeira', 'adicionadas'}: `primeira` = nome do
    arquivo da primeira foto NOVA (para o cartão virar capa). Respeita o limite de 40 fotos (o que sobra vai para 'ignoradas')."""
    novas = repetidas = ignoradas = 0
    primeira = None
    adicionadas = []   # nomes dos arquivos novos na galeria (o lote guarda para poder desfazer a passada)
    for n, _, b in ler(origem, incluir_perfil):
        try:
            e, novo = gal.adicionar(mid, b, '3mf', n.rsplit('/', 1)[-1])
        except G.GaleriaErro:
            ignoradas += 1
            continue
        if novo:
            novas += 1
            adicionadas.append(e['f'])
            primeira = primeira or e['f']
        else:
            repetidas += 1
    return {'novas': novas, 'repetidas': repetidas, 'ignoradas': ignoradas, 'primeira': primeira, 'adicionadas': adicionadas}
