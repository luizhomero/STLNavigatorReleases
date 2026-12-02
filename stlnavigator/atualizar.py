"""Verificar e instalar atualizações do STL Navigator.

Dois jeitos, escolhidos sozinhos:
- **git** (instalado com `git clone`): `git fetch` + `git pull --ff-only`. Recusa se houver mudanças locais no código.
- **zip** (instalado de um .zip): baixa o zip da branch do GitHub e copia por cima, preservando `config.json`, `.venv`
  e `.icone`. Precisa do repositório público (ou acesso) — configure em config.json › "repositorio" ("dono/nome").

Depois de atualizar: instala dependências novas (se o requirements.txt mudou) e o servidor reinicia com o código novo.
A última verificação fica em <biblioteca>/_stlnavigator/versao.json (o servidor verifica 1x por dia).
"""
import io, json, os, re, shutil, subprocess, sys, tempfile, time, urllib.request, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plataforma as P

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.realpath(os.path.join(AQUI, '..'))
REPO_PAD = 'luizhomero/STLNavigatorReleases'   # repositório PÚBLICO de releases (o de código é privado)
BRANCH = 'main'
PRESERVAR = {'config.json', '.venv', '.icone', '__pycache__'}


def _versao_de(texto):
    return (texto or '').strip().splitlines()[0].strip() if texto and texto.strip() else '?'


def local():
    return _versao_de(open(os.path.join(RAIZ, 'VERSION'), encoding='utf-8').read()) if os.path.exists(os.path.join(RAIZ, 'VERSION')) else '?'


def novidades(limite=8):
    """Seções do CHANGELOG.md (a mais nova primeiro) para o menu Novidades: versão, data e itens em markdown simples."""
    try:
        texto = open(os.path.join(RAIZ, 'CHANGELOG.md'), encoding='utf-8').read()
    except OSError:
        return {'versao': local(), 'secoes': []}
    secoes, atual = [], None
    for linha in texto.splitlines():
        if linha.startswith('## '):
            t = linha[3:].strip()
            m = re.match(r'(\d+\.\d+\.\d+)\s*[—-]\s*([\d/]+)', t)
            atual = {'versao': m.group(1), 'data': m.group(2)} if m else {'versao': 'dev', 'data': ''} if t.lower().startswith('em desenvolvimento') else None
            if atual is not None:
                atual['itens'], atual['intro'] = [], []
                secoes.append(atual)
        elif atual is not None:
            if linha.startswith('- '):
                atual['itens'].append(linha[2:].strip())
            elif linha.startswith('  ') and linha.strip() and atual['itens']:
                atual['itens'][-1] += ' ' + linha.strip()
            elif linha.strip() and not atual['itens']:
                atual['intro'].append(linha.strip())
    secoes = [s for s in secoes if s['itens']][:limite]
    return {'versao': local(), 'secoes': secoes}


def _git(*a, timeout=60):
    return subprocess.run(['git', '-C', RAIZ, *a], capture_output=True, text=True, timeout=timeout)


def modo():
    return 'git' if os.path.isdir(os.path.join(RAIZ, '.git')) and shutil.which('git') else 'zip'


def _num(v):
    return tuple(int(x) for x in re.findall(r'\d+', v)[:3]) or (0,)


def _novidades(changelog, desde):
    """Seções do CHANGELOG mais novas que a versão instalada."""
    out, pegar = [], False
    for linha in (changelog or '').splitlines():
        m = re.match(r'##\s+(\d+\.\d+\.\d+)', linha)
        if m:
            pegar = _num(m[1]) > _num(desde)
        if pegar:
            out.append(linha)
    return '\n'.join(out).strip()


