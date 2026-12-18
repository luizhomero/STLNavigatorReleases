"""Gera o índice da biblioteca e os dados do navegador local.

Uso:  python3 gerar_navegador.py "<biblioteca>"

Saídas (dentro da biblioteca):
  INDICE.md                  índice em texto, por categoria
  Navegador/index.html       navegador (copiado de stlnavigator/navegador.html)
  Navegador/data.js          dados de todos os modelos
  Navegador/thumbs/<id>.jpg  miniaturas (geradas só se ainda não existirem)
  Navegador/avaliacoes.js    suas avaliações (de avaliacoes.json, exportado pelo navegador)

Usa também cache_malhas.json (analisar_malhas.py) na nota "pronto para imprimir".
"""
import json, os, re, sys, shutil, subprocess, urllib.request, zipfile, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plataforma as P   # Mac / Windows / Linux (config.json)
import fotos3mf as FOTOS3MF   # foto do designer dentro do 3MF (Auxiliaries/)


dest = os.path.abspath(sys.argv[1])
here = os.path.dirname(os.path.abspath(__file__))
nav = os.path.join(dest, 'Navegador')
thumbs = os.path.join(nav, 'thumbs')
os.makedirs(thumbs, exist_ok=True)

safe = lambda s: re.sub(r'[\\/:*?"<>|]+', '-', (s or 'Sem categoria')).strip()[:90]
# catálogo do kit (opcional: módulo kits/central3d). Sem ele, o navegador mostra só a biblioteca pessoal.
_cat_p = os.path.join(dest, '_catalogo_completo.json')
cat = json.load(open(_cat_p, encoding='utf-8')) if os.path.exists(_cat_p) else []
# modelos excluídos à mão (ex.: vendidos à parte) — <biblioteca>/_excluidos.json
_exc_p = os.path.join(dest, '_excluidos.json')
EXCLUIDOS = set(json.load(open(_exc_p, encoding='utf-8')).get('ids', {})) if os.path.exists(_exc_p) else set()
cat = [r for r in cat if r['id'] not in EXCLUIDOS]

SECOES = {
    'sec-gta6': 'GTA 6', 'sec-pokemon': 'Pokémon', 'sec-veiculos': 'Carros & Veículos',
    'sec-series': 'Séries & Cinema', 'sec-animes-vip': 'Animes & Heróis', 'sec-articulados': 'Articulados',
    'sec-minifiguras': 'Minifiguras Lego 500%', 'sec-bustos': 'Bustos HQ', 'sec-animais': 'Animais Articulados',
    'sec-canecas': 'Canecas de Time', 'sec-virais': 'Modelos Virais', 'sec-aeromodelos': 'Aeromodelos & RC',
    'sec-natal': 'Natal', 'sec-portacopos': 'Porta Copos & Latas', 'sec-mascotes': 'Mascotes & Clubes',
    'sec-dc-comics': 'Lego 500% & DC', 'sec-funkos': 'Funkos', 'sec-mistas': 'Coleções Mistas',
    'sec-monster': 'Monster', 'sec-bobesponja': 'Bob Esponja', 'sec-minecraft': 'Minecraft',
    'sec-brinquedos': 'Brinquedos & Jogos', 'sec-estadios': 'Estádios de Futebol', 'sec-pocketpals': 'Pocket Pals',
    'sec-chaveiros': 'Chaveiros', 'sec-religiao': 'Arte Sacra', 'sec-dragonball': 'Dragon Ball',
    'sec-fallout': 'Fallout', 'sec-canecas-gamer': 'Canecas Gamer',
    'sec-destaques-dashboard': 'Action Figures & Destaques',
}
IMG = ('.jpg', '.jpeg', '.png', '.webp')
MODEL = ('.stl', '.3mf', '.obj', '.step', '.stp')
ARCH = ('.zip', '.rar', '.7z', '.001')


