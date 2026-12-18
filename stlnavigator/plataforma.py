"""Diferenças entre Mac, Windows e Linux num lugar só (base para compartilhar o projeto).

Configuração: stlnavigator/config.json — ou, instalado por .exe/.dmg, na pasta do usuário (%APPDATA%/STL Navigator no Windows,
~/Library/Application Support/STL Navigator) — (criado na primeira execução com os padrões do sistema detectado).
Qualquer valor vazio ("") usa o padrão do sistema. "plataforma": "auto" | "mac" | "windows" | "linux".

Uso nos scripts:
    import plataforma as P
    P.CFG['apps']['orca_cli']          # caminho do fatiador (CLI)
    cmd, kw = P.baixa_prioridade(cmd, pesado=True); subprocess.Popen(cmd, **kw)
    P.abrir_com('orca', arquivo); P.revelar(caminho); P.imagem_jpeg(src, out, 480)
"""
import json, os, platform, shutil, subprocess, sys, zipfile

AQUI = os.path.dirname(os.path.abspath(__file__))
_det = {'Darwin': 'mac', 'Windows': 'windows'}.get(platform.system(), 'linux')
H = os.path.expanduser('~')
# Instalado por um instalador (.exe/.dmg, que grava o arquivo EMPACOTADO na raiz): a pasta do programa é do instalador
# (é trocada a cada versão e, no Mac, fica dentro do .app) — a configuração mora na pasta do usuário.
# Cópia de zip/git: config.json ao lado do código, como sempre.
EMPACOTADO = os.path.exists(os.path.join(AQUI, '..', 'EMPACOTADO'))


def pasta_usuario():
    if _det == 'windows':
        return os.path.join(os.environ.get('APPDATA') or os.path.join(H, 'AppData', 'Roaming'), 'STL Navigator')
    if _det == 'mac':
        return os.path.join(H, 'Library', 'Application Support', 'STL Navigator')
    return os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.join(H, '.config'), 'stlnavigator')


if EMPACOTADO:
    os.makedirs(pasta_usuario(), exist_ok=True)
CFG_P = os.path.join(pasta_usuario(), 'config.json') if EMPACOTADO else os.path.join(AQUI, 'config.json')
if os.environ.get('STLNAV_TESTE') == '1' and os.environ.get('STLNAV_CONFIG'):   # testes: config.json separado
    CFG_P = os.environ['STLNAV_CONFIG']


def padroes(so):
    if so == 'mac':
        return {
            'downloads': os.path.join(H, 'Downloads'),
            'importar_de': [os.path.join(H, 'Downloads'), os.path.join(H, 'Documents', 'Impressao 3D')],
            'backup_externo': os.path.join(H, 'Documents', 'STL Navigator - backup'),
            'apps': {'orca_app': 'Snapmaker Orca',
                     'orca_cli': '/Applications/Snapmaker Orca.app/Contents/MacOS/Snapmaker_Orca',
                     'orca_perfis_app': '/Applications/Snapmaker Orca.app/Contents/Resources/profiles',
                     'orca_perfis_usuario': os.path.join(H, 'Library/Application Support/Snapmaker_Orca/user/default'),
                     'openscad': shutil.which('openscad') or '/Applications/OpenSCAD.app/Contents/MacOS/OpenSCAD'}}
    if so == 'windows':
        pf = os.environ.get('ProgramFiles', r'C:\Program Files'); ad = os.environ.get('APPDATA', os.path.join(H, 'AppData', 'Roaming'))
        return {
            'downloads': os.path.join(H, 'Downloads'),
            'importar_de': [os.path.join(H, 'Downloads'), os.path.join(H, 'Documents', 'Impressao 3D')],
            'backup_externo': os.path.join(H, 'Documents', 'STL Navigator - backup'),
            'apps': {'orca_app': os.path.join(pf, 'Snapmaker_Orca', 'snapmaker-orca.exe'),      # pasta real no Windows: Snapmaker_Orca
                     'orca_cli': os.path.join(pf, 'Snapmaker_Orca', 'snapmaker-orca.exe'),
                     'orca_perfis_app': os.path.join(pf, 'Snapmaker_Orca', 'resources', 'profiles'),
                     'orca_perfis_usuario': os.path.join(ad, 'Snapmaker_Orca', 'user', 'default'),
                     'openscad': shutil.which('openscad') or os.path.join(pf, 'OpenSCAD', 'openscad.exe')}}
    return {  # linux
        'downloads': os.path.join(H, 'Downloads'),
        'importar_de': [os.path.join(H, 'Downloads')],
        'backup_externo': os.path.join(H, 'Documentos', 'STL Navigator - backup'),
        'apps': {'orca_app': shutil.which('snapmaker-orca') or 'snapmaker-orca', 'orca_cli': shutil.which('snapmaker-orca') or 'snapmaker-orca',
                 'orca_perfis_app': '', 'orca_perfis_usuario': os.path.join(H, '.config', 'Snapmaker_Orca', 'user', 'default'),
                 'openscad': shutil.which('openscad') or 'openscad'}}


