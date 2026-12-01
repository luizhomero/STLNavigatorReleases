"""Analisa a qualidade das malhas (STL/3MF) do kit e grava o resultado em cache — versão protegida.

Uso:
  cd <pasta do STL Navigator>/stlnavigator
  taskpolicy -b .venv/bin/python -I analisar_malhas.py "<biblioteca>"            # rodada completa
  taskpolicy -b .venv/bin/python -I analisar_malhas.py "<biblioteca>" --piloto   # 200 menores + 20 maiores
Opções: --processos 2  --ram-gb 2.5  --refazer-suspeitos

Mede, para cada STL/3MF solto e cada STL/3MF dentro de .zip:
  triângulos, se a malha é fechada (sem furos), dimensões em mm e volume em cm³ (se fechada).
Resultado: <biblioteca>/_stlnavigator/cache_malhas.json (lido pelo gerar_navegador.py).

Proteções (o Mac travou 2x com a versão anterior: 6 processos chegaram a ~66 GB de RAM):
  - no máximo 2 processos, com prioridade baixa;
  - cada processo é vigiado a cada 0,5 s e encerrado se passar do teto de RAM (2,5 GB) ou de 3 min;
  - não distribui trabalho novo se o Mac tiver menos de 3 GB de memória disponível;
  - STL binário é lido direto do disco (memmap) e com numpy puro, sem a biblioteca trimesh;
  - acima de 2 milhões de triângulos só mede tamanho, sem testar furos;
  - STL dentro de ZIP é extraído para uma pasta temporária no próprio disco do kit, não para a RAM;
  - 3MF com XML acima de 15 MB só tem os triângulos contados;
  - ordem do menor para o maior arquivo;
  - o cache é salvo após cada arquivo, e o arquivo em andamento fica anotado: se o Mac cair,
    na próxima vez ele é marcado como "suspeito" e pulado (use --refazer-suspeitos para tentar de novo).
"""
import json, os, re, shutil, sys, time, zipfile
import multiprocessing as mp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plataforma as P   # Mac / Windows / Linux (config.json)


EXT = ('.stl', '.3mf')
MAX_TRI_FUROS = 2_000_000
MAX_XML_3MF = 15 * 2**20  # trimesh usa ~10x o XML (um 3MF de 2,4M triângulos chegou a 6,4 GB)
TEMPO_MAX = 180


# ------------------------------------------------------------------ medição (roda no processo filho)
def stl_binario(p):
    import numpy as np
    tam = os.path.getsize(p)
    with open(p, 'rb') as fh:
        fh.seek(80); n = int.from_bytes(fh.read(4), 'little')
    if n == 0 or 84 + 50 * n != tam:
        return None  # não é binário (ASCII)
    dt = np.dtype([('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')])
    tri = np.memmap(p, dtype=dt, mode='r', offset=84, shape=(n,))['v']
    lo = np.full(3, np.inf); hi = np.full(3, -np.inf)
    for i in range(0, n, 500_000):  # em blocos, para não carregar tudo
        b = np.asarray(tri[i:i + 500_000]).reshape(-1, 3)
        lo = np.minimum(lo, b.min(0)); hi = np.maximum(hi, b.max(0))
    ext = [round(float(x), 1) for x in hi - lo]
    if n > MAX_TRI_FUROS:
        return [n, None, *ext, None]
    v = np.asarray(tri).reshape(-1, 3)
    uniq, inv = np.unique(v, axis=0, return_inverse=True)
    f = inv.reshape(-1, 3).astype(np.int64)
    e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
    _, cont = np.unique(e[:, 0] * len(uniq) + e[:, 1], return_counts=True)
    fechada = bool((cont == 2).all())
    vol = None
    if fechada:
        a, b, c = (uniq[f[:, k]].astype(np.float64) for k in range(3))
        vol = round(abs(float(np.einsum('ij,ij->i', a, np.cross(b, c)).sum()) / 6) / 1000, 1)
    return [n, int(fechada), *ext, vol]