# conteúdo dos RAR/ZIP/7Z (cacheado; só lê compactados novos) — antes, pois entra na nota
subprocess.run([sys.executable, os.path.join(here, 'listar_compactados.py'), dest])
def _ld(n):
    """Cache em <biblioteca>/_stlnavigator; junta com <biblioteca>/_ferramentas (instalação antiga) se existir,
    ficando com o registro mais novo de cada chave (campo "em" do fatiamento)."""
    novo, velho = P.dados(dest, n), P.legado(dest, n)
    d = json.load(open(novo, encoding='utf-8')) if os.path.exists(novo) else {}
    if velho:
        try:
            for k, v in json.load(open(velho, encoding='utf-8')).items():
                if k not in d or (isinstance(v, dict) and isinstance(d[k], dict) and v.get('em', '') > d[k].get('em', '')):
                    d[k] = v
        except Exception:
            pass
    return d
CMP = _ld('cache_compactados.json')   # "arquivo compactado" -> {"i": [[nome, bytes], ...]}
MAL = _ld('cache_malhas.json')        # "arquivo" ou "zip!membro" -> {"r": [tri, fechada, dx, dy, dz, vol]}
MAL_ZIP = {}
for k_, v_ in MAL.items():
    if '!' in k_ and 'r' in v_:
        MAL_ZIP.setdefault(k_.split('!', 1)[0], []).append(v_['r'])
# fatiamento real na Snapmaker U1 (fatiar_u1.py): "arq|tam|mtime|assin" ou "zip!membro|tam|mtime|assin"
FAT = {}
for k_, v_ in sorted(_ld('cache_fatiamento.json').items(), key=lambda kv: kv[1].get('em', '')):
    FAT[k_.split('|', 1)[0]] = v_   # o mais recente vence (perfil novo substitui o antigo)
# fatiamentos avulsos (--so, ou ajustados à mão, ex.: kit de um 3MF com várias placas) têm prioridade
for k_, v_ in sorted(_ld('cache_fatiamento_avulso.json').items(), key=lambda kv: kv[1].get('em', '')):
    if 'h' in v_ or k_.split('|', 1)[0] not in FAT:
        FAT[k_.split('|', 1)[0]] = v_
FAT_ZIP = {}
for k_, v_ in FAT.items():
    if '!' in k_:
        z_, m_ = k_.split('!', 1); FAT_ZIP.setdefault(z_, []).append((m_, v_))
EM_ALTA = ('DESTAQUE DASHBOARD', 'TENDÊNCIA 3D', 'TOP VIRAL')
PARTE = re.compile(r'\.part0*([2-9]|\d{2,})\.rar$', re.I)


def malha(files):
    rs = []
    for f in files:
        if f['e'] in ('.stl', '.3mf') and 'r' in MAL.get(f['p'], {}):
            rs.append(MAL[f['p']]['r'])
        elif f['e'] == '.zip':
            rs += MAL_ZIP.get(f['p'], [])
    if not rs:
        return None
    test = [r for r in rs if r[1] is not None]
    com_dim = [r for r in rs if None not in r[2:5]]
    maior = max(com_dim, key=lambda r: r[2] ** 2 + r[3] ** 2 + r[4] ** 2) if com_dim else [0, None, None, None, None, None]
    # [analisadas, fechadas, com furos, triângulos, dx, dy, dz da maior peça]
    return [len(rs), sum(1 for r in test if r[1] == 1), sum(1 for r in test if r[1] == 0),
            sum(r[0] or 0 for r in rs), maior[2], maior[3], maior[4]]


