"""Fatia os modelos do kit com os perfis da Snapmaker U1, UM ARQUIVO POR VEZ, e guarda tempo e peso reais.

Uso:
  taskpolicy -b .venv/bin/python -I fatiar_u1.py "<biblioteca>" [opções]

Opções:
  --piloto N         só N arquivos espalhados pela fila, do menor ao maior (teste)
  --vigiar SEG       ao terminar a fila, dorme SEG segundos e procura arquivos novos (loop constante)
  --filamento NOME   perfil de filamento em perfis_u1/ (padrão: o do perfil configurado; sem perfil, "Generic PLA")
  --ram-gb G         RAM máxima do fatiador; acima disso ele é encerrado (padrão: automático pela RAM da máquina, até 4)
  --ram-livre-gb G   pausa enquanto a RAM livre do computador estiver abaixo disto (padrão: automático, até 3)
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
  pausa enquanto a RAM livre do computador estiver abaixo do mínimo, tempo máximo por arquivo.
  Os limites são automáticos (calculados pela RAM total, ver maquina.py); dá para fixá-los em
  Painel › Tarefas › Limites (arquivo fatiar_limites.json) ou pela linha de comando (vence os dois).
- Controle ao vivo, pelo painel (arquivos fatiar_sinais.json e fatiar_status.json em _stlnavigator): pausar/retomar
  (suspende o Orca na hora), continuar mesmo com RAM livre baixa, pular o arquivo atual (fica como erro
  "pulado pelo usuário"; entra de novo em "Refazer os erros"). Os limites mudam sem reiniciar o fatiador.
- A chave do cache inclui tamanho, data e uma assinatura dos perfis. Mudou o perfil: os resultados antigos
  continuam sendo usados, mas ficam "desatualizados" e só são refeitos com --refazer-perfil
  (tarefa "Refazer com o perfil atual"). Arquivo novo ou modificado (tamanho/data) conta como novo.
"""
import hashlib, json, os, re, shutil, signal, subprocess, sys, tempfile, time, zipfile
import psutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plataforma as P   # Mac / Windows / Linux (config.json)
import maquina as M      # hardware, uso ao vivo e limites automáticos


ORCA, ORCA_ORIGEM = P.achar_cli_fatiador()   # '' se não houver fatiador com linha de comando


class FatiadorAusente(RuntimeError):
    pass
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
RAM_ARG = arg('--ram-gb', None, float)           # None = painel (fatiar_limites.json) ou automático
RAM_LIVRE_ARG = arg('--ram-livre-gb', None, float)
TEMPO_ARG = arg('--tempo-max', None, int)
REFAZER = arg('--refazer-erros', False, bool)
REFAZER_PERFIL = arg('--refazer-perfil', False, bool)
RESUMO = arg('--resumo', False, bool)
SO = arg('--so', '')  # só caminhos que contenham este texto (teste de um modelo)
LISTA = None          # --lista: arquivos de um modelo (botão "Fatiar este modelo" no navegador)
if arg('--lista'):
    LISTA = [os.path.normpath(x) for x in json.load(open(arg('--lista'), encoding='utf-8'))]

# --so / --lista (avulso): arquivos próprios, para rodar junto com o loop sem um sobrescrever o outro
SUF = '_avulso' if (SO or LISTA) else ''
# tudo o que o fatiador grava fica em <biblioteca>/_stlnavigator (não no código)
PERFIS = P.dados(KIT, 'perfis_u1')
CACHE = P.dados(KIT, f'cache_fatiamento{SUF}.json')
ANDAMENTO = P.dados(KIT, f'fatiamento_em_andamento{SUF}.json')
LOG = P.dados(KIT, f'fatiar_u1{SUF}.log')
TMP = P.dados(KIT, f'.tmp_fatiar{SUF}')  # no mesmo disco da biblioteca
LIMITES = P.dados(KIT, 'fatiar_limites.json')          # escolhidos no painel (vale para todos os fatiadores)
SINAIS = P.dados(KIT, f'fatiar_sinais{SUF}.json')      # painel -> fatiador: pausar, continuar mesmo assim, pular
STATUS = P.dados(KIT, f'fatiar_status{SUF}.json')      # fatiador -> painel: o que está fazendo agora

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


