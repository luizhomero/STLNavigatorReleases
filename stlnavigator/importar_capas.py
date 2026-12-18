"""Importar capas dos projetos originais: leva a foto do designer que o 3MF traz (Auxiliaries/) para a capa do card e para a
galeria do modelo. Roda em segundo plano pelo Painel › Tarefas, um modelo por vez, e é retomável (o que já foi tratado não entra
de novo: a capa vira 'foto3mf' e as fotos já estão na galeria).

    python importar_capas.py <biblioteca>              executa a passada
    python importar_capas.py <biblioteca> --resumo     só conta (JSON na última linha); não grava nada
    python importar_capas.py <biblioteca> --desfazer   desfaz a última passada (capas e fotos que ela trouxe)

Opções (caixas do painel) em <biblioteca>/_stlnavigator/importar_capas_opcoes.json; regras em capas_lote.py.
Nunca abre o 3MF em app nenhum: só lê a lista de nomes e os bytes das imagens. Nunca troca capa escolhida por você.
"""
import json, os, re, sys, tempfile, time, uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plataforma as P
import galeria as G
import capas as C
import fotos3mf as F
import capas_lote as L
from cache_inventario import CacheInventario

MAX_3MF_ZIP = 400 * 1024 * 1024    # 3MF dentro de .zip é lido inteiro na memória: acima disto, pula
LADO_CAPA = 800


class Pasta:
    """Caminhos de dados de uma biblioteca (os mesmos do servidor: <biblioteca>/_meus_dados e _stlnavigator)."""
    def __init__(self, kit):
        self.kit = os.path.realpath(kit)
        self.meus = os.path.join(self.kit, '_meus_dados')
        self.capas = C.Capas(os.path.join(self.meus, 'capas'))
        self.gal = G.Galeria(os.path.join(self.meus, 'fotos'))
        self.opcoes = P.dados(self.kit, 'importar_capas_opcoes.json')
        self.log = P.dados(self.kit, 'logs', 'importar_capas.jsonl')
        self.tmp = P.dados(self.kit, '.tmp_importar_capas')
        self.cache_inv = P.dados(self.kit, 'cache_capas_inventario.json')   # acelera a contagem: ver cache_inventario.py

    def ler_opcoes(self):
        try:
            return L.limpar_opcoes(json.load(open(self.opcoes, encoding='utf-8')))
        except (OSError, ValueError):
            return L.limpar_opcoes(None)


def _js(caminho, prefixo):
    """Lê um .js de dados do navegador (`window.X=<json>;`)."""
    try:
        t = open(caminho, encoding='utf-8').read().strip()
    except OSError:
        return None
    if not t.startswith(prefixo):
        return None
    try:
        return json.loads(t[len(prefixo):].rstrip(';').strip())
    except ValueError:
        return None


def itens_da_biblioteca(pasta):
    """[{id, titulo, dir, th, imgs, alvo}] dos modelos que têm um 3MF utilizável (solto ou dentro de .zip)."""
    kit = _js(os.path.join(pasta.kit, 'Navegador', 'data.js'), 'window.KIT=') or {}
    arq = _js(os.path.join(pasta.kit, 'Navegador', 'compactados.js'), 'window.KIT_ARQ=') or {}
    r = []
    for it in kit.get('itens') or []:
        if not isinstance(it, dict) or not it.get('id'):
            continue
        alvo = L.alvo_3mf(it.get('f'), arq.get(it.get('dir')), it.get('dir') or '')
        if alvo:
            r.append({'id': str(it['id']), 'titulo': str(it.get('t') or it['id']), 'th': it.get('th'), 'imgs': it.get('imgs') or [], 'alvo': alvo})
    return r


def ler_3mf(pasta, alvo):
    """Bytes do 3MF (solto: o caminho; dentro de .zip: o membro). Nunca fora da biblioteca."""
    p = os.path.realpath(os.path.join(pasta.kit, alvo['p']))
    if not p.startswith(pasta.kit + os.sep) or not os.path.isfile(p):
        raise FileNotFoundError(alvo['p'])
    if not alvo['m']:
        return p                       # fotos3mf lê o zip direto do disco, sem carregar o arquivo inteiro
    import zipfile
    with zipfile.ZipFile(p) as z:
        if z.getinfo(alvo['m']).file_size > MAX_3MF_ZIP:
            raise ValueError('3MF grande demais dentro do .zip')
    return P.extrair_membro(p, alvo['m'])


def _assinatura(pasta, alvo):
    """[tamanho, data] do arquivo que contém o 3MF (o .3mf ou o .zip), ou None se não dá para usar o cache."""
    p = os.path.realpath(os.path.join(pasta.kit, alvo['p']))
    if not p.startswith(pasta.kit + os.sep):
        return None
    try:
        st = os.stat(p)
    except OSError:
        return None
    return [st.st_size, st.st_mtime_ns]