def fatiado(files):
    """Soma tempo/peso fatiados na U1. Se o modelo tem 3MF, usa só os 3MF (projeto pronto); senão os STL."""
    res = []  # (ext, resultado)
    for f in files:
        if f['e'] in ('.stl', '.3mf') and f['p'] in FAT:
            res.append((f['e'], FAT[f['p']], os.path.basename(f['p'])))
        elif f['e'] == '.zip':
            res += [(os.path.splitext(m)[1].lower(), v, m.rsplit('/', 1)[-1]) for m, v in FAT_ZIP.get(f['p'], [])]
    if not res:
        return None
    def esperados(ext):  # arquivos desse tipo no modelo (soltos + dentro de .zip; < 1 KB fica de fora, como no fatiador)
        n = sum(1 for f in files if f['e'] == ext and f['s'] >= 1024)
        return n + sum(1 for f in files if f['e'] == '.zip' for nm, sz in CMP.get(f['p'], {}).get('i', [])
                       if nm.lower().endswith(ext) and sz >= 1024 and '__MACOSX' not in nm and not nm.rsplit('/', 1)[-1].startswith('._'))
    # tem 3MF (projeto pronto)? então vale o 3MF, mesmo que ainda não tenha sido fatiado
    ext = '.3mf' if esperados('.3mf') or any(e == '.3mf' and 'h' in v for e, v, _ in res) else '.stl'
    if ext == '.3mf' and not any(e == '.3mf' for e, v, _ in res) and esperados('.3mf'):
        return None
    grp = [v for e, v, _ in res if e == ext]
    ok = [v for v in grp if 'h' in v]
    if not ok:
        return None
    esperado = esperados(ext)
    # mesas: [arquivo, nº da mesa, segundos, gramas, camadas] — só quando há mais de uma (tabela no detalhe)
    mesas = [[nome, (pl[4] if len(pl) > 4 and pl[4] else i + 1), round(pl[0]), round(pl[1], 1), pl[2] if len(pl) > 2 else None]
             for e, v, nome in res if e == ext and 'h' in v for i, pl in enumerate(v.get('p') or [])]
    r = {'h': round(sum(v['h'] for v in ok), 2), 'g': round(sum(v['g'] for v in ok), 1),
            'n': len(ok), 'nt': len(grp), 'esp': max(esperado, len(grp)), 'ref': ext[1:].upper(), 'fil': 'PLA',
            # parcial: falta fatiar algum arquivo OU algum deu erro (ex.: caneca com erro e só o emblema fatiado)
            'parcial': 1 if len(ok) < max(esperado, len(grp)) and not any(v.get('aviso', '').startswith(('kit', 'peças reorg')) for v in ok) else 0,
            'obs': '; '.join(v['aviso'] for v in ok if v.get('aviso'))[:400] or None}
    if len(mesas) > 1:
        r['pl'] = mesas[:60]
    return r


def nota(r, files, imgs, m, pessoal=False):
    """Nota 0–100 'pronto para imprimir' + motivos (+/-)."""
    if not files:
        return 0, ['– Download pendente']
    s, why = 50, []
    def add(v, t):
        nonlocal s; s += v; why.append(('+' if v > 0 else '–') + ' ' + t)
    b = (r.get('badge') or '').upper()
    if 'FOTO REAL' in b or 'FOTO OFICIAL' in b: add(15, 'Foto real da peça impressa')
    elif imgs: add(5, 'Tem fotos na pasta')
    exts = {f['e'] for f in files}
    dentro = [n for f in files if f['e'] in ARCH for n, _ in CMP.get(f['p'], {}).get('i', [])]
    soltos = [f for f in files if f['e'] in MODEL]
    if '.3mf' in exts or any(n.lower().endswith('.3mf') for n in dentro): add(15, 'Tem 3MF (placa pronta)')
    if soltos: add(5, 'Arquivos soltos, sem extrair')
    elif exts & {'.rar', '.7z', '.001'}: add(-5, 'Precisa extrair RAR/7Z')
    if any(PARTE.search(f['p']) for f in files): add(-10, 'RAR dividido em várias partes')
    t = (r.get('title') or '').lower()
    if 'PRINT-IN-PLACE' in b or 'PIP' in b or 'print in place' in t or 'articulad' in t: add(5, 'Print-in-place / articulado')
    if r.get('printTimeHours') and (r.get('weightGrams') or r.get('filamentGrams')): add(5, 'Tempo e filamento informados')
    npecas = len(soltos) + sum(1 for n in dentro if n.lower().endswith(('.stl', '.3mf', '.obj')))
    if npecas > 40: add(-5, f'Muitas peças ({npecas})')
    if pessoal: add(10, 'Arquivo seu (já conhecido)')
    if m:
        test = m[1] + m[2]
        if test:
            fr = m[1] / test
            if fr >= .9: add(10, 'Malhas fechadas (sem furos)')
            elif fr < .5: add(-5, f'{m[2]} de {test} malhas com furos (o fatiador costuma reparar)')
    return max(5, min(100, s)), why


