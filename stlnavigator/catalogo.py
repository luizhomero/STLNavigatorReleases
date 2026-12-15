"""Cadastros dos geradores (hoje: telefones da capa de celular) e a busca de medidas pelo Gemini.

- Itens embutidos: geradores/<id>/<arquivo> (no repositório, só leitura; dados públicos com a fonte).
- Itens do usuário: <biblioteca>/_stlnavigator/geradores/<id>/<arquivo> (salvar, duplicar, aprovar, apagar).
  Um item do usuário com o mesmo id de um embutido não é aceito: "duplicar" cria outro id.
- Cada valor é conferido contra o campo do gerador.json (tipo e limites). Cada valor tem uma origem:
  oficial (fabricante ou ficha técnica), medido (paquímetro / capa testada) ou estimado.
- "🔎 Buscar medidas" pergunta ao Gemini (com a busca do Google) e só SUGERE: nada é gravado até o usuário salvar.
  Envia só o nome do aparelho. Usa a chave do cofre do sistema (segredos.py) e conta no limite diário da IA (traduzir.py).
"""
import json, os, re, threading, time, urllib.error, urllib.request

import plataforma as P
import segredos as SEG
import traduzir as TR

import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'geradores'))
import esquema as ESQ   # noqa: E402

ORIGENS = ('oficial', 'medido', 'estimado')
RE_ID = re.compile(r'^[a-z0-9][a-z0-9-]{1,59}$')
_trava = threading.Lock()
CUSTO_BUSCA = 10          # "nomes" contados no limite diário da IA por busca (uma busca é um pedido grande)


def _def(gid):
    esq = ESQ.carregar(gid)
    c = esq.get('catalogo')
    if not c:
        raise ESQ.ErroParametro('este gerador não tem cadastro')
    return esq, c


def _p_usuario(kit, gid, c):
    return os.path.join(P.dados(kit, 'geradores'), gid, c['arquivo'])


def _ler(p):
    try:
        with open(p, encoding='utf-8') as fh:
            d = json.load(fh)
        if not isinstance(d, dict):
            return []
        itens = d.get('itens') or d.get('telefones') or []
        return [i for i in itens if isinstance(i, dict)]
    except (OSError, ValueError):
        return []


def listar(kit, gid):
    esq, c = _def(gid)
    emb = _ler(os.path.join(ESQ.AQUI, gid, c['arquivo']))
    usu = _ler(_p_usuario(kit, gid, c))
    ids = {i.get('id') for i in emb}
    out = [dict(i, embutido=True) for i in emb] + [dict(i, embutido=False) for i in usu if i.get('id') not in ids]
    return {'itens': sorted(out, key=lambda i: (str(i.get('marca', '')).lower(), str(i.get('nome', '')).lower())),
            'campos': c['campos'], 'padrao': c.get('padrao', '')}


def _texto(v, n, rotulo):
    if v is None:
        return ''
    if not isinstance(v, str) or len(v) > n:
        raise ESQ.ErroParametro(f'{rotulo}: texto inválido (até {n} letras)')
    return re.sub(r'[\x00-\x1f]+', ' ', v).strip()