# Fatiadores conhecidos. "cli": o cálculo automático de tempo/peso (fatiar_u1.py) usa a linha de comando da
# família Orca/Bambu; os outros servem para "Abrir no fatiador". Caminhos com * aceitam qualquer versão.
FATIADORES = {
    'snapmaker_orca': {'nome': 'Snapmaker Orca', 'cli': True,
        'mac': ['/Applications/Snapmaker Orca.app'], 'win': [r'%PF%\Snapmaker_Orca\snapmaker-orca.exe', r'%PF%\Snapmaker Orca\snapmaker-orca.exe', r'%PF%\Snapmaker*Orca*\snapmaker-orca.exe'], 'linux': ['snapmaker-orca']},
    'orcaslicer': {'nome': 'OrcaSlicer', 'cli': True,
        'mac': ['/Applications/OrcaSlicer.app'], 'win': [r'%PF%\OrcaSlicer\orca-slicer.exe'], 'linux': ['orca-slicer', 'OrcaSlicer']},
    'bambu_studio': {'nome': 'Bambu Studio', 'cli': True,
        'mac': ['/Applications/BambuStudio.app', '/Applications/Bambu Studio.app'], 'win': [r'%PF%\Bambu Studio\bambu-studio.exe'], 'linux': ['bambu-studio']},
    'creality_print': {'nome': 'Creality Print', 'cli': False,
        'mac': ['/Applications/Creality Print.app', '/Applications/CrealityPrint.app', '/Applications/Creality Print*.app'], 'win': [r'%PF%\Creality\Creality Print*\CrealityPrint.exe'], 'linux': ['CrealityPrint']},
    'elegoo_slicer': {'nome': 'ElegooSlicer', 'cli': False,
        'mac': ['/Applications/ElegooSlicer.app'], 'win': [r'%PF%\ElegooSlicer\elegoo-slicer.exe'], 'linux': ['elegoo-slicer']},
    'anycubic_next': {'nome': 'Anycubic Slicer Next', 'cli': False,
        'mac': ['/Applications/AnycubicSlicerNext.app'], 'win': [r'%PF%\AnycubicSlicerNext\AnycubicSlicerNext.exe'], 'linux': []},
    'prusaslicer': {'nome': 'PrusaSlicer', 'cli': False,
        'mac': ['/Applications/PrusaSlicer.app', '/Applications/Original Prusa Drivers/PrusaSlicer.app'], 'win': [r'%PF%\Prusa3D\PrusaSlicer\prusa-slicer.exe'], 'linux': ['prusa-slicer']},
    'cura': {'nome': 'UltiMaker Cura', 'cli': False,
        'mac': ['/Applications/UltiMaker Cura.app', '/Applications/Ultimaker Cura.app'], 'win': [r'%PF%\UltiMaker Cura*\UltiMaker-Cura.exe'], 'linux': ['cura']},
    'flashprint': {'nome': 'FlashPrint (Flashforge)', 'cli': False,
        'mac': ['/Applications/FlashPrint 5.app', '/Applications/FlashPrint*.app'], 'win': [r'%PF%\FlashForge\FlashPrint*\FlashPrint.exe'], 'linux': []},
}


