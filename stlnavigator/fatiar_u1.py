"""Fatia os modelos do kit com os perfis da Snapmaker U1, UM ARQUIVO POR VEZ, e guarda tempo e peso reais.

Uso:
  taskpolicy -b .venv/bin/python -I fatiar_u1.py "<biblioteca>" [opções]

Opções:
  --piloto N         só N arquivos espalhados pela fila, do menor ao maior (teste)
  --vigiar SEG       ao terminar a fila, dorme SEG segundos e procura arquivos novos (loop constante)
  --filamento NOME   perfil de filamento em perfis_u1/ (padrão: o do perfil configurado; sem perfil, "Generic PLA")
  --ram-gb G         RAM máxima do fatiador; acima disso ele é encerrado (padrão 4)
  --tempo-max S      tempo máximo por arquivo (padrão 900 s)
  --refazer-erros    tenta de novo os arquivos que deram erro
  --refazer-perfil   refaz também os arquivos fatiados com OUTRO perfil (assinatura antiga); sem isto, "o que falta"
                     é só o que nunca foi fatiado (os resultados antigos continuam valendo até serem refeitos)
  --resumo           só conta (novos / com perfil antigo / com erro) e imprime em JSON; não fatia nada
  --so TEXTO         só arquivos cujo caminho contém TEXTO (ex.: --so minifig-098)
  --lista ARQ.json   só os arquivos da lista (caminhos relativos à biblioteca; .zip = todos os STL/3MF de dentro),
                     SEMPRE de novo (ignora o que já foi fatiado). Usado pelo botão "Fatiar este modelo".

O que faz:
- Varre STL e 3MF soltos e dentro de .zip (RAR/7Z ficam de fora). Pula Navegador/ e pastas com _ ou .
- 3MF: fatia o projeto inteiro (todas as placas) trocando impressora/processo/filamento pelos da U1.
  STL: uma peça por vez, centralizada na mesa (--arrange 1).
- Lê tempo e peso do cabeçalho do G-code e APAGA o G-code logo em seguida.
- Salva cache_fatiamento.json depois de CADA arquivo (escrita atômica). Se o Mac cair, o arquivo
  que estava aberto fica marcado como "suspeito" e não é repetido sem --refazer-erros.
- Proteções: um processo só, prioridade baixa (taskpolicy/nice), vigia de RAM do fatiador,
  pausa enquanto a RAM livre do Mac estiver abaixo de 3 GB, tempo máximo por arquivo.
- A chave do cache inclui tamanho, data e uma assinatura dos perfis. Mudou o perfil: os resultados antigos
  continuam sendo usados, mas ficam "desatualizados" e só são refeitos com --refazer-perfil
  (tarefa "Refazer com o perfil atual"). Arquivo novo ou modificado (tamanho/data) conta como novo.
"""
import hashlib, json, os, re, shutil, signal, subprocess, sys, tempfile, time, zipfile
import psutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plataforma as P   # Mac / Windows / Linux (config.json)


ORCA = P.CFG['apps']['orca_cli']
AQUI = os.path.dirname(os.path.abspath(__file__))
EXT = ('.stl', '.3mf')


def arg(nome, padrao=None, tipo=str):
    if nome in sys.argv:
        i = sys.argv.index(nome)
        return tipo(sys.argv[i + 1]) if tipo is not bool else True
    return padrao


KIT = os.path.abspath(sys.argv[1])
PILOTO = arg('--piloto', 0, int)
VIGIAR = arg('--vigiar', 0, int)
def _filamento_padrao():
    """Configuração › perfil gerado (_perfil.json) › "Generic PLA"."""
    fs = (P.CFG.get('perfil') or {}).get('filamentos')
    if not fs:
        try:
            fs = json.load(open(os.path.join(P.dados(KIT, 'perfis_u1'), '_perfil.json'), encoding='utf-8')).get('filamentos')
        except Exception:
            fs = None
    return (fs or ['Generic PLA'])[0]
