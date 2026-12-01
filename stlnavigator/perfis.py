"""Presets dos fatiadores da família Orca (Snapmaker Orca, OrcaSlicer, Bambu Studio…): listar e gerar perfis completos.

- Listar: fabricantes → máquinas → processos e filamentos compatíveis (presets do sistema + os seus, do usuário).
- Gerar: resolve a cadeia "inherits" e grava perfis "achatados" em <biblioteca>/_stlnavigator/perfis_u1/, que a CLI usa
  no cálculo automático (fatiar_u1.py). Qual perfil usar fica em config.json › "perfil".

Uso pela linha de comando:
  python3 perfis.py listar [fatiador] [fabricante] [máquina]
  python3 perfis.py gerar          (usa config.json › perfil)
"""
import glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plataforma as P

AQUI = os.path.dirname(os.path.abspath(__file__))
def saida():
    """<biblioteca>/_stlnavigator/perfis_u1 (calculado na hora: a biblioteca pode ter acabado de ser configurada)."""
    return P.dados(None, 'perfis_u1')
PADRAO = {'fatiador': 'snapmaker_orca', 'fabricante': 'Snapmaker', 'maquina': 'Snapmaker U1 (0.4 nozzle)',
          'processo': '0.20mm Standard @Snapmaker U1 (0.4 nozzle)', 'filamentos': ['Generic PLA']}
# onde cada fatiador guarda os perfis: (pasta "profiles" dentro do programa, pasta do usuário)
LOCAIS = {
    'snapmaker_orca': {'mac': ('Contents/Resources/profiles', '~/Library/Application Support/Snapmaker_Orca/user/default'),
                       'win': ('resources/profiles', '%APPDATA%/Snapmaker_Orca/user/default'), 'linux': ('', '~/.config/Snapmaker_Orca/user/default')},
    'orcaslicer': {'mac': ('Contents/Resources/profiles', '~/Library/Application Support/OrcaSlicer/user/default'),
                   'win': ('resources/profiles', '%APPDATA%/OrcaSlicer/user/default'), 'linux': ('', '~/.config/OrcaSlicer/user/default')},
    'bambu_studio': {'mac': ('Contents/Resources/profiles', '~/Library/Application Support/BambuStudio/user/*'),
                     'win': ('resources/profiles', '%APPDATA%/BambuStudio/user/*'), 'linux': ('', '~/.config/BambuStudio/user/*')},
    'elegoo_slicer': {'mac': ('Contents/Resources/profiles', '~/Library/Application Support/ElegooSlicer/user/default'),
                      'win': ('resources/profiles', '%APPDATA%/ElegooSlicer/user/default'), 'linux': ('', '')},
    'creality_print': {'mac': ('Contents/Resources/profiles', '~/Library/Application Support/Creality/Creality Print/*/user/*'),
                       'win': ('resources/profiles', '%APPDATA%/Creality/Creality Print/*/user/*'), 'linux': ('', '')},
    'anycubic_next': {'mac': ('Contents/Resources/profiles', '~/Library/Application Support/AnycubicSlicerNext/user/default'),
                      'win': ('resources/profiles', '%APPDATA%/AnycubicSlicerNext/user/default'), 'linux': ('', '')},
}
TIPOS = {'machine': 'maquinas', 'process': 'processos', 'filament': 'filamentos'}


def _ler(p):
    try:
        return json.load(open(p, encoding='utf-8-sig'))
    except Exception:
        return {}