def folder(r):
    return os.path.join(safe(r['category']), safe(f"{r['id']} - {r['title']}"))


def scan(r):
    rel = folder(r)
    absd = os.path.join(dest, rel)
    files, imgs, inside = [], [], []
    if os.path.isdir(absd):
        for root, _, fs in os.walk(absd):
            for f in sorted(fs):
                if f == '.ok' or f.startswith('._'):
                    continue
                p = os.path.join(root, f)
                rp = os.path.relpath(p, dest)
                ext = os.path.splitext(f)[1].lower()
                size = os.path.getsize(p)
                files.append({'p': rp, 's': size, 'e': ext})
                if ext in IMG:
                    imgs.append(p)
                if ext == '.zip':
                    try:
                        with zipfile.ZipFile(p) as z:
                            inside += [os.path.basename(n) for n in z.namelist()
                                       if os.path.splitext(n)[1].lower() in MODEL]
                    except Exception:
                        pass
    return rel, files, imgs, inside


def make_thumb(r, imgs):
    out = os.path.join(thumbs, re.sub(r'[^A-Za-z0-9_.-]', '_', r['id']) + '.jpg')
    if os.path.exists(out) and os.path.getsize(out) > 0:
        return os.path.relpath(out, nav)
    src = None
    if imgs:  # maior foto local costuma ser a melhor
        src = max(imgs, key=os.path.getsize)
    else:
        remote = [u for u in (r.get('images') or []) if u.startswith('https://')]
        if remote:
            u = re.sub(r'=s\d+$', '=s480', remote[0])
            tmp = out + '.dl'
            try:
                with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=20) as resp, open(tmp, 'wb') as fh:
                    fh.write(resp.read())
                src = tmp
            except Exception:
                src = None
    if not src:
        return None
    rc = 0 if P.imagem_jpeg(src, out, 480, 75) else 1
    if src.endswith('.dl'):
        os.remove(src)
    return os.path.relpath(out, nav) if rc == 0 and os.path.exists(out) else None


def build(r):
    rel, files, imgs, inside = scan(r)
    th = make_thumb(r, imgs)
    sec = r.get('sectionId') or ''
    m = malha(files)
    pq, why = nota(r, files, imgs, m)
    b = (r.get('badge') or '').upper()
    u1 = fatiado(files); u1x = None
    kg = r.get('weightGrams') or r.get('filamentGrams')
    # resultado da U1 absurdo perto do informado pelo kit (ex.: 0,1 g contra 145 g): STL em outra escala
    # (metros/polegadas) ou só uma peça minúscula foi fatiada -> descarta e usa o kit, avisando no modelo
    if u1 and kg and u1['g'] < 0.05 * kg:
        u1x = {'h': u1['h'], 'g': u1['g'], 'kg': kg}; u1 = None
    return {
        'pq': pq, 'pw': why, 'm': m, 'u1': u1, 'u1x': u1x,
        'hot': 1 if (b in EM_ALTA or b.startswith('NOVO') or sec == 'sec-virais') else 0,
        'id': r['id'], 't': r['title'],
        'sec': SECOES.get(sec, sec.replace('sec-', '').title() or 'Outros'),
        'sub': r.get('category') or 'Sem categoria',
        'b': r.get('badge'), 'sc': r.get('scale'), 'h': r.get('printTimeHours'),
        'g': r.get('weightGrams') or r.get('filamentGrams'), 'pr': r.get('suggestedPrice'),
        'inf': r.get('infill'), 'ct': r.get('colorTheme'), 'd': r.get('description'),
        'dir': rel, 'th': th, 'f': files, 'z': inside,
        'imgs': [os.path.relpath(p, dest) for p in imgs][:12],
        'drive': r.get('driveUrl') or r.get('downloadUrl'),
        'ok': os.path.exists(os.path.join(dest, rel, '.ok')),
        # data de entrada na biblioteca (ordenar por "adicionados recentemente"): quando o download terminou
        'ad': int(os.path.getmtime(os.path.join(dest, rel, '.ok'))) if os.path.exists(os.path.join(dest, rel, '.ok')) else None,
    }


t0 = time.time()
with ThreadPoolExecutor(8) as ex:
    items = list(ex.map(build, cat))