FIL = arg('--filamento', _filamento_padrao())
RAM_MAX = arg('--ram-gb', 4.0, float) * 2**30
TEMPO_MAX = arg('--tempo-max', 900, int)
REFAZER = arg('--refazer-erros', False, bool)
REFAZER_PERFIL = arg('--refazer-perfil', False, bool)
RESUMO = arg('--resumo', False, bool)
SO = arg('--so', '')  # só caminhos que contenham este texto (teste de um modelo)
LISTA = None          # --lista: arquivos de um modelo (botão "Fatiar este modelo" no navegador)
if arg('--lista'):
    LISTA = [os.path.normpath(x) for x in json.load(open(arg('--lista'), encoding='utf-8'))]
RAM_LIVRE_MIN = 3 * 2**30

# --so / --lista (avulso): arquivos próprios, para rodar junto com o loop sem um sobrescrever o outro
SUF = '_avulso' if (SO or LISTA) else ''
# tudo o que o fatiador grava fica em <biblioteca>/_stlnavigator (não no código)
PERFIS = P.dados(KIT, 'perfis_u1')
CACHE = P.dados(KIT, f'cache_fatiamento{SUF}.json')
ANDAMENTO = P.dados(KIT, f'fatiamento_em_andamento{SUF}.json')
LOG = P.dados(KIT, f'fatiar_u1{SUF}.log')
TMP = P.dados(KIT, f'.tmp_fatiar{SUF}')  # no mesmo disco da biblioteca

MAQ = os.path.join(PERFIS, 'maquina.json')
PROC = os.path.join(PERFIS, 'processo.json')
FILJ = os.path.join(PERFIS, FIL + '.json')
if not all(os.path.exists(p) for p in (MAQ, PROC, FILJ)) and '--filamento' not in sys.argv:
    # perfil ainda não gerado (ex.: o assistente não conseguiu): gera agora a partir da configuração
    try:
        import perfis
        print('Perfil de fatiamento ainda não gerado; gerando a partir da configuração…', flush=True)
        perfis.gerar()
    except (SystemExit, Exception) as e:
        print(f'  não deu: {e}', flush=True)
for p in (MAQ, PROC, FILJ):
    if not os.path.exists(p):
        sys.exit(f'Perfil ausente: {p}\nEscolha impressora, processo e filamento em Painel › Tarefas › Perfil de fatiamento e salve.')
ASSIN = hashlib.sha1(b''.join(open(p, 'rb').read() for p in (MAQ, PROC, FILJ))).hexdigest()[:10]


def log(msg):
    linha = time.strftime('%d/%m %H:%M:%S ') + msg
    print(linha, flush=True)
    with open(LOG, 'a', encoding='utf-8') as fh:
        fh.write(linha + '\n')


def carregar(p, padrao):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return padrao


def salvar(p, d):
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(d, fh, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, p)


def _itens_de(p, itens):
    """Acrescenta a itens o que dá para fatiar no arquivo p (STL/3MF solto ou os de dentro de um .zip)."""
    low = p.lower()
    try:
        st = os.stat(p)
    except OSError:
        return
    r = os.path.relpath(p, KIT)
    if low.endswith(EXT):
        if st.st_size < 1024:
            return  # STL de 284 bytes etc.: sem geometria, o fatiador acusa "No layers"
        itens.append((f'{r}|{st.st_size}|{int(st.st_mtime)}', p, None, st.st_size))
    elif low.endswith('.zip'):
        try:
            with zipfile.ZipFile(p) as z:
                for i in z.infolist():
                    nm = i.filename; b = nm.rsplit('/', 1)[-1]
                    if i.is_dir() or i.file_size < 1024 or '__MACOSX' in nm or b.startswith('._') or not b.lower().endswith(EXT):
                        continue
                    itens.append((f'{r}!{nm}|{i.file_size}|{int(st.st_mtime)}', p, nm, i.file_size))
        except Exception:
            pass