def conferir_item(esq, c, item):
    """Item limpo e conferido. Só as chaves conhecidas; valores pelo esquema do gerador."""
    if not isinstance(item, dict):
        raise ESQ.ErroParametro('item inválido')
    iid = str(item.get('id') or '')
    if not RE_ID.match(iid):
        raise ESQ.ErroParametro('id inválido (use letras minúsculas, números e hífen)')
    nome = _texto(item.get('nome'), 80, 'Nome')
    if not nome:
        raise ESQ.ErroParametro('dê um nome ao aparelho')
    vals = item.get('valores') or {}
    if not isinstance(vals, dict):
        raise ESQ.ErroParametro('valores inválidos')
    if item.get('cam_ressalto') is not None and 'cam_ressalto' in c['campos'] and 'cam_ressalto' not in vals:
        vals = dict(vals, cam_ressalto=item['cam_ressalto'])   # formato antigo: fora de "valores"
    campos = {f['id']: f for f in ESQ.campos(esq) if f['id'] in c['campos']}
    desconhecidos = [k for k in vals if k not in campos]
    if desconhecidos:
        raise ESQ.ErroParametro(f'campo que não é do cadastro: {desconhecidos[0]}')
    # valida só os valores enviados (o resto do esquema fica no padrão, só para o validar não reclamar)
    conferidos = ESQ.validar({'grupos': [{'campos': [campos[k] for k in vals]}]}, vals)
    origens = item.get('origens') or {}
    if not isinstance(origens, dict) or any(k not in conferidos or o not in ORIGENS for k, o in origens.items()):
        raise ESQ.ErroParametro('origem inválida (oficial, medido ou estimado, só para campos com valor)')
    fontes = item.get('fontes') or []
    if not isinstance(fontes, list) or len(fontes) > 8:
        raise ESQ.ErroParametro('fontes: no máximo 8')
    fontes = [_texto(f, 300, 'Fonte') for f in fontes]
    outros = item.get('outros_nomes') or []
    if not isinstance(outros, list) or len(outros) > 10:
        raise ESQ.ErroParametro('outros nomes: no máximo 10')
    if not isinstance(item.get('aprovado', False), bool):
        raise ESQ.ErroParametro('aprovado: use sim ou não')
    return {'id': iid, 'nome': nome, 'marca': _texto(item.get('marca'), 40, 'Marca'),
            'outros_nomes': [x for x in (_texto(o, 60, 'Outro nome') for o in outros) if x],
            'valores': conferidos, 'origens': {k: origens.get(k, 'estimado') for k in conferidos},
            'fontes': [f for f in fontes if f], 'notas': _texto(item.get('notas'), 600, 'Notas'),
            'aprovado': bool(item.get('aprovado', False)), 'alterado': time.strftime('%Y-%m-%d %H:%M')}