# ---- limites, sinais do painel e status ao vivo ----
GB = 2 ** 30
vg = lambda v: f'{v:g}'.replace('.', ',')   # 3.9 -> "3,9"
_ult_lim = None
PULAR_VISTO = 0          # contador de "pular" já atendido (o painel só soma 1 a cada clique)
ORCA_PID = None          # Orca em execução (para encerrar junto se o fatiador for parado)
GERADOR = None           # gerar_navegador em execução (idem)
PARADO = [0.0]           # segundos que o Orca ficou suspenso pelo painel (não entram no ritmo/tempo restante)
ST = {'pid': os.getpid(), 'inicio': time.time(), 'estado': 'iniciando', 'perfil': None, 'ok': 0, 'erros': 0, 'pulados': 0,
      'pico_ram_gb': 0.0, 'tempos': []}


def _num(v, lo, hi):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if lo <= v <= hi else None


def limites(logar=False):
    """Limites em vigor: linha de comando › painel (fatiar_limites.json) › automático (RAM total).
    Relido a cada chamada, então mudar no painel vale para o arquivo que está rodando.
    Devolve {ram_gb|ram_livre_gb|tempo_max: (valor, origem)} e, em bytes, ram_max / ram_livre_min."""
    global _ult_lim
    auto = M.limites_auto(psutil.virtual_memory().total)
    salvo = carregar(LIMITES, {})
    r = {}
    for k, cli, lo, hi in (('ram_gb', RAM_ARG, 0.5, 64), ('ram_livre_gb', RAM_LIVRE_ARG, 0.2, 64), ('tempo_max', TEMPO_ARG, 30, 86400)):
        if cli is not None:
            r[k] = (cli, 'linha de comando')
        elif _num(salvo.get(k), lo, hi) is not None:
            r[k] = (_num(salvo.get(k), lo, hi), 'painel')
        else:
            r[k] = (auto[k], 'automático')
    r['ram_max'] = r['ram_gb'][0] * GB
    r['ram_livre_min'] = r['ram_livre_gb'][0] * GB
    if logar and (r['ram_gb'], r['ram_livre_gb'], r['tempo_max']) != _ult_lim:
        if _ult_lim is not None:
            log(f'Limites mudaram: Orca ≤ {vg(r["ram_gb"][0])} GB ({r["ram_gb"][1]}), RAM livre ≥ {vg(r["ram_livre_gb"][0])} GB '
                f'({r["ram_livre_gb"][1]}), {vg(r["tempo_max"][0])} s por arquivo ({r["tempo_max"][1]})')
        _ult_lim = (r['ram_gb'], r['ram_livre_gb'], r['tempo_max'])
    return r


def sinais():
    """(pausar, forcar, pular) pedidos pelo painel. pular é um contador: cada clique soma 1."""
    d = carregar(SINAIS, {})
    return bool(d.get('pausar')), bool(d.get('forcar')), int(d.get('pular') or 0)


def estado(**kw):
    """Atualiza o status que o painel lê. Nunca derruba o fatiamento (no Windows o painel pode estar lendo o arquivo)."""
    ST.update(kw)
    ST['atualizado'] = time.time()
    ST['ram_livre'] = psutil.virtual_memory().available
    ST['ram_total'] = psutil.virtual_memory().total
    ST['cpu'] = round(psutil.cpu_percent(interval=None))
    lim = limites()
    ST['limites'] = {k: lim[k] for k in ('ram_gb', 'ram_livre_gb', 'tempo_max')}
    t = ST['tempos'][-20:]
    ST['media_s'] = round(sum(t) / len(t), 1) if t else None
    if ST['media_s'] and ST.get('total'):
        ST['resta_s'] = int(ST['media_s'] * max(0, ST['total'] - ST.get('n', 0)))
    try:
        salvar(STATUS, {k: v for k, v in ST.items() if k != 'tempos'})
    except OSError:
        pass


