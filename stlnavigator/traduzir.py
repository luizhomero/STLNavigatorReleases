"""Tradução de nomes de modelo (opcional, online) para a revisão de nomes do navegador.

Só é chamada quando o usuário liga "Traduzir nomes em outro idioma" (Painel › Tarefas › Sistema) ou clica em
"Traduzir" num modelo. Envia APENAS o texto do nome (nada da biblioteca, caminho ou usuário) e guarda o resultado em
<biblioteca>/_stlnavigator/cache_traducoes.json para não perguntar de novo.

Serviços gratuitos, em ordem (se um não responder ou recusar, tenta o próximo):
  1. Google Tradutor (endpoint público "gtx", sem chave)
  2. MyMemory (api.mymemory.translated.net; anônimo, limite diário de caracteres) — independente do Google
  3. Google, endereço alternativo (clients5 "dict-chrome-ex"; serve quando o 1 é limitado/bloqueado)
  4. Lingva Translate (instâncias públicas; em 02/12/2026 estavam fora do ar — última tentativa)
LibreTranslate público hoje exige chave; não entra.
  5. Gemini (opcional, só com a SUA chave — Painel › Tarefas › Sistema): recebe, em lotes de até 50, os nomes que
     nenhum dos gratuitos traduziu. Limite fixo de LIMITE_DIA nomes por dia (contados em _stlnavigator/uso_ia.json).
     A chave fica no cofre do sistema (segredos.py) e só é enviada ao Google no cabeçalho x-goog-api-key.
"""
import json, os, re, threading, time, urllib.error, urllib.parse, urllib.request

import plataforma as P
import segredos as SEG

UA = {'User-Agent': 'Mozilla/5.0 (STL Navigator)'}
TIMEOUT = 8
DESTINO = 'pt'
LINGVA = ('https://lingva.ml', 'https://lingva.lunar.icu')
_trava = threading.Lock()
LIMITE_DIA = 500          # nomes por dia enviados ao Gemini (fixo; a cota do projeto no Google Cloud é a 2ª trava)
LOTE_IA = 50
GEMINI = 'https://generativelanguage.googleapis.com/v1beta'
MODELO_PADRAO = 'gemini-2.5-flash-lite'


def _get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=TIMEOUT) as r:
        return json.loads(r.read().decode('utf-8'))


def _origem(t):
    """Idioma de origem para quem não detecta sozinho (MyMemory)."""
    if re.search(r'[぀-ヿ]', t):
        return 'ja'
    if re.search(r'[가-힯]', t):
        return 'ko'
    if re.search(r'[㐀-鿿]', t):
        return 'zh-CN'
    return 'en'


def google(t):
    d = _get('https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=' + DESTINO
             + '&dt=t&q=' + urllib.parse.quote(t))
    return ''.join(p[0] for p in d[0] if p and p[0])


def mymemory(t):
    d = _get('https://api.mymemory.translated.net/get?q=' + urllib.parse.quote(t)
             + '&langpair=' + urllib.parse.quote(_origem(t) + '|pt-BR'))
    if int(d.get('responseStatus') or 0) != 200:
        raise RuntimeError(d.get('responseDetails') or 'recusado')
    r = (d.get('responseData') or {}).get('translatedText') or ''
    if 'MYMEMORY WARNING' in r.upper():
        raise RuntimeError('limite diário')
    return r


def google2(t):
    d = _get('https://clients5.google.com/translate_a/t?client=dict-chrome-ex&sl=auto&tl=' + DESTINO + '&q=' + urllib.parse.quote(t))
    x = d[0] if isinstance(d, list) and d else d
    return x[0] if isinstance(x, list) else str(x)


def lingva(t):
    erro = None
    for base in LINGVA:
        try:
            return _get(f'{base}/api/v1/auto/{DESTINO}/' + urllib.parse.quote(t, safe='')).get('translation') or ''
        except Exception as e:
            erro = e
    raise erro or RuntimeError('sem resposta')


SERVICOS = (('Google Tradutor', google), ('MyMemory', mymemory), ('Google (alternativo)', google2), ('Lingva', lingva))


# ---------- Gemini (chave do usuário)
def _uso_p(kit):
    return P.dados(kit, 'uso_ia.json')


def uso(kit):
    try:
        u = json.load(open(_uso_p(kit), encoding='utf-8'))
    except Exception:
        u = {}
    if u.get('dia') != time.strftime('%Y-%m-%d'):
        u = {'dia': time.strftime('%Y-%m-%d'), 'nomes': 0, 'pedidos': 0, 'modelo': u.get('modelo'), 'modelo_em': u.get('modelo_em')}
    return u


def _uso_salvar(kit, u):
    tmp = _uso_p(kit) + '.tmp'
    json.dump(u, open(tmp, 'w', encoding='utf-8'))
    os.replace(tmp, _uso_p(kit))


