"""Geradores no servidor (página Personalizar): roda geradores/<id>/gerar.py, guarda rascunhos e histórico, salva na biblioteca.

- Só roda geradores que têm pasta com gerador.json (nunca um comando vindo da página). Os parâmetros são conferidos por
  geradores/esquema.py antes (e de novo dentro do gerar.py).
- Cada execução é uma pasta: <biblioteca>/_stlnavigator/geradores/<id>/<execução>/ com pedido.json (parâmetros e modelo de
  origem), log.txt, resultado.json, previa.png, miniatura.jpg e o 3MF. Isso é o histórico e o "refazer com estes parâmetros".
- Um job por vez. Um pedido novo cancela o que estiver rodando (é rascunho; a última mudança é a que vale — "regerar sozinho").
- Não entra no histórico de Tarefas (cada "Gerar" leva ~1 s); só "Salvar na biblioteca" é registrado lá (pelo servidor).
- Salvar copia o 3MF para <biblioteca>/Pessoais/<pasta do gerador>/ e põe no catálogo Pessoais/_pessoais.json
  (mesmo formato do Importar, com "gerado" = gerador, execução, parâmetros e modelo de origem) e a miniatura em Navegador/thumbs.
"""
import base64, hashlib, json, os, re, secrets, shutil, subprocess, threading, time
import plataforma as P

AQUI = os.path.dirname(os.path.abspath(__file__))
GER = os.path.join(AQUI, 'geradores')
import sys
sys.path.insert(0, GER)
import esquema as ESQ   # noqa: E402

RE_RUN = re.compile(r'^\d{8}-\d{6}-[0-9a-f]{4}$')
MODOS = ('gerar', 'analisar')
GUARDAR = 150            # rascunhos por gerador (os salvos na biblioteca não saem)
PASTA_BIB = {'moeda_baioneta': 'Moedas', 'capa_celular': 'Capas'}   # subpasta em Pessoais para o que for salvo


ARTE_MAX = 20 * 1024 * 1024   # arquivo de desenho enviado pela página
ARTES_GUARDAR = 40

class Ocupado(Exception):
    pass


