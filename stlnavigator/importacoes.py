"""Importações: o que o Importar faz em cada pasta de origem, ações sob demanda e o registro de tudo.

Opções (config.json › importar_opcoes; o padrão de tudo é o comportamento antigo, só copiar):
  modos[pasta]  copiar  — copia para Pessoais; o original fica (padrão)
                mover   — copia, confere o SHA-1 da cópia e só então tira o original
                clonar  — "copiar sem gastar espaço": clone APFS (Mac, origem no mesmo disco da biblioteca);
                          fora disso vira cópia normal
  remocao       lixeira (padrão; reversível) | apagar (definitivo)
  zips          manter (padrão; o .zip fica na origem) | mover (o .zip inteiro vai para Pessoais/_originais)

Ações sob demanda (só quando a pessoa pede): varrer as pastas de origem atrás do que já está no Kit e mandar para a
Lixeira, apagar ou mover zips para o Kit. Nada sai sem a cópia no Kit conferida pelo SHA-1.

Registro: toda mudança de configuração e toda remoção vai para <biblioteca>/_stlnavigator/logs/importacoes.jsonl
(quando, quem, o quê, de onde, para onde) — para a pessoa saber o que ela mesma ligou e quando.
Testes (STLNAV_TESTE=1): "Lixeira" é a pasta STLNAV_LIXEIRA_TESTE (sem ela, recusa).
"""
import ctypes, getpass, hashlib, json, os, shutil, subprocess, time, zipfile

import plataforma as P

MODOS, REMOCOES, ZIPS = ('copiar', 'mover', 'clonar'), ('lixeira', 'apagar'), ('manter', 'mover')
EXT = ('.stl', '.3mf')
RECENTE = 300   # s: arquivo mexido há menos de 5 min fica na origem (download ou edição em andamento)
NOMES = {'Downloads': 'Downloads', 'Impressao 3D': 'Documentos - Impressao 3D'}
TESTE = os.environ.get('STLNAV_TESTE') == '1'
ROTULO = {'copiar': 'Copiar', 'mover': 'Mover', 'clonar': 'Copiar sem gastar espaço', 'lixeira': 'Lixeira',
          'apagar': 'Apagar definitivamente', 'manter': 'Manter na origem'}


# ---------- opções
def _norm(p):
    return os.path.realpath(os.path.expanduser(p or ''))


def origens():
    return [p for p in P.CFG.get('importar_de') or [] if p]


def opcoes():
    o = P.CFG.get('importar_opcoes') or {}
    modos = {}
    for p in origens():
        m = next((v for k, v in (o.get('modos') or {}).items() if _norm(k) == _norm(p)), 'copiar')
        modos[p] = m if m in MODOS else 'copiar'
    return {'modos': modos, 'remocao': o.get('remocao') if o.get('remocao') in REMOCOES else 'lixeira',
            'zips': o.get('zips') if o.get('zips') in ZIPS else 'manter'}


def modo_de(pasta):
    return next((m for p, m in opcoes()['modos'].items() if _norm(p) == _norm(pasta)), 'copiar')


def nome_origem(pasta):
    b = os.path.basename(_norm(pasta))
    return NOMES.get(b, b)


def mesmo_disco(a, b):
    try:
        return os.stat(_norm(a)).st_dev == os.stat(_norm(b)).st_dev
    except OSError:
        return False


def clone_possivel(pasta, kit):
    return P.MAC and mesmo_disco(pasta, kit)