def fila():
    """Lista (chave, caminho, membro_zip, tamanho) de tudo que pode ser fatiado (com --lista, só dos arquivos dela)."""
    itens = []
    if LISTA is not None:
        for rel in LISTA:
            p = os.path.realpath(os.path.join(KIT, rel))
            if p.startswith(os.path.realpath(KIT) + os.sep):   # nunca fora da biblioteca
                _itens_de(p, itens)
    else:
        for raiz, dirs, arqs in os.walk(KIT):
            rel = os.path.relpath(raiz, KIT)
            dirs[:] = [d for d in dirs if not d.startswith(('.', '_')) and not (rel == '.' and d == 'Navegador')]
            for a in arqs:
                if not a.startswith(('.', '._')):
                    _itens_de(os.path.join(raiz, a), itens)
    itens.sort(key=lambda x: x[3])  # menores primeiro: resultado rápido para muitos modelos
    return itens


def n_filamentos_3mf(p):
    try:
        with zipfile.ZipFile(p) as z:
            s = z.read('Metadata/project_settings.config').decode('utf-8', 'ignore')
        d = json.loads(s)
        for k in ('filament_colour', 'filament_settings_id', 'filament_type'):
            if isinstance(d.get(k), list) and d[k]:
                return len(d[k])
    except Exception:
        pass
    return 1


def placas_3mf(p):
    """Placas com objeto no projeto (Metadata/plate_N.png ou entradas <plate> do model_settings)."""
    try:
        with zipfile.ZipFile(p) as z:
            nomes = z.namelist()
            ms = z.read('Metadata/model_settings.config').decode('utf-8', 'ignore') if 'Metadata/model_settings.config' in nomes else ''
        n1 = len(set(re.findall(r'Metadata/plate_(\d+)\.png', ' '.join(nomes))))
        n2 = len(re.findall(r'<plate>', ms))
        return max(n1, n2)
    except Exception:
        return 0


def ajustar_versao(src, dst):
    """Cópia com a versão rebaixada para a CLI 01.10.01.50 aceitar projetos salvos pelo Orca 2.x."""
    with zipfile.ZipFile(src) as zi, zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as zo:
        for i in zi.infolist():
            b = zi.read(i)
            if i.filename in ('3D/3dmodel.model', 'Metadata/project_settings.config', 'Metadata/slice_info.config'):
                s = b.decode('utf-8', 'ignore')
                s = re.sub(r'(Snapmaker_Orca|OrcaSlicer|BambuStudio)-[\d.]+', r'\g<1>-01.10.01.50', s)
                s = re.sub(r'"version": "[\d.]+"', '"version": "01.10.01.50"', s)
                # projetos Bambu recentes usam 0 = "padrão" em *_filament; a CLI exige >= 1
                s = re.sub(r'"(\w+_filament)": "0"', r'"\1": "1"', s)
                b = s.encode('utf-8')
            zo.writestr(i, b)


def sem_relevo_svg(src, dst):
    """Remove peças de relevo SVG/texto do Bambu Studio 2.x (<BambuStudioShape>): o Orca da U1 cai (rc=-11) ao
    carregá-las. São relevos finos (~0,2 mm); o peso e o tempo mudam pouco. Devolve quantas peças tirou."""
    with zipfile.ZipFile(src) as zi:
        cfg = zi.read('Metadata/model_settings.config').decode('utf-8', 'ignore') if 'Metadata/model_settings.config' in zi.namelist() else ''
        ids = [m[1] for m in re.finditer(r'<part id="(\d+)"[^>]*>((?:(?!</part>).)*?<BambuStudioShape)', cfg, re.S)]
        if not ids:
            return 0
        with zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as zo:
            for i in zi.infolist():
                b = zi.read(i)
                if i.filename == 'Metadata/model_settings.config':
                    for pid in ids:
                        cfg = re.sub(r'\s*<part id="%s"[^>]*>(?:(?!</part>).)*?</part>' % pid, '', cfg, count=1, flags=re.S)
                    b = cfg.encode()
                elif i.filename == '3D/3dmodel.model':
                    x = b.decode('utf-8', 'ignore')
                    for pid in ids:
                        x = re.sub(r'\s*<component[^>]*objectid="%s"[^>]*/>' % pid, '', x)
                    b = x.encode()
                zo.writestr(i, b)
    return len(ids)


