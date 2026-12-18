"""Assistente de primeiro uso do STL Navigator (página /setup).

- Sem biblioteca configurada, o servidor.py chama rodar(): um servidor mínimo só com o assistente — nada é criado
  na pasta do código nem em lugar nenhum até a pessoa salvar.
- Com biblioteca, o servidor normal também atende /setup (para trocar de biblioteca ou refazer a configuração).
- Ao salvar: grava config.json, cria <biblioteca>/_meus_dados com os custos, gera os perfis do fatiador e o
  navegador da biblioteca e reinicia o servidor apontando para ela.
"""
import json, os, subprocess, sys, threading, time, urllib.parse
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plataforma as P

AQUI = os.path.dirname(os.path.abspath(__file__))
CUSTOS_PAD = {'fil': 90, 'kwh': 1.00, 'w': 150, 'maq': 3000, 'vida': 5000, 'falha': 5, 'margem': 100}
ESTADO = {'etapa': '', 'erro': '', 'pronto': False}


def estado():
    import perfis
    bib = P.CFG.get('biblioteca') or ''
    bruto = P.bruto()
    padrao = P.padroes(P.SO)['importar_de']
    return {'so': P.SO, 'biblioteca': bib, 'biblioteca_ok': bool(bib) and os.path.isdir(bib),
            'sugestao': os.path.join(os.path.expanduser('~'), 'Documents', 'STL Navigator'),
            # organização: a salva (ou None na primeira vez, e a página sugere pela prévia da pasta)
            'organizacao': bruto.get('organizacao') if bruto.get('organizacao') in P.ORGANIZACOES else (None if not bib else 'central'),
            'importar_salvo': bruto.get('importar_de') or [], 'importar_padrao': padrao, 'downloads': padrao[:1],
            'importar_de': P.CFG['importar_de'], 'fatiadores': P.detectar_fatiadores(P.SO),
            'fatiador': P.CFG['fatiador'], 'perfil': {**perfis.PADRAO, **(P.CFG.get('perfil') or {})},
            'perfis_suportados': list(perfis.LOCAIS), 'custos': CUSTOS_PAD, 'progresso': ESTADO}


MODELOS = ('.stl', '.3mf', '.obj', '.step', '.stp')
COMPACTADOS = ('.zip', '.rar', '.7z')
IGNORAR = {'Navegador', 'Pessoais', '_meus_dados', '_stlnavigator', '_ferramentas'}


def previa(pasta, limite_s=4.0, limite_itens=200000):
    """Conta o que já existe na pasta (para o passo “Como organizar”): só lê nomes, para em ~4 s em pastas enormes."""
    pasta = os.path.abspath(os.path.expanduser(str(pasta or '').strip()))
    if not pasta or not os.path.isdir(pasta):
        return {'existe': False, 'modelos': 0, 'compactados': 0, 'pastas': 0, 'parcial': False}
    t0, n, mod, comp, pastas, parcial = time.time(), 0, 0, 0, set(), False
    for raiz, ds, fs in os.walk(pasta):
        if raiz == pasta:
            ds[:] = [d for d in ds if d not in IGNORAR and not d.startswith(('.', '_'))]
        else:
            ds[:] = [d for d in ds if not d.startswith('.') and d != '__MACOSX']
        for f in fs:
            e = os.path.splitext(f)[1].lower()
            if e in MODELOS or e in COMPACTADOS:
                mod += e in MODELOS; comp += e in COMPACTADOS
                rel = os.path.relpath(raiz, pasta)
                pastas.add('' if rel == '.' else rel.split(os.sep)[0])
        n += len(fs) + len(ds)
        if n > limite_itens or time.time() - t0 > limite_s:
            parcial = True
            break
    return {'existe': True, 'modelos': mod, 'compactados': comp, 'pastas': len(pastas - {''}), 'parcial': parcial}


def escolher_pasta():
    """Abre a janela nativa de escolher pasta (só quando a pessoa clica no botão do assistente)."""
    titulo = 'Escolha a pasta da sua biblioteca de modelos 3D'
    try:
        if P.MAC:
            r = subprocess.run(['osascript', '-e', f'POSIX path of (choose folder with prompt "{titulo}")'],
                               capture_output=True, text=True, timeout=600)
        elif P.WIN:
            ps = ("Add-Type -AssemblyName System.Windows.Forms; $f = New-Object System.Windows.Forms.FolderBrowserDialog; "
                  f"$f.Description = '{titulo}'; $f.ShowNewFolderButton = $true; "
                  "if ($f.ShowDialog() -eq 'OK') { $f.SelectedPath }")
            r = subprocess.run(['powershell', '-NoProfile', '-STA', '-Command', ps], capture_output=True, text=True, timeout=600)
        else:
            r = subprocess.run(['zenity', '--file-selection', '--directory', f'--title={titulo}'], capture_output=True, text=True, timeout=600)
    except Exception as e:
        return {'erro': f'não consegui abrir a janela ({e}); digite o caminho'}
    caminho = (r.stdout or '').strip().rstrip('/\\') if r.returncode == 0 else ''
    return {'caminho': caminho} if caminho else {'cancelado': True}