def salvar_opcoes(kit, novas, origem='página'):
    """Grava as opções (só valores válidos) e registra cada mudança no log."""
    antes = opcoes()
    modos = {p: (novas.get('modos') or {}).get(p, antes['modos'].get(p, 'copiar')) for p in origens()}
    depois = {'modos': {p: (m if m in MODOS else 'copiar') for p, m in modos.items()},
              'remocao': novas.get('remocao') if novas.get('remocao') in REMOCOES else antes['remocao'],
              'zips': novas.get('zips') if novas.get('zips') in ZIPS else antes['zips']}
    bruto = P.bruto(); bruto['importar_opcoes'] = depois
    P.salvar(bruto); P.recarregar()
    mud = [('Modo de “' + p + '”', antes['modos'].get(p, 'copiar'), m) for p, m in depois['modos'].items() if antes['modos'].get(p, 'copiar') != m]
    if antes['remocao'] != depois['remocao']:
        mud.append(('Original, quando sair', antes['remocao'], depois['remocao']))
    if antes['zips'] != depois['zips']:
        mud.append(('Arquivos .zip', antes['zips'], depois['zips']))
    for campo, de, para in mud:
        log(kit, {'tipo': 'config', 'campo': campo, 'de': ROTULO.get(de, de), 'para': ROTULO.get(para, para), 'origem': origem})
    return {'ok': True, 'mudancas': len(mud), 'opcoes': opcoes()}


def log_config(kit, antes, depois, origem='página'):
    """Registra o que mudou no config.json (Painel › Tarefas › Sistema › Salvar configuração)."""
    def plano(d, pre=''):
        out = {}
        for k, v in (d or {}).items():
            if k.startswith('_') or k == 'importar_opcoes':
                continue
            if isinstance(v, dict):
                out.update(plano(v, pre + k + '.'))
            else:
                out[pre + k] = ' | '.join(map(str, v)) if isinstance(v, list) else str(v)
        return out
    a, d = plano(antes), plano(depois)
    for k in sorted(set(a) | set(d)):
        if a.get(k, '') != d.get(k, ''):
            log(kit, {'tipo': 'config', 'campo': k, 'de': a.get(k, ''), 'para': d.get(k, ''), 'origem': origem})


# ---------- registro (log)
def _log_p(kit):
    return P.dados(kit, 'logs', 'importacoes.jsonl')


def log(kit, ev):
    os.makedirs(os.path.dirname(_log_p(kit)), exist_ok=True)
    ev = {'quando': time.strftime('%Y-%m-%dT%H:%M:%S'), 'usuario': getpass.getuser(), **ev}
    with open(_log_p(kit), 'a', encoding='utf-8') as f:
        f.write(json.dumps(ev, ensure_ascii=False) + '\n')


def registro(kit, n=300):
    try:
        linhas = open(_log_p(kit), encoding='utf-8').read().splitlines()
    except OSError:
        return []
    out = []
    for l in reversed(linhas[-n:]):
        try:
            out.append(json.loads(l))
        except ValueError:
            pass
    return out


# ---------- arquivos
def sha1(p):
    h = hashlib.sha1()
    with open(p, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def copiar(src, dst, modo):
    """Cópia preservando datas; em "clonar", clone APFS (não ocupa espaço novo) quando der."""
    if modo == 'clonar' and P.MAC and mesmo_disco(src, os.path.dirname(dst)):
        if subprocess.run(['cp', '-c', '-p', src, dst], capture_output=True).returncode == 0:
            return 'clone'
    shutil.copy2(src, dst)
    return 'copia'


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [('hwnd', ctypes.c_void_p), ('wFunc', ctypes.c_uint), ('pFrom', ctypes.c_wchar_p), ('pTo', ctypes.c_wchar_p),
                ('fFlags', ctypes.c_ushort), ('fAnyOperationsAborted', ctypes.c_int), ('hNameMappings', ctypes.c_void_p),
                ('lpszProgressTitle', ctypes.c_wchar_p)]


def _lixeira(p):
    if TESTE:
        dest = os.environ.get('STLNAV_LIXEIRA_TESTE')
        if not dest:
            raise OSError('teste sem STLNAV_LIXEIRA_TESTE')
        os.makedirs(dest, exist_ok=True)
        alvo = os.path.join(dest, f'{int(time.time() * 1000)}-{os.path.basename(p)}')
        shutil.move(p, alvo)
        return
    if P.MAC:
        if shutil.which('trash'):
            r = subprocess.run(['trash', p], capture_output=True, text=True)
        else:
            r = subprocess.run(['osascript', '-e', f'tell application "Finder" to delete (POSIX file {json.dumps(p)})'], capture_output=True, text=True)
        if r.returncode or os.path.exists(p):
            raise OSError((r.stderr or 'não foi para a Lixeira').strip())
    elif P.WIN:
        op = _SHFILEOPSTRUCTW(None, 3, p + '\0', None, 0x0040 | 0x0010 | 0x0004 | 0x0400, 0, None, None)   # FO_DELETE + ALLOWUNDO, sem janelas
        if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) or os.path.exists(p):
            raise OSError('não foi para a Lixeira')
    else:
        r = subprocess.run(['gio', 'trash', p], capture_output=True, text=True)
        if r.returncode or os.path.exists(p):
            raise OSError((r.stderr or 'não foi para a Lixeira').strip())