# itens sem título real (botões do site raspados por engano) ficam fora
items = [i for i in items if i['f'] or i['drive']]

# biblioteca pessoal (gerada por importar_pessoais.py): um item por arquivo
pes_p = os.path.join(dest, 'Pessoais', '_pessoais.json')
if os.path.exists(pes_p):
    for c in json.load(open(pes_p, encoding='utf-8')):
        ap = os.path.join(dest, c['arquivo'])
        if not os.path.exists(ap):
            continue
        sub = c['origem'] + (f" / {c['pasta']}" if c.get('pasta') else '')
        fl = [{'p': c['arquivo'], 's': os.path.getsize(ap), 'e': c['ext']}]
        m = malha(fl)
        pq, why = nota({}, fl, [], m, pessoal=True)
        ger = c.get('gerado') or {}
        if ger:   # feito por um gerador (página Personalizar): diz de onde veio e permite "Refazer"
            o = ger.get('origem') or {}
            desc = (f"Gerada pelo STL Navigator ({ger.get('gerador', '')}) a partir de “{o.get('titulo') or o.get('arquivo') or '?'}”"
                    f"  ·  Arquivo: {os.path.basename(dest)}/{c['arquivo']}")
        else:
            desc = ('Cópia na biblioteca: ' + os.path.basename(dest) + '/' + c['arquivo'] + '  ·  Copiado de (original intacto): '
                    + ' | '.join(o.replace(os.path.expanduser('~'), '~') for o in c['origens']))
        items.append({
            'pq': pq, 'pw': why, 'm': m, 'hot': 0, 'u1': fatiado(fl),
            'id': c['id'], 't': c['titulo'], 'sec': 'Pessoais', 'sub': sub,
            'b': f"{'Gerada' if ger else 'Pessoal'} · {c['ext'][1:].upper()} · {c['data']}", 'sc': None, 'h': None, 'g': None, 'pr': None,
            'inf': None, 'ct': None,
            'd': desc,
            'gr': {'g': ger.get('gerador'), 'run': ger.get('run'), 'o': (ger.get('origem') or {}).get('id'),
                   'ot': (ger.get('origem') or {}).get('titulo')} if ger else None,
            'dir': os.path.dirname(c['arquivo']), 'th': c.get('thumb'),
            'f': fl, 'z': [], 'imgs': [],
            'drive': None, 'ok': True, 'data': c['data'],
            'ad': int(os.stat(ap).st_ctime),  # quando foi copiado para Pessoais (a cópia preserva a data do arquivo, não o ctime)
        })

# biblioteca genérica: qualquer estrutura de pastas fora do kit e de Pessoais.
# <biblioteca>/<Categoria>/<Modelo>/... -> um modelo por pasta (com tudo o que tem dentro);
# arquivos soltos em <Categoria>/ ou na raiz -> um modelo por arquivo.
import hashlib
IGNORAR = {'Navegador', 'Pessoais', '_meus_dados', '_stlnavigator', '_ferramentas'}
dirs_kit = {i['dir'] for i in items}
def _thumb_3mf(p, out):
    """Miniatura a partir do 3MF: foto do designer (Auxiliaries/) > prévia da placa (Metadata/). Ver fotos3mf.ordem_capa."""
    try:
        c = FOTOS3MF.capa_3mf(p)
        if not c:
            return False
        tmp = out + '.' + c[0].rsplit('.', 1)[-1].lower()
        open(tmp, 'wb').write(c[1])
        ok = P.imagem_jpeg(tmp, out, 480, 75); os.remove(tmp)
        return ok
    except Exception:
        return False