def com_trimesh(p):
    import trimesh
    obj = trimesh.load(p, force='mesh', process=False)
    if obj is None or not len(getattr(obj, 'faces', [])):
        raise ValueError('sem geometria')
    n = int(len(obj.faces)); ext = [round(float(x), 1) for x in obj.extents]
    if n > MAX_TRI_FUROS:
        return [n, None, *ext, None]
    obj.merge_vertices()
    fechada = bool(obj.is_watertight)
    return [n, int(fechada), *ext, round(abs(float(obj.volume)) / 1000, 1) if fechada else None]


def contar_3mf(p):
    """3MF enorme: conta triângulos lendo o XML aos pedaços, sem montar a malha."""
    n = 0; resto = b''
    with zipfile.ZipFile(p) as z:
        for nm in z.namelist():
            if nm.lower().endswith('.model'):
                with z.open(nm) as fh:
                    while True:
                        b = fh.read(8 << 20)
                        if not b: break
                        b = resto + b; n += b.count(b'<triangle ')
                        resto = b[-9:]  # menor que a etiqueta: não conta duas vezes
                    resto = b''
    return [n, None, None, None, None, None]


def medir_arquivo(p):
    if p.lower().endswith('.stl'):
        r = stl_binario(p)
        if r is not None:
            return r
        if os.path.getsize(p) > 80 * 2**20:
            raise ValueError('STL texto grande demais')
        return com_trimesh(p)
    with zipfile.ZipFile(p) as z:
        xml = sum(i.file_size for i in z.infolist() if i.filename.lower().endswith('.model'))
    return contar_3mf(p) if xml > MAX_XML_3MF else com_trimesh(p)


def trabalhador(con, tmpdir):
    try:
        os.nice(15)
    except Exception:
        pass
    while True:
        t = con.recv()
        if t is None:
            return
        chave, fonte, membro = t
        tmp = None
        try:
            if membro:
                with zipfile.ZipFile(fonte) as z:
                    os.makedirs(tmpdir, exist_ok=True)
                    tmp = os.path.join(tmpdir, f'{os.getpid()}{os.path.splitext(membro)[1].lower()}')
                    with z.open(membro) as src, open(tmp, 'wb') as dst:
                        shutil.copyfileobj(src, dst, 8 << 20)
                res = {'r': medir_arquivo(tmp)}
            else:
                res = {'r': medir_arquivo(fonte)}
        except Exception as e:
            res = {'erro': (type(e).__name__ + ': ' + str(e))[:160]}
        finally:
            if tmp and os.path.exists(tmp):
                os.remove(tmp)
        con.send((chave, res))


# ------------------------------------------------------------------ coordenação (processo principal)
def salvar(p, dados):
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(dados, fh, ensure_ascii=False)
    os.replace(tmp, p)