def _gravar(p, itens):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump({'versao': 1, 'itens': itens}, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def salvar(kit, gid, item):
    esq, c = _def(gid)
    it = conferir_item(esq, c, item)
    if any(i.get('id') == it['id'] for i in _ler(os.path.join(ESQ.AQUI, gid, c['arquivo']))):
        raise ESQ.ErroParametro('esse aparelho vem com o programa e não pode ser alterado: use Duplicar')
    with _trava:
        p = _p_usuario(kit, gid, c)
        itens = [i for i in _ler(p) if i.get('id') != it['id']]
        novo = len(itens) == len(_ler(p))
        itens.append(it)
        _gravar(p, itens)
    return {'ok': True, 'item': dict(it, embutido=False), 'novo': novo}


def apagar(kit, gid, iid):
    esq, c = _def(gid)
    with _trava:
        p = _p_usuario(kit, gid, c)
        itens = _ler(p)
        resto = [i for i in itens if i.get('id') != iid]
        if len(resto) == len(itens):
            raise FileNotFoundError('aparelho não encontrado (os que vêm com o programa não podem ser apagados)')
        _gravar(p, resto)
    return {'ok': True}


# ------------------------------------------------------------------ busca pelo Gemini
def _chave():
    if SEG.TESTE and os.environ.get('STLNAV_GEMINI_CHAVE_TESTE'):
        return os.environ['STLNAV_GEMINI_CHAVE_TESTE']
    return SEG.ler('gemini')


def _base():
    return (os.environ.get('STLNAV_GEMINI_URL') if SEG.TESTE else None) or TR.GEMINI


def _post(caminho, chave, corpo, timeout=90):
    req = urllib.request.Request(_base() + caminho, method='POST', data=json.dumps(corpo).encode(),
                                 headers={**TR.UA, 'x-goog-api-key': chave, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode('utf-8')).get('error', {}).get('message') or str(e)
        except Exception:
            msg = str(e)
        raise RuntimeError(f'HTTP {e.code}: {msg[:160]}')


def _pedido(nome, campos_txt):
    return (
        'Você ajuda a modelar uma capa de celular para impressão 3D. Pesquise as medidas do aparelho '
        f'"{nome}" (ficha técnica do fabricante e sites de especificações) e responda SÓ com um objeto JSON, sem texto '
        'antes ou depois, no formato:\n'
        '{"nome": "nome comercial", "marca": "...", "outros_nomes": ["modelos/códigos"], '
        '"valores": {"campo": número em mm ou null}, "origens": {"campo": "oficial" | "estimado"}, '
        '"notas": "curto, em português"}\n'
        'Use null quando não souber; "oficial" só para o que está numa ficha técnica; posições de câmera e botões '
        'quase sempre são "estimado". Vista de FRENTE (tela para você): as distâncias são do topo do aparelho até o '
        'início/fim de cada botão, no lado direito; a câmera é medida até o topo e até a lateral direita vista de '
        'frente (que é o lado esquerdo visto por trás). Campos:\n' + campos_txt)


def buscar(kit, gid, nome):
    """Sugestão de item (não grava). {'ok', 'sugestao', 'avisos'} ou {'erro'}."""
    esq, c = _def(gid)
    nome = _texto(nome, 80, 'Aparelho')
    if len(nome) < 3:
        raise ESQ.ErroParametro('escreva o nome do aparelho (ex.: Galaxy A37 5G)')
    chave = _chave()
    if not chave:
        return {'erro': 'sem chave do Gemini: guarde a sua em Painel › Tarefas › Sistema'}
    u = TR.uso(kit)
    if u['nomes'] + CUSTO_BUSCA > TR.LIMITE_DIA:
        return {'erro': f'limite diário de IA atingido ({TR.LIMITE_DIA})'}
    campos = [f for f in ESQ.campos(esq) if f['id'] in c['campos'] and f['tipo'] == 'numero']
    campos_txt = '\n'.join(f'- {f["id"]}: {f["rotulo"]}' + (f' ({f["ajuda"]})' if f.get('ajuda') else '') for f in campos)
    u['nomes'] += CUSTO_BUSCA; u['pedidos'] += 1
    try:
        modelo = TR._modelo(kit, chave, u) if not SEG.TESTE else 'teste'
        d = _post(f'/models/{modelo}:generateContent', chave,
                  {'contents': [{'role': 'user', 'parts': [{'text': _pedido(nome, campos_txt)}]}],
                   'tools': [{'google_search': {}}]})
    except Exception as e:
        return {'erro': f'Gemini: {str(e)[:200]}'}
    finally:
        TR._uso_salvar(kit, u)
    cand = (d.get('candidates') or [{}])[0]
    txt = ''.join(p.get('text', '') for p in (cand.get('content') or {}).get('parts', []) if not p.get('thought'))
    m = re.search(r'\{.*\}', txt, re.S)
    try:
        bruto = json.loads(m.group(0)) if m else None
    except ValueError:
        bruto = None
    if not isinstance(bruto, dict):
        return {'erro': 'o Gemini não respondeu no formato esperado; tente de novo ou preencha à mão'}
    avisos, vals, origens = [], {}, {}
    por_id = {f['id']: f for f in campos}
    for k, v in (bruto.get('valores') or {}).items():
        if k not in por_id or v is None:
            continue
        try:
            vals[k] = ESQ.validar({'grupos': [{'campos': [por_id[k]]}]}, {k: v})[k]
            o = (bruto.get('origens') or {}).get(k)
            origens[k] = o if o in ('oficial', 'estimado') else 'estimado'   # da IA nunca vem "medido"
        except ESQ.ErroParametro as e:
            avisos.append(f'ignorado: {e}')
    fontes = []
    for ch in (cand.get('groundingMetadata') or {}).get('groundingChunks') or []:
        w = ch.get('web') or {}
        if w.get('uri') and len(fontes) < 6:
            fontes.append(str(w.get('title') or '')[:80] + ' — ' + str(w['uri'])[:200] if w.get('title') else str(w['uri'])[:280])
    nome_s = _texto(str(bruto.get('nome') or nome)[:80], 80, 'Nome') or nome
    iid = re.sub(r'[^a-z0-9]+', '-', (str(bruto.get('marca') or '') + ' ' + nome_s).lower()).strip('-')[:60] or 'aparelho'
    sug = {'id': iid if RE_ID.match(iid) else 'aparelho', 'nome': nome_s, 'marca': _texto(str(bruto.get('marca') or '')[:40], 40, 'Marca'),
           'outros_nomes': [str(x)[:60] for x in (bruto.get('outros_nomes') or []) if isinstance(x, str)][:10],
           'valores': vals, 'origens': origens, 'fontes': fontes,
           'notas': ('Sugerido pelo Gemini em ' + time.strftime('%d/%m/%Y') + '. ' + str(bruto.get('notas') or ''))[:600],
           'aprovado': False}
    if not vals:
        avisos.append('o Gemini não achou nenhuma medida')
    return {'ok': True, 'sugestao': sug, 'avisos': avisos}