def pastas(fid):
    """(pasta de perfis do programa, [pastas do usuário]) do fatiador instalado; None se não houver."""
    if fid not in LOCAIS:
        return None, []
    det = P.detectar_fatiadores(P.SO).get(fid) or {}
    inst = det.get('caminho')
    so = {'mac': 'mac', 'windows': 'win'}.get(P.SO, 'linux')
    rel, usr = LOCAIS[fid][so]
    app = None
    if inst:
        base = inst if P.MAC else os.path.dirname(inst)
        app = os.path.join(base, rel) if rel else None
        if app and not os.path.isdir(app):
            app = None
    if fid == 'snapmaker_orca' and P.CFG['apps'].get('orca_perfis_app') and os.path.isdir(P.CFG['apps']['orca_perfis_app']):
        app = P.CFG['apps']['orca_perfis_app']
    usr = os.path.expanduser(usr.replace('%APPDATA%', os.environ.get('APPDATA', ''))) if usr else ''
    usuarios = [u for u in glob.glob(usr) if os.path.isdir(u)] if usr else []
    if fid == 'snapmaker_orca' and P.CFG['apps'].get('orca_perfis_usuario') and os.path.isdir(P.CFG['apps']['orca_perfis_usuario']):
        usuarios = [P.CFG['apps']['orca_perfis_usuario']]
    return app, usuarios


def fabricantes(fid):
    app, _ = pastas(fid)
    if not app:
        return []
    res = []
    for f in sorted(glob.glob(os.path.join(app, '*.json'))):
        d = _ler(f); nome = os.path.splitext(os.path.basename(f))[0]
        if nome == 'OrcaFilamentLibrary' or not d.get('machine_list'):
            continue
        res.append(nome)
    return res


def _vendor(app, fab):
    d = _ler(os.path.join(app, fab + '.json'))
    out = {}
    for t, chave in (('machine', 'machine_list'), ('process', 'process_list'), ('filament', 'filament_list')):
        for x in d.get(chave, []):
            j = _ler(os.path.join(app, fab, x['sub_path']))
            if j.get('name'):
                out.setdefault(t, []).append(j)
    return out


def _usuario(usuarios):
    out = {}
    for u in usuarios:
        for t in TIPOS:
            for p in glob.glob(os.path.join(u, t, '*.json')):
                j = _ler(p)
                if j.get('name'):
                    j['_usuario'] = True; out.setdefault(t, []).append(j)
    return out


def listar(fid, fab=None, maquina=None):
    """Presets visíveis (instantiation=true ou do usuário). Com "maquina", processos e filamentos compatíveis."""
    app, usuarios = pastas(fid)
    res = {'fatiador': fid, 'perfis_app': app, 'perfis_usuario': usuarios, 'fabricantes': fabricantes(fid),
           'maquinas': [], 'processos': [], 'filamentos': []}
    if not app or not fab:
        return res
    v = _vendor(app, fab); u = _usuario(usuarios)
    def visivel(j):
        return j.get('_usuario') or str(j.get('instantiation', 'true')).lower() == 'true'
    def compat(j):
        if not maquina:
            return True
        cp = j.get('compatible_printers')
        if j.get('_usuario'):
            return not cp or maquina in cp or True   # presets do usuário: sempre oferece (você escolhe)
        return not cp or maquina in cp
    for t, chave in TIPOS.items():
        itens = [j for j in u.get(t, []) + v.get(t, []) if visivel(j) and (t == 'machine' or compat(j))]
        vistos = set()
        for j in itens:
            if j['name'] in vistos:
                continue
            vistos.add(j['name'])
            if t == 'machine':
                pai = next((x for x in v.get('machine', []) if x['name'] == j.get('inherits')), {})
                bico = (j.get('nozzle_diameter') or pai.get('nozzle_diameter') or [''])
                res[chave].append({'nome': j['name'], 'usuario': bool(j.get('_usuario')), 'herda': j.get('inherits'),
                                   'impressora': j.get('printer_model') or pai.get('printer_model') or j['name'].split(' (')[0],
                                   'bico': (bico[0] if isinstance(bico, list) else bico) or ''})
                continue
            res[chave].append({'nome': j['name'], 'usuario': bool(j.get('_usuario')),
                               'tipo': j.get('filament_type', [None])[0] if isinstance(j.get('filament_type'), list) else j.get('filament_type'),
                               'herda': j.get('inherits')})
    return res