def avaliar_item(pasta, it, opcoes, cache=None):
    """Lê o estado do modelo e pergunta às regras. -> {**it, 'estado', 'total', 'novas', 'mb', 'decisao'} (ou 'erro').
    Com `cache` (CacheInventario), o 3MF só é aberto se for novo ou tiver mudado; o que depende da galeria e das opções é refeito sempre."""
    try:
        alvo = it['alvo']
        ler = lambda: F.inventario(ler_3mf(pasta, alvo), com_capa=True)
        inv = cache.obter(f"{alvo['p']}::{alvo['m'] or ''}", _assinatura(pasta, alvo), ler) if cache is not None else ler()
        ja = {x['h'] for x in pasta.gal.listar(it['id'])['fotos']}
        av = F.avaliar_inventario(inv, ja, opcoes['perfil'])
        tem_capa, bytes_capa = inv['capa'] is not None, inv['capa'] or 0
    except Exception as e:                                                  # 3MF ilegível, zip quebrado, grande demais…
        return {**it, 'erro': f'{type(e).__name__}: {e}'[:200]}
    estado = L.estado_capa(pasta.capas.origem(it['id']), bool(it['th']), bool(it['imgs']))
    dec = L.decidir(estado, av['total'], av['novas'], tem_capa, opcoes)
    return {**it, 'estado': estado, 'total': av['total'], 'novas': av['novas'], 'decisao': dec, 'bytes': bytes_capa}


def resumo(pasta, opcoes=None):
    """O que a passada faria agora, sem gravar nada."""
    opcoes = L.limpar_opcoes(opcoes) if opcoes is not None else pasta.ler_opcoes()
    itens = itens_da_biblioteca(pasta)
    cache = CacheInventario(pasta.cache_inv)
    av = [avaliar_item(pasta, it, opcoes, cache) for it in itens]
    cache.salvar()
    ok = [a for a in av if 'erro' not in a]
    r = L.somar(a['decisao'] for a in ok)
    r.update({'modelos_3mf': len(itens), 'sem_foto': sum(1 for a in ok if a['total'] == 0), 'erros': len(av) - len(ok), 'opcoes': opcoes,
              'fotos_novas': sum(a['novas'] for a in ok if a['decisao']['importar']), 'capas_trocar': sum(1 for a in ok if a['decisao']['trocar_capa']),
              'bytes': sum(a['bytes'] for a in ok if a['decisao']['trocar_capa']),
              'antigas': sum(1 for a in ok if a['estado'] == 'antiga' and a['bytes'])})   # capas de antes do registro que a opção "capa antiga" trocaria
    return r


def _jpeg_capa(pasta, dados, nome):
    """Imagem do 3MF -> JPEG de até 800 px no lado maior, sem cortar (sips no Mac, Pillow nos outros)."""
    os.makedirs(pasta.tmp, exist_ok=True)
    ext = os.path.splitext(nome)[1].lower()    # o nome vem de fotos3mf: sempre termina em .jpg/.png/.webp
    src = os.path.join(pasta.tmp, uuid.uuid4().hex + ext); dst = os.path.join(pasta.tmp, uuid.uuid4().hex + '.jpg')
    try:
        with open(src, 'wb') as fh:
            fh.write(dados)
        if not P.imagem_jpeg(src, dst, LADO_CAPA, 85):
            raise RuntimeError('não consegui converter a imagem (sem sips/Pillow)')
        return open(dst, 'rb').read()
    finally:
        for f in (src, dst):
            try:
                os.remove(f)
            except OSError:
                pass


def tratar(pasta, a, opcoes, rec):
    """Aplica a decisão de um modelo e vai anotando em `rec` ({capa, fotos}) o que mudou, para o registro (e o desfazer) valer
    mesmo se algo falhar no meio. A conversão da capa vem primeiro: se ela falhar, nada foi mexido."""
    d = a['decisao']
    origem = ler_3mf(pasta, a['alvo'])                 # lido de novo aqui: não segura 3MF de dentro de .zip na memória entre os modelos
    capa = None
    if d['trocar_capa']:
        nome, dados = F.capa_3mf(origem, so_auxiliar=True)
        capa = (nome, dados, _jpeg_capa(pasta, dados, nome))
    if d['importar']:
        r = F.importar(pasta.gal, a['id'], origem, opcoes['perfil'])
        rec['fotos'] = r['adicionadas']
    if capa:
        pasta.capas.salvar(a['id'], capa[2], 'foto3mf')
        rec['capa'] = True
        if opcoes['fotos_extras']:                    # a foto da capa também fica marcada na galeria
            try:
                e, novo = pasta.gal.adicionar(a['id'], capa[1], '3mf', capa[0].rsplit('/', 1)[-1])
                if novo:
                    rec['fotos'].append(e['f'])
                pasta.gal.definir_capa(a['id'], e['f'])
            except G.GaleriaErro:
                pass
    return rec


def _gravar_log(pasta, linha):
    os.makedirs(os.path.dirname(pasta.log), exist_ok=True)
    with open(pasta.log, 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(linha, ensure_ascii=False) + '\n')


def _lin(msg):
    linha = time.strftime('%d/%m %H:%M:%S ') + msg
    print(linha, flush=True)