def _expande(padrao):
    import glob
    pf = os.environ.get('ProgramFiles', r'C:\Program Files')
    p = os.path.expanduser(padrao.replace('%PF%', pf))
    if '*' in p:
        achados = sorted(glob.glob(p))
        return achados[-1] if achados else None
    if os.sep not in p and '/' not in p:      # nome de comando (Linux)
        return shutil.which(p)
    if os.path.exists(p):
        return p
    alt = os.path.join(H, 'Applications', os.path.basename(p)) if p.startswith('/Applications/') else None
    return alt if alt and os.path.exists(alt) else None


def detectar_fatiadores(so=None):
    so = so or _det
    chave = {'mac': 'mac', 'windows': 'win'}.get(so, 'linux')
    res = {}
    for k, f in FATIADORES.items():
        achou = next((x for x in map(_expande, f.get(chave, [])) if x), None)
        res[k] = {'nome': f['nome'], 'cli': f['cli'], 'caminho': achou}
    return res


ORGANIZACOES = ('central', 'catalogo_downloads', 'catalogo')


def importar_ligado():
    """Há o que importar? (desligado no modo “Só catalogar” ou sem pastas)."""
    return CFG.get('organizacao') != 'catalogo' and bool(CFG.get('importar_de'))


def _carregar():
    salvo = {}
    if os.path.exists(CFG_P):
        try:
            salvo = json.load(open(CFG_P, encoding='utf-8'))
        except Exception:
            salvo = {}
    so = salvo.get('plataforma', 'auto')
    so = _det if so in ('', 'auto', None) else so
    base = padroes(so)
    cfg = {'plataforma': salvo.get('plataforma', 'auto'), 'so': so, 'porta': salvo.get('porta', 8765), **base,
           'biblioteca': salvo.get('biblioteca') or ''}   # pasta com os seus modelos (ex.: .../Modelos 3D)
    # fatiador que a pessoa usa (para "Abrir no fatiador"): um dos FATIADORES ou "personalizado" + caminho
    det = detectar_fatiadores(so)
    escolhido = salvo.get('fatiador') or next((k for k, v in det.items() if v['caminho']), 'snapmaker_orca')
    if escolhido == 'personalizado':
        caminho, nome = salvo.get('fatiador_caminho', ''), salvo.get('fatiador_nome') or os.path.splitext(os.path.basename(salvo.get('fatiador_caminho', '') or 'Fatiador'))[0]
    else:
        caminho, nome = (det.get(escolhido) or {}).get('caminho'), FATIADORES.get(escolhido, {}).get('nome', escolhido)
    cfg['fatiador'] = {'id': escolhido, 'nome': nome, 'caminho': caminho or '', 'auto': not salvo.get('fatiador')}
    for k in ('downloads', 'importar_de', 'backup_externo'):
        if salvo.get(k):
            cfg[k] = salvo[k]
    cfg['importar_opcoes'] = salvo.get('importar_opcoes') or {}   # modo por pasta, Lixeira/apagar, zips (importacoes.py)
    # organização (assistente /setup, passo 2, e Sistema › Importações):
    #   central            — biblioteca central: importa das pastas de importar_de para Pessoais (padrão, comportamento antigo)
    #   catalogo_downloads — cataloga a biblioteca onde está e importa só de Downloads (ou das pastas que a pessoa listar)
    #   catalogo           — só cataloga a biblioteca onde está: importar fica desligado (a lista salva fica guardada)
    org = salvo.get('organizacao')
    cfg['organizacao'] = org if org in ORGANIZACOES else 'central'
    if cfg['organizacao'] == 'catalogo':
        cfg['importar_de'] = []
    elif cfg['organizacao'] == 'catalogo_downloads' and not salvo.get('importar_de'):
        cfg['importar_de'] = base['importar_de'][:1]   # Downloads
    if salvo.get('perfil'):   # perfil de fatiamento escolhido (assistente / Painel › Tarefas › Perfil)
        cfg['perfil'] = salvo['perfil']
    for k, v in (salvo.get('apps') or {}).items():
        if v:
            cfg['apps'][k] = v
    if not os.path.exists(CFG_P):   # primeira vez: grava o modelo editável (valores vazios = padrão do sistema)
        salvar({'biblioteca': '', 'plataforma': 'auto', 'porta': 8765, 'fatiador': '', 'fatiador_caminho': '', 'fatiador_nome': '',
                'downloads': '', 'importar_de': [], 'backup_externo': '',
                'apps': {k: '' for k in base['apps']},
                '_ajuda': 'Deixe "" para usar o padrão do sistema. plataforma: auto | mac | windows | linux.'})
    return cfg