def _indice(app, fab, usuarios):
    idx = {}
    bases = [os.path.join(app, 'OrcaFilamentLibrary'), os.path.join(app, fab)] + list(usuarios)  # usuário prevalece
    for tipo in TIPOS:
        for base in bases:
            for p in glob.glob(os.path.join(base, tipo, '**', '*.json'), recursive=True):
                d = _ler(p)
                if 'name' in d:
                    idx[(tipo, d['name'])] = d
    return idx


def gerar(perfil=None):
    """Achata máquina/processo/filamentos do perfil escolhido em <biblioteca>/_stlnavigator/perfis_u1/."""
    pf = {**PADRAO, **(perfil or P.CFG.get('perfil') or {})}
    app, usuarios = pastas(pf['fatiador'])
    if not app:
        raise SystemExit(f"Perfis do fatiador “{pf['fatiador']}” não encontrados neste computador.")
    idx = _indice(app, pf['fabricante'], usuarios)
    ren = {}
    for (t, n), d in list(idx.items()):
        if d.get('renamed_from'):
            ren[(t, d['renamed_from'])] = n

    def achar(tipo, nome):
        for cand in (nome, ren.get((tipo, nome)), nome + ' @System'):
            if cand and (tipo, cand) in idx:
                return cand
        # nome genérico ("Generic PLA") e o fatiador só tem a versão da impressora ("Generic PLA @U1 0.4 nozzle")
        parecidos = sorted(n for (t, n) in idx if t == tipo and n.lower().startswith(nome.lower() + ' @'))
        if parecidos:
            return parecidos[0]
        raise SystemExit(f'perfil não encontrado: {tipo}/{nome}')

    def resolver(tipo, nome, cadeia=()):
        nome = achar(tipo, nome)
        d = idx[(tipo, nome)]
        if nome in cadeia:
            raise SystemExit(f'herança circular em {tipo}/{nome}')
        base = resolver(tipo, d['inherits'], cadeia + (nome,)) if d.get('inherits') else {}
        r = dict(base); r.update(d); r.pop('inherits', None)
        r.pop('wipe_tower_filament', None)   # derruba a CLI do Snapmaker Orca 01.10.01.50 (segfault ao carregar)
        return r

    def salvar(arq, d, tipo, versao):
        d['from'] = 'system' if tipo != 'filament' else 'User'
        if not d.get('version'):
            d['version'] = versao
        chave = {'machine': 'printer_settings_id', 'process': 'print_settings_id'}.get(tipo)
        if chave:
            d[chave] = d['name']
        else:
            d['filament_settings_id'] = [d['name']]
        json.dump(d, open(os.path.join(saida(), arq), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    OUT = saida()
    os.makedirs(OUT, exist_ok=True)
    for f in glob.glob(os.path.join(OUT, '*.json')):   # tira filamentos de um perfil anterior
        os.remove(f)
    m = resolver('machine', pf['maquina']); versao = m.get('version', '2.2.0.4')
    salvar('maquina.json', m, 'machine', versao)
    salvar('processo.json', resolver('process', pf['processo']), 'process', versao)
    for f in pf['filamentos']:
        fd = resolver('filament', f); fd['compatible_printers'] = []   # evita recusa por compatibilidade
        salvar(f.replace('/', '-') + '.json', fd, 'filament', versao)
    json.dump(pf, open(os.path.join(OUT, '_perfil.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return pf


if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == 'listar':
        r = listar(*(a[1:4] + [None] * (3 - len(a[1:4]))) if len(a) > 1 else ('snapmaker_orca',))
        print(json.dumps({k: (v if not isinstance(v, list) or len(v) < 40 else v[:40] + ['…']) for k, v in r.items()}, ensure_ascii=False, indent=1))
    else:
        pf = gerar()
        print('ok:', pf['maquina'], '|', pf['processo'], '|', ', '.join(pf['filamentos']), '->', saida())