def aguardar(nome):
    """Segura o próximo arquivo enquanto estiver pausado pelo painel ou a RAM livre estiver abaixo do mínimo.
    True = o painel pediu para pular este arquivo."""
    global PULAR_VISTO
    motivo = None; desde = time.time(); lembrou = desde
    while True:
        pausar, forcar, pular = sinais()
        if pular != PULAR_VISTO:
            PULAR_VISTO = pular
            return True
        lim = limites(logar=True)
        livre = psutil.virtual_memory().available
        if pausar:
            novo = 'pausa'
        elif not forcar and livre < lim['ram_livre_min']:
            novo = 'ram'
        else:
            if motivo:
                log(f'Retomado após {time.time() - desde:.0f} s parado')
                estado(estado='fatiando', motivo=None)
            return False
        if novo != motivo:
            if novo == 'pausa':
                log(f'Pausado pelo painel (próximo: {nome})')
                estado(estado='pausado', motivo='painel', arquivo=nome)
            else:
                log(f'RAM livre {livre / GB:.1f} GB abaixo do mínimo de {vg(lim["ram_livre_gb"][0])} GB: pausado até liberar '
                    f'(no painel dá para “Continuar mesmo assim” ou baixar o mínimo)')
                estado(estado='pausado', motivo='ram', arquivo=nome)
            motivo = novo; desde = lembrou = time.time()
        elif time.time() - lembrou >= 300:
            lembrou = time.time()
            log(f'Ainda parado ({"pausa do painel" if motivo == "pausa" else f"RAM livre {livre / GB:.1f} GB"}) há {(lembrou - desde) / 60:.0f} min')
        estado()
        time.sleep(2)


def _sair(sig, frame):
    """Parado pelo painel (SIGTERM): não deixa o Orca órfão e não marca o arquivo aberto como "suspeito"."""
    if ORCA_PID:
        P.encerrar_grupo(ORCA_PID)
    if GERADOR and GERADOR.poll() is None:
        GERADOR.kill()
    try:
        os.remove(ANDAMENTO)
    except OSError:
        pass
    log('Fatiador parado')
    estado(estado='parado')
    sys.exit(1)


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
    """Roda o fatiador vigiando RAM e tempo e atendendo o painel (pausar / pular). Retorna (código, motivo, pico).
    Código -9 = encerrado pelo vigia; -8 = pulado pelo painel."""
    global ORCA_PID, PULAR_VISTO
    cmd, kw = P.baixa_prioridade(cmd, pesado=True)
    try:
        pr = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, **P.popen_kw(kw))
    except FileNotFoundError as e:   # o executável sumiu (ou nunca existiu): não é erro do arquivo
        raise FatiadorAusente(f'não consegui executar o fatiador ({ORCA})') from e
    ORCA_PID = pr.pid
    inicio = time.time(); pico = 0
    parado_s = 0.0; parou_em = None; suspensos = {}   # tempo parado não conta para o limite de tempo
    try:
        while pr.poll() is None:
            time.sleep(1)
            try:
                ps = psutil.Process(pr.pid)
                procs = [ps] + ps.children(recursive=True)
                rss = sum(c.memory_info().rss for c in procs)
            except psutil.Error:
                continue
            pico = max(pico, rss)
            pausar, _, pular = sinais()
            if pular != PULAR_VISTO:
                PULAR_VISTO = pular
                P.encerrar_grupo(pr.pid); pr.wait()
                return -8, 'pulado pelo usuário', pico
            if pausar:   # suspende o Orca (e os filhos) na hora: libera a CPU; a RAM dele continua ocupada
                for c in procs:
                    if c.pid not in suspensos:
                        try:
                            c.suspend(); suspensos[c.pid] = c
                        except psutil.Error:
                            pass
                if parou_em is None:
                    parou_em = time.time(); log('Pausado pelo painel (Orca suspenso)')
            elif suspensos:
                for c in suspensos.values():
                    try:
                        c.resume()
                    except psutil.Error:
                        pass
                suspensos.clear()
                parado_s += time.time() - parou_em; PARADO[0] += time.time() - parou_em; parou_em = None; log('Retomado')
            lim = limites(logar=True)
            ativo = time.time() - inicio - parado_s - (time.time() - parou_em if parou_em else 0)
            ST['pico_ram_gb'] = max(ST['pico_ram_gb'], round(pico / GB, 2))
            estado(estado='pausado' if parou_em else 'fatiando', motivo='painel' if parou_em else None,
                   orca_rss=rss, arquivo_s=int(ativo))
            if parou_em:
                continue
            motivo = ('RAM' if rss > lim['ram_max'] else 'tempo' if ativo > lim['tempo_max'][0] else None)
            if motivo:
                P.encerrar_grupo(pr.pid); pr.wait()
                alvo = f'limite {vg(lim["ram_gb"][0])} GB' if motivo == 'RAM' else f'limite {vg(lim["tempo_max"][0])} s'
                return -9, f'encerrado pelo vigia ({motivo}: {rss / GB:.1f} GB, {ativo:.0f} s; {alvo})', pico
        err = pr.stderr.read().decode('utf-8', 'ignore')[-400:]
        return pr.returncode, err, pico
    finally:
        if pr.poll() is None:   # erro no vigia ou fatiador interrompido: nunca deixa o Orca (talvez suspenso) para trás
            P.encerrar_grupo(pr.pid)
        ORCA_PID = None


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
        ultimo = err if rc == -8 else f'rc={rc} {err.strip()[-200:]}'
        if rc in (-8, -9):
            break  # vigia ou painel já encerraram; não insistir
    return {'erro': ultimo or 'sem G-code', 'ram': round(pico / 2**30, 2)}


