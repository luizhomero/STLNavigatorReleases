"""Lista o conteúdo dos arquivos compactados do kit (RAR, ZIP, 7Z) sem extrair nada
e gera Navegador/compactados.js para a busca do navegador.

Uso:  python3 listar_compactados.py "<biblioteca>"

- RAR: usa a biblioteca `rarfile` se estiver instalada (python3 -m pip install --user rarfile),
  senão o `bsdtar` que já vem no macOS. Nenhum dos dois precisa do unrar só para listar.
- ZIP: módulo zipfile do Python.
- 7Z e outros: bsdtar.
- Cache em <biblioteca>/_stlnavigator/cache_compactados.json (por caminho + tamanho + data), então
  rodar de novo só lê os arquivos novos ou alterados.
"""
import json, os, re, subprocess, sys, time, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plataforma as P   # Mac / Windows / Linux (config.json)


dest = os.path.abspath(sys.argv[1])
here = os.path.dirname(os.path.abspath(__file__))
cache_p = P.dados(dest, 'cache_compactados.json')
out_p = os.path.join(dest, 'Navegador', 'compactados.js')

try:
    import rarfile
except ImportError:
    rarfile = None

ARQ = re.compile(r'\.(rar|zip|7z|001)$', re.I)
PARTE_N = re.compile(r'\.part0*([2-9]|\d{2,})\.rar$', re.I)  # volumes 2+ de RAR multipartes
MODEL = ('.stl', '.3mf', '.obj', '.step', '.stp', '.lys', '.chitubox', '.ctb', '.blend', '.fbx', '.gcode')


def by_bsdtar(p):
    r = subprocess.run([P.tar_bin(), '-tvf', p], capture_output=True, text=True, timeout=300)
    if r.returncode and not r.stdout:
        raise RuntimeError((r.stderr or 'bsdtar falhou').strip().splitlines()[-1])
    out = []
    for line in r.stdout.splitlines():
        # formato ls -l: perms links user group size mes dia hora nome
        m = re.match(r'^\S+\s+\S+\s+\S+\s+\S+\s+(\d+)\s+\S+\s+\S+\s+\S+\s+(.*)$', line)
        if m and not line.startswith('d'):
            out.append((m[2], int(m[1])))
    return out


def listar(p):
    ext = p.lower().rsplit('.', 1)[-1]
    if ext == 'zip':
        with zipfile.ZipFile(p) as z:
            return [(i.filename, i.file_size) for i in z.infolist() if not i.is_dir()]
    if ext == 'rar' and rarfile:
        with rarfile.RarFile(p) as r:
            return [(i.filename, i.file_size) for i in r.infolist() if not i.is_dir()]
    return by_bsdtar(p)


cache = json.load(open(cache_p, encoding='utf-8')) if os.path.exists(cache_p) else {}
res, novos, erros = {}, 0, []
t0 = time.time()
for root, dirs, files in os.walk(dest):
    dirs[:] = [d for d in dirs if not d.startswith('_') and d != 'Navegador']
    for f in files:
        if not ARQ.search(f) or PARTE_N.search(f) or f.startswith('._'):
            continue
        p = os.path.join(root, f)
        rel = os.path.relpath(p, dest)
        st = os.stat(p)
        key = f'{st.st_size}:{int(st.st_mtime)}'
        c = cache.get(rel)
        if not c or c.get('k') != key:
            try:
                itens = listar(p)
                c = {'k': key, 'i': [[n, s] for n, s in itens]}
            except Exception as e:
                c = {'k': key, 'i': [], 'erro': str(e)[:200]}
            cache[rel] = c
            novos += 1
            if novos % 25 == 0:
                print(f'  {novos} lidos…', flush=True)
        if c.get('erro'):
            erros.append((rel, c['erro']))
        # chave = pasta do modelo (Categoria/ID - Título), igual ao campo "dir" do data.js
        partes = rel.split(os.sep)
        mdir = '/'.join(partes[:2])
        lista = res.setdefault(mdir, [])
        for n, s in c['i']:
            n = n.replace('\\', '/')
            base = n.rsplit('/', 1)[-1]
            if base and not base.startswith('._') and '__MACOSX' not in n:
                lista.append([n, s, '/'.join(partes[2:])])  # caminho interno completo; compactado relativo à pasta do modelo

# limpa do cache arquivos que não existem mais
cache = {k: v for k, v in cache.items() if os.path.exists(os.path.join(dest, k))}
json.dump(cache, open(cache_p, 'w', encoding='utf-8'), ensure_ascii=False)

os.makedirs(os.path.dirname(out_p), exist_ok=True)
with open(out_p, 'w', encoding='utf-8') as fh:
    fh.write('window.KIT_ARQ=')
    json.dump(res, fh, ensure_ascii=False, separators=(',', ':'))
    fh.write(';\n')

tot = sum(len(v) for v in res.values())
mod = sum(1 for v in res.values() for n, *_ in v if n.lower().endswith(MODEL))
print(f'{len(cache)} compactados ({novos} lidos agora, {len(erros)} com erro) · {tot} arquivos internos '
      f'({mod} de modelo 3D) · motor RAR: {"rarfile" if rarfile else "bsdtar"} · {time.time() - t0:.0f}s')
for r, e in erros[:10]:
    print('  ERRO', r, '→', e)
