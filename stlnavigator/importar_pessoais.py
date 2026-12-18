"""Copia os STL/3MF pessoais para <biblioteca>/Pessoais e mantém o catálogo Pessoais/_pessoais.json.

Uso:  python3 importar_pessoais.py "<biblioteca>" [pasta_origem ...]
      (sem origens: ~/Downloads e ~/Documents/Impressao 3D)

- Copia preservando datas. O que acontece com o original depende do modo de cada pasta (Painel › Tarefas › Sistema ›
  Importações; padrão: copiar e não mexer no original): mover = copia, confere o SHA-1 da cópia e manda o original para
  a Lixeira (ou apaga, se assim escolhido); clonar = clone APFS no Mac (não ocupa espaço novo). Ver importacoes.py.
- STL/3MF dentro de .zip são extraídos para Pessoais/<origem>/<nome do zip>/.
- Estrutura: Pessoais/<nome da origem>/<subpastas>/<arquivo>
- Arquivos com conteúdo idêntico (SHA-1) são copiados uma vez só; repetir o comando
  só copia o que é novo. O SHA-1 de cada origem fica em Pessoais/_pessoais_hash.json (com tamanho
  e data): nas próximas vezes só é recalculado para arquivos novos ou alterados.
- Miniatura: a imagem que o Bambu/Orca grava dentro do 3MF; se não houver, um render
  pelo OpenSCAD (STL e 3MF).
"""
import hashlib, json, os, shutil, subprocess, sys, tempfile, time, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plataforma as P   # Mac / Windows / Linux (config.json)
import fotos3mf as FOTOS3MF   # foto do designer dentro do 3MF (Auxiliaries/)
import importacoes as IMP


dest = os.path.abspath(sys.argv[1])
srcs = sys.argv[2:] or P.CFG['importar_de']
if not srcs:   # modo "Só catalogar" (ou nenhuma pasta configurada): não cria Pessoais nem nada na biblioteca
    print('Importar está desligado: nenhuma pasta para importar (Painel › Tarefas › Sistema › Importações).', flush=True)
    sys.exit(0)
base = os.path.join(dest, 'Pessoais')
thumbs = os.path.join(dest, 'Navegador', 'thumbs')
cat_p = os.path.join(base, '_pessoais.json')
os.makedirs(base, exist_ok=True); os.makedirs(thumbs, exist_ok=True)
EXT = ('.stl', '.3mf')
NOMES = IMP.NOMES
OPC = IMP.opcoes()
sair = []        # (caminho, sha1) de originais que saem da origem (pastas em "mover"), depois do catálogo gravado
zips_kit = []    # .zip que vão inteiros para Pessoais/_originais (pastas em "mover" + zips "mover")
OPENSCAD = P.CFG['apps']['openscad']

cat = json.load(open(cat_p, encoding='utf-8')) if os.path.exists(cat_p) else []
por_hash = {c['sha1']: c for c in cat}
# cache de hash por caminho (tamanho + data): só recalcula o SHA-1 do que é novo ou mudou desde a última importação
cache_p = os.path.join(base, '_pessoais_hash.json')
try:
    cache = json.load(open(cache_p, encoding='utf-8'))
except Exception:
    cache = {}
cache_novo = {}


def sha1_origem(p):
    st = os.stat(p)
    marca = [st.st_size, st.st_mtime_ns]
    c = cache.get(p)
    h = c[2] if c and c[:2] == marca else sha1(p)
    cache_novo[p] = marca + [h]
    return h