def atualizar_navegador():
    """Regera o Navegador para os números da U1 aparecerem enquanto o lote roda (mantém o status do painel vivo)."""
    try:
        global GERADOR
        GERADOR = pr = subprocess.Popen([sys.executable, '-I', '-X', 'utf8', os.path.join(AQUI, 'gerar_navegador.py'), KIT],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        **({'creationflags': 0x08000000} if P.WIN else {}))   # sem janela preta no Windows
        fim = time.time() + 900
        while pr.poll() is None:
            if time.time() > fim:
                pr.kill(); pr.wait(); raise TimeoutError('passou de 900 s')
            estado(estado='atualizando', arquivo=None, motivo=None)
            time.sleep(3)
        GERADOR = None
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
    estado(estado='lendo', arquivo=None, motivo=None)   # varrer a biblioteca (e os .zip) pode demorar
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
    ST.update(ok=0, erros=0, pulados=0, tempos=[], n=0, total=len(pend), arquivo=None)
    estado(estado='fatiando', motivo=None)
    for n, (chave, caminho, membro, tam) in enumerate(pend, 1):
        k = f'{chave}|{ASSIN}'
        nome = os.path.relpath(caminho, KIT) + (f' ! {membro}' if membro else '')
        ST.update(n=n - 1, arquivo=nome, arquivo_s=0, orca_rss=None, tam_mb=round(tam / 2**20, 1))
        estado(estado='fatiando', motivo=None)
        if aguardar(nome):   # o painel pediu para pular este arquivo enquanto ele esperava a vez
            ini = time.time(); p0 = PARADO[0]; r = {'erro': 'pulado pelo usuário'}
        else:
            salvar(ANDAMENTO, {'chave': k, 'inicio': time.time()})
            ini = time.time(); p0 = PARADO[0]
            try:
                r = fatiar(caminho, membro)
            except FatiadorAusente as e:
                if os.path.exists(ANDAMENTO):
                    os.remove(ANDAMENTO)   # a falha foi do fatiador, não do arquivo: não deixa "suspeito"
                _sem_fatiador(str(e))
        r['s'] = round(time.time() - ini, 1); r['em'] = time.strftime('%Y-%m-%d %H:%M')
        pulou = r.get('erro', '').startswith('pulado pelo usuário')
        cache[k] = r; salvar(CACHE, cache)
        if os.path.exists(ANDAMENTO):
            os.remove(ANDAMENTO)
        if 'erro' in r:
            er += 1; ST['erros'] += 1; ST['pulados'] += pulou
            log(f'[{n}/{len(pend)}] ✗ {nome} — {r["erro"][:120]}')
        else:
            ok += 1; ST['ok'] += 1
            log(f'[{n}/{len(pend)}] ✓ {nome} — {r["h"]} h, {r["g"]} g, {len(r["p"])} placa(s), {r["s"]} s, {r["ram"]} GB')
        if not pulou:   # o arquivo pulado não conta no ritmo
            ST['tempos'].append(max(0.0, r['s'] - (PARADO[0] - p0)))
        ST.update(n=n, arquivo=None, orca_rss=None)
        estado(estado='fatiando')
        if n % 200 == 0:
            atualizar_navegador()
    shutil.rmtree(TMP, ignore_errors=True)
    if pend:
        atualizar_navegador()
    log(f'Passada concluída: {ok} ok, {er} erro(s), {(time.time() - t0) / 60:.0f} min')
    estado(estado='concluido', arquivo=None, orca_rss=None)
    return len(pend)


