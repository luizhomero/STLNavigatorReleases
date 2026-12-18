"""Tarefas manuais do STL Navigator, acionadas pelo navegador (Painel › Tarefas) via servidor.py.

- Só roda o que está em `lista()` (nunca um comando vindo da página).
- Cada execução vira um registro no histórico (<biblioteca>/_stlnavigator/tarefas/historico.json) com início, fim, duração,
  resultado e o log próprio (<biblioteca>/_stlnavigator/tarefas/historico/<execução>.log).
- Progresso ao vivo: lê "[n/N]" do log (fatiador, malhas…), calcula % e tempo restante.
- Tarefas "pesadas" rodam uma de cada vez. "Terminal" abre numa janela própria (sessão à parte).
- Mac / Windows / Linux: prioridade baixa, manter acordado e terminal vêm de plataforma.py.
- Controle do fatiamento ao vivo: o painel e o fatiador conversam por arquivos em <biblioteca>/_stlnavigator
  (fatiar_sinais.json: pausar / continuar mesmo assim / pular; fatiar_limites.json: limites de RAM e tempo;
  fatiar_status.json: o que o fatiador está fazendo). Dados da máquina: maquina.py.
"""
import json, os, re, shlex, signal, subprocess, sys, threading, time
import plataforma as P
import capas_lote as CAPAS_LOTE

AQUI = os.path.dirname(os.path.abspath(__file__))
# histórico e logs ficam em <biblioteca>/_stlnavigator/tarefas (definido em Tarefas(kit))
PASTA = HIST_DIR = HIST = ''


def _pastas(kit):
    global PASTA, HIST_DIR, HIST
    PASTA = P.dados(kit, 'tarefas'); HIST_DIR = os.path.join(PASTA, 'historico'); HIST = os.path.join(PASTA, 'historico.json')
    os.makedirs(HIST_DIR, exist_ok=True)
PY = P.python_console()   # Windows: python.exe mesmo com o servidor em pythonw.exe
PROG = re.compile(r'\[(\d+)/(\d+)\]')
QUANDO = re.compile(r'^(\d\d)/(\d\d) (\d\d):(\d\d):(\d\d) ')
juntar = (lambda c: subprocess.list2cmdline(c)) if P.WIN else shlex.join