def verificar(kit=None):
    """{local, remota, ha_nova, modo, novidades, erro?} — e grava em <biblioteca>/_stlnavigator/versao.json."""
    r = {'local': local(), 'modo': modo(), 'quando': int(time.time()), 'repositorio': P.CFG.get('repositorio') or REPO_PAD}
    try:
        if r['modo'] == 'git':
            f = _git('fetch', '--quiet', '--tags', 'origin', BRANCH, timeout=90)
            if f.returncode:
                raise RuntimeError((f.stderr or 'git fetch falhou').strip().splitlines()[-1])
            r['remota'] = _versao_de(_git('show', f'origin/{BRANCH}:VERSION').stdout)
            r['atras'] = int((_git('rev-list', '--count', f'HEAD..origin/{BRANCH}').stdout or '0').strip() or 0)
            r['mudancas_locais'] = [l for l in _git('status', '--porcelain', '--untracked-files=no').stdout.splitlines() if l.strip()]
            r['novidades'] = _novidades(_git('show', f'origin/{BRANCH}:CHANGELOG.md').stdout, r['local'])
            r['ha_nova'] = _num(r['remota']) > _num(r['local'])   # commits só de documentação não contam
        else:
            base = f"https://raw.githubusercontent.com/{r['repositorio']}/refs/heads/{BRANCH}"   # refs/heads evita cache antigo da CDN
            with urllib.request.urlopen(base + '/VERSION', timeout=20) as h:
                r['remota'] = _versao_de(h.read().decode('utf-8'))
            with urllib.request.urlopen(base + '/CHANGELOG.md', timeout=20) as h:
                r['novidades'] = _novidades(h.read().decode('utf-8'), r['local'])
            r['ha_nova'] = _num(r['remota']) > _num(r['local'])
    except Exception as e:
        r['erro'] = f'não consegui verificar ({e}). Sem internet? Repositório privado sem acesso?'
        r['ha_nova'] = False
    try:
        json.dump(r, open(P.dados(kit, 'versao.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    except Exception:
        pass
    return r


def ultima(kit=None):
    try:
        r = json.load(open(P.dados(kit, 'versao.json'), encoding='utf-8'))
        r['local'] = local()                                    # pode ter sido atualizado desde a verificação
        r['ha_nova'] = bool(r.get('remota')) and _num(r['remota']) > _num(r['local'])
        return r
    except Exception:
        return {'local': local(), 'modo': modo(), 'ha_nova': False}


def _req_hash():
    p = os.path.join(RAIZ, 'requirements.txt')
    return open(p, 'rb').read() if os.path.exists(p) else b''


def atualizar(kit=None):
    """Atualiza o código. Devolve {ok, de, para, log} ou {erro}. Não reinicia (o servidor faz isso)."""
    de, log, req_antes = local(), [], _req_hash()
    if modo() == 'git':
        mud = [l for l in _git('status', '--porcelain', '--untracked-files=no').stdout.splitlines() if l.strip()]
        if mud:
            return {'erro': 'há mudanças locais no código (' + ', '.join(l[3:] for l in mud[:5]) + '). '
                            'Atualize pelo git manualmente ou desfaça as mudanças.'}
        f = _git('pull', '--ff-only', '--quiet', 'origin', BRANCH, timeout=180)
        log.append((f.stdout + f.stderr).strip())
        if f.returncode:
            return {'erro': 'git pull falhou: ' + (f.stderr.strip().splitlines() or ['?'])[-1], 'log': log}
        _git('fetch', '--quiet', '--tags', 'origin', timeout=60)
    else:
        repo = P.CFG.get('repositorio') or REPO_PAD
        url = f'https://github.com/{repo}/archive/refs/heads/{BRANCH}.zip'
        try:
            with urllib.request.urlopen(url, timeout=120) as h:
                dados = h.read()
            with zipfile.ZipFile(io.BytesIO(dados)) as z, tempfile.TemporaryDirectory() as td:
                z.extractall(td)
                origem = os.path.join(td, os.listdir(td)[0])
                if not os.path.exists(os.path.join(origem, 'stlnavigator', 'servidor.py')):
                    return {'erro': 'o zip baixado não parece ser do STL Navigator'}
                for raiz, dirs, arqs in os.walk(origem):
                    rel = os.path.relpath(raiz, origem)
                    dirs[:] = [d for d in dirs if d not in PRESERVAR]
                    os.makedirs(os.path.join(RAIZ, rel), exist_ok=True)
                    for a in arqs:
                        if a in PRESERVAR:
                            continue
                        shutil.copy2(os.path.join(raiz, a), os.path.join(RAIZ, rel, a))
            log.append(f'baixado {url} ({len(dados) // 1024} KB)')
        except Exception as e:
            return {'erro': f'não consegui baixar a versão nova ({e})'}
    # dependências novas
    if _req_hash() != req_antes and P.EMPACOTADO:   # instalado por .exe/.dmg: Python embutido, sem pip
        log.append('dependências mudaram nesta versão: baixe e rode o instalador novo para atualizá-las')
    elif _req_hash() != req_antes:
        r = subprocess.run([P.venv_python(), '-m', 'pip', 'install', '-q', '--disable-pip-version-check', '-r',
                            os.path.join(RAIZ, 'requirements.txt')], capture_output=True, text=True, timeout=900)
        log.append('dependências: ' + ('ok' if r.returncode == 0 else 'falhou: ' + r.stderr[-300:]))
    para = local()
    # página nova na biblioteca (o gerar_navegador completo roda nas tarefas; aqui só a página e o 3D)
    if kit and os.path.isdir(os.path.join(kit, 'Navegador')):
        shutil.copy(os.path.join(AQUI, 'navegador.html'), os.path.join(kit, 'Navegador', 'index.html'))
        if os.path.isdir(os.path.join(AQUI, 'vendor')):
            shutil.copytree(os.path.join(AQUI, 'vendor'), os.path.join(kit, 'Navegador', 'vendor'), dirs_exist_ok=True)
    verificar(kit)
    return {'ok': True, 'de': de, 'para': para, 'log': log}


if __name__ == '__main__':
    kit = sys.argv[2] if len(sys.argv) > 2 else None
    if len(sys.argv) > 1 and sys.argv[1] == 'atualizar':
        print(json.dumps(atualizar(kit), ensure_ascii=False, indent=1))
    else:
        print(json.dumps(verificar(kit), ensure_ascii=False, indent=1))