def _sem_fatiador(motivo):
    msg = (f'{motivo}. Instale o Snapmaker Orca, OrcaSlicer ou Bambu Studio, ou informe o caminho do fatiador em '
           'Painel › Tarefas › Sistema (Fatiador › caminho). Nada foi marcado como erro nos seus arquivos.')
    log('✗ ' + msg)
    estado(estado='parado', motivo='sem_fatiador', arquivo=None, orca_rss=None)
    sys.exit(3)


def main():
    cache = carregar(CACHE, {})
    if RESUMO:
        print(json.dumps(resumo(fila(), cache)))
        return
    if not ORCA:
        _sem_fatiador(f'Nenhum fatiador com linha de comando foi encontrado ({ORCA_ORIGEM})')
    em = carregar(ANDAMENTO, None)
    if em:  # o Mac caiu (ou o processo foi morto) no meio deste arquivo
        cache[em['chave']] = {'erro': 'suspeito: fatiamento interrompido', 'em': time.strftime('%Y-%m-%d %H:%M')}
        salvar(CACHE, cache); os.remove(ANDAMENTO)
        log('Arquivo interrompido na última execução marcado como suspeito: ' + em['chave'])
    signal.signal(signal.SIGTERM, _sair)
    d = carregar(SINAIS, {})   # começa sem pausa nem "continuar mesmo assim"; o contador de "pular" segue de onde estava
    global PULAR_VISTO
    PULAR_VISTO = int(d.get('pular') or 0)
    salvar(SINAIS, {'pausar': False, 'forcar': False, 'pular': PULAR_VISTO})
    ST.update(perfil=FIL, assinatura=ASSIN, modo='avulso' if SUF else 'principal')
    h = M.hardware(KIT)
    log('Máquina: ' + M.resumo(h, limites(logar=True)))
    log(f'Fatiador: {ORCA} ({ORCA_ORIGEM})')
    estado(estado='iniciando')
    while True:
        passada(cache)
        if not VIGIAR or PILOTO:
            break
        log(f'Aguardando {VIGIAR} s por arquivos novos…')
        estado(estado='vigiando', motivo=None)
        fim = time.time() + VIGIAR
        while time.time() < fim:   # a cada 5 s, para o painel ver que está vivo
            time.sleep(min(5, max(0, fim - time.time())))
            estado()


if __name__ == '__main__':
    main()