def remover(p, como):
    if como == 'apagar':
        os.remove(p)
    else:
        _lixeira(p)


def catalogo(kit):
    try:
        cat = json.load(open(os.path.join(kit, 'Pessoais', '_pessoais.json'), encoding='utf-8'))
    except Exception:
        cat = []
    return {c['sha1']: c for c in cat if c.get('sha1')}


def copia_no_kit(kit, h, por_hash, conferir=True):
    """Caminho da cópia no Kit com o mesmo conteúdo (SHA-1 conferido), ou None."""
    c = por_hash.get(h)
    if not c:
        return None
    k = os.path.join(kit, c['arquivo'])
    if not os.path.isfile(k):
        return None
    return k if not conferir or sha1(k) == h else None


def _dentro(p, pasta):
    p, pasta = _norm(p), _norm(pasta)
    return p == pasta or p.startswith(pasta.rstrip(os.sep) + os.sep)


def pasta_de(p):
    return next((o for o in origens() if _dentro(p, o)), None)


def andar(src, kit):
    """os.walk das pastas de origem com as mesmas regras do Importar (sem ocultas, sem a biblioteca, sem cópias do
    STL Navigator)."""
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if not d.startswith('.') and _norm(os.path.join(root, d)) != _norm(kit)
                   and not os.path.exists(os.path.join(root, d, 'stlnavigator', 'servidor.py'))
                   and not os.path.exists(os.path.join(root, d, 'servidor.py'))]
        yield root, sorted(files)


def _zip_info(zp, por_hash):
    modelos = no_kit = outros = outros_tam = 0
    with zipfile.ZipFile(zp) as z:
        for i in z.infolist():
            nm = i.filename.replace('\\', '/'); b = nm.rsplit('/', 1)[-1]
            if i.is_dir() or '__MACOSX' in nm or b.startswith('._'):
                continue
            if b.lower().endswith(EXT):
                modelos += 1
                no_kit += hashlib.sha1(z.read(i)).hexdigest() in por_hash
            else:
                outros += 1; outros_tam += i.file_size
    return {'modelos': modelos, 'no_kit': no_kit, 'outros': outros, 'outros_tam': outros_tam}


def mover_zip_para_kit(kit, zp):
    pasta = pasta_de(zp)
    rel = os.path.relpath(zp, _norm(pasta)) if pasta else os.path.basename(zp)
    alvo = os.path.join(kit, 'Pessoais', '_originais', nome_origem(pasta or ''), rel)
    os.makedirs(os.path.dirname(alvo), exist_ok=True)
    if os.path.exists(alvo):
        n, e = os.path.splitext(alvo); alvo = f'{n} ({int(time.time())}){e}'
    tmp = alvo + '.parcial'
    shutil.copy2(zp, tmp)
    if sha1(tmp) != sha1(zp):
        os.remove(tmp); raise OSError('a cópia do zip não confere')
    os.replace(tmp, alvo); os.remove(zp)
    return alvo