def tempo_s(txt):
    t = 0
    for n, u in re.findall(r'(\d+)\s*([dhms])', txt):
        t += int(n) * {'d': 86400, 'h': 3600, 'm': 60, 's': 1}[u]
    return t


def n_placa(nome):
    """Número da mesa pelo nome do G-code ("plate_10.gcode" -> 10); None se não houver."""
    m = re.search(r'plate_(\d+)', nome, re.I) or re.search(r'(\d+)(?!.*\d)', nome)
    return int(m.group(1)) if m else None


def ler_gcodes(pasta):
    """Uma linha por mesa, na ordem das mesas (plate_2 antes de plate_10):
    [segundos, gramas, camadas, trocas de filamento, nº da mesa]."""
    placas = []
    gs = [g for g in os.listdir(pasta) if g.endswith('.gcode')]
    for g in sorted(gs, key=lambda g: (n_placa(g) is None, n_placa(g) or 0, g)):
        with open(os.path.join(pasta, g), 'rb') as fh:  # o resumo pode vir no começo ou no fim do G-code
            cab = fh.read(200_000)
            fh.seek(max(0, os.path.getsize(os.path.join(pasta, g)) - 300_000))
            cab = (cab + b'\n' + fh.read()).decode('utf-8', 'ignore')
        tm = re.search(r'^; estimated printing time \(normal mode\) = (.+)$', cab, re.M)
        gr = re.search(r'^; total filament used \[g\] = ([\d.]+)', cab, re.M)
        ca = re.search(r'^; total layers count = (\d+)', cab, re.M)
        tr = re.search(r'^; total filament change = (\d+)', cab, re.M)
        if tm and gr:
            placas.append([tempo_s(tm.group(1)), float(gr.group(1)), int(ca.group(1)) if ca else None,
                           int(tr.group(1)) if tr else None, n_placa(g)])
    return placas


def rodar(cmd, cwd):
    """Roda o fatiador vigiando RAM e tempo. Retorna (código, motivo)."""
    cmd, kw = P.baixa_prioridade(cmd, pesado=True)
    pr = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, **P.popen_kw(kw))
    inicio = time.time(); pico = 0
    while pr.poll() is None:
        time.sleep(1)
        try:
            ps = psutil.Process(pr.pid)
            rss = sum(c.memory_info().rss for c in [ps] + ps.children(recursive=True))
        except psutil.Error:
            continue
        pico = max(pico, rss)
        motivo = 'RAM' if rss > RAM_MAX else ('tempo' if time.time() - inicio > TEMPO_MAX else None)
        if motivo:
            P.encerrar_grupo(pr.pid); pr.wait()
            return -9, f'encerrado pelo vigia ({motivo}: {rss / 2**30:.1f} GB, {time.time() - inicio:.0f} s)', pico
    err = pr.stderr.read().decode('utf-8', 'ignore')[-400:]
    return pr.returncode, err, pico