def passada(pasta, opcoes=None, parar=lambda: False):
    """Uma passada em lote. Devolve o resultado {capas, fotos, sem_foto, erros, run}. Retomável: o que já foi tratado não volta."""
    opcoes = L.limpar_opcoes(opcoes) if opcoes is not None else pasta.ler_opcoes()
    run = time.strftime('%Y%m%d-%H%M%S')
    itens = itens_da_biblioteca(pasta)
    _lin(f'Importar capas: {len(itens)} modelos com 3MF; opções: ' + ', '.join(k for k, v in opcoes.items() if v))
    _gravar_log(pasta, {'tipo': 'passada', 'run': run, 'em': time.strftime('%Y-%m-%dT%H:%M:%S'), 'opcoes': opcoes})
    res = {'capas': 0, 'fotos': 0, 'sem_foto': 0, 'erros': 0, 'run': run}
    fila = []
    cache = CacheInventario(pasta.cache_inv)
    completo = True
    for it in itens:                                   # a leitura de cada 3MF é rápida (só o índice do zip + as fotos)
        if parar():
            completo = False
            break
        a = avaliar_item(pasta, it, opcoes, cache)
        if 'erro' in a:
            res['erros'] += 1
            _gravar_log(pasta, {'tipo': 'item', 'run': run, 'id': it['id'], 'erro': a['erro']})
            continue
        if a['total'] == 0:
            res['sem_foto'] += 1
        elif a['decisao']['trocar_capa'] or a['decisao']['importar']:
            fila.append(a)
    cache.salvar(completo)
    for n, a in enumerate(fila, 1):
        if parar():
            _lin('Parado; o que falta fica para a próxima passada.')
            break
        _lin(f'[{n}/{len(fila)}] {a["titulo"][:80]}')
        rec = {'id': a['id'], 'titulo': a['titulo'], 'capa': False, 'fotos': [], 'estado': a['estado']}
        try:
            tratar(pasta, a, opcoes, rec)
        except Exception as e:
            res['erros'] += 1
            rec['erro'] = f'{type(e).__name__}: {e}'[:200]      # o que mudou antes da falha continua registrado (e dá para desfazer)
        res['capas'] += int(rec['capa']); res['fotos'] += len(rec['fotos'])
        _gravar_log(pasta, {'tipo': 'item', 'run': run, **rec})
    _lin(L.texto_resultado(res))
    return res


def ultima_passada(pasta):
    """(run, [registros dos itens]) da última passada que MUDOU alguma coisa e ainda não foi desfeita, ou (None, []).
    Passada que não tinha nada a fazer não conta (senão ela esconderia a anterior)."""
    try:
        linhas = [json.loads(x) for x in open(pasta.log, encoding='utf-8') if x.strip()]
    except (OSError, ValueError):
        return None, []
    desfeitas = {x.get('run') for x in linhas if x.get('tipo') == 'desfeita'}
    mudou = {}
    for x in linhas:
        if x.get('tipo') == 'item' and (x.get('capa') or x.get('fotos')):     # mesmo com erro depois: o que mudou antes vale
            mudou.setdefault(x.get('run'), []).append(x)
    runs = [r for r in mudou if r not in desfeitas]
    return (runs[-1], mudou[runs[-1]]) if runs else (None, [])


def desfazer(pasta):
    """Volta capas e fotos da última passada. Capa que você trocou depois (origem diferente de foto3mf) fica como está."""
    run, itens = ultima_passada(pasta)
    if not run:
        _lin('Nada a desfazer.')
        return {'capas': 0, 'fotos': 0, 'mantidas': 0, 'run': None}
    res = {'capas': 0, 'fotos': 0, 'mantidas': 0, 'run': run}
    for i, rec in enumerate(itens, 1):
        _lin(f'[{i}/{len(itens)}] {str(rec.get("titulo") or rec["id"])[:80]}')
        if rec.get('capa'):
            if pasta.capas.origem(rec['id']) == 'foto3mf':
                res['capas'] += int(pasta.capas.reverter(rec['id']))
            else:
                res['mantidas'] += 1
        for f in rec.get('fotos') or []:
            try:
                res['fotos'] += int(pasta.gal.remover(rec['id'], f))
            except (G.GaleriaErro, KeyError, OSError):
                pass
    _gravar_log(pasta, {'tipo': 'desfeita', 'run': run, 'em': time.strftime('%Y-%m-%dT%H:%M:%S'), **{k: res[k] for k in ('capas', 'fotos', 'mantidas')}})
    _lin(f'{res["capas"]} capas e {res["fotos"]} fotos desfeitas' + (f'; {res["mantidas"]} capas que você trocou depois ficaram como estão' if res['mantidas'] else ''))
    return res


def main(argv):
    if len(argv) < 2 or not os.path.isdir(argv[1]):
        sys.exit('uso: importar_capas.py <biblioteca> [--resumo | --desfazer]')
    pasta = Pasta(argv[1])
    if '--resumo' in argv:
        print(json.dumps(resumo(pasta), ensure_ascii=False))
    elif '--desfazer' in argv:
        desfazer(pasta)
    else:
        passada(pasta)


if __name__ == '__main__':
    main(sys.argv)