def _item_local(rel_dir, arquivos, titulo, sec, sub):
    files, imgs = [], []
    for ap in arquivos:
        e = os.path.splitext(ap)[1].lower()
        try:
            files.append({'p': os.path.relpath(ap, dest), 's': os.path.getsize(ap), 'e': e})
        except OSError:
            continue
        if e in IMG:
            imgs.append(ap)
    if not any(f['e'] in MODEL or f['e'] in ARCH for f in files):
        return None
    iid = 'loc-' + hashlib.sha1((rel_dir + '|' + titulo).encode('utf-8')).hexdigest()[:10]
    th = make_thumb({'id': iid, 'images': []}, imgs)
    if not th:
        m3 = next((ap for ap in arquivos if ap.lower().endswith('.3mf')), None)
        out = os.path.join(thumbs, iid + '.jpg')
        if m3 and (os.path.exists(out) or _thumb_3mf(m3, out)):
            th = os.path.relpath(out, nav)
    m = malha(files)
    pq, why = nota({}, files, imgs, m)
    ad = max((os.path.getmtime(a) for a in arquivos if os.path.exists(a)), default=0)
    return {'pq': pq, 'pw': why, 'm': m, 'hot': 0, 'u1': fatiado(files), 'id': iid, 't': titulo, 'sec': sec, 'sub': sub,
            'b': None, 'sc': None, 'h': None, 'g': None, 'pr': None, 'inf': None, 'ct': None, 'd': None,
            'dir': rel_dir, 'th': th, 'f': files, 'z': [], 'imgs': [os.path.relpath(p, dest) for p in imgs][:12],
            'drive': None, 'ok': True, 'ad': int(ad)}
def _bonito(n):
    return re.sub(r'\s{2,}', ' ', re.sub(r'[_+]+', ' ', os.path.splitext(n)[0] if os.path.splitext(n)[1].lower() in MODEL + ARCH else n)).strip()
locais = []
def _todos(d):
    out = []
    for r, ds, fs in os.walk(d):
        ds[:] = [x for x in ds if not x.startswith('.') and x != '__MACOSX']
        out += [os.path.join(r, f) for f in sorted(fs) if not f.startswith('.') and f != '.ok']
    return out
for nivel1 in sorted(os.listdir(dest)):
    p1 = os.path.join(dest, nivel1)
    if nivel1.startswith(('.', '_')) or nivel1 in IGNORAR:
        continue
    if os.path.isfile(p1):   # arquivo solto na raiz
        if os.path.splitext(nivel1)[1].lower() in MODEL + ARCH:
            it = _item_local('', [p1], _bonito(nivel1), 'Sem pasta', 'Sem pasta')
            it and locais.append(it)
        continue
    if not os.path.isdir(p1) or nivel1 in dirs_kit or any(d.startswith(nivel1 + os.sep) for d in dirs_kit):
        continue   # pasta do kit (já listada pelo catálogo)
    for nome in sorted(os.listdir(p1)):
        p2 = os.path.join(p1, nome)
        if nome.startswith('.'):
            continue
        if os.path.isdir(p2):
            it = _item_local(os.path.relpath(p2, dest), _todos(p2), _bonito(nome), nivel1, nivel1)
        elif os.path.splitext(nome)[1].lower() in MODEL + ARCH:
            it = _item_local(os.path.relpath(p1, dest), [p2], _bonito(nome), nivel1, nivel1)
        else:
            continue
        it and locais.append(it)
items += locais
print(f'{len(locais)} modelos de pastas próprias (fora do kit e de Pessoais)', flush=True)

# metadados dos 3MF (aba "Projeto" do Snapmaker Orca / Bambu): Title = nome do modelo, Designer = criado por.
# Lê só o começo de 3D/3dmodel.model (as malhas ficam em outros arquivos ou depois); cache por tamanho + data.
# DesignModelId/DesignProfileId/DesignRegion: 3MF baixado do MakerWorld (vira o botão "MakerWorld" no detalhe).
import html as _html
from collections import Counter
META_P = P.dados(dest, 'cache_meta3mf.json')
try:
    META = json.load(open(META_P, encoding='utf-8'))
except Exception:
    META = {}