def _importar(bib, origens):
    """Primeira importação (opção do último passo): copia os modelos das pastas de origem para Pessoais.
    O andamento aparece no assistente; o log fica em <biblioteca>/_stlnavigator/tarefas/primeira-importacao.log."""
    ESTADO['etapa'] = 'Importando os modelos de ' + ', '.join(origens) + '…'
    log_p = P.dados(bib, os.path.join('tarefas', 'primeira-importacao.log'))
    os.makedirs(os.path.dirname(log_p), exist_ok=True)
    n = 0
    with open(log_p, 'w', encoding='utf-8') as log:
        p = subprocess.Popen([P.python_console(), '-I', '-X', 'utf8', os.path.join(AQUI, 'importar_pessoais.py'), bib] + list(origens),
                             cwd=AQUI, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             text=True, encoding='utf-8', errors='replace', **P.popen_kw({}))
        for linha in p.stdout:
            log.write(linha)
            if linha.startswith(('✓', '✗')):
                n += 1
                ESTADO['etapa'] = f'Importando ({n} arquivo(s))… {linha[2:].strip()[-90:]}'
            elif linha.startswith('Pessoais:'):
                ESTADO['etapa'] = linha.strip()
        p.wait()
    if p.returncode:
        ESTADO['erro'] = f'a importação falhou (veja {log_p}); dá para repetir em Painel › Tarefas › Importar Downloads'


ESTILO_OK = {'modo': ('auto', 'claro', 'escuro'), 'cor': ('verde', 'azul', 'roxo', 'rosa', 'vermelho', 'laranja', 'ambar', 'grafite'),
             'botoes': ('sobrio', 'tingido', 'funcao')}

ESTILO_OPCIONAL = {'anim': ('auto', 'reduzida', 'off')}   # + 'contador' (booleano); campos ausentes ficam no padrão da página


def estilo_valido(estilo):
    """Devolve só o que a página pode gravar em 'estilo' (campos conhecidos, valores válidos) ou None se os 3 obrigatórios não valerem."""
    if not isinstance(estilo, dict) or not all(estilo.get(k) in v for k, v in ESTILO_OK.items()):
        return None
    ok = {k: estilo[k] for k in ESTILO_OK}
    for k, v in ESTILO_OPCIONAL.items():
        if estilo.get(k) in v:
            ok[k] = estilo[k]
    if isinstance(estilo.get('contador'), bool):          # isinstance: 0/1 não valem como booleano
        ok['contador'] = estilo['contador']
    return ok