def salvar(dados):
    tmp = CFG_P + '.tmp'
    json.dump(dados, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    os.replace(tmp, CFG_P)


def bruto():
    """config.json como está no disco (para editar no navegador)."""
    _ = CFG  # garante que existe
    return json.load(open(CFG_P, encoding='utf-8'))


CFG = _carregar()
SO = CFG['so']
MAC, WIN = SO == 'mac', SO == 'windows'


def _exe_existe(p):
    return bool(p) and (os.path.isfile(p) or shutil.which(p) is not None)


def _exe_de(caminho):
    """Caminho executável de um fatiador: no Mac o .app vira o binário dentro de Contents/MacOS."""
    if caminho and caminho.endswith('.app') and os.path.isdir(caminho):
        pasta = os.path.join(caminho, 'Contents', 'MacOS')
        try:
            achados = sorted(f for f in os.listdir(pasta) if os.path.isfile(os.path.join(pasta, f)))
        except OSError:
            return ''
        return os.path.join(pasta, achados[0]) if achados else ''
    return caminho or ''


def achar_cli_fatiador():
    """Executável usado para FATIAR pela linha de comando. Devolve (caminho, origem); caminho '' se nada foi achado.
    1) apps.orca_cli (padrão: Snapmaker Orca), se existir; 2) o fatiador escolhido em Painel › Tarefas › Sistema;
    3) qualquer fatiador instalado que tenha linha de comando. Antes só valia o 1): quem usa OrcaSlicer ou Bambu Studio
    (ou instalou o Snapmaker Orca em outra pasta) tomava FileNotFoundError no meio do fatiamento."""
    cfg = CFG['apps'].get('orca_cli') or ''
    if _exe_existe(cfg):
        return cfg, 'config'
    f = CFG['fatiador']
    esc = _exe_de(f.get('caminho') or '')
    if esc and _exe_existe(esc) and (FATIADORES.get(f.get('id'), {}).get('cli', True)):
        return esc, f"fatiador escolhido: {f.get('nome')}"
    for k, v in detectar_fatiadores().items():
        exe = _exe_de(v['caminho'])
        if v['cli'] and exe and _exe_existe(exe):
            return exe, f"detectado: {v['nome']}"
    return '', f'esperado em {cfg or "?"}'


def dados(kit=None, *partes):
    """Pasta de dados do STL Navigator DENTRO da biblioteca (<biblioteca>/_stlnavigator): caches, logs,
    perfis gerados, histórico de tarefas. O código (repositório) fica limpo e pode ser atualizado à vontade."""
    base = os.path.join(kit or CFG.get('biblioteca') or os.path.join(AQUI, '..'), '_stlnavigator')
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, *partes)


def legado(kit, nome):
    """Arquivo da instalação antiga (<biblioteca>/_ferramentas/nome), se existir — só para leitura/migração."""
    p = os.path.join(kit or CFG.get('biblioteca') or '', '_ferramentas', nome)
    return p if os.path.exists(p) else None


def recarregar():
    global CFG, SO, MAC, WIN
    CFG = _carregar(); SO = CFG['so']; MAC, WIN = SO == 'mac', SO == 'windows'
    return CFG