META_NOVO = {}
_RE_META = re.compile(r'<metadata name="(Title|Designer|License|Description|DesignModelId|DesignProfileId|DesignRegion)">(.*?)</metadata>', re.S)
_META_K = {'Title': 't', 'Designer': 'd', 'License': 'l', 'Description': 'x', 'DesignModelId': 'i', 'DesignProfileId': 'p', 'DesignRegion': 'g'}
_META_VER = 2   # muda quando passa a ler campos novos: refaz o cache
def _meta_de(fh):
    with zipfile.ZipFile(fh) as z:
        nome = next((n for n in z.namelist() if n.lower() == '3d/3dmodel.model'), None)
        if not nome:
            return {}
        with z.open(nome) as m:
            txt = m.read(131072).decode('utf-8', 'ignore')
    r = {}
    for k, v in _RE_META.findall(txt):
        v = _html.unescape(_html.unescape(v))
        if k == 'Description':
            v = re.sub(r'<[^>]+>', ' ', v); v = _html.unescape(v)
        v = re.sub(r'\s+', ' ', v).strip()
        if v and v not in ('[]',):
            r[_META_K[k]] = v[:300] if k == 'Description' else v[:160]
    return r
def _meta(rel, membro=None):
    ap = os.path.join(dest, rel)
    try:
        st_ = os.stat(ap)
    except OSError:
        return {}
    ch = rel + ('!' + membro if membro else ''); k = [st_.st_size, int(st_.st_mtime), _META_VER]
    c = META.get(ch)
    if c and c.get('k') == k:
        META_NOVO[ch] = c; return c['r']
    r = {}
    try:
        if membro:
            with zipfile.ZipFile(ap) as zz, zz.open(membro) as fh:
                r = _meta_de(fh)
        else:
            r = _meta_de(ap)
    except Exception:
        r = {}
    META_NOVO[ch] = {'k': k, 'r': r}
    return r
def _meta_item(it):
    rs = []
    for f in it['f']:
        if f['e'] == '.3mf':
            rs.append(_meta(f['p']))
        elif f['e'] == '.zip':
            try:
                with zipfile.ZipFile(os.path.join(dest, f['p'])) as z:
                    ms = [i for i in z.infolist() if i.filename.lower().endswith('.3mf') and not i.filename.startswith('__MACOSX')
                          and i.file_size < 150 * 2**20][:3]
            except Exception:
                ms = []
            rs += [_meta(f['p'], i.filename) for i in ms]
    rs = [r for r in rs if r]
    if not rs:
        return
    for k, campo in (('t', 'mt'), ('d', 'md'), ('l', 'ml'), ('x', 'mx')):
        vs = [r[k] for r in rs if r.get(k)]
        if vs:
            it[campo] = Counter(vs).most_common(1)[0][0]
    # origem MakerWorld: [id do modelo, id do perfil, região, título original] do 3MF mais comum
    mws = [(r['i'], r.get('p', ''), r.get('g', ''), r.get('t', '')) for r in rs if re.fullmatch(r'[A-Za-z0-9]{6,40}', r.get('i', ''))]
    if mws:
        it['mw'] = list(Counter(mws).most_common(1)[0][0])
_t = time.time()
with ThreadPoolExecutor(6) as ex:
    list(ex.map(_meta_item, items))
_tmp = META_P + '.tmp'
json.dump(META_NOVO, open(_tmp, 'w', encoding='utf-8'), ensure_ascii=False)
os.replace(_tmp, META_P)
print(f"Metadados 3MF: {sum(1 for i in items if i.get('mt'))} modelos com nome do projeto, "
      f"{sum(1 for i in items if i.get('md'))} com designer, {sum(1 for i in items if i.get('mw'))} do MakerWorld "
      f"({time.time() - _t:.0f} s)", flush=True)

# duplicatas e STL ASCII (duplicatas.py) -> painel "Problemas"
subprocess.run([sys.executable, '-I', '-X', 'utf8', os.path.join(here, 'duplicatas.py'), dest], capture_output=True)  # incremental (cache de CRC)
DUP = _ld('cache_duplicatas.json')
dono = {f['p']: i for i in items for f in i['f']}
dup_info = {'gerado': DUP.get('gerado'), 'grupos': 0, 'bytes': 0, 'ascii': 0, 'ascii_b': 0}
for k_, ents in DUP.get('grupos', {}).items():
    tam = int(k_.split(':')[0])
    donos = [(dono.get(rel), rel, nm) for rel, nm in ents]
    dup_info['grupos'] += 1; dup_info['bytes'] += tam * (len(ents) - 1)
    ids = {d['id'] for d, *_ in donos if d}
    if len(ids) < 2:
        continue  # repetido dentro do mesmo modelo (ex.: ZIP + soltos) não marca o modelo
    for d, rel, nm in donos:
        if not d:
            continue
        lst = d.setdefault('dup', [])
        for o, rel2, nm2 in donos:
            if o and o['id'] != d['id'] and len(lst) < 12 and not any(x[0] == o['id'] for x in lst):
                lst.append([o['id'], (nm or rel).rsplit('/', 1)[-1], tam])