def _g(metodo, caminho, chave, corpo=None, timeout=30):
    req = urllib.request.Request(GEMINI + caminho, method=metodo, data=json.dumps(corpo).encode() if corpo is not None else None,
                                 headers={**UA, 'x-goog-api-key': chave, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode('utf-8')).get('error', {}).get('message') or str(e)
        except Exception:
            msg = str(e)
        raise RuntimeError(f'HTTP {e.code}: {msg[:160]}')


def _ver(nome):
    return tuple(int(x) for x in re.findall(r'\d+', nome)[:3])


def _modelo(kit, chave, u):
    """O Flash-Lite estável mais novo que a chave enxerga (revisto a cada 7 dias); se a lista falhar, o padrão."""
    if u.get('modelo') and time.time() - (u.get('modelo_em') or 0) < 7 * 86400:
        return u['modelo']
    try:
        nomes = [m['name'].split('/', 1)[-1] for m in _g('GET', '/models?pageSize=1000', chave).get('models', [])
                 if 'generateContent' in (m.get('supportedGenerationMethods') or [])]
        lite = [n for n in nomes if 'flash-lite' in n and not re.search(r'preview|exp|latest|tts|image|live|audio', n)]
        m = max(lite, key=_ver) if lite else MODELO_PADRAO
    except Exception:
        u['modelo'], u['modelo_em'] = MODELO_PADRAO, 0   # não guarda: tenta listar de novo na próxima vez
        return MODELO_PADRAO
    u['modelo'], u['modelo_em'] = m, time.time()
    return m


def _gemini_lote(chave, modelo, textos):
    pedido = ('Traduza para português do Brasil estes nomes de modelos para impressão 3D. Mantenha marcas, nomes '
              'próprios, números e siglas (ex.: Xbox, PS5, M3). Seja curto, como um título. Responda só com um array JSON '
              'de strings, na mesma ordem e com o mesmo tamanho da entrada.\nEntrada: ' + json.dumps(textos, ensure_ascii=False))
    d = _g('POST', f'/models/{modelo}:generateContent', chave,
           {'contents': [{'role': 'user', 'parts': [{'text': pedido}]}],
            'generationConfig': {'responseMimeType': 'application/json'}}, timeout=60)
    txt = ''.join(p.get('text', '') for c in d.get('candidates', [])[:1] for p in (c.get('content') or {}).get('parts', []) if not p.get('thought'))
    r = json.loads(txt)
    if not isinstance(r, list) or len(r) != len(textos):
        raise RuntimeError('resposta fora do formato')
    return [str(x) for x in r]


def gemini(kit, textos):
    """{texto: tradução} para o que couber no limite do dia. Sem chave: {}."""
    chave = SEG.ler('gemini')
    if not chave or not textos:
        return {}, None
    u = uso(kit)
    livre = max(0, LIMITE_DIA - u['nomes'])
    if not livre:
        return {}, f'limite diário de IA atingido ({LIMITE_DIA} nomes)'
    erro = f'limite diário de IA atingido ({LIMITE_DIA} nomes)' if len(textos) > livre else None
    textos, out = textos[:livre], {}
    modelo = _modelo(kit, chave, u)
    for i in range(0, len(textos), LOTE_IA):
        lote = textos[i:i + LOTE_IA]
        u['nomes'] += len(lote); u['pedidos'] += 1   # conta o que foi enviado, mesmo se der erro
        try:
            out.update(zip(lote, _gemini_lote(chave, modelo, lote)))
        except Exception as e:
            erro = f'Gemini: {str(e)[:120]}'
            break
    _uso_salvar(kit, u)
    return out, erro


def estado_ia(kit):
    """Para a tela Sistema: nunca devolve a chave, só o final dela."""
    chave = SEG.ler('gemini')
    u = uso(kit)
    return {'tem': bool(chave), 'final': chave[-4:] if chave else '', 'onde': SEG.onde_de('gemini') if chave else '',
            'limite': LIMITE_DIA, 'usados': u['nomes'], 'pedidos': u['pedidos'], 'modelo': u.get('modelo') or ''}


def testar_ia(kit):
    chave = SEG.ler('gemini')
    if not chave:
        return {'erro': 'nenhuma chave guardada'}
    u = uso(kit)
    try:
        modelo = _modelo(kit, chave, u)
        r = _gemini_lote(chave, modelo, ['防尘网'])
        u['nomes'] += 1; u['pedidos'] += 1
        return {'ok': True, 'modelo': modelo, 'exemplo': f'防尘网 → {r[0]}'}
    except Exception as e:
        return {'erro': str(e)[:200]}
    finally:
        _uso_salvar(kit, u)


def _cache_p(kit):
    return P.dados(kit, 'cache_traducoes.json')


def cache(kit):
    try:
        return json.load(open(_cache_p(kit), encoding='utf-8'))
    except Exception:
        return {}


def traduzir(kit, textos):
    """{texto: {'t': tradução, 'via': serviço}} para cada texto (do cache ou online). Erros ficam em 'erro'."""
    with _trava:
        c = cache(kit)
        novos = 0
        for t in dict.fromkeys(x.strip()[:300] for x in textos if x and x.strip()):
            if t in c and c[t].get('t'):
                continue
            tentativas = []
            for nome, f in SERVICOS:
                try:
                    r = re.sub(r'\s+', ' ', f(t) or '').strip()
                    if r and r.lower() != t.lower():
                        c[t] = {'t': r, 'via': nome, 'em': time.strftime('%Y-%m-%d')}; novos += 1
                        break
                    tentativas.append(f'{nome}: vazio')
                except Exception as e:
                    tentativas.append(f'{nome}: {str(e)[:60]}')
            else:
                c[t] = {'erro': '; '.join(tentativas)}
        falhas = [t for t, v in c.items() if v.get('erro')]
        if falhas:   # último recurso: Gemini com a chave do usuário (se houver), em lote
            feitos, erro = gemini(kit, falhas)
            for t in falhas:
                r = re.sub(r'\s+', ' ', feitos.get(t) or '').strip()
                if r and r.lower() != t.lower():
                    c[t] = {'t': r, 'via': 'Gemini', 'em': time.strftime('%Y-%m-%d')}; novos += 1
                elif erro:
                    c[t]['erro'] += '; ' + erro
        if novos:
            tmp = _cache_p(kit) + '.tmp'
            json.dump({k: v for k, v in c.items() if v.get('t')}, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False)
            os.replace(tmp, _cache_p(kit))
        return {t: c.get(t.strip()[:300], {}) for t in textos if t}