def python_console(exe=None):
    """No Windows o servidor roda com pythonw.exe (sem janela). Para tarefas e terminal é preciso o python.exe
    (o pythonw não mostra nada e não espera terminar)."""
    exe = exe or sys.executable
    if WIN and os.path.basename(exe).lower() == 'pythonw.exe':
        alt = os.path.join(os.path.dirname(exe), 'python.exe')
        if os.path.exists(alt):
            return alt
    return exe


def venv_python():
    p = os.path.join(AQUI, '.venv', 'Scripts', 'python.exe') if WIN else os.path.join(AQUI, '.venv', 'bin', 'python')
    return p if os.path.exists(p) else python_console()


def baixa_prioridade(cmd, pesado=False):
    """Devolve (comando, kwargs do Popen) rodando com prioridade baixa no sistema atual."""
    if MAC:
        return (['taskpolicy', '-b', 'nice', '-n', '15'] if pesado else ['nice', '-n', '10']) + cmd, {}
    if WIN:
        return cmd, {'creationflags': 0x00000040 if pesado else 0x00004000}   # IDLE / BELOW_NORMAL_PRIORITY_CLASS
    return ['nice', '-n', '15' if pesado else '10'] + cmd, {}


def manter_acordado(cmd):
    if MAC:
        return ['caffeinate', '-i'] + cmd
    if not WIN and shutil.which('systemd-inhibit'):
        return ['systemd-inhibit', '--what=sleep', '--why=STL Navigator'] + cmd
    return cmd   # Windows: ajuste "Suspender" nas opções de energia


def popen_kw(base_kw=None):
    """kwargs do Popen = prioridade (base_kw, de baixa_prioridade) + grupo próprio de processos.
    No Windows as duas coisas são a mesma opção (creationflags): combina os bits num valor só."""
    kw = dict(base_kw or {})
    ns = nova_sessao()
    if 'creationflags' in ns:   # + CREATE_NO_WINDOW: tarefa em segundo plano sem janela preta
        kw['creationflags'] = kw.get('creationflags', 0) | ns['creationflags'] | 0x08000000
    else:
        kw.update(ns)
    return kw


def encerrar_grupo(pid, forte=True):
    """Encerra o processo e os filhos dele (grupo próprio). Windows: taskkill /T; Mac/Linux: killpg."""
    import signal
    if WIN:
        subprocess.run(['taskkill', '/T', '/F', '/PID', str(pid)], capture_output=True)
    else:
        try:
            os.killpg(pid, signal.SIGKILL if forte else signal.SIGTERM)
        except ProcessLookupError:
            pass


def nova_sessao():
    """kwargs para o processo filho ficar num grupo próprio (dá para parar só ele)."""
    return {'creationflags': 0x00000200} if WIN else {'start_new_session': True}   # CREATE_NEW_PROCESS_GROUP


def abrir_no_fatiador(arquivo):
    """Abre o arquivo no fatiador escolhido em config.json (Painel › Tarefas › Sistema)."""
    f = CFG['fatiador']
    # escolhido à mão e não instalado: avisa (nunca abre outro programa no lugar); no automático usa o padrão do sistema
    app = f['caminho'] or (CFG['apps'].get('orca_app') if f.get('auto') else '')
    if f['caminho'] and not (os.path.exists(f['caminho']) or shutil.which(f['caminho'])):
        app = ''
    if not app:
        raise FileNotFoundError(f"{f['nome']} não encontrado; informe o caminho em Painel › Tarefas › Sistema")
    return subprocess.Popen(_cmd_abrir(app, arquivo, _eh_orca(f.get('id'), app)))


def _eh_orca(fid, app):
    """Fatiadores que aceitam --no-single-instance (com o programa já aberto, abre outra janela em vez de ignorar o arquivo).
    Conferido no código-fonte (12/2026): Snapmaker Orca pula a opção no leitor da linha de comando e PrusaSlicer a
    declara. OrcaSlicer, Bambu Studio, Creality Print, ElegooSlicer e Anycubic Slicer Next recusam a opção
    ("Invalid option") e não abririam; Cura só tem --single-instance. Esses seguem sem a opção."""
    nome = os.path.basename(str(app)).lower().replace(' ', '').replace('_', '').replace('-', '')
    return fid in ('snapmaker_orca', 'prusaslicer', 'orca') or 'snapmakerorca' in nome or 'prusaslicer' in nome