def fatiar(caminho, membro):
    shutil.rmtree(TMP, ignore_errors=True); os.makedirs(os.path.join(TMP, 'out'))
    if membro:
        alvo = os.path.join(TMP, os.path.basename(membro))
        with zipfile.ZipFile(caminho) as z, open(alvo, 'wb') as fh:
            shutil.copyfileobj(z.open(membro), fh)
    else:
        alvo = caminho
    e3mf = alvo.lower().endswith('.3mf')
    nf = n_filamentos_3mf(alvo) if e3mf else 1
    base = [ORCA, '--load-settings', f'{MAQ};{PROC}', '--load-filaments', ';'.join([FILJ] * nf),
            '--slice', '0', '--outputdir', os.path.join(TMP, 'out')]
    extra = [] if e3mf else ['--arrange', '1', '--ensure-on-bed']
    if e3mf:
        # 3MF: sempre a cópia ajustada (versão/índices). Sem --no-check primeiro: com ele a CLI chegou a
        # fatiar só 1 de 6 placas (minifig-098). --no-check fica como último recurso.
        cop = os.path.join(TMP, 'versao.3mf')
        # Último recurso: 3MF de outra impressora (ex.: A1 mini, mesa 180 mm) cujas placas caem fora da mesa
        # da U1 ("Nothing to be sliced", rc=206) -> reorganiza todas as peças na mesa da U1.
        svg = os.path.join(TMP, 'sem_svg.3mf')
        tentativas = [None, base + [cop], base + ['--no-check', cop], base + ['--arrange', '1', '--ensure-on-bed', cop],
                      'SVG', base + [svg]]  # 'SVG' = gerar cópia sem relevos SVG/texto (Bambu 2.x)
    else:
        tentativas = [base + extra + [alvo]]
    pico = 0; ultimo = ''
    for cmd in tentativas:
        if cmd is None:
            try:
                ajustar_versao(alvo, cop)
            except Exception as e:
                ultimo = f'cópia falhou: {e}'; break
            continue
        if cmd == 'SVG':
            try:
                n_svg = sem_relevo_svg(cop, svg)
            except Exception:
                n_svg = 0
            if not n_svg:
                break
            continue
        rc, err, pk = rodar(cmd, TMP); pico = max(pico, pk)
        placas = ler_gcodes(os.path.join(TMP, 'out'))
        if rc == 0 and placas:
            r = {'p': placas, 'h': round(sum(x[0] for x in placas) / 3600, 2),
                 'g': round(sum(x[1] for x in placas), 1), 'nf': nf, 'ram': round(pico / 2**30, 2)}
            esp = placas_3mf(alvo) if e3mf else 0
            if e3mf and cmd[-1].endswith('sem_svg.3mf'):
                r['aviso'] = f'sem {n_svg} relevo(s) SVG/texto do Bambu 2.x (o Orca não abre); peso/tempo quase iguais'
            elif e3mf and '--arrange' in cmd:
                r['aviso'] = f'peças reorganizadas na mesa da U1 ({esp} placas do projeto original viraram {len(placas)})'
            elif esp and len(placas) < esp:
                r['aviso'] = f'{len(placas)} de {esp} placas fatiadas'
                if '--no-check' not in cmd:
                    ultimo = r['aviso']; continue   # tenta o próximo modo antes de aceitar
            return r
        ultimo = f'rc={rc} {err.strip()[-200:]}'
        if rc == -9:
            break  # vigia já encerrou; não insistir
    return {'erro': ultimo or 'sem G-code', 'ram': round(pico / 2**30, 2)}


def esperar_ram():
    avisou = False
    while psutil.virtual_memory().available < RAM_LIVRE_MIN:
        if not avisou:
            log('RAM livre abaixo de 3 GB: pausado até liberar'); avisou = True
        time.sleep(30)


def atualizar_navegador():
    """Regera o Navegador para os números da U1 aparecerem enquanto o lote roda."""
    try:
        subprocess.run([sys.executable, '-I', '-X', 'utf8', os.path.join(AQUI, 'gerar_navegador.py'), KIT],
                       capture_output=True, timeout=900)
        log('Navegador atualizado')
    except Exception as e:
        log(f'Falha ao atualizar o navegador: {e}')


