"""Servidor local do STL Navigator (só nesta máquina: 127.0.0.1).

Uso:  python3 servidor.py ["<biblioteca>"] [--porta 8765] [--sem-abrir]
      (ou abra o app/atalho "STL Navigator" criado pelo instalador)

Por que existe:
- Seus ajustes (avaliações, custos, vendas, produção, filamentos) passam a ser salvos em
  disco, em <biblioteca>/_meus_dados/meus_dados.json, e não só no Safari (que pode apagar).
- Permite o visualizador 3D: lê STL/3MF soltos e de dentro de ZIP/RAR/7Z sem extrair.

Rotas:
  GET  /                         -> redireciona para /Navegador/index.html
  GET  /<caminho>                -> arquivos da biblioteca
  GET  /api/dados                -> {"avaliacoes":..., "custos":..., ...}
  POST /api/dados                -> {"chave": "...", "valor": ...}  grava uma chave
  GET  /api/arquivo?p=..&m=..    -> arquivo p (ou o membro m dentro do compactado p)
  POST /api/revelar              -> {"p": "..."} mostra o arquivo no Finder
  POST /api/capa {id, img, origem}, POST /api/capa_desfazer {id}  -> capas dos cards (capas.py)
  GET  /api/fotos?id=            -> galeria do modelo (galeria.py); GET /api/foto?id=&f= bytes; POST /api/foto {acao: adicionar|remover|mover|capa}
  GET  /api/fotos_3mf?id=&p=&m=  -> fotos que o 3MF traz (fotos3mf.py); POST /api/foto {acao: importar_3mf, p, m, perfil}
  GET  /api/geradores            -> esquemas dos geradores (página Personalizar)
  GET  /api/gerador/estado|historico|arquivo, POST /api/gerador {acao: gerar|analisar|parar|salvar|enviar_arte}  (geradores_srv.py)
  GET  /api/gerador/catalogo, POST /api/gerador {acao: catalogo_salvar|catalogo_apagar|buscar_medidas}  (catalogo.py)

Backup: cada gravação guarda uma cópia em _meus_dados/backup/ (no máximo 1 a cada 10 min,
mantém as 60 últimas) e, 1 vez por dia, copia _meus_dados e os caches caros (fatiamento,
malhas) para a pasta de backup (config.json › backup_externo) (no disco interno, outro disco = proteção extra).
"""
import base64, json, os, platform, re, shutil, subprocess, sys, threading, time, urllib.parse, webbrowser, zipfile
import tempfile
if sys.stdout is None or sys.stderr is None:   # pythonw (Windows) não tem console: manda saída para um log
    _log = open(os.path.join(tempfile.gettempdir(), 'stlnavigator-servidor.log'), 'a', encoding='utf-8', buffering=1)
    sys.stdout = sys.stdout or _log; sys.stderr = sys.stderr or _log
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plataforma as P   # Mac / Windows / Linux (config.json)


AQUI = os.path.dirname(os.path.abspath(__file__))
PORTA = int(sys.argv[sys.argv.index('--porta') + 1]) if '--porta' in sys.argv else int(P.CFG.get('porta') or 8765)
args = [a for i, a in enumerate(sys.argv[1:], 1) if not a.startswith('--') and sys.argv[i - 1] != '--porta']
# biblioteca (pasta dos modelos): argumento > config.json › biblioteca. Sem ela: assistente de primeiro uso.
_bib = args[0] if args else P.CFG.get('biblioteca')
if not _bib or not os.path.isdir(_bib):
    import primeiro_uso
    primeiro_uso.rodar(PORTA, abrir='--sem-abrir' not in sys.argv)
    sys.exit(0)
KIT = os.path.realpath(_bib)
import primeiro_uso
import atualizar as ATUALIZAR
DADOS_DIR = os.path.join(KIT, '_meus_dados')
DADOS = os.path.join(DADOS_DIR, 'meus_dados.json')
BKP_DIR = os.path.join(DADOS_DIR, 'backup')
BKP_EXT = P.CFG['backup_externo']
CACHES = ['cache_fatiamento.json', 'cache_malhas.json', 'cache_compactados.json']
CHAVES = {'avaliacoes', 'custos', 'vendas', 'producao', 'filamentos', 'colecoes', 'prefs', 'menu', 'precos', 'estilo'}
TRAVA = threading.Lock()
CAPAS = os.path.join(DADOS_DIR, 'capas')            # miniaturas geradas no visualizador 3D
ORCA_TMP = P.dados(KIT, '.abrir_orca')               # membros de ZIP/RAR extraídos para abrir no fatiador
seguro = lambda i: re.sub(r'[^A-Za-z0-9_.-]', '_', i)[:120]
os.makedirs(CAPAS, exist_ok=True)
sys.path.insert(0, AQUI)
import galeria as GALERIA
import fotos3mf as FOTOS3MF
import capas as CAPAS_MOD
CAP = CAPAS_MOD.Capas(CAPAS)   # capas dos cards + a origem de cada uma (capas.py)
GAL = GALERIA.Galeria(os.path.join(DADOS_DIR, 'fotos'))   # fotos coladas/importadas por modelo (backup diário junto com _meus_dados)
from tarefas import Tarefas
import perfis as PERFIS
import traduzir as TRADUZIR
import importacoes as IMP
import geradores_srv as GSRV
import catalogo as CATALOGO
TAREFAS = Tarefas(KIT)
if not os.environ.get('STLNAV_TESTE'):
    TAREFAS.resumo_capas_sv()   # esquenta a contagem de capas em segundo plano: a aba Tarefas já encontra o número pronto