# ---------- sob demanda
def varrer(kit):
    """O que, nas pastas de origem, já está no Kit (pode sair) — e os .zip, com o que têm dentro."""
    por_hash = catalogo(kit)
    try:
        cache = json.load(open(os.path.join(kit, 'Pessoais', '_pessoais_hash.json'), encoding='utf-8'))
    except Exception:
        cache = {}
    pastas = []
    for src in origens():
        info = {'pasta': src, 'modo': modo_de(src), 'existe': os.path.isdir(src), 'arquivos': [], 'zips': [], 'fora': 0, 'fora_tam': 0}
        pastas.append(info)
        if not info['existe']:
            continue
        for root, files in andar(src, kit):
            for f in files:
                if f.startswith('._'):
                    continue
                p = os.path.join(root, f)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                if f.lower().endswith('.zip') and not f.lower().startswith('stlnavigator-'):
                    try:
                        z = _zip_info(p, por_hash)
                    except Exception:
                        continue
                    if z['modelos']:
                        info['zips'].append({'p': p, 'tam': st.st_size, 'mt': int(st.st_mtime), **z})
                    continue
                if not f.lower().endswith(EXT):
                    continue
                c = cache.get(p)
                try:
                    h = c[2] if c and c[:2] == [st.st_size, st.st_mtime_ns] else sha1(p)
                except OSError:
                    continue
                k = copia_no_kit(kit, h, por_hash, conferir=False)
                if k and os.path.getsize(k) == st.st_size:
                    info['arquivos'].append({'p': p, 'tam': st.st_size, 'mt': int(st.st_mtime), 'kit': os.path.relpath(k, kit),
                                             'recente': time.time() - st.st_mtime < RECENTE})
                else:
                    info['fora'] += 1; info['fora_tam'] += st.st_size
    return {'pastas': pastas, 'remocao': opcoes()['remocao']}


def executar(kit, itens, acao, origem='manual'):
    """acao: lixeira | apagar | zip_kit. Cada item é conferido de novo aqui (pasta de origem + cópia no Kit)."""
    if acao not in ('lixeira', 'apagar', 'zip_kit'):
        return {'erro': 'ação inválida'}
    por_hash = catalogo(kit)
    feitos, pulados, liberado = 0, [], 0
    for p in itens or []:
        p = str(p)
        motivo = None
        if not pasta_de(p) or _dentro(p, kit):
            motivo = 'fora das pastas de importação'
        elif not os.path.isfile(p):
            motivo = 'não existe mais'
        if motivo:
            pulados.append({'p': p, 'motivo': motivo}); continue
        tam = os.path.getsize(p)
        try:
            if p.lower().endswith('.zip'):
                z = _zip_info(p, por_hash)
                if z['no_kit'] < z['modelos']:
                    pulados.append({'p': p, 'motivo': f"{z['modelos'] - z['no_kit']} modelo(s) do zip ainda não estão no Kit"}); continue
                if acao == 'zip_kit':
                    alvo = mover_zip_para_kit(kit, p)
                    log(kit, {'tipo': 'zip_kit', 'arquivo': p, 'tam': tam, 'para': os.path.relpath(alvo, kit), 'origem': origem})
                else:
                    remover(p, acao)
                    log(kit, {'tipo': 'remocao', 'como': acao, 'arquivo': p, 'tam': tam, 'outros_no_zip': z['outros'], 'origem': origem})
            else:
                if acao == 'zip_kit':
                    pulados.append({'p': p, 'motivo': 'não é zip'}); continue
                h = sha1(p); k = copia_no_kit(kit, h, por_hash)
                if not k:
                    pulados.append({'p': p, 'motivo': 'a cópia no Kit não confere (SHA-1)'}); continue
                remover(p, acao)
                log(kit, {'tipo': 'remocao', 'como': acao, 'arquivo': p, 'tam': tam, 'sha1': h, 'copia_no_kit': os.path.relpath(k, kit), 'origem': origem})
            feitos += 1; liberado += tam
        except Exception as e:
            pulados.append({'p': p, 'motivo': str(e)[:200]})
    return {'ok': True, 'feitos': feitos, 'pulados': pulados, 'liberado': liberado}