for rel, nm, tam in DUP.get('ascii', []):
    d = dono.get(rel)
    dup_info['ascii'] += 1; dup_info['ascii_b'] += tam
    if d:
        d['asc'] = d.get('asc', 0) + 1

with open(os.path.join(nav, 'data.js'), 'w', encoding='utf-8') as fh:
    fh.write('window.KIT=')
    json.dump({'gerado': time.strftime('%d/%m/%Y %H:%M'), 'dup': dup_info, 'itens': items}, fh, ensure_ascii=False, separators=(',', ':'))
    fh.write(';\n')
shutil.copy(os.path.join(here, 'navegador.html'), os.path.join(nav, 'index.html'))
# three.js (visualizador 3D, licença MIT) — só funciona pelo servidor local (Abrir Navegador.command)
if os.path.isdir(os.path.join(here, 'vendor')):
    shutil.copytree(os.path.join(here, 'vendor'), os.path.join(nav, 'vendor'), dirs_exist_ok=True)
# leitor próprio de 3MF colorido ("3D Colorido"): módulo + Worker (importam o fflate de vendor/)
for _f in ('leitor3mf.js', 'leitor3mf.worker.js'):
    if os.path.exists(os.path.join(here, _f)):
        shutil.copy(os.path.join(here, _f), os.path.join(nav, _f))
# avaliações pessoais exportadas pelo navegador (botão "Salvar no kit") -> base para todos os navegadores
av_p = os.path.join(dest, 'avaliacoes.json')
with open(os.path.join(nav, 'avaliacoes.js'), 'w', encoding='utf-8') as fh:
    fh.write('window.KIT_AVAL=')
    json.dump(json.load(open(av_p, encoding='utf-8')) if os.path.exists(av_p) else {}, fh, ensure_ascii=False, separators=(',', ':'))
    fh.write(';\n')

# INDICE.md
fmt = lambda b: f"{b / 2**20:.1f} MB" if b < 2**30 else f"{b / 2**30:.2f} GB"
tot = sum(f['s'] for i in items for f in i['f'])
L = ['# Índice — ' + os.path.basename(dest), '',
     f"Gerado em {time.strftime('%d/%m/%Y %H:%M')} · {len(items)} modelos · {fmt(tot)}", '',
     'Navegador visual: abra `Navegador/index.html` no seu navegador.', '']
secs = {}
for i in items:
    secs.setdefault(i['sec'], {}).setdefault(i['sub'], []).append(i)
L.append('## Categorias'); L.append('')
for s in sorted(secs):
    n = sum(len(v) for v in secs[s].values())
    L.append(f"- [{s}](#{re.sub(r'[^a-z0-9à-ú -]', '', s.lower()).replace(' ', '-')}) — {n}")
for s in sorted(secs):
    L += ['', f'## {s}']
    for sub in sorted(secs[s]):
        L += ['', f'### {sub}', '', '| ID | Modelo | Arquivos | Tamanho |', '|---|---|---|---|']
        for i in sorted(secs[s][sub], key=lambda x: x['t'].lower()):
            nm = sum(1 for f in i['f'] if f['e'] in MODEL + ARCH)
            link = '<' + i['dir'] + '>'
            L.append(f"| `{i['id']}` | [{i['t'].replace('|', '/')}]({link}) | {nm} | {fmt(sum(f['s'] for f in i['f']))} |")
open(os.path.join(dest, 'INDICE.md'), 'w', encoding='utf-8').write('\n'.join(L) + '\n')

print(f"{len(items)} modelos · {sum(1 for i in items if i['th'])} com miniatura · "
      f"{sum(1 for i in items if not i['f'])} sem arquivos ainda · {fmt(tot)} · {time.time() - t0:.0f}s")