def main():
    import psutil
    a = sys.argv
    dest = os.path.abspath(a[1])
    procs = int(a[a.index('--processos') + 1]) if '--processos' in a else 2
    ram = float(a[a.index('--ram-gb') + 1]) if '--ram-gb' in a else 2.5
    piloto = '--piloto' in a
    here = os.path.dirname(os.path.abspath(__file__))
    cache_p = P.dados(dest, 'cache_malhas.json')
    and_p = P.dados(dest, 'malhas_em_andamento.json')
    tmpdir = P.dados(dest, '.tmp_malhas')
    cache = json.load(open(cache_p, encoding='utf-8')) if os.path.exists(cache_p) else {}

    # arquivos que estavam abertos quando o Mac/script caiu da última vez
    if os.path.exists(and_p):
        for chave, k in json.load(open(and_p, encoding='utf-8')).items():
            if '--refazer-suspeitos' not in a:
                cache[chave] = {'k': k, 'erro': 'suspeito: estava em análise quando a execução anterior caiu'}
                print('  pulando suspeito:', chave, flush=True)
        os.remove(and_p)
    if '--refazer-suspeitos' in a:
        cache = {c: v for c, v in cache.items() if not str(v.get('erro', '')).startswith('suspeito')}

    fila, vistos = [], set()
    for root, dirs, files in os.walk(dest):
        dirs[:] = [d for d in dirs if not d.startswith(('_', '.')) and d != 'Navegador']
        for f in files:
            if f.startswith('._'):
                continue
            p = os.path.join(root, f); rel = os.path.relpath(p, dest); low = f.lower()
            st = os.stat(p); k = f'{st.st_size}:{int(st.st_mtime)}'
            if low.endswith(EXT):
                vistos.add(rel)
                if cache.get(rel, {}).get('k') != k:
                    fila.append((st.st_size, rel, k, p, None))
            elif low.endswith('.zip'):
                try:
                    with zipfile.ZipFile(p) as z:
                        membros = [i for i in z.infolist() if i.filename.lower().endswith(EXT)
                                   and '__MACOSX' not in i.filename and not i.filename.rsplit('/', 1)[-1].startswith('._')]
                except Exception:
                    continue
                for i in membros:
                    chave = rel + '!' + i.filename
                    vistos.add(chave)
                    if cache.get(chave, {}).get('k') != k:
                        fila.append((i.file_size, chave, k, p, i.filename))
    cache = {c: v for c, v in cache.items() if c in vistos}
    fila.sort()
    if piloto:
        fila = fila[:200] + fila[-20:] if len(fila) > 220 else fila
    print(f'{len(vistos)} malhas no kit · {len(fila)} para analisar · {procs} processos · teto {ram} GB cada', flush=True)

    em_and = {}       # chave -> k, gravado em disco
    livres = []       # trabalhadores ociosos
    ocupados = {}     # con -> (proc, tarefa, início)
    def novo():
        pai, filho = mp.Pipe()
        pr = mp.Process(target=trabalhador, args=(filho, tmpdir), daemon=True); pr.start()
        return pai, pr
    trab = [novo() for _ in range(procs)]
    livres = list(trab)
    i = feitos = mortos = 0; t0 = time.time(); pico = 0.0

    def concluir(chave, k, res):
        nonlocal feitos
        res['k'] = k; cache[chave] = res; em_and.pop(chave, None); feitos += 1
        salvar(cache_p, cache); salvar(and_p, em_and)
        if feitos % 50 == 0 or feitos == len(fila):
            el = time.time() - t0
            print(f'  {feitos}/{len(fila)} · {el / 60:.0f} min · faltam ~{el / feitos * (len(fila) - feitos) / 60:.0f} min · '
                  f'pico {pico:.1f} GB · {mortos} encerrados', flush=True)

    while i < len(fila) or ocupados:
        # distribui, se houver memória sobrando
        while livres and i < len(fila) and psutil.virtual_memory().available > 3 * 2**30:
            con, pr = livres.pop()
            tam, chave, k, p, m = fila[i]; i += 1
            em_and[chave] = k; salvar(and_p, em_and)
            con.send((chave, p, m)); ocupados[con] = (pr, (chave, k), time.time())
        time.sleep(0.5)
        for con, (pr, (chave, k), ini) in list(ocupados.items()):
            if con.poll():
                _, res = con.recv()
                del ocupados[con]; livres.append((con, pr)); concluir(chave, k, res)
                continue
            try:
                rss = psutil.Process(pr.pid).memory_info().rss / 2**30
            except psutil.NoSuchProcess:
                rss = 0
            pico = max(pico, rss)
            motivo = ('memória acima de %.1f GB' % ram) if rss > ram else ('mais de %d s' % TEMPO_MAX) if time.time() - ini > TEMPO_MAX \
                else 'processo morreu' if not pr.is_alive() else None
            if motivo:
                pr.kill(); pr.join(); mortos += 1
                del ocupados[con]; livres.append(novo())
                print(f'  encerrado ({motivo}): {chave}', flush=True)
                concluir(chave, k, {'erro': motivo})

    for con, pr in livres:
        con.send(None)
    if os.path.exists(and_p):
        os.remove(and_p)
    shutil.rmtree(tmpdir, ignore_errors=True)
    ok = [v['r'] for v in cache.values() if 'r' in v]
    print(f'Pronto: {len(ok)} malhas medidas · {sum(1 for r in ok if r[1] == 1)} fechadas · '
          f'{sum(1 for r in ok if r[1] == 0)} com furos · {sum(1 for v in cache.values() if "erro" in v)} sem leitura · '
          f'pico de RAM por processo {pico:.1f} GB · {mortos} encerrados pelo vigia', flush=True)


if __name__ == '__main__':
    main()