def classificar(itens, cache):
    """Separa a fila em (novos, antigos, erros).
    novo    = nenhuma entrada no cache, de nenhuma assinatura (arquivo nunca fatiado ou modificado);
    antigo  = só há resultado de OUTRO perfil (assinatura diferente da atual);
    erro    = o resultado mais recente (da assinatura atual, ou do perfil antigo se não houver) é um erro."""
    por_base = {}
    for k, v in cache.items():
        b, _, a = k.rpartition('|')
        por_base.setdefault(b, []).append((a, v))
    novos, antigos, erros = [], [], []
    for x in itens:
        es = por_base.get(x[0])
        if not es:
            novos.append(x); continue
        atual = [v for a, v in es if a == ASSIN]
        if not atual:
            antigos.append(x)
        ref = atual[0] if atual else max((v for a, v in es), key=lambda v: v.get('em', ''))
        if 'erro' in ref:
            erros.append(x)
    return novos, antigos, erros


def resumo(itens, cache):
    novos, antigos, erros = classificar(itens, cache)
    return {'arquivos': len(itens), 'novos': len(novos), 'antigos': len(antigos), 'erros': len(erros), 'assinatura': ASSIN}


def passada(cache):
    itens = fila()
    novos, antigos, erros = classificar(itens, cache)
    if LISTA is not None:
        pend = list(itens)
    else:
        sel = {x[0] for x in novos}
        if REFAZER_PERFIL:
            sel |= {x[0] for x in antigos}
        if REFAZER:
            sel |= {x[0] for x in erros}
        pend = [x for x in itens if x[0] in sel]
    if SO:
        pend = [x for x in pend if SO.lower() in x[0].lower()]
    if PILOTO:  # amostra espalhada por tamanho (pequenos, médios e grandes)
        pend = pend[::max(1, len(pend) // PILOTO)][:PILOTO]
    log(f'Fila: {len(itens)} arquivos, {len(pend)} a fatiar ({len(novos)} novos, {len(antigos)} com perfil antigo'
        f'{" — incluídos" if REFAZER_PERFIL else " — mantidos"}, {len(erros)} com erro{" — incluídos" if REFAZER else ""}; perfil {FIL}, assinatura {ASSIN})')
    ok = er = 0; t0 = time.time()
    for n, (chave, caminho, membro, tam) in enumerate(pend, 1):
        esperar_ram()
        k = f'{chave}|{ASSIN}'
        salvar(ANDAMENTO, {'chave': k, 'inicio': time.time()})
        ini = time.time()
        r = fatiar(caminho, membro)
        r['s'] = round(time.time() - ini, 1); r['em'] = time.strftime('%Y-%m-%d %H:%M')
        cache[k] = r; salvar(CACHE, cache); os.remove(ANDAMENTO)
        nome = os.path.relpath(caminho, KIT) + (f' ! {membro}' if membro else '')
        if 'erro' in r:
            er += 1; log(f'[{n}/{len(pend)}] ✗ {nome} — {r["erro"][:120]}')
        else:
            ok += 1; log(f'[{n}/{len(pend)}] ✓ {nome} — {r["h"]} h, {r["g"]} g, {len(r["p"])} placa(s), {r["s"]} s, {r["ram"]} GB')
        if n % 200 == 0:
            atualizar_navegador()
    shutil.rmtree(TMP, ignore_errors=True)
    if pend:
        atualizar_navegador()
    log(f'Passada concluída: {ok} ok, {er} erro(s), {(time.time() - t0) / 60:.0f} min')
    return len(pend)


def main():
    cache = carregar(CACHE, {})
    if RESUMO:
        print(json.dumps(resumo(fila(), cache)))
        return
    em = carregar(ANDAMENTO, None)
    if em:  # o Mac caiu (ou o processo foi morto) no meio deste arquivo
        cache[em['chave']] = {'erro': 'suspeito: fatiamento interrompido', 'em': time.strftime('%Y-%m-%d %H:%M')}
        salvar(CACHE, cache); os.remove(ANDAMENTO)
        log('Arquivo interrompido na última execução marcado como suspeito: ' + em['chave'])
    while True:
        passada(cache)
        if not VIGIAR or PILOTO:
            break
        log(f'Aguardando {VIGIAR} s por arquivos novos…')
        time.sleep(VIGIAR)


if __name__ == '__main__':
    main()
