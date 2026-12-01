"""Acha arquivos de modelo 3D repetidos na biblioteca (inclusive Pessoais e dentro de ZIPs) e STL em texto (ASCII).

Uso:  python3 duplicatas.py "<biblioteca>"

Como compara (leve para a memória e para o disco):
- Membros de .zip: tamanho + CRC32 que o próprio ZIP já guarda (não precisa descompactar).
- Arquivos soltos: só calcula o CRC32 quando o tamanho bate com algum outro arquivo.
- RAR/7Z ficam de fora (não guardam CRC acessível sem extrair).
- STL ASCII ("ineficiente", como no Manyfold): ocupa ~5x mais que o binário; detectado pelos primeiros bytes.
Saída: <biblioteca>/_stlnavigator/cache_duplicatas.json  (o gerar_navegador.py usa para o painel "Problemas").
Cache de CRC por caminho+tamanho+data: rodar de novo só lê o que mudou.
"""
import json, os, sys, time, zipfile, zlib, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plataforma as P   # Mac / Windows / Linux (config.json)


KIT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), '..'))
AQUI = os.path.dirname(os.path.abspath(__file__))
SAIDA = P.dados(KIT, 'cache_duplicatas.json')
MODEL = ('.stl', '.3mf', '.obj', '.step', '.stp')
MIN = 10 * 1024  # arquivos menores que 10 KB não valem a comparação

ant = json.load(open(SAIDA, encoding='utf-8')) if os.path.exists(SAIDA) else {}
crc_cache = ant.get('crc', {})


def crc_arquivo(p):
    c = 0
    with open(p, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 20), b''):
            c = zlib.crc32(b, c)
    return c & 0xffffffff


def stl_ascii(cab, tam):
    """cab = primeiros 84 bytes. Binário: 84 + 50*n bytes. ASCII: começa com 'solid' e não fecha a conta."""
    if len(cab) < 84:
        return False
    n = struct.unpack('<I', cab[80:84])[0]
    return cab[:5].lower() == b'solid' and 84 + 50 * n != tam


t0 = time.time()
soltos, membros, ascii_ = [], [], []   # soltos: (rel, tam, mtime); membros: (rel_zip, nome, tam, crc)
for root, dirs, files in os.walk(KIT):
    dirs[:] = [d for d in dirs if not d.startswith(('.', '_')) and d != 'Navegador']
    for f in files:
        if f.startswith('._'):
            continue
        p = os.path.join(root, f); rel = os.path.relpath(p, KIT); e = os.path.splitext(f)[1].lower()
        if e in MODEL:
            st = os.stat(p)
            if st.st_size >= MIN:
                soltos.append((rel, st.st_size, int(st.st_mtime)))
                if e == '.stl':
                    with open(p, 'rb') as fh:
                        if stl_ascii(fh.read(84), st.st_size):
                            ascii_.append([rel, '', st.st_size])
        elif e == '.zip':
            try:
                with zipfile.ZipFile(p) as z:
                    for i in z.infolist():
                        nm = i.filename
                        if i.is_dir() or '__MACOSX' in nm or nm.rsplit('/', 1)[-1].startswith('._'):
                            continue
                        if os.path.splitext(nm)[1].lower() in MODEL and i.file_size >= MIN:
                            membros.append((rel, nm, i.file_size, i.CRC))
                            if nm.lower().endswith('.stl'):
                                try:
                                    with z.open(i) as fh:
                                        if stl_ascii(fh.read(84), i.file_size):
                                            ascii_.append([rel, nm, i.file_size])
                                except Exception:
                                    pass
            except Exception:
                pass

tamanhos = {}
for rel, s, _ in soltos:
    tamanhos[s] = tamanhos.get(s, 0) + 1
for *_, s, _c in membros:
    tamanhos[s] = tamanhos.get(s, 0) + 1

grupos, lidos, novo_cache = {}, 0, {}
for rel, s, mt in soltos:
    if tamanhos[s] < 2:
        continue
    k = f'{rel}|{s}|{mt}'
    c = crc_cache.get(k)
    if c is None:
        c = crc_arquivo(os.path.join(KIT, rel)); lidos += 1
        if lidos % 200 == 0:
            print(f'  {lidos} arquivos lidos…', flush=True)
    novo_cache[k] = c
    grupos.setdefault(f'{s}:{c}', []).append([rel, ''])
for rel, nm, s, c in membros:
    if tamanhos[s] >= 2:
        grupos.setdefault(f'{s}:{c}', []).append([rel, nm])

grupos = {k: v for k, v in grupos.items() if len(v) > 1}
desperd = sum(int(k.split(':')[0]) * (len(v) - 1) for k, v in grupos.items())
json.dump({'gerado': time.strftime('%Y-%m-%d %H:%M'), 'grupos': grupos, 'ascii': ascii_, 'crc': novo_cache},
          open(SAIDA + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False)
os.replace(SAIDA + '.tmp', SAIDA)
print(f'{len(soltos)} soltos + {len(membros)} em ZIP · {len(grupos)} grupos repetidos · '
      f'{desperd / 2**30:.2f} GB repetidos · {len(ascii_)} STL ASCII · {lidos} CRC calculados · {time.time() - t0:.0f}s')