def sha1(p):
    h = hashlib.sha1()
    with open(p, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def thumb_3mf(p, out):
    """Miniatura a partir do 3MF: foto do designer (Auxiliaries/) > prévia da placa (Metadata/). Ver fotos3mf.ordem_capa."""
    try:
        c = FOTOS3MF.capa_3mf(p)
        if not c:
            return False
        tmp = out + '.' + c[0].rsplit('.', 1)[-1].lower()
        with open(tmp, 'wb') as fh:
            fh.write(c[1])
        ok = P.imagem_jpeg(tmp, out, 480)
        os.remove(tmp)
        return ok and os.path.exists(out)
    except Exception:
        return False


def maior_malha_3mf(p, stl_out):
    """3MF com objetos em arquivos separados (production extension) chega vazio no OpenSCAD:
    extrai a malha com mais triângulos para um STL ASCII."""
    import re
    melhor = None
    with zipfile.ZipFile(p) as z:
        for n in z.namelist():
            if not n.lower().endswith('.model'):
                continue
            x = z.read(n).decode('utf-8', 'ignore')
            for obj in re.finditer(r'<(?:\w+:)?mesh>(.*?)</(?:\w+:)?mesh>', x, re.S):
                tri = re.findall(r'<(?:\w+:)?triangle\s+[^>]*?v1="(\d+)"\s+v2="(\d+)"\s+v3="(\d+)"', obj[1])
                if not melhor or len(tri) > len(melhor[1]):
                    ver = re.findall(r'<(?:\w+:)?vertex\s+x="([^"]+)"\s+y="([^"]+)"\s+z="([^"]+)"', obj[1])
                    melhor = (ver, tri)
    if not melhor or not melhor[1]:
        return False
    ver, tri = melhor
    with open(stl_out, 'w') as fh:
        fh.write('solid m\n')
        for a, b, c in tri:
            fh.write('facet normal 0 0 0\nouter loop\n')
            for i in (a, b, c):
                fh.write('vertex %s %s %s\n' % ver[int(i)])
            fh.write('endloop\nendfacet\n')
        fh.write('endsolid m\n')
    return True


def tem_modelo(png, td):
    """Render vazio = só fundo; conta pixels na cor verde do modelo (#2fc48d e sombras)."""
    if not P.MAC:   # fora do Mac: Pillow, se instalado
        try:
            from PIL import Image
            im = Image.open(png).convert('RGB'); im.thumbnail((150, 150))
            return sum(1 for r, g, b in (getattr(im, "get_flattened_data", None) or im.getdata)() if g > r + 40) > 30
        except Exception:
            return os.path.getsize(png) > 15000
    bmp = os.path.join(td, 'chk.bmp')
    if subprocess.run(['sips', '-s', 'format', 'bmp', '-Z', '150', png, '--out', bmp], capture_output=True).returncode:
        return os.path.getsize(png) > 15000
    b = open(bmp, 'rb').read()
    off = int.from_bytes(b[10:14], 'little'); bpp = int.from_bytes(b[28:30], 'little') // 8
    w = int.from_bytes(b[18:22], 'little'); h = abs(int.from_bytes(b[22:26], 'little', signed=True))
    passo = (w * bpp + 3) // 4 * 4  # linhas do BMP têm preenchimento até múltiplo de 4
    verdes = 0
    for y in range(h):
        lin = b[off + y * passo: off + y * passo + w * bpp]
        verdes += sum(1 for i in range(0, len(lin) - bpp + 1, bpp) if lin[i + 1] > lin[i + 2] + 40)  # BGR: G > R
    return verdes > 30


def thumb_render(p, out, _tentativa=0):
    if not os.path.exists(OPENSCAD):
        return False
    with tempfile.TemporaryDirectory() as td:
        scad = os.path.join(td, 'v.scad'); png = os.path.join(td, 'v.png')
        open(scad, 'w').write('color("#2fc48d") import("%s");\n' % p.replace('\\', '\\\\').replace('"', '\\"'))
        try:
            r = subprocess.run([OPENSCAD, '-o', png, '--imgsize=900,900', '--autocenter', '--viewall',
                                '--colorscheme=Tomorrow', '--projection=p', scad], capture_output=True, text=True, timeout=240)
        except subprocess.TimeoutExpired:
            return False
        vazio = not os.path.exists(png) or not tem_modelo(png, td)
        if vazio:
            if _tentativa == 0 and p.lower().endswith('.3mf'):
                stl = os.path.join(td, 'maior.stl')
                try:
                    malha = maior_malha_3mf(p, stl)
                except Exception:   # 3MF corrompido / não é zip: fica sem miniatura, a importação segue
                    malha = False
                if malha:
                    return thumb_render(stl, out, 1)
            return False
        return P.imagem_jpeg(png, out, 480)


def importar_zip(zp, src, nome_origem):   # noqa: C901
    """Extrai os STL/3MF de um .zip para Pessoais/<origem>/<subpastas>/<nome do zip>/<caminho interno>."""
    n_novos = n_dup = 0
    try:
        z = zipfile.ZipFile(zp)
    except Exception:
        return 0, 0
    with z:
        for i in z.infolist():
            nm = i.filename.replace('\\', '/')
            base_nm = nm.rsplit('/', 1)[-1]
            if i.is_dir() or '__MACOSX' in nm or base_nm.startswith('._') or not base_nm.lower().endswith(EXT):
                continue
            dados = z.read(i)
            h = hashlib.sha1(dados).hexdigest()
            ref = zp + '!' + nm
            if h in por_hash:
                c = por_hash[h]
                if ref not in c['origens']:
                    c['origens'].append(ref); n_dup += 1
                continue
            rel_sub = os.path.relpath(os.path.dirname(zp), src)
            pasta = os.path.join('' if rel_sub == '.' else rel_sub, os.path.splitext(os.path.basename(zp))[0])
            alvo = os.path.join(base, nome_origem, pasta, *[p for p in nm.split('/') if p not in ('', '.', '..')])
            os.makedirs(os.path.dirname(alvo), exist_ok=True)
            if os.path.exists(alvo):
                n, e = os.path.splitext(alvo); alvo = f'{n} ({h[:6]}){e}'
            with open(alvo, 'wb') as fh:
                fh.write(dados)
            ts = time.mktime(i.date_time + (0, 0, -1))
            os.utime(alvo, (ts, ts))
            c = {'id': 'pes-' + h[:10], 'sha1': h, 'arquivo': os.path.relpath(alvo, dest),
                 'titulo': os.path.splitext(base_nm)[0].replace('+', ' ').replace('_', ' ').strip(),
                 'origem': nome_origem, 'pasta': pasta, 'origens': [ref], 'tamanho': len(dados),
                 'data': time.strftime('%Y-%m-%d', time.localtime(ts)), 'ext': os.path.splitext(base_nm)[1].lower()}
            cat.append(c); por_hash[h] = c; n_novos += 1
    return n_novos, n_dup


novos = dup = 0
for src in srcs:
    src = os.path.abspath(src)
    nome_origem = NOMES.get(os.path.basename(src), os.path.basename(src))
    modo = IMP.modo_de(src)
    if modo != 'copiar':
        print(f'· {src}: modo “{IMP.ROTULO[modo]}”' + (f' (original → {IMP.ROTULO[OPC["remocao"]]})' if modo == 'mover' else ''), flush=True)
    for root, dirs, files in os.walk(src):
        # pula pastas ocultas, a própria biblioteca e qualquer cópia do STL Navigator (ex.: zip descompactado em Downloads)
        dirs[:] = [d for d in dirs if not d.startswith('.') and os.path.realpath(os.path.join(root, d)) != os.path.realpath(dest)
                   and not os.path.exists(os.path.join(root, d, 'stlnavigator', 'servidor.py'))
                   and not os.path.exists(os.path.join(root, d, 'servidor.py'))]
        for f in sorted(files):
            if f.lower().startswith('stlnavigator-') and f.lower().endswith('.zip'):
                continue   # o zip de instalação do próprio STL Navigator
            if f.lower().endswith('.zip') and not f.startswith('._'):
                n_novos, n_dup = importar_zip(os.path.join(root, f), src, nome_origem)
                novos += n_novos; dup += n_dup
                if modo == 'mover' and OPC['zips'] == 'mover':   # executar() confere se todos os modelos estão no Kit
                    zips_kit.append(os.path.join(root, f))
                continue
            if not f.lower().endswith(EXT) or f.startswith('._'):
                continue
            p = os.path.join(root, f)
            try:
                h = sha1_origem(p)
            except OSError as e:   # sem permissão, em uso ou sumiu no meio: pula este e segue com os outros
                print('✗ ignorado (não deu para ler):', p, '—', e.strerror or e, flush=True)
                continue
            if h in por_hash:
                c = por_hash[h]
                if p not in c['origens']:
                    c['origens'].append(p); dup += 1
                if modo == 'mover':
                    sair.append((p, h))
                continue
            rel_sub = os.path.relpath(root, src)
            alvo_dir = os.path.join(base, nome_origem, '' if rel_sub == '.' else rel_sub)
            os.makedirs(alvo_dir, exist_ok=True)
            alvo = os.path.join(alvo_dir, f)
            if os.path.exists(alvo) and sha1(alvo) != h:  # mesmo nome, conteúdo diferente
                n, e = os.path.splitext(f); alvo = os.path.join(alvo_dir, f'{n} ({h[:6]}){e}')
            if not (os.path.exists(alvo) and sha1(alvo) == h):   # já copiado (ex.: importação interrompida antes)
                IMP.copiar(p, alvo, modo)
            st = os.stat(p)
            c = {'id': 'pes-' + h[:10], 'sha1': h, 'arquivo': os.path.relpath(alvo, dest),
                 'titulo': os.path.splitext(f)[0].replace('+', ' ').replace('_', ' ').strip(),
                 'origem': nome_origem, 'pasta': '' if rel_sub == '.' else rel_sub,
                 'origens': [p], 'tamanho': st.st_size, 'data': time.strftime('%Y-%m-%d', time.localtime(st.st_mtime)),
                 'ext': os.path.splitext(f)[1].lower()}
            cat.append(c); por_hash[h] = c; novos += 1
            if modo == 'mover':
                sair.append((p, h))

# catálogo gravado já aqui: se algo falhar nas miniaturas, a próxima importação não copia tudo de novo
json.dump(cat, open(cat_p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
json.dump(cache_novo, open(cache_p, 'w', encoding='utf-8'), ensure_ascii=False)

# pastas em "mover": o original só sai depois do catálogo gravado e com a cópia no Kit conferida (SHA-1)
n_sair = liberado = 0
for p, h in sair:
    try:
        if time.time() - os.path.getmtime(p) < IMP.RECENTE:
            print('· fica (alterado há menos de 5 min):', p, flush=True); continue
        if sha1(p) != h or not IMP.copia_no_kit(dest, h, por_hash):
            print('✗ fica (a cópia no Kit não confere):', p, flush=True); continue
        tam = os.path.getsize(p)
        IMP.remover(p, OPC['remocao'])
        k = IMP.copia_no_kit(dest, h, por_hash, conferir=False)
        IMP.log(dest, {'tipo': 'remocao', 'como': OPC['remocao'], 'arquivo': p, 'tam': tam, 'sha1': h,
                       'copia_no_kit': os.path.relpath(k, dest) if k else '', 'origem': 'importar'})
        n_sair += 1; liberado += tam
    except OSError as e:
        print('✗ fica (não deu para tirar):', p, '—', e, flush=True)
for zp in zips_kit:
    try:
        r = IMP.executar(dest, [zp], 'zip_kit', origem='importar')
        for x in r.get('pulados', []):
            print('· zip fica na origem:', x['p'], '—', x['motivo'], flush=True)
    except Exception as e:
        print('✗ zip fica na origem:', zp, '—', e, flush=True)
if sair:
    print(f'Originais tirados das pastas em “Mover”: {n_sair} de {len(sair)} '
          f'({liberado / 1e6:.1f} MB; {"na Lixeira — o espaço volta ao esvaziá-la" if OPC["remocao"] == "lixeira" else "apagados"}). Registro: _stlnavigator/logs/importacoes.jsonl', flush=True)

# miniaturas (só as que faltam)
sem = 0
for c in cat:
    out = os.path.join(thumbs, c['id'] + '.jpg')
    if os.path.exists(out):
        c['thumb'] = os.path.relpath(out, os.path.join(dest, 'Navegador')); continue
    p = os.path.join(dest, c['arquivo'])
    tipo = '3mf' if c['ext'] == '.3mf' and thumb_3mf(p, out) else ('render' if thumb_render(p, out) else None)
    ok = tipo is not None
    if ok:
        c['thumb'] = os.path.relpath(out, os.path.join(dest, 'Navegador')); c['thumb_tipo'] = tipo
    else:
        c.pop('thumb', None); sem += 1
    print(('✓ ' if ok else '✗ ') + c['arquivo'], flush=True)

json.dump(cat, open(cat_p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(f'Pessoais: {len(cat)} arquivos no catálogo ({novos} copiados agora, {dup} duplicatas ignoradas, {sem} sem miniatura)')