def lista(kit):
    """id -> (grupo, título, descrição, comando base, pesado, manter acordado)"""
    VPY = P.venv_python()
    imp = [PY, '-I', '-X', 'utf8', 'importar_e_atualizar.py', kit]
    t = {
        'importar': ('Biblioteca', 'Importar Downloads', 'Copia os STL/3MF novos (inclusive de .zip) das pastas configuradas (Configuração › importar de) para Pessoais e atualiza o navegador.', imp, False, False),
        'gerar': ('Biblioteca', 'Atualizar navegador', 'Regera a lista de modelos, miniaturas do kit, duplicatas e conteúdo dos compactados.', [PY, '-I', '-X', 'utf8', 'gerar_navegador.py', kit], False, False),
        'capas': ('Biblioteca', 'Importar capas dos projetos originais', 'Leva a foto do designer que o 3MF traz para a capa do card e para a galeria do modelo, um modelo por vez. Só troca capa que ainda é automática (nunca a que você escolheu) e dá para desfazer a passada. Pode parar e continuar: o que já foi tratado não volta.', [VPY, '-I', '-X', 'utf8', 'importar_capas.py', kit], False, False),
        'capas_desfazer': ('Biblioteca', 'Desfazer a última passada de capas', 'Volta as capas e tira da galeria as fotos que a última passada de “Importar capas dos projetos originais” trouxe. Capa que você trocou depois fica como está.', [VPY, '-I', '-X', 'utf8', 'importar_capas.py', kit, '--desfazer'], False, False),
        'duplicatas': ('Biblioteca', 'Procurar duplicatas e STL ASCII', 'Compara tamanho + CRC32 (rápido, usa cache).', [PY, '-I', '-X', 'utf8', 'duplicatas.py', kit], False, False),
        'compactados': ('Biblioteca', 'Listar conteúdo dos ZIP/RAR/7Z', 'Lê só os compactados novos para a busca achar arquivos de dentro.', [PY, '-I', '-X', 'utf8', 'listar_compactados.py', kit], False, False),
        'fatiar': ('Fatiamento', 'Fatiar o que falta (uma passada)', 'Fatia só o que NUNCA foi fatiado (arquivos novos ou modificados), com o seu fatiador e perfil (Painel › Tarefas › Perfil), um por vez. Resultados feitos com um perfil antigo continuam valendo; para atualizá-los use “Refazer com o perfil atual”.', [VPY, '-I', '-X', 'utf8', 'fatiar_u1.py', kit], True, True),
        'fatiar_perfil': ('Fatiamento', 'Refazer com o perfil atual', 'Refaz o que foi fatiado com OUTRO perfil (depois de trocar ou reler o perfil), além do que falta. Pode levar horas; dá para parar e continuar depois, o progresso fica guardado a cada arquivo.', [VPY, '-I', '-X', 'utf8', 'fatiar_u1.py', kit, '--refazer-perfil'], True, True),
        'fatiar_erros': ('Fatiamento', 'Refazer os erros do fatiamento', 'Tenta de novo o que deu erro, com as correções novas (reorganizar na mesa, tirar relevo SVG).', [VPY, '-I', '-X', 'utf8', 'fatiar_u1.py', kit, '--refazer-erros'], True, True),
        'fatiar_loop': ('Fatiamento', 'Fatiador em loop (background)', 'Termina o que falta (só arquivos nunca fatiados), espera 30 min e procura arquivos novos, sem parar.', [VPY, '-I', '-X', 'utf8', 'fatiar_u1.py', kit, '--vigiar', '1800'], True, True),
        'perfis': ('Fatiamento', 'Reler o perfil de fatiamento', 'Gera de novo máquina/processo/filamento escolhidos em Sistema › Perfil (útil depois de atualizar o fatiador). Se algo mudou, os resultados antigos ficam “desatualizados”: continuam valendo e só são refeitos em “Refazer com o perfil atual”.', [PY, '-I', '-X', 'utf8', 'perfis.py', 'gerar'], False, False),
        'malhas': ('Análise', 'Analisar malhas (furos, medidas)', 'Abre cada STL/3MF para contar triângulos, medir e ver se a malha é fechada.', [VPY, '-I', '-X', 'utf8', 'analisar_malhas.py', kit], True, True),
        'retomar': ('Kit Central3D (opcional)', 'Tentar de novo os downloads que falharam', 'Baixa do Google Drive o que está pendente no FALHAS.md (ignora os excluídos).', [PY, '-I', '-X', 'utf8', os.path.join('kits', 'central3d', 'retomar.py'), kit], False, False),
        'falhas': ('Kit Central3D (opcional)', 'Atualizar FALHAS.md', 'Só regera a lista de pendências.', [PY, '-I', '-X', 'utf8', os.path.join('kits', 'central3d', 'falhas_md.py'), kit], False, False),
    }
    if not P.importar_ligado():   # modo “Só catalogar” (ou sem pastas): o botão Importar Downloads some
        t.pop('importar', None)
    if not os.path.isdir(os.path.join(AQUI, 'kits', 'central3d')):   # pacote público não traz o módulo do kit
        t.pop('retomar', None); t.pop('falhas', None)
    return t


def _hist_ler():
    try:
        return json.load(open(HIST, encoding='utf-8'))
    except Exception:
        return []