def _gravar_meus_dados(bib, custos, estilo=None):
    d = os.path.join(bib, '_meus_dados'); os.makedirs(d, exist_ok=True)
    f = os.path.join(d, 'meus_dados.json')
    dados = json.load(open(f, encoding='utf-8')) if os.path.exists(f) else {}
    if custos:
        dados['custos'] = {**(dados.get('custos') or {}), **{k: float(v) for k, v in custos.items() if k in CUSTOS_PAD}}
    ok = estilo_valido(estilo)
    if ok:
        dados['estilo'] = ok
    json.dump(dados, open(f, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def salvar(corpo, porta, reiniciar):
    """Valida, grava tudo e prepara a biblioteca. reiniciar(bib) é chamado no fim (troca o servidor)."""
    bib = os.path.abspath(os.path.expanduser(str(corpo.get('biblioteca') or '').strip()))
    if not corpo.get('biblioteca'):
        return {'erro': 'escolha a pasta da biblioteca'}
    if not os.path.isdir(bib):
        if not corpo.get('criar'):
            return {'erro': 'pasta não existe — marque “criar a pasta” ou escolha outra'}
        os.makedirs(bib, exist_ok=True)
    # não pode ficar dentro do programa (pasta do código ou raiz do repositório, que tem launchers/)
    raiz = os.path.realpath(os.path.join(AQUI, '..'))
    rb = os.path.realpath(bib) + os.sep
    if rb.startswith(os.path.realpath(AQUI) + os.sep) or (os.path.isdir(os.path.join(raiz, 'launchers')) and rb.startswith(raiz + os.sep)):
        return {'erro': 'a biblioteca não pode ficar dentro da pasta do programa'}
    cfg = P.bruto()
    cfg['biblioteca'] = bib
    org = corpo.get('organizacao')
    if org is not None and org not in P.ORGANIZACOES:
        return {'erro': 'escolha como organizar os modelos'}
    if org:
        cfg['organizacao'] = org
    # no “Só catalogar” a lista de pastas salva fica como está (volta se a pessoa religar a importação)
    if isinstance(corpo.get('importar_de'), list) and org != 'catalogo':
        cfg['importar_de'] = [x.strip() for x in corpo['importar_de'] if str(x).strip()]
    if 'fatiador' in corpo:
        cfg['fatiador'] = corpo.get('fatiador') or ''
    pf = corpo.get('perfil')
    if pf and all(pf.get(k) for k in ('fatiador', 'fabricante', 'maquina', 'processo')) and pf.get('filamentos'):
        cfg['perfil'] = pf
    antes = P.bruto()
    P.salvar(cfg); P.recarregar()
    try:   # a troca de organização/pastas fica no Registro de Sistema › Importações
        import importacoes
        importacoes.log_config(bib, {k: antes.get(k) or '' for k in ('organizacao', 'importar_de')},
                               {k: cfg.get(k) for k in ('organizacao', 'importar_de')}, origem='assistente')
    except Exception:
        pass
    _gravar_meus_dados(bib, corpo.get('custos'), corpo.get('estilo'))
    ESTADO.update(etapa='Preparando a biblioteca…', erro='', pronto=False)

    def preparar():
        try:
            if cfg.get('perfil'):
                ESTADO['etapa'] = 'Gerando o perfil do fatiador…'
                import perfis
                try:
                    perfis.gerar(cfg['perfil'])
                except SystemExit as e:
                    ESTADO['erro'] = f'perfil: {e} (dá para escolher outro depois em Painel › Tarefas)'
            if corpo.get('importar') and cfg.get('organizacao') != 'catalogo' and cfg.get('importar_de'):
                _importar(bib, cfg['importar_de'])
            ESTADO['etapa'] = 'Lendo os modelos e montando o navegador (pode levar alguns minutos na primeira vez)…'
            subprocess.run([sys.executable, '-I', '-X', 'utf8', os.path.join(AQUI, 'gerar_navegador.py'), bib], cwd=AQUI,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3600)
            ESTADO.update(etapa='Pronto! Abrindo o STL Navigator…', pronto=True)
            time.sleep(1.5)
            reiniciar(bib)
        except Exception as e:
            ESTADO['erro'] = str(e)
    threading.Thread(target=preparar, daemon=True).start()
    return {'ok': True, 'biblioteca': os.path.realpath(bib)}


def reiniciar_servidor(bib, porta):
    """Troca o processo atual por um servidor novo apontando para a biblioteca (o socket é fechado no exec)."""
    args = [sys.executable, '-I', '-X', 'utf8', os.path.join(AQUI, 'servidor.py'), bib, '--sem-abrir', '--porta', str(porta)]
    if P.WIN:
        subprocess.Popen(args, creationflags=0x00000008)   # DETACHED_PROCESS
        os._exit(0)
    os.execv(sys.executable, args)


def rodar(porta, abrir=True):
    """Servidor mínimo só com o assistente (quando ainda não há biblioteca)."""
    import perfis

    class H(SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=AQUI, **k)

        def log_message(self, *a):
            pass

        def _json(self, obj, code=200):
            b = json.dumps(obj, ensure_ascii=False).encode('utf-8')
            self.send_response(code); self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            if u.path in ('/', '/setup', '/Navegador/index.html'):
                self.path = '/setup.html'; return super().do_GET()
            if u.path == '/api/setup':
                return self._json(estado())
            if u.path == '/api/perfis':
                q = urllib.parse.parse_qs(u.query); g = lambda k: (q.get(k) or [None])[0]
                return self._json(perfis.listar(g('f') or 'snapmaker_orca', g('fab'), g('maq')))
            if u.path == '/setup.html' or u.path.startswith('/vendor/'):
                return super().do_GET()
            self.send_error(404)

        def do_POST(self):
            o = self.headers.get('Origin')
            if o and o not in (f'http://127.0.0.1:{porta}', f'http://localhost:{porta}'):
                return self.send_error(403)
            n = int(self.headers.get('Content-Length') or 0)
            corpo = json.loads(self.rfile.read(n) or b'{}')
            u = urllib.parse.urlparse(self.path)
            if u.path == '/api/setup/pasta':
                return self._json(escolher_pasta())
            if u.path == '/api/setup/previa':
                return self._json(previa(corpo.get('pasta')))
            if u.path == '/api/setup/salvar':
                r = salvar(corpo, porta, lambda bib: reiniciar_servidor(bib, porta))
                return self._json(r, 200 if r.get('ok') else 400)
            self.send_error(404)

    url = f'http://127.0.0.1:{porta}/setup'
    try:
        srv = ThreadingHTTPServer(('127.0.0.1', porta), H)
    except OSError:
        print('Já há um servidor nessa porta; abrindo', url)
        if abrir:
            import webbrowser; webbrowser.open(url)
        return
    print(f'STL Navigator — primeiro uso: {url}', flush=True)
    if abrir:
        import webbrowser; threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    srv.serve_forever()