GERADORES = GSRV.Geradores(KIT)
INICIO = time.time()   # para "ligado há …" (o reinício troca o processo e zera)


def arquivo_log():
    """Arquivo para onde a saída do servidor está indo (log do Controle STL Navigator, do pythonw…), se for um arquivo."""
    try:
        nome = getattr(sys.stdout, 'name', '')
        if isinstance(nome, str) and os.path.isfile(nome):
            return os.path.realpath(nome)
        if P.MAC:
            import fcntl
            nome = fcntl.fcntl(sys.stdout.fileno(), 50, b'\0' * 1024).split(b'\0', 1)[0].decode()   # F_GETPATH
        elif not P.WIN:
            nome = os.readlink('/proc/self/fd/1')
        if nome and os.path.isfile(nome) and not nome.startswith('/dev/'):
            return nome
    except Exception:
        pass
    return None


def estado_servidor():
    log = arquivo_log()
    return {'pid': os.getpid(), 'porta': PORTA, 'endereco': f'http://127.0.0.1:{PORTA}', 'inicio': INICIO,
            'agora': time.time(), 'biblioteca': KIT, 'versao': ATUALIZAR.local(), 'python': platform.python_version(),
            'log': log, 'pasta_logs': os.path.dirname(log) if log else P.dados(KIT, 'logs'),
            'tarefas': [i for i in TAREFAS.jobs if TAREFAS.rodando(i)]}
os.makedirs(BKP_DIR, exist_ok=True)


def impressora():
    """Impressora do perfil de fatiamento (para os textos da página): nome, nome curto, mesa (mm), processo."""
    try:
        pasta = P.dados(KIT, 'perfis_u1')   # perfil da biblioteca EM USO
        m = json.load(open(os.path.join(pasta, 'maquina.json'), encoding='utf-8'))
        try:
            pf = json.load(open(os.path.join(pasta, '_perfil.json'), encoding='utf-8'))
        except Exception:
            pf = {**PERFIS.PADRAO, **(P.CFG.get('perfil') or {})}
        nome = m.get('printer_model') or m.get('name', '').split(' (')[0]
        fab = pf.get('fabricante') or ''
        curto = nome[len(fab):].strip() if fab and nome.lower().startswith(fab.lower()) and len(nome) > len(fab) else nome
        pts = [tuple(float(v) for v in x.split('x')) for x in m.get('printable_area') or [] if 'x' in x]
        mesa = [round(max(p[0] for p in pts) - min(p[0] for p in pts)), round(max(p[1] for p in pts) - min(p[1] for p in pts)),
                round(float(m.get('printable_height') or 0))] if pts else None
        return {'nome': nome, 'curto': curto, 'mesa': mesa, 'processo': (pf.get('processo') or '').split(' @')[0],
                'filamento': (pf.get('filamentos') or [''])[0]}
    except Exception:
        return {}


def ler():
    try:
        with open(DADOS, encoding='utf-8') as fh:
            return json.load(fh)
    except FileNotFoundError:
        return {}


def gravar(d):
    tmp = DADOS + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(d, fh, ensure_ascii=False, indent=1)
        fh.flush(); os.fsync(fh.fileno())
    os.replace(tmp, DADOS)
    # cópia de segurança versionada (no máx. 1 a cada 10 min, guarda 60)
    bk = sorted(f for f in os.listdir(BKP_DIR) if f.startswith('meus_dados-'))
    if not bk or time.time() - os.path.getmtime(os.path.join(BKP_DIR, bk[-1])) > 600:
        shutil.copy2(DADOS, os.path.join(BKP_DIR, time.strftime('meus_dados-%Y%m%d-%H%M%S.json')))
        for f in sorted(f for f in os.listdir(BKP_DIR) if f.startswith('meus_dados-'))[:-60]:
            os.remove(os.path.join(BKP_DIR, f))


def backup_diario():
    """Copia _meus_dados + caches caros para o disco interno, uma vez por dia (guarda 14 dias)."""
    while True:
        try:
            dia = time.strftime('%Y-%m-%d')
            alvo = os.path.join(BKP_EXT, dia)
            if not os.path.exists(alvo):
                os.makedirs(alvo)
                if os.path.exists(DADOS):
                    shutil.copy2(DADOS, alvo)
                for p in [P.dados(KIT, c) for c in CACHES] + [os.path.join(KIT, 'avaliacoes.json')]:
                    if os.path.exists(p):
                        shutil.copy2(p, alvo)
                # fotos da galeria e capas escolhidas: espelho incremental único (arquivos de nome-sha1 não mudam), sem apagar
                for sub in ('fotos', 'capas'):
                    GALERIA.espelhar(os.path.join(DADOS_DIR, sub), os.path.join(BKP_EXT, '_espelho', sub))
                for velho in sorted(d for d in os.listdir(BKP_EXT) if not d.startswith('_'))[:-14]:
                    shutil.rmtree(os.path.join(BKP_EXT, velho), ignore_errors=True)
                print(f'backup diário em {alvo}', flush=True)
        except Exception as e:
            print('backup diário falhou:', e, flush=True)
        time.sleep(3600)