def _cmd_abrir(app, arquivo, orca=False):
    if MAC:   # -n: nova instância mesmo com o app aberto (o arquivo vai para ela)
        return ['open', '-n', '-a', app, arquivo, '--args', '--no-single-instance'] if orca else ['open', '-a', app, arquivo]
    return [app, '--no-single-instance', arquivo] if orca else [app, arquivo]


def abrir_com(app_chave, arquivo):
    app = CFG['apps'].get(app_chave + '_app') or CFG['apps'].get(app_chave)
    return subprocess.Popen(_cmd_abrir(app, arquivo, _eh_orca(app_chave, app)))


def revelar(caminho):
    if os.environ.get('STLNAV_TESTE') == '1':   # testes: não abre Finder/Explorer
        print('[teste] revelar', caminho, flush=True); return None
    if MAC:
        return subprocess.run(['open', '-R', caminho] if os.path.isfile(caminho) else ['open', caminho])
    if WIN:
        return subprocess.run(['explorer', '/select,', caminho] if os.path.isfile(caminho) else ['explorer', caminho])
    return subprocess.run(['xdg-open', caminho if os.path.isdir(caminho) else os.path.dirname(caminho)])


def tar_bin():
    """bsdtar lê ZIP/RAR/7Z (macOS: bsdtar; Windows 10+: tar.exe é bsdtar; Linux: bsdtar do libarchive)."""
    return shutil.which('bsdtar') or (shutil.which('tar') if WIN else None) or 'bsdtar'


def extrair_membro(arquivo, membro, timeout=300):
    if arquivo.lower().endswith('.zip'):
        with zipfile.ZipFile(arquivo) as z:
            return z.read(membro)
    r = subprocess.run([tar_bin(), '-xOf', arquivo, membro], capture_output=True, timeout=timeout)
    if r.returncode or not r.stdout:
        raise KeyError(membro)
    return r.stdout


def imagem_jpeg(src, out, lado=480, qualidade=80):
    """Converte/reduz imagem para JPEG. Mac: sips (nativo). Outros: Pillow (pip install pillow)."""
    if MAC:
        return subprocess.run(['sips', '-s', 'format', 'jpeg', '-s', 'formatOptions', str(qualidade), '-Z', str(lado), src, '--out', out],
                              capture_output=True).returncode == 0 and os.path.exists(out)
    try:
        from PIL import Image
        im = Image.open(src); im.thumbnail((lado, lado)); im.convert('RGB').save(out, 'JPEG', quality=qualidade)
        return True
    except Exception:
        return False


def abrir_terminal(nome, linhas_cmd, pasta):
    """Cria um script e abre numa janela própria do terminal. Devolve o caminho do script."""
    os.makedirs(pasta, exist_ok=True)
    if WIN:
        f = os.path.join(pasta, nome + '.bat')
        open(f, 'w', encoding='utf-8').write('@echo off\r\nchcp 65001 >nul\r\ncd /d "%s"\r\n%s\r\necho.\r\npause\r\n' % (AQUI, '\r\n'.join(linhas_cmd)))
        subprocess.Popen(['cmd', '/c', 'start', '', 'cmd', '/k', f])
        return f
    f = os.path.join(pasta, nome + ('.command' if MAC else '.sh'))
    open(f, 'w', encoding='utf-8').write('#!/bin/bash\n# Gerado pelo STL Navigator. Pode rodar de novo com duplo clique.\n'
                                         'cd "%s" || exit 1\n%s\necho; read -n1 -p "Terminou. Tecle algo para fechar…"\n' % (AQUI, '\n'.join(linhas_cmd)))
    os.chmod(f, 0o755)
    if MAC:
        subprocess.Popen(['open', '-a', 'Terminal', f])
    else:
        term = shutil.which('x-terminal-emulator') or shutil.which('gnome-terminal') or 'xterm'
        subprocess.Popen([term, '-e', f])
    return f