def _hist_gravar(h):
    tmp = HIST + '.tmp'
    json.dump(h[:300], open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    os.replace(tmp, HIST)


def _cauda(f, n=4000):
    try:
        with open(f, 'rb') as fh:
            fh.seek(max(0, os.path.getsize(f) - n))
            return fh.read().decode('utf-8', 'ignore')
    except Exception:
        return ''


def _ts(linha, ano):
    m = QUANDO.match(linha)
    if not m:
        return None
    d, mo, h, mi, s = map(int, m.groups())
    try:
        return time.mktime((ano, mo, d, h, mi, s, 0, 0, -1))
    except Exception:
        return None


def progresso(texto, ini=None):
    """{n, total, pct, resta_s, ultima} a partir do log (formato "[n/N]" e, se houver, "dd/mm HH:MM:SS")."""
    linhas = [l for l in texto.splitlines() if l.strip()]
    ult = linhas[-1][-240:] if linhas else ''
    ps = [(i, PROG.search(l)) for i, l in enumerate(linhas)]
    ps = [(i, m) for i, m in ps if m]
    if not ps:
        return {'ultima': ult}
    i, m = ps[-1]; n, tot = int(m[1]), int(m[2])
    r = {'n': n, 'total': tot, 'pct': round(100 * n / tot, 1) if tot else None, 'ultima': ult}
    ano = time.localtime().tm_year
    marcas = [(int(mm[1]), _ts(linhas[j], ano)) for j, mm in ps[-60:]]
    marcas = [(k, t) for k, t in marcas if t]
    if len(marcas) >= 2 and marcas[-1][0] > marcas[0][0] and marcas[-1][1] > marcas[0][1]:
        ritmo = (marcas[-1][1] - marcas[0][1]) / (marcas[-1][0] - marcas[0][0])
    elif ini and n:
        ritmo = (time.time() - ini) / n
    else:
        ritmo = None
    if ritmo:
        r['resta_s'] = int(ritmo * (tot - n)); r['por_item_s'] = round(ritmo, 1)
    return r


class Tarefas:
    def __init__(self, kit):
        _pastas(kit)
        self.kit = kit
        self.defs = lista(kit)
        self.jobs = {}      # id -> {p, run, ini, parado}
        self.trava = threading.Lock()
        self.trava_rc = threading.Lock()   # contagem de capas em segundo plano (resumo_capas_sv)
        self._rc_rodando = False
        h = _hist_ler()     # execuções que estavam "rodando" quando o servidor caiu
        mud = False
        for e in h:
            if e.get('status') == 'rodando':
                e['status'] = 'interrompido'; e['fim'] = e.get('fim') or int(time.time()); mud = True
        if mud:
            _hist_gravar(h)

    def fatiador_externo(self):
        """Processos do fatiador iniciados fora do painel (ex.: loop no Terminal); ignora os avulsos (--so)."""
        if P.WIN:
            return []
        try:
            out = subprocess.run(['pgrep', '-f', 'fatiar_u1.py'], capture_output=True, text=True).stdout.split()
        except Exception:
            return []
        meus = {str(j['p'].pid) for j in self.jobs.values() if j['p'].poll() is None}
        pids = []
        for pid in out:
            try:
                pgid, _, cmd = subprocess.run(['ps', '-o', 'pgid=,command=', '-p', pid], capture_output=True, text=True).stdout.strip().partition(' ')
            except Exception:
                continue
            # só um Python EXECUTANDO o fatiar_u1.py (nunca um terminal/editor que só tenha o nome no comando)
            partes = cmd.split()
            exe = os.path.basename(partes[0]).lower() if partes else ''
            roda = 'python' in exe and any(x.endswith('fatiar_u1.py') for x in partes[1:6])
            if roda and '--so' not in partes and pgid not in meus:
                pids.append(int(pid))
        return pids

    def resumo_fatiar(self):
        """{arquivos, novos, antigos, erros, assinatura}: o que a próxima passada do fatiador faria (cache de 30 s)."""
        agora = time.time()
        c = getattr(self, '_resumo', None)
        if c and agora - c[0] < 30:
            return c[1]
        try:
            out = subprocess.run([P.venv_python(), '-I', '-X', 'utf8', 'fatiar_u1.py', self.kit, '--resumo'], cwd=AQUI,
                                 capture_output=True, text=True, timeout=120).stdout.strip().splitlines()
            r = json.loads(out[-1])
        except Exception:
            r = {'erro': 'não deu para contar'}
        self._resumo = (agora, r)
        return r

    # ---- capas dos projetos originais: contagem antes de rodar (cache 30 s) e opções do painel ----
    def _opcoes_capas_arq(self):
        return P.dados(self.kit, 'importar_capas_opcoes.json')

    def capas_opcoes(self, corpo=None):
        """Lê (corpo None) ou grava as caixas da tarefa; sempre devolve as opções limpas (só chaves e booleanos conhecidos)."""
        f = self._opcoes_capas_arq()
        if corpo is not None:
            op = CAPAS_LOTE.limpar_opcoes({**CAPAS_LOTE.limpar_opcoes(self._ler(f)), **{k: corpo[k] for k in CAPAS_LOTE.OPCOES_PADRAO if k in corpo}})
            self._gravar(f, op)
            self.invalidar_resumo_capas()
        return CAPAS_LOTE.limpar_opcoes(self._ler(f))

    def _contar_capas(self):
        try:
            out = subprocess.run([P.venv_python(), '-I', '-X', 'utf8', 'importar_capas.py', self.kit, '--resumo'], cwd=AQUI,
                                 capture_output=True, text=True, timeout=300).stdout.strip().splitlines()
            return json.loads(out[-1])
        except Exception:
            return {'erro': 'não deu para contar'}

    def resumo_capas(self):
        """{sem_capa, capa_auto, capa_antiga, so_fotos, tratado, melhorar, …}: o que a próxima passada faria (só conta, não grava).
        Espera a conta terminar (cache de 30 s). A tela usa `resumo_capas_sv`, que nunca espera."""
        agora = time.time()
        c = getattr(self, '_resumo_capas', None)
        if c and agora - c[0] < 30:
            return c[1]
        r = self._contar_capas()
        self._resumo_capas = (agora, r)
        self._resumo_capas_ult = r
        return r

    def invalidar_resumo_capas(self):
        """Algo que muda a contagem aconteceu (opções, passada rodou): a conta de antes não vale mais, nem como "último resultado"."""
        with self.trava_rc:
            self._resumo_capas = None
            self._resumo_capas_ult = None
            self._rc_gen = getattr(self, '_rc_gen', 0) + 1

    def resumo_capas_sv(self, ttl=30):
        """Para a tela: responde na hora, sem esperar a contagem (que abre os 3MF e pode levar segundos).
        -> (resultado ou None, atualizando). Contagem de menos de `ttl` s: devolve (r, False). Vencida: devolve a última boa e recalcula
        em segundo plano (r, True). Nunca contada: (None, True). A tela repete a pergunta enquanto `atualizando`."""
        with self.trava_rc:
            agora = time.time()
            c = getattr(self, '_resumo_capas', None)
            ult = getattr(self, '_resumo_capas_ult', None)
            if c and agora - c[0] < ttl:
                return c[1], False
            if not self._rc_rodando:
                self._rc_rodando = True
                gen = getattr(self, '_rc_gen', 0)
                threading.Thread(target=self._recontar_capas, args=(gen,), daemon=True).start()
            return ult, True

    def _recontar_capas(self, gen):
        try:
            r = self._contar_capas()
        except Exception:                                  # _contar_capas já trata o esperado; isto garante que a trava solta
            r = {'erro': 'não deu para contar'}
        with self.trava_rc:
            self._rc_rodando = False
            if gen == getattr(self, '_rc_gen', 0):          # nada mudou a contagem enquanto contava: pode guardar
                if 'erro' not in r:
                    self._resumo_capas_ult = r
                self._resumo_capas = (time.time(), r)

    # ---- fatiamento: status ao vivo, controles, limites e dados da máquina ----
    VIVO_S = 60   # status sem atualização há mais que isto = fatiador não está mais rodando (ou travado)

    def _arq(self, nome, suf=''):
        base, ext = os.path.splitext(nome)
        return P.dados(self.kit, base + suf + ext)

    @staticmethod
    def _ler(f):
        try:
            return json.load(open(f, encoding='utf-8'))
        except Exception:
            return None

    def fat_status(self, suf=''):
        """O que o fatiador escreveu em fatiar_status.json, com 'idade' (s desde a última atualização) e 'vivo'."""
        d = self._ler(self._arq('fatiar_status.json', suf))
        if not d:
            return None
        d['idade'] = int(time.time() - d.get('atualizado', 0))
        d['vivo'] = d['idade'] < self.VIVO_S and d.get('estado') not in ('concluido', 'parado')
        sn = self.fat_sinais(suf)   # o que foi pedido (vale já, antes de o fatiador atualizar o status)
        d['pausar'], d['forcar'] = bool(sn.get('pausar')), bool(sn.get('forcar'))
        return d

    def fat_sinais(self, suf=''):
        return self._ler(self._arq('fatiar_sinais.json', suf)) or {}

    def fat_limites(self):
        """Limites escolhidos no painel (só os que foram definidos)."""
        return self._ler(self._arq('fatiar_limites.json')) or {}

    LIMITES = {'ram_gb': (0.5, 64), 'ram_livre_gb': (0.2, 64), 'tempo_max': (30, 86400)}

    def fatiar_controle(self, c):
        """Ações do painel sobre o fatiador em execução. c: {alvo?: 'avulso', pausar?: bool, forcar?: bool, pular?: true,
        limites?: {ram_gb, ram_livre_gb, tempo_max}  (vazio/null = automático)}."""
        suf = '_avulso' if c.get('alvo') == 'avulso' else ''
        if 'limites' in c:
            lim = {}
            for k, (lo, hi) in self.LIMITES.items():
                v = (c['limites'] or {}).get(k)
                if v in (None, ''):
                    continue
                try:
                    v = float(str(v).replace(',', '.'))
                except ValueError:
                    return {'erro': f'valor inválido em {k}'}
                if not lo <= v <= hi:
                    return {'erro': f'{k} precisa ficar entre {lo:g} e {hi:g}'}
                lim[k] = v
            self._gravar(self._arq('fatiar_limites.json'), lim)
        if any(k in c for k in ('pausar', 'forcar', 'pular')):
            st = self.fat_status(suf)
            if not st or not st['vivo']:
                return {'erro': 'o fatiador não está rodando agora'}
            d = self.fat_sinais(suf)
            if 'pausar' in c:
                d['pausar'] = bool(c['pausar'])
            if 'forcar' in c:
                d['forcar'] = bool(c['forcar'])
            if c.get('pular'):
                d['pular'] = int(d.get('pular') or 0) + 1   # contador: o fatiador atende cada clique uma vez
            self._gravar(self._arq('fatiar_sinais.json', suf), d)
        return {'ok': True, 'limites': self.fat_limites()}

    @staticmethod
    def _gravar(f, d):
        tmp = f + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(d, fh, ensure_ascii=False)
        os.replace(tmp, f)

    def _maq_cli(self, *args):
        try:
            kw = {'creationflags': 0x08000000} if P.WIN else {}   # sem janela preta no Windows
            out = subprocess.run([P.venv_python(), '-I', '-X', 'utf8', 'maquina.py', self.kit, *args], cwd=AQUI, capture_output=True,
                                 text=True, timeout=30, **kw).stdout.strip().splitlines()
            return json.loads(out[-1])
        except Exception:
            return None

    def maquina(self):
        """{hw, auto, uso, limites, fatiamento}: hardware (lido de novo a cada 10 min), uso ao vivo (do status do fatiador se
        ele estiver rodando; senão medido agora, com cache de 8 s) e limites salvos e automáticos."""
        agora = time.time()
        c = getattr(self, '_maq', None)
        if not c or agora - c['t'] > 600:
            r = self._maq_cli()
            c = self._maq = {'t': agora, 'r': r, 'uso': (r or {}).get('uso'), 'tu': agora}
        st = self.fat_status('')
        if st and st['vivo'] and st.get('ram_total'):
            uso = {'em': st['atualizado'], 'ram_livre': st['ram_livre'], 'ram_total': st['ram_total'], 'cpu': st.get('cpu')}
        else:
            if agora - c['tu'] > 8:
                c['uso'] = self._maq_cli('--uso') or c['uso']; c['tu'] = agora
            uso = c['uso']
        r = c['r']
        if not r:
            return {'erro': 'não deu para ler os dados da máquina (falta o psutil? rode Atualizar)', 'fatiamento': st}
        return {'hw': r['hw'], 'auto': r['auto'], 'uso': uso, 'limites': self.fat_limites(), 'fatiamento': st}

    def diagnostico(self):
        """Texto para colar num pedido de ajuda: versão, máquina, limites, estado do fatiamento e fim do log."""
        m = self.maquina()
        try:
            ver = open(os.path.join(AQUI, '..', 'VERSION'), encoding='utf-8').read().strip()
        except OSError:
            ver = '?'
        gb = lambda b, n=1: '?' if b is None else f'{b / 2**30:.{n}f}'.replace('.', ',') + ' GB'
        L = [f'STL Navigator {ver} · {time.strftime("%d/%m/%Y %H:%M")}']
        if m.get('hw'):
            h, u, a, sv = m['hw'], m.get('uso') or {}, m['auto'], m['limites']
            L += [f'Sistema: {h["so"]} · {h["arq"]} · Python {h["python"]}',
                  f'CPU: {h["cpu"]} · {h["nucleos_fisicos"] or "?"} núcleos físicos / {h["nucleos"]} threads' + (f' · até {h["mhz"] / 1000:.1f} GHz'.replace('.', ',') if h['mhz'] else ''),
                  f'RAM: {gb(h["ram_total"])} no total · {gb(u.get("ram_livre"))} livres agora · CPU em uso {u.get("cpu", "?")}%',
                  f'Disco da biblioteca: {gb(h["disco_livre"], 0)} livres de {gb(h["disco_total"], 0)}']
            if h.get('bateria'):
                L.append(f'Bateria: {h["bateria"]["pct"]}% ({"na tomada" if h["bateria"]["tomada"] else "sem tomada"})')
            nome = {'ram_gb': 'Orca até (GB)', 'ram_livre_gb': 'RAM livre mínima (GB)', 'tempo_max': 'Tempo máx. por arquivo (s)'}
            num = lambda v: f'{v:g}'.replace('.', ',')
            L.append('Limites: ' + ' · '.join(f'{nome[k]} {num(sv[k])} (painel)' if k in sv else f'{nome[k]} {num(a[k])} (automático)' for k in nome))
        else:
            L.append('Máquina: ' + m.get('erro', 'sem dados'))
        exe, org = P.achar_cli_fatiador()
        L.append(f'Fatiador (CLI): {exe or "NÃO ENCONTRADO"} ({org})')
        st = m.get('fatiamento')
        if st:
            L.append(f'Fatiamento: {st.get("estado")}{" (" + st["motivo"] + ")" if st.get("motivo") else ""} · {st.get("n", 0)} de {st.get("total", "?")} · '
                     f'ok {st.get("ok", 0)}, erros {st.get("erros", 0)} (pulados {st.get("pulados", 0)}) · pico de RAM do Orca {st.get("pico_ram_gb", 0)} GB'
                     + (f' · {st["media_s"]} s por arquivo' if st.get('media_s') else '') + f' · perfil {st.get("perfil")} · último sinal há {st["idade"]} s')
        else:
            L.append('Fatiamento: nunca rodou neste computador')
        f = self._arq('fatiar_u1.log')
        if os.path.exists(f):
            L += ['', 'Fim do log do fatiador:'] + _cauda(f, 12000).splitlines()[-25:]
        return '\n'.join(L)

    def rodando(self, i):
        j = self.jobs.get(i)
        return j is not None and j['p'].poll() is None

    def bloqueio(self, i):
        d = self.defs[i]
        if self.rodando(i):
            return 'já está rodando'
        if d[4]:
            for k, j in self.jobs.items():
                if j['p'].poll() is None and k in self.defs and self.defs[k][4]:
                    return f'espere “{self.defs[k][1]}” terminar (uma tarefa pesada por vez)'
            ext = self.fatiador_externo()
            if ext:
                return f'o fatiador já está rodando fora daqui (PID {ext[0]}); use “Parar fatiador” antes'
        return ''

    def _cmd(self, i):
        _, _, _, base, pesado, acordado = self.defs[i]
        cmd, kw = P.baixa_prioridade(base, pesado)
        if acordado:
            cmd = P.manter_acordado(cmd)
        return cmd, kw

    def externo_status(self):
        """Progresso do fatiador rodando por fora (lê fatiar_u1.log)."""
        pids = self.fatiador_externo()
        if not pids:
            return None
        logs = [x for x in (P.dados(self.kit, 'fatiar_u1.log'), P.legado(self.kit, 'fatiar_u1.log')) if x and os.path.exists(x)]
        r = progresso(_cauda(max(logs, key=os.path.getmtime), 60000)) if logs else {}
        r['pids'] = pids
        return r

    def estado(self):
        h = _hist_ler()
        res = []
        for i, (grupo, tit, desc, base, pesado, acordado) in self.defs.items():
            j = self.jobs.get(i)
            ult = next((e for e in h if e['tarefa'] == i), None)
            item = {'id': i, 'grupo': grupo, 'titulo': tit, 'desc': desc, 'pesado': pesado, 'rodando': self.rodando(i),
                    'bloqueio': self.bloqueio(i), 'comando': juntar(self._cmd(i)[0]), 'ultima_exec': ult}
            if item['rodando']:
                item['progresso'] = progresso(_cauda(os.path.join(PASTA, j['log']), 60000), j['ini'])
                item['inicio'] = j['ini']; item['run'] = j['run']
            res.append(item)
        return {'tarefas': res, 'externo': self.externo_status(), 'historico': h[:60], 'so': P.SO,
                'fatiamento': self.fat_status(''), 'limites': self.fat_limites()}

    def rodar(self, i):
        if i not in self.defs:
            return {'erro': 'tarefa desconhecida'}
        with self.trava:
            b = self.bloqueio(i)
            if b:
                return {'erro': b}
            cmd, kw = self._cmd(i)
            self.invalidar_resumo_capas()
            return self._iniciar(i, self.defs[i][1], cmd, kw)

    def _iniciar(self, i, titulo, cmd, kw):
        """Abre o processo com log próprio e registro no histórico (chamar com self.trava)."""
        ini = time.time(); run = f'{i}-{time.strftime("%Y%m%d-%H%M%S")}'
        rel = os.path.join('historico', run + '.log')
        log = open(os.path.join(PASTA, rel), 'w', encoding='utf-8')
        log.write(f'# {time.strftime("%d/%m %H:%M:%S")} — {titulo}\n# {juntar(cmd)}\n\n'); log.flush()
        p = subprocess.Popen(cmd, cwd=AQUI, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             env=dict(os.environ, PYTHONUNBUFFERED='1'), **P.popen_kw(kw))
        self.jobs[i] = {'p': p, 'run': run, 'ini': ini, 'log': rel, 'parado': False}
        h = _hist_ler()
        h.insert(0, {'run': run, 'tarefa': i, 'titulo': titulo, 'ini': int(ini), 'fim': None, 'dur': None,
                     'rc': None, 'status': 'rodando', 'resumo': '', 'log': rel, 'origem': 'painel'})
        _hist_gravar(h)
        threading.Thread(target=self._esperar, args=(i, p, log), daemon=True).start()
        return {'ok': True, 'pid': p.pid, 'run': run}

    # ---- "Fatiar este modelo" (detalhe do modelo no navegador): só os arquivos dele, sempre de novo ----
    MODELO = 'fatiar_modelo'

    def rodar_modelo(self, arquivos, titulo, mid=''):
        """arquivos: caminhos relativos à biblioteca (STL/3MF/ZIP), já conferidos pelo servidor.
        Roda à parte (cache avulso), então pode conviver com o fatiador em loop; um modelo por vez."""
        if not arquivos:
            return {'erro': 'este modelo não tem STL, 3MF ou ZIP para fatiar'}
        with self.trava:
            if self.rodando(self.MODELO):
                return {'erro': 'já há um modelo sendo fatiado; espere terminar'}
            lista = os.path.join(PASTA, 'fatiar_modelo.json')
            json.dump(arquivos, open(lista, 'w', encoding='utf-8'), ensure_ascii=False)
            base = [P.venv_python(), '-I', '-X', 'utf8', 'fatiar_u1.py', self.kit, '--lista', lista]
            cmd, kw = P.baixa_prioridade(base, True)
            r = self._iniciar(self.MODELO, f'Fatiar modelo: {titulo}'[:120], cmd, kw)
            self.jobs[self.MODELO]['modelo'] = titulo; self.jobs[self.MODELO]['id'] = mid
            return r

    def estado_modelo(self):
        j = self.jobs.get(self.MODELO)
        if not j:
            return {'rodando': False}
        # sem o cabeçalho "# comando" (caminhos internos): só o que o fatiador escreveu
        texto = '\n'.join(l for l in _cauda(os.path.join(PASTA, j['log']), 60000).splitlines() if not l.startswith('# '))
        rc = j['p'].poll()
        r = {'rodando': rc is None, 'rc': rc, 'run': j['run'], 'modelo': j.get('modelo', ''), 'id': j.get('id', ''), 'inicio': j['ini'],
             'progresso': progresso(texto, j['ini']),
             'log': '\n'.join(l for l in texto.splitlines() if l.strip() and 'Navegador atualizado' not in l)[-3000:]}
        r['erros'] = len(re.findall(r'\] ✗ ', texto)); r['ok_n'] = len(re.findall(r'\] ✓ ', texto))
        return r

    def _esperar(self, i, p, log):
        rc = p.wait(); log.close()
        if i in ('capas', 'capas_desfazer'):
            self.invalidar_resumo_capas()      # a contagem do painel mudou: não servir a de antes
        j = self.jobs.get(i, {})
        texto = _cauda(os.path.join(PASTA, j.get('log', '')), 60000)
        pr = progresso(texto, j.get('ini'))
        with self.trava:
            h = _hist_ler()
            for e in h:
                if e['run'] == j.get('run'):
                    e['fim'] = int(time.time()); e['dur'] = int(time.time() - j['ini']); e['rc'] = rc
                    e['status'] = 'parado' if j.get('parado') else ('ok' if rc == 0 else 'erro')
                    e['resumo'] = pr.get('ultima', '')
                    if pr.get('total'):
                        e['itens'] = f"{pr['n']}/{pr['total']}"
                    break
            _hist_gravar(h)

    def parar(self, i):
        j = self.jobs.get(i)
        if not j or j['p'].poll() is not None:
            return {'erro': 'não está rodando'}
        j['parado'] = True
        if P.WIN:
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(j['p'].pid)], capture_output=True)
        else:
            os.killpg(j['p'].pid, signal.SIGTERM)   # grupo do próprio job (nunca processos pelo nome)
        return {'ok': True}

    def parar_fatiador_externo(self):
        pids = self.fatiador_externo()
        for pid in pids:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        h = _hist_ler()
        h.insert(0, {'run': f'parar-fatiador-{time.strftime("%Y%m%d-%H%M%S")}', 'tarefa': 'fatiar_loop', 'titulo': 'Fatiador externo parado',
                     'ini': int(time.time()), 'fim': int(time.time()), 'dur': 0, 'rc': 0, 'status': 'parado',
                     'resumo': f'PID {", ".join(map(str, pids))} encerrado pelo painel', 'log': '', 'origem': 'painel'})
        _hist_gravar(h)
        return {'ok': True, 'parados': pids}

    def registrar(self, r):
        """Execução feita no navegador (ex.: miniaturas 3D): só entra no histórico, com campos conferidos."""
        r = r or {}
        st = r.get('status') if r.get('status') in ('ok', 'erro', 'parado') else 'ok'
        ini, fim = int(r.get('ini') or time.time()), int(r.get('fim') or time.time())
        h = _hist_ler()
        h.insert(0, {'run': f"{str(r.get('tarefa', 'navegador'))[:20]}-{time.strftime('%Y%m%d-%H%M%S')}", 'tarefa': str(r.get('tarefa', 'navegador'))[:20],
                     'titulo': str(r.get('titulo', 'Tarefa no navegador'))[:80], 'ini': ini, 'fim': fim, 'dur': max(0, fim - ini), 'rc': 0 if st == 'ok' else 1,
                     'status': st, 'itens': str(r.get('itens', ''))[:20], 'resumo': str(r.get('resumo', ''))[:300], 'log': '', 'origem': 'navegador'})
        _hist_gravar(h)
        return {'ok': True}

    def terminal(self, i):
        if i not in self.defs:
            return {'erro': 'tarefa desconhecida'}
        cmd, _ = self._cmd(i)
        titulo = f'echo == {self.defs[i][1]}' if P.WIN else f'echo "== {self.defs[i][1]}"'
        f = P.abrir_terminal(i, [titulo, juntar(cmd)], PASTA)
        h = _hist_ler()
        h.insert(0, {'run': f'{i}-{time.strftime("%Y%m%d-%H%M%S")}-terminal', 'tarefa': i, 'titulo': self.defs[i][1],
                     'ini': int(time.time()), 'fim': None, 'dur': None, 'rc': None, 'status': 'no terminal',
                     'resumo': 'Aberto numa janela do Terminal (acompanhe por lá)', 'log': '', 'origem': 'terminal'})
        _hist_gravar(h)
        return {'ok': True, 'arquivo': f}

    def log(self, ref, n=400):
        """ref = id da tarefa (última execução) ou id de uma execução do histórico."""
        if ref in self.defs:
            e = next((e for e in _hist_ler() if e['tarefa'] == ref and e.get('log')), None)
            rel = e['log'] if e else ''
        else:
            e = next((e for e in _hist_ler() if e['run'] == ref), None)
            rel = e['log'] if e else ''
        if ref == 'externo':
            logs = [x for x in (P.dados(self.kit, 'fatiar_u1.log'), P.legado(self.kit, 'fatiar_u1.log')) if x and os.path.exists(x)]
            f = max(logs, key=os.path.getmtime) if logs else ''
        else:
            f = os.path.normpath(os.path.join(PASTA, rel)) if rel else ''
            if not f.startswith(PASTA):
                return ''
        if not f or not os.path.exists(f):
            return ''
        return '\n'.join(_cauda(f, 200_000).splitlines()[-n:])