def dentro_do_kit(rel):
    p = os.path.realpath(os.path.join(KIT, rel))
    if not (p == KIT or p.startswith(os.path.realpath(KIT) + os.sep)):
        raise PermissionError(rel)
    return p


class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=KIT, **k)

    def log_message(self, fmt, *a):
        if '/api/' in (self.path or ''):
            sys.stderr.write('%s %s\n' % (time.strftime('%H:%M:%S'), fmt % a))

    def end_headers(self):
        self.send_header('Cache-Control', 'no-cache')
        super().end_headers()

    def _json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def _corpo(self):
        n = int(self.headers.get('Content-Length') or 0)
        if n > 50 * 1024 * 1024:
            raise ValueError('corpo grande demais')
        return json.loads(self.rfile.read(n) or b'{}')

    def _origem_ok(self):
        o = self.headers.get('Origin')
        return o is None or o in (f'http://127.0.0.1:{PORTA}', f'http://localhost:{PORTA}')

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == '/':
            self.send_response(302); self.send_header('Location', '/Navegador/index.html'); self.end_headers(); return
        if u.path == '/api/dados':
            with TRAVA:
                return self._json({**ler(), '_kit': KIT, '_capas': CAP.mtimes(), '_capas_o': CAP.origens(), '_fotos': GAL.contagens(), '_fatiador': P.CFG['fatiador'], '_impressora': impressora()})  # _kit: caminho da pasta (para "Copiar caminho")
        if u.path == '/api/arquivo':
            return self._arquivo(urllib.parse.parse_qs(u.query))
        if u.path == '/setup':   # assistente (trocar de biblioteca / refazer a configuração)
            self.path = '/_codigo_setup'; return self._setup_html()
        if u.path == '/api/setup':
            return self._json(primeiro_uso.estado())
        if u.path == '/api/versao':   # ?verificar=1 consulta o GitHub agora; sem isso, devolve a última verificação
            q = urllib.parse.parse_qs(u.query)
            return self._json(ATUALIZAR.verificar(KIT) if q.get('verificar') else ATUALIZAR.ultima(KIT))
        if u.path == '/api/traduzir':   # traduções já feitas (cache); nada sai do computador
            return self._json(TRADUZIR.cache(KIT))
        if u.path == '/api/importacoes':   # Sistema › Importações: opções por pasta e o registro (log)
            return self._json({'opcoes': IMP.opcoes(), 'rotulos': IMP.ROTULO, 'mac': P.MAC, 'organizacao': P.CFG.get('organizacao', 'central'),
                               'pastas': [{'p': p, 'existe': os.path.isdir(p), 'clone': IMP.clone_possivel(p, KIT)} for p in IMP.origens()],
                               'registro': IMP.registro(KIT, 300), 'log': IMP._log_p(KIT)})
        if u.path == '/api/servidor':   # quadro Servidor (Painel › Tarefas › Sistema)
            return self._json(estado_servidor())
        if u.path == '/api/ia':   # estado da chave do Gemini (nunca a chave em si)
            return self._json(TRADUZIR.estado_ia(KIT))
        if u.path == '/api/novidades':   # menu Novidades (lido do CHANGELOG.md)
            return self._json(ATUALIZAR.novidades())
        if u.path == '/api/tarefas':
            return self._json(TAREFAS.estado())
        if u.path == '/api/maquina':   # 💻 Esta máquina: hardware, uso ao vivo, limites e (com ?diag=1) o texto para copiar
            r = TAREFAS.maquina()
            if urllib.parse.parse_qs(u.query).get('diag'):
                r['diagnostico'] = TAREFAS.diagnostico()
            return self._json(r)
        if u.path == '/api/fatiar_resumo':   # novos / com perfil antigo / com erro, antes de rodar o fatiador
            return self._json(TAREFAS.resumo_fatiar())
        if u.path == '/api/capas_resumo':    # quantos projetos a tarefa "Importar capas dos projetos originais" melhoraria
            r, atualizando = TAREFAS.resumo_capas_sv()      # responde na hora; a contagem (abre os 3MF) roda em segundo plano
            return self._json({**(r or {}), 'opcoes': TAREFAS.capas_opcoes(), **({'atualizando': True} if atualizando else {}), **({'calculando': True} if r is None else {})})
        if u.path == '/api/geradores' or u.path.startswith('/api/gerador/'):
            return self._gerador_get(u)
        if u.path == '/api/fatiar_modelo':
            return self._json(TAREFAS.estado_modelo())
        if u.path == '/api/perfis':
            q = urllib.parse.parse_qs(u.query); g = lambda k: (q.get(k) or [None])[0]
            try:
                aplicado = json.load(open(os.path.join(PERFIS.saida(), '_perfil.json'), encoding='utf-8'))
            except Exception:
                aplicado = None
            atual = {**PERFIS.PADRAO, **(aplicado or {}), **(P.CFG.get('perfil') or {})}   # config › aplicado › padrão
            r = PERFIS.listar(g('f') or atual['fatiador'], g('fab'), g('maq'))
            r['atual'] = atual; r['aplicado'] = aplicado
            r['fatiadores'] = {k: v for k, v in P.detectar_fatiadores(P.SO).items() if k in PERFIS.LOCAIS}
            return self._json(r)
        if u.path == '/api/config':
            return self._json({'efetiva': P.CFG, 'arquivo': P.bruto(), 'caminho': P.CFG_P, 'fatiadores': P.detectar_fatiadores(P.SO),
                               'existe': {k: bool(v) and os.path.exists(v) for k, v in P.CFG['apps'].items() if os.path.isabs(str(v))}})
        if u.path == '/api/tarefas/log':
            i = urllib.parse.parse_qs(u.query).get('id', [''])[0]
            b = TAREFAS.log(i).encode('utf-8')
            self.send_response(200); self.send_header('Content-Type', 'text/plain; charset=utf-8'); self.send_header('Content-Length', str(len(b)))
            self.end_headers(); self.wfile.write(b); return
        if u.path == '/api/fotos':   # galeria do modelo: lista (ordem salva e foto de capa)
            return self._json(GAL.listar(urllib.parse.parse_qs(u.query).get('id', [''])[0]))
        if u.path == '/api/fotos_3mf':   # o que o 3MF do modelo traz de fotos e quantas ainda não estão na galeria
            q = urllib.parse.parse_qs(u.query); g = lambda k: (q.get(k) or [''])[0]
            try:
                origem = self._origem_3mf(g('p'), g('m'))
            except PermissionError:
                return self.send_error(403)
            except (FileNotFoundError, KeyError) as e:
                return self._json({'erro': str(e) or 'arquivo não encontrado'}, 404)
            except (ValueError, zipfile.BadZipFile) as e:
                return self._json({'erro': str(e) or 'compactado inválido'}, 400)
            ja = {x['h'] for x in GAL.listar(g('id'))['fotos']}
            return self._json(FOTOS3MF.avaliar(origem, ja, g('perfil') == '1'))
        if u.path == '/api/foto':   # bytes de uma foto da galeria (só as que estão no índice)
            q = urllib.parse.parse_qs(u.query)
            r = GAL.bytes_de(q.get('id', [''])[0], q.get('f', [''])[0])
            if not r:
                return self.send_error(404)
            self.send_response(200); self.send_header('Content-Type', r[1]); self.send_header('Content-Length', str(len(r[0])))
            self.send_header('Cache-Control', 'private, max-age=31536000, immutable'); self.end_headers(); self.wfile.write(r[0]); return
        if u.path == '/api/capa':
            f = os.path.join(CAPAS, seguro(urllib.parse.parse_qs(u.query).get('id', [''])[0]) + '.jpg')
            if not os.path.isfile(f):
                return self.send_error(404)
            b = open(f, 'rb').read()
            self.send_response(200); self.send_header('Content-Type', 'image/jpeg'); self.send_header('Content-Length', str(len(b)))
            self.end_headers(); self.wfile.write(b); return
        if u.path == '/Navegador/gerador.html':   # página Personalizar (geradores): servida do código, como o /setup
            b = open(os.path.join(AQUI, 'gerador.html'), 'rb').read()
            self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b); return
        if u.path.startswith('/_meus_dados'):
            return self.send_error(403)
        return super().do_GET()

    def do_POST(self):
        if not self._origem_ok():
            return self.send_error(403)
        u = urllib.parse.urlparse(self.path)
        try:
            corpo = self._corpo()
            if u.path == '/api/dados':
                ch = corpo.get('chave')
                if ch not in CHAVES:
                    return self._json({'erro': 'chave inválida'}, 400)
                with TRAVA:
                    d = ler(); v = corpo.get('valor')
                    if ch == 'avaliacoes' and isinstance(v, dict) and isinstance(d.get(ch), dict):
                        # junta por modelo (o mais recente vence): uma aba aberta há tempo não apaga o que
                        # foi gravado depois por outra aba ou por script. Remoção = avaliação com "u" mais novo.
                        junto = dict(d[ch])
                        for k, a in v.items():
                            if k not in junto or (a or {}).get('u', '') >= (junto[k] or {}).get('u', ''):
                                junto[k] = a
                        for k in [k for k in junto if k not in v and k in corpo.get('removidos', [])]:
                            junto.pop(k)
                        v = junto
                    d[ch] = v; d['_atualizado'] = time.strftime('%Y-%m-%dT%H:%M:%S')
                    gravar(d)
                return self._json({'ok': True})
            if u.path == '/api/atualizar':
                ini = time.time(); r = ATUALIZAR.atualizar(KIT)
                TAREFAS.registrar({'tarefa': 'atualizar', 'titulo': 'Atualizar STL Navigator', 'ini': ini, 'fim': time.time(),
                                   'status': 'ok' if r.get('ok') else 'erro',
                                   'resumo': f"{r['de']} → {r['para']}" if r.get('ok') else r.get('erro', '')})
                if r.get('ok'):   # recarrega o código novo (o navegador espera e recarrega a página)
                    threading.Timer(1.0, lambda: primeiro_uso.reiniciar_servidor(KIT, PORTA)).start()
                return self._json(r, 200 if r.get('ok') else 409)
            if u.path == '/api/importacoes':   # salvar | varrer | executar (lixeira | apagar | zip_kit)
                acao = corpo.get('acao')
                if acao == 'salvar':
                    return self._json(IMP.salvar_opcoes(KIT, corpo.get('opcoes') or {}))
                if acao == 'varrer':
                    return self._json(IMP.varrer(KIT))
                if acao == 'executar':
                    ini = time.time(); r = IMP.executar(KIT, corpo.get('itens') or [], corpo.get('como'))
                    if r.get('ok') and (r['feitos'] or r['pulados']):
                        TAREFAS.registrar({'tarefa': 'importacoes', 'titulo': 'Liberar espaço (importações)', 'ini': ini, 'fim': time.time(),
                                           'status': 'ok' if not r['pulados'] else 'erro', 'itens': str(r['feitos']),
                                           'resumo': f"{IMP.ROTULO.get(corpo.get('como'), 'Zip para o Kit')}: {r['feitos']} arquivo(s), {r['liberado'] / 1e6:.1f} MB"
                                                     + (f"; {len(r['pulados'])} ficaram" if r['pulados'] else '') + ' · detalhes em _stlnavigator/logs/importacoes.jsonl'})
                    return self._json(r, 200 if r.get('ok') else 400)
                if acao == 'abrir_log':
                    lp = IMP._log_p(KIT); os.makedirs(os.path.dirname(lp), exist_ok=True)
                    P.revelar(lp if os.path.exists(lp) else os.path.dirname(lp))
                    return self._json({'ok': True})
                return self._json({'erro': 'ação inválida'}, 400)
            if u.path == '/api/servidor':   # reiniciar | desligar | logs
                acao = corpo.get('acao')
                if acao == 'logs':
                    pasta = estado_servidor()['pasta_logs']; os.makedirs(pasta, exist_ok=True)
                    P.revelar(arquivo_log() or pasta)
                    return self._json({'ok': True, 'pasta': pasta})
                if acao not in ('reiniciar', 'desligar'):
                    return self._json({'erro': 'ação inválida'}, 400)
                for i in [i for i in TAREFAS.jobs if TAREFAS.rodando(i)]:   # não deixa tarefa órfã rodando
                    TAREFAS.parar(i)
                TAREFAS.registrar({'tarefa': 'servidor', 'titulo': 'Reiniciar servidor' if acao == 'reiniciar' else 'Desligar servidor',
                                   'ini': time.time(), 'fim': time.time(), 'status': 'ok', 'resumo': f'pela página (PID {os.getpid()})'})

                def fim():
                    with TRAVA:   # espera uma gravação em andamento terminar
                        if acao == 'reiniciar':
                            primeiro_uso.reiniciar_servidor(KIT, PORTA)
                        print('Servidor desligado pela página.', flush=True)
                        os._exit(0)
                threading.Timer(0.8, fim).start()
                return self._json({'ok': True, 'acao': acao})
            if u.path == '/api/setup/pasta':
                return self._json(primeiro_uso.escolher_pasta())
            if u.path == '/api/setup/previa':
                return self._json(primeiro_uso.previa(corpo.get('pasta')))
            if u.path == '/api/setup/salvar':
                r = primeiro_uso.salvar(corpo, PORTA, lambda bib: primeiro_uso.reiniciar_servidor(bib, PORTA))
                return self._json(r, 200 if r.get('ok') else 400)
            if u.path == '/api/perfis':
                pf = {k: corpo.get(k) for k in ('fatiador', 'fabricante', 'maquina', 'processo', 'filamentos')}
                if not all(pf.values()) or not isinstance(pf['filamentos'], list):
                    return self._json({'erro': 'escolha fatiador, fabricante, impressora, processo e ao menos um filamento'}, 400)
                ext = TAREFAS.fatiador_externo()
                if ext or any(TAREFAS.rodando(i) for i in ('fatiar', 'fatiar_perfil', 'fatiar_erros', 'fatiar_loop')):
                    return self._json({'erro': 'o fatiador está rodando; pare-o antes de trocar o perfil (senão a fila mistura perfis)'}, 409)
                try:
                    PERFIS.gerar(pf)
                except SystemExit as e:
                    return self._json({'erro': str(e)}, 400)
                novo = P.bruto(); novo['perfil'] = pf; P.salvar(novo); P.recarregar()
                TAREFAS.defs = __import__('tarefas').lista(KIT)
                import hashlib
                arqs = [os.path.join(PERFIS.saida(), n) for n in ('maquina.json', 'processo.json', pf['filamentos'][0].replace('/', '-') + '.json')]
                assin = hashlib.sha1(b''.join(open(a, 'rb').read() for a in arqs)).hexdigest()[:10]
                TAREFAS.registrar({'tarefa': 'perfis', 'titulo': 'Aplicar perfil de fatiamento', 'status': 'ok', 'resumo': f"{pf['maquina']} · {pf['processo']} · {', '.join(pf['filamentos'])} (assinatura {assin})"})
                return self._json({'ok': True, 'assinatura': assin})
            if u.path == '/api/config':
                novo = P.bruto()
                for k in ('plataforma', 'downloads', 'backup_externo', 'fatiador', 'fatiador_caminho', 'fatiador_nome'):
                    if k in corpo: novo[k] = str(corpo[k]).strip()
                if 'importar_de' in corpo: novo['importar_de'] = [x.strip() for x in corpo['importar_de'] if str(x).strip()]
                if 'organizacao' in corpo:
                    if corpo['organizacao'] not in P.ORGANIZACOES:
                        return self._json({'erro': 'organização inválida'}, 400)
                    novo['organizacao'] = corpo['organizacao']
                for k, v in (corpo.get('apps') or {}).items():
                    if k in novo.get('apps', {}): novo['apps'][k] = str(v).strip()
                if 'porta' in corpo: novo['porta'] = int(corpo['porta'] or 8765)
                antes = P.bruto()
                P.salvar(novo); P.recarregar()
                try:
                    IMP.log_config(KIT, antes, novo)
                except Exception:
                    pass
                TAREFAS.defs = __import__('tarefas').lista(KIT)   # comandos dependem da config
                return self._json({'ok': True, 'efetiva': P.CFG})
            if u.path == '/api/tarefas':
                i, ac = corpo.get('id', ''), corpo.get('acao', '')
                r = (TAREFAS.rodar(i) if ac == 'rodar' else TAREFAS.parar(i) if ac == 'parar' else TAREFAS.terminal(i) if ac == 'terminal'
                     else TAREFAS.parar_fatiador_externo() if ac == 'parar_fatiador' else TAREFAS.registrar(corpo.get('registro')) if ac == 'registrar'
                     else TAREFAS.fatiar_controle(corpo) if ac == 'fatiar_ctl'
                     else TAREFAS.capas_opcoes(corpo.get('opcoes') if isinstance(corpo.get('opcoes'), dict) else {}) if ac == 'capas_opcoes'
                     else {'erro': 'ação inválida'})
                return self._json(r, 200 if 'erro' not in r else 409)
            if u.path == '/api/ia':   # chave do Gemini: salvar | apagar | testar (a chave vai para o cofre do sistema)
                ac = corpo.get('acao')
                try:
                    if ac == 'salvar':
                        __import__('segredos').gravar('gemini', str(corpo.get('chave') or ''))
                    elif ac == 'apagar':
                        __import__('segredos').apagar('gemini')
                    elif ac == 'testar':
                        r = TRADUZIR.testar_ia(KIT)
                        return self._json({**r, **TRADUZIR.estado_ia(KIT)}, 200 if 'erro' not in r else 409)
                    else:
                        return self._json({'erro': 'ação inválida'}, 400)
                except ValueError as e:
                    return self._json({'erro': str(e)}, 400)
                return self._json(TRADUZIR.estado_ia(KIT))
            if u.path == '/api/traduzir':   # só nomes de modelo, no máx. 60 por vez (revisão de nomes)
                textos = [str(x)[:300] for x in (corpo.get('textos') or [])][:60]
                return self._json(TRADUZIR.traduzir(KIT, textos))
            if u.path == '/api/fatiar_modelo':
                if corpo.get('acao') == 'parar':
                    r = TAREFAS.parar(TAREFAS.MODELO)
                    return self._json(r, 200 if 'erro' not in r else 409)
                arqs = []
                for rel in corpo.get('arquivos') or []:
                    p = dentro_do_kit(rel)   # PermissionError (403) se sair da biblioteca
                    if os.path.isfile(p) and p.lower().endswith(('.stl', '.3mf', '.zip')):
                        arqs.append(os.path.relpath(p, KIT))
                r = TAREFAS.rodar_modelo(arqs[:200], str(corpo.get('titulo') or 'modelo'), str(corpo.get('id') or '')[:200])
                return self._json(r, 200 if 'erro' not in r else 409)
            if u.path == '/api/capa':   # origem: manual (padrão) | foto | foto3mf | 3d-auto | 3d-cor
                img = corpo.get('img', '')
                if not isinstance(img, str) or not img.startswith('data:image/jpeg;base64,') or len(img) > 4_100_000:
                    return self._json({'erro': 'imagem inválida'}, 400)
                try:
                    CAP.salvar(str(corpo.get('id') or 'x'), base64.b64decode(img.split(',', 1)[1], validate=True), str(corpo.get('origem') or 'manual'))
                except (CAPAS_MOD.CapaErro, ValueError) as e:
                    return self._json({'erro': str(e)}, 400)
                return self._json({'ok': True})
            if u.path == '/api/capa_desfazer':   # volta à capa anterior (um nível)
                ok = CAP.desfazer(str(corpo.get('id') or ''))
                return self._json({'ok': True} if ok else {'erro': 'não há capa anterior'}, 200 if ok else 404)
            if u.path == '/api/foto':   # galeria: adicionar | remover | mover | capa
                return self._foto_post(corpo)
            if u.path == '/api/preparar':
                # ferramentas web (ex.: Split3MF): o site recebe o arquivo arrastado; aqui só extraímos
                # (se estiver em ZIP/RAR) e mostramos o arquivo selecionado no Finder/Explorer
                p = dentro_do_kit(corpo.get('p', '')); m = corpo.get('m', '')
                if not os.path.isfile(p):
                    return self._json({'erro': 'arquivo não encontrado'}, 404)
                if m:
                    os.makedirs(ORCA_TMP, exist_ok=True)
                    alvo = os.path.join(ORCA_TMP, os.path.basename(m))
                    try:
                        open(alvo, 'wb').write(P.extrair_membro(p, m))
                    except KeyError:
                        return self._json({'erro': 'não consegui extrair'}, 500)
                    p = alvo
                P.revelar(p)
                return self._json({'ok': True, 'arquivo': os.path.basename(p), 'caminho': p, 'mb': round(os.path.getsize(p) / 2**20, 1)})
            if u.path == '/api/orca':
                p = dentro_do_kit(corpo.get('p', '')); m = corpo.get('m', '')
                if not os.path.isfile(p):
                    return self._json({'erro': 'arquivo não encontrado'}, 404)
                if m:  # membro de compactado: extrai para uma pasta temporária no disco externo
                    os.makedirs(ORCA_TMP, exist_ok=True)
                    for velho in sorted(os.listdir(ORCA_TMP), key=lambda f: os.path.getmtime(os.path.join(ORCA_TMP, f)))[:-20]:
                        os.remove(os.path.join(ORCA_TMP, velho))
                    alvo = os.path.join(ORCA_TMP, os.path.basename(m))
                    try:
                        open(alvo, 'wb').write(P.extrair_membro(p, m))
                    except KeyError:
                        return self._json({'erro': 'não consegui extrair'}, 500)
                    p = alvo
                try:
                    P.abrir_no_fatiador(p)
                except FileNotFoundError as e:
                    return self._json({'erro': str(e)}, 404)
                return self._json({'ok': True, 'arquivo': os.path.basename(p), 'fatiador': P.CFG['fatiador']['nome']})
            if u.path == '/api/revelar':
                p = dentro_do_kit(corpo.get('p', ''))
                P.revelar(p)
                return self._json({'ok': True})
            if u.path == '/api/gerador':
                return self._gerador_post(corpo)
        except PermissionError:
            return self.send_error(403)
        except Exception as e:
            return self._json({'erro': str(e)}, 500)
        self.send_error(404)

    # ---- geradores (página Personalizar): geradores_srv.py; erros de parâmetro = 400, não encontrado = 404 ----
    def _gerador_get(self, u):
        q = urllib.parse.parse_qs(u.query); g = lambda k: (q.get(k) or [''])[0]
        try:
            if u.path == '/api/geradores':
                return self._json({'geradores': GERADORES.lista()})
            if u.path == '/api/gerador/estado':
                return self._json(GERADORES.estado(g('g'), g('run')))
            if u.path == '/api/gerador/catalogo':
                return self._json(CATALOGO.listar(KIT, g('g')))
            if u.path == '/api/gerador/historico':
                return self._json({'historico': GERADORES.historico(g('g'), g('m'), todos=bool(g('todos')))})
            if u.path == '/api/gerador/arquivo':
                f = GERADORES.arquivo(g('g'), g('run'), g('n'))
                tipo = {'.png': 'image/png', '.jpg': 'image/jpeg', '.json': 'application/json; charset=utf-8'}.get(
                    os.path.splitext(f)[1].lower(), 'application/octet-stream')
                b = open(f, 'rb').read()
                self.send_response(200); self.send_header('Content-Type', tipo); self.send_header('Content-Length', str(len(b)))
                disp = 'attachment' if g('baixar') else 'inline'
                self.send_header('Content-Disposition', f"{disp}; filename*=UTF-8''" + urllib.parse.quote(os.path.basename(f)))
                self.end_headers(); self.wfile.write(b); return
        except GSRV.ESQ.ErroParametro as e:
            return self._json({'erro': str(e)}, 400)
        except FileNotFoundError:
            return self._json({'erro': 'não encontrado'}, 404)
        return self.send_error(404)

    def _gerador_post(self, corpo):
        acao, gid = corpo.get('acao'), str(corpo.get('g') or '')
        try:
            if acao in ('gerar', 'analisar'):
                p = str(corpo.get('p') or '')
                p = dentro_do_kit(p) if p else None   # PermissionError (403) se sair da biblioteca; None = sem entrada
                r = GERADORES.rodar(gid, acao, p, str(corpo.get('m') or ''), corpo.get('params') or {}, corpo.get('origem') or {})
                return self._json(r)
            if acao == 'enviar_arte':
                return self._json(GERADORES.enviar_arte(gid, corpo.get('nome'), corpo.get('dados')))
            if acao == 'catalogo_salvar':
                return self._json(CATALOGO.salvar(KIT, gid, corpo.get('item')))
            if acao == 'catalogo_apagar':
                return self._json(CATALOGO.apagar(KIT, gid, str(corpo.get('id') or '')))
            if acao == 'buscar_medidas':
                r = CATALOGO.buscar(KIT, gid, corpo.get('nome'))
                return self._json(r, 200 if r.get('ok') else 502)
            if acao == 'parar':
                r = GERADORES.parar()
                return self._json(r, 200 if 'erro' not in r else 409)
            if acao == 'salvar':
                if TAREFAS.rodando('importar'):   # o Importar regrava o mesmo catálogo (Pessoais/_pessoais.json)
                    return self._json({'erro': 'o Importar está rodando; salve quando ele terminar'}, 409)
                with TRAVA:
                    r = GERADORES.salvar(gid, str(corpo.get('run') or ''), str(corpo.get('titulo') or ''))
                TAREFAS.registrar({'tarefa': 'gerador', 'titulo': f'Salvar na biblioteca ({gid})', 'ini': time.time(), 'fim': time.time(),
                                   'status': 'ok', 'resumo': r['arquivo'] + ('' if r['novo'] else ' (já estava na biblioteca)')})
                if r['novo']:   # para a moeda aparecer na lista: roda o "Atualizar navegador" (se já não estiver rodando)
                    r['atualizando'] = 'erro' not in TAREFAS.rodar('gerar')
                return self._json(r)
        except GSRV.ESQ.ErroParametro as e:
            return self._json({'erro': str(e)}, 400)
        except FileNotFoundError as e:
            return self._json({'erro': str(e) or 'não encontrado'}, 404)
        return self._json({'erro': 'ação inválida'}, 400)

    def _setup_html(self):
        b = open(os.path.join(AQUI, 'setup.html'), 'rb').read()
        self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)

    def _origem_3mf(self, p, m):
        """Caminho do .3mf solto, ou os bytes dele quando está dentro de um compactado (p = o ZIP/RAR, m = o membro)."""
        ap = dentro_do_kit(p)
        if not os.path.isfile(ap):
            raise FileNotFoundError('arquivo não encontrado')
        if not (m or p).lower().endswith('.3mf'):
            raise ValueError('não é um arquivo 3MF')
        return P.extrair_membro(ap, m) if m else ap

    def _foto_post(self, c):
        mid, ac = str(c.get('id') or ''), c.get('acao')
        if not mid or len(mid) > 200:
            return self._json({'erro': 'modelo inválido'}, 400)
        try:
            if ac == 'adicionar':
                e, novo = GAL.adicionar(mid, GALERIA.decodificar_data_url(c.get('img')), str(c.get('origem') or 'arquivo'), c.get('nome') or '')
                return self._json({'ok': True, 'foto': e, 'novo': novo, **GAL.listar(mid)})
            if ac == 'importar_3mf':   # leva as fotos de dentro do 3MF para a galeria
                r = FOTOS3MF.importar(GAL, mid, self._origem_3mf(str(c.get('p') or ''), str(c.get('m') or '')), bool(c.get('perfil')))
                return self._json({'ok': True, **r, **GAL.listar(mid)})
            f = c.get('f')
            if ac == 'remover':
                ok = GAL.remover(mid, f)
            elif ac == 'mover':
                ok = GAL.mover(mid, f, int(c.get('delta') or 0))
            elif ac == 'capa':
                ok = GAL.definir_capa(mid, f if f else None)
            else:
                return self._json({'erro': 'ação inválida'}, 400)
        except PermissionError:
            return self._json({'erro': 'caminho fora da biblioteca'}, 403)
        except (FileNotFoundError, KeyError) as e:
            return self._json({'erro': str(e) or 'arquivo não encontrado'}, 404)
        except (GALERIA.GaleriaErro, TypeError, ValueError, zipfile.BadZipFile) as e:
            return self._json({'erro': str(e) or 'compactado inválido'}, 400)
        return self._json({'ok': True, **GAL.listar(mid)} if ok else {'erro': 'foto não encontrada'}, 200 if ok else 404)

    def _arquivo(self, q):
        try:
            p = dentro_do_kit(q.get('p', [''])[0])
        except PermissionError:
            return self.send_error(403)
        m = q.get('m', [''])[0]
        if not os.path.isfile(p):
            return self.send_error(404)
        nome = os.path.basename(m or p)
        try:
            if not m:
                dados = open(p, 'rb').read()
            else:   # ZIP: zipfile; RAR / 7Z: bsdtar (tar.exe no Windows)
                dados = P.extrair_membro(p, m)
        except KeyError:
            return self.send_error(404, 'membro não encontrado')
        self.send_response(200)
        self.send_header('Content-Type', 'application/octet-stream')
        self.send_header('Content-Disposition', "inline; filename*=UTF-8''" + urllib.parse.quote(nome))
        self.send_header('Content-Length', str(len(dados)))
        self.end_headers(); self.wfile.write(dados)


if __name__ == '__main__':
    url = f'http://127.0.0.1:{PORTA}/Navegador/index.html'
    try:
        srv = ThreadingHTTPServer(('127.0.0.1', PORTA), H)
    except OSError:  # já está rodando: só abre a página
        print('Servidor já está rodando; abrindo', url)
        if '--sem-abrir' not in sys.argv:
            webbrowser.open(url)
        sys.exit(0)
    threading.Thread(target=backup_diario, daemon=True).start()

    def checa_versao():   # 1x por dia, em segundo plano, se há versão nova (aviso no topo da página)
        while True:
            try:
                if time.time() - ATUALIZAR.ultima(KIT).get('quando', 0) > 86400:
                    ATUALIZAR.verificar(KIT)
            except Exception:
                pass
            time.sleep(3600)
    threading.Thread(target=checa_versao, daemon=True).start()
    print(f'STL Navigator em {url}  (Ctrl+C para parar)', flush=True)
    if '--sem-abrir' not in sys.argv:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