def _ler_json(p, padrao=None):
    try:
        with open(p, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return padrao


def _gravar_json(p, obj):
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


class Geradores:
    def __init__(self, kit):
        self.kit = kit
        self.base = P.dados(kit, 'geradores')
        self.trava = threading.Lock()
        self.job = None   # {'p', 'gid', 'run', 'modo', 'ini'}

    # ---------------------------------------------------------------- esquemas
    def lista(self):
        out = []
        for gid in ESQ.ids():
            try:
                out.append(dict(ESQ.carregar(gid), pasta_bib=PASTA_BIB.get(gid, gid)))
            except (OSError, ValueError) as e:
                print(f'gerador {gid} com gerador.json inválido: {e}', flush=True)
        return out

    def _pasta(self, gid, run):
        if gid not in ESQ.ids() or not RE_RUN.match(run or ''):
            raise ESQ.ErroParametro('execução inválida')
        return os.path.join(self.base, gid, run)

    # ---------------------------------------------------------------- rodar
    def rodar(self, gid, modo, entrada, membro, params, origem):
        """entrada: caminho absoluto já conferido (dentro da biblioteca) ou None (só em gerador com "entrada_opcional");
        membro: arquivo dentro do ZIP/RAR/7Z ou ''."""
        if modo not in MODOS:
            raise ESQ.ErroParametro('modo inválido')
        esq = ESQ.carregar(gid)
        params = ESQ.validar(esq, params)
        if entrada is None:
            if not esq.get('entrada_opcional'):
                raise ESQ.ErroParametro('escolha o arquivo de entrada')
            membro, ext = '', ''
        else:
            nome_ent = membro or entrada
            ext = os.path.splitext(nome_ent)[1].lower()
            if ext not in esq['entradas']:
                raise ESQ.ErroParametro(f'este gerador aceita {", ".join(esq["entradas"])}')
            if not os.path.isfile(entrada):
                raise FileNotFoundError('arquivo não encontrado')
        with self.trava:
            self._cancelar()
            run = time.strftime('%Y%m%d-%H%M%S-') + secrets.token_hex(2)
            pasta = os.path.join(self.base, gid, run)
            os.makedirs(pasta)
            if membro:   # STL/3MF de dentro de um compactado: extrai para a pasta da execução
                arq = os.path.join(pasta, 'entrada' + ext)
                with open(arq, 'wb') as fh:
                    fh.write(P.extrair_membro(entrada, membro))
            else:
                arq = entrada
            rel = os.path.relpath(entrada, self.kit) if entrada else ''
            _gravar_json(os.path.join(pasta, 'params.json'), params)
            _gravar_json(os.path.join(pasta, 'pedido.json'), {
                'gerador': gid, 'versao': esq.get('versao'), 'modo': modo, 'ini': time.time(), 'params': params,
                'origem': {'id': str(origem.get('id') or '')[:200], 'titulo': str(origem.get('titulo') or '')[:300],
                           'arquivo': rel, 'membro': membro}})
            cmd = [P.venv_python(), '-I', '-X', 'utf8', os.path.join(GER, gid, 'gerar.py'), modo,
                   '--params', os.path.join(pasta, 'params.json'), '--pasta', pasta] + (['--entrada', arq] if arq else [])
            cmd, kw = P.baixa_prioridade(cmd, False)
            log = open(os.path.join(pasta, 'log.txt'), 'w', encoding='utf-8')
            p = subprocess.Popen(cmd, cwd=os.path.join(GER, gid), stdout=log, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, env=dict(os.environ, PYTHONUNBUFFERED='1'), **P.popen_kw(kw))
            self.job = {'p': p, 'gid': gid, 'run': run, 'modo': modo, 'ini': time.time(), 'log': log}
            threading.Thread(target=self._esperar, args=(self.job,), daemon=True).start()
        self._podar(gid)
        return {'ok': True, 'run': run, 'gerador': gid, 'modo': modo}

    def _esperar(self, job):
        rc = job['p'].wait()
        job['log'].close()
        job['fim'] = time.time(); job['rc'] = rc

    def _cancelar(self):
        j = self.job
        if j and j['p'].poll() is None:
            j['cancelado'] = True
            try:
                P.encerrar_grupo(j['p'].pid)
            except Exception:
                j['p'].kill()
            try:
                j['p'].wait(5)
            except subprocess.TimeoutExpired:
                pass
            _gravar_json(os.path.join(self.base, j['gid'], j['run'], 'resultado.json'),
                         {'ok': False, 'erro': 'cancelado (um pedido mais novo tomou o lugar)', 'cancelado': True})

    def parar(self):
        with self.trava:
            if not (self.job and self.job['p'].poll() is None):
                return {'erro': 'nada rodando'}
            self._cancelar()
        return {'ok': True}

    # ---------------------------------------------------------------- estado e histórico
    def estado(self, gid='', run=''):
        """Sem run: o job atual (ou o último). Com run: aquele (do disco, se já não for o atual)."""
        j = self.job
        if not run:
            if not j:
                return {'rodando': False}
            gid, run = j['gid'], j['run']
        pasta = self._pasta(gid, run)
        if not os.path.isdir(pasta):
            raise FileNotFoundError('execução não encontrada')
        atual = j and j['run'] == run and j['gid'] == gid
        rodando = bool(atual and j['p'].poll() is None)
        r = {'rodando': rodando, 'gerador': gid, 'run': run}
        ped = _ler_json(os.path.join(pasta, 'pedido.json'), {})
        r['modo'] = ped.get('modo'); r['origem'] = ped.get('origem'); r['params'] = ped.get('params'); r['ini'] = ped.get('ini')
        r['versao'] = ped.get('versao') or 1   # versão do gerador.json usada nessa geração
        if rodando:
            r['segundos'] = round(time.time() - j['ini'], 1)
            return r
        res = _ler_json(os.path.join(pasta, 'resultado.json'))
        if res is None:   # terminou sem resultado.json (morreu antes de começar: Python, dependência…)
            res = {'ok': False, 'erro': 'o gerador parou sem resposta; veja o log'}
        r['resultado'] = res
        if not res.get('ok'):
            r['log'] = self._cauda(os.path.join(pasta, 'log.txt'))
        r['salvo'] = _ler_json(os.path.join(pasta, 'salvo.json'))
        return r

    @staticmethod
    def _cauda(p, n=3000):
        try:
            with open(p, encoding='utf-8', errors='replace') as fh:
                return fh.read()[-n:]
        except OSError:
            return ''

    def historico(self, gid, modelo='', n=40, todos=False):
        """Execuções mais novas primeiro. Padrão: só as do modo gerar que deram certo; modelo = id do modelo de origem."""
        if gid not in ESQ.ids():
            raise ESQ.ErroParametro('gerador desconhecido')
        pasta = os.path.join(self.base, gid)
        out = []
        for run in sorted((d for d in os.listdir(pasta) if RE_RUN.match(d)) if os.path.isdir(pasta) else [], reverse=True):
            ped = _ler_json(os.path.join(pasta, run, 'pedido.json'), {})
            if modelo and (ped.get('origem') or {}).get('id') != modelo:
                continue
            res = _ler_json(os.path.join(pasta, run, 'resultado.json'), {}) or {}
            if not todos and (ped.get('modo') != 'gerar' or not res.get('ok')):
                continue
            out.append({'run': run, 'modo': ped.get('modo'), 'ini': ped.get('ini'), 'origem': ped.get('origem'),
                        'params': ped.get('params'), 'ok': res.get('ok'), 'erro': res.get('erro'),
                        'arquivo_3mf': res.get('arquivo_3mf'), 'filamentos': res.get('filamentos'),
                        'avisos': res.get('avisos'), 'salvo': _ler_json(os.path.join(pasta, run, 'salvo.json'))})
            if len(out) >= n:
                break
        return out

    def arquivo(self, gid, run, nome):
        """Caminho de um arquivo da execução que a página pode baixar (prévia, miniatura, resultado, 3MF)."""
        pasta = self._pasta(gid, run)
        ok = nome in ('previa.png', 'miniatura.jpg', 'resultado.json') or (
            nome.lower().endswith('.3mf') and '/' not in nome and '\\' not in nome and not nome.startswith('.'))
        p = os.path.realpath(os.path.join(pasta, nome))
        if not ok or os.path.dirname(p) != os.path.realpath(pasta) or not os.path.isfile(p):
            raise FileNotFoundError(nome)
        return p

    def _podar(self, gid):
        pasta = os.path.join(self.base, gid)
        runs = sorted(d for d in os.listdir(pasta) if RE_RUN.match(d))
        j = self.job
        for run in [r for r in runs if not os.path.exists(os.path.join(pasta, r, 'salvo.json'))][:-GUARDAR]:
            if j and j['run'] == run:
                continue
            shutil.rmtree(os.path.join(pasta, run), ignore_errors=True)

    # ---------------------------------------------------------------- arquivo enviado pela página
    def enviar_arte(self, gid, nome, dados_b64):
        """Arquivo do desenho enviado pela página (geradores com "entrada_opcional"): grava em
        _stlnavigator/geradores/<id>/artes/<sha1>.<ext> e devolve o caminho relativo à biblioteca."""
        esq = ESQ.carregar(gid)
        if not esq.get('entrada_opcional'):
            raise ESQ.ErroParametro('este gerador não recebe arquivo enviado')
        nome = os.path.basename(str(nome or ''))[:120]
        ext = os.path.splitext(nome)[1].lower()
        if ext not in esq['entradas']:
            raise ESQ.ErroParametro(f'este gerador aceita {", ".join(esq["entradas"])}')
        try:
            dados = base64.b64decode(str(dados_b64 or '').split(',', 1)[-1], validate=True)
        except (ValueError, TypeError):
            raise ESQ.ErroParametro('arquivo inválido')
        if not dados:
            raise ESQ.ErroParametro('arquivo vazio')
        if len(dados) > ARTE_MAX:
            raise ESQ.ErroParametro(f'arquivo grande demais (até {ARTE_MAX // (1024 * 1024)} MB)')
        pasta = os.path.join(self.base, gid, 'artes')
        os.makedirs(pasta, exist_ok=True)
        arq = os.path.join(pasta, hashlib.sha1(dados).hexdigest()[:16] + ext)
        if not os.path.exists(arq):
            with open(arq + '.tmp', 'wb') as fh:
                fh.write(dados)
            os.replace(arq + '.tmp', arq)
        _gravar_json(arq + '.json', {'nome': nome, 'quando': time.time()})
        # guarda só os mais recentes
        velhos = sorted((f for f in os.listdir(pasta) if not f.endswith('.json')),
                        key=lambda f: os.path.getmtime(os.path.join(pasta, f)))[:-ARTES_GUARDAR]
        for f in velhos:
            for x in (f, f + '.json'):
                try:
                    os.remove(os.path.join(pasta, x))
                except OSError:
                    pass
        return {'ok': True, 'p': os.path.relpath(arq, self.kit), 'n': nome, 's': len(dados)}

    # ---------------------------------------------------------------- salvar na biblioteca
    def salvar(self, gid, run, titulo=''):
        """Copia o 3MF da execução para Pessoais/<pasta>/ e cataloga. Devolve {'ok', 'id', 'arquivo', 'novo'}."""
        pasta = self._pasta(gid, run)
        res = _ler_json(os.path.join(pasta, 'resultado.json'), {}) or {}
        if not res.get('ok') or not res.get('arquivo_3mf'):
            raise ESQ.ErroParametro('essa execução não tem 3MF (gere antes de salvar)')
        src = self.arquivo(gid, run, res['arquivo_3mf'])
        ped = _ler_json(os.path.join(pasta, 'pedido.json'), {})
        h = hashlib.sha1(open(src, 'rb').read()).hexdigest()
        base = os.path.join(self.kit, 'Pessoais')
        cat_p = os.path.join(base, '_pessoais.json')
        cat = _ler_json(cat_p, []) if os.path.exists(cat_p) else []
        if not isinstance(cat, list):
            raise RuntimeError('Pessoais/_pessoais.json ilegível; nada foi alterado')
        ja = next((c for c in cat if c.get('sha1') == h), None)
        if ja:
            _gravar_json(os.path.join(pasta, 'salvo.json'), {'id': ja['id'], 'arquivo': ja['arquivo'], 'quando': time.time()})
            return {'ok': True, 'id': ja['id'], 'arquivo': ja['arquivo'], 'novo': False}
        sub = PASTA_BIB.get(gid, gid)
        os.makedirs(os.path.join(base, sub), exist_ok=True)
        titulo = re.sub(r'\s+', ' ', str(titulo or '')).strip()[:120]
        nome = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', '_', titulo).strip(' .') if titulo else os.path.splitext(res['arquivo_3mf'])[0]
        alvo = os.path.join(base, sub, nome + '.3mf')
        if os.path.exists(alvo):   # mesmo nome, outro conteúdo (o mesmo conteúdo já teria saído acima)
            alvo = os.path.join(base, sub, f'{nome} ({h[:6]}).3mf')
        shutil.copy2(src, alvo)
        c = {'id': 'pes-' + h[:10], 'sha1': h, 'arquivo': os.path.relpath(alvo, self.kit),
             'titulo': titulo or nome.replace('_', ' '), 'origem': sub, 'pasta': '', 'origens': [],
             'tamanho': os.path.getsize(alvo), 'data': time.strftime('%Y-%m-%d'), 'ext': '.3mf',
             'gerado': {'gerador': gid, 'run': run, 'params': ped.get('params'), 'origem': ped.get('origem')}}
        mini = os.path.join(pasta, 'miniatura.jpg')
        if os.path.isfile(mini):
            thumbs = os.path.join(self.kit, 'Navegador', 'thumbs')
            os.makedirs(thumbs, exist_ok=True)
            shutil.copy2(mini, os.path.join(thumbs, c['id'] + '.jpg'))
            c['thumb'] = 'thumbs/' + c['id'] + '.jpg'; c['thumb_tipo'] = 'gerador'
        cat.append(c)
        _gravar_json(cat_p, cat)
        _gravar_json(os.path.join(pasta, 'salvo.json'), {'id': c['id'], 'arquivo': c['arquivo'], 'quando': time.time()})
        return {'ok': True, 'id': c['id'], 'arquivo': c['arquivo'], 'novo': True}
