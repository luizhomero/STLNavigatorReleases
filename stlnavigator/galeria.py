"""Galeria de fotos por modelo (lógica pura, sem servidor): guarda as fotos que o usuário colou, escolheu de um arquivo
ou importou do 3MF, em <raiz>/<id>/ com um index.json. Nada aqui abre rede, app ou arquivo fora da raiz.

Formato (index.json): {"v": 1, "fotos": [{"f": "<sha1:12>.jpg", "o": origem, "n": nome original, "h": sha1, "t": data}],
                       "capa": "<f>" | null}
`capa` marca a foto que leva a estrela (e `definir_capa` a põe na frente); a miniatura do card (a "capa" de verdade) continua em
_meus_dados/capas/<id>.jpg, escrita por quem chama.

Usada por servidor.py (rotas /api/fotos e /api/foto) e por importar_capas.py (lote).
"""
import base64, hashlib, json, os, re, shutil, tempfile, threading, time

ORIGENS = ('colada', 'arquivo', '3mf', '3d')
MAX_BYTES = 8 * 1024 * 1024      # por foto
MAX_FOTOS = 40                   # por modelo
_DATA_URL = re.compile(r'^data:image/(?:jpeg|png|webp);base64,', re.I)


def espelhar(origem, destino):
    """Backup incremental: copia para `destino` (mesma estrutura) o que falta ou mudou de tamanho/data. Nunca apaga nada do
    destino (foto removida da galeria continua guardada no espelho). Devolve quantos arquivos copiou. As fotos têm o nome
    do sha1, então um arquivo igual nunca é copiado de novo; só o index.json (que muda) e os novos."""
    n = 0
    if not os.path.isdir(origem):
        return 0
    for pasta, _, arqs in os.walk(origem):
        rel = os.path.relpath(pasta, origem)
        for a in arqs:
            if a.endswith('.tmp'):
                continue
            src, dst = os.path.join(pasta, a), os.path.normpath(os.path.join(destino, rel, a))
            try:
                if os.path.exists(dst) and os.path.getsize(dst) == os.path.getsize(src) and os.path.getmtime(dst) >= os.path.getmtime(src):
                    continue
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst); n += 1
            except OSError:
                pass
    return n


class GaleriaErro(ValueError):
    """Erro de uso (entrada inválida, limite): o servidor devolve 400 com a mensagem."""


def seguro(i):
    """Nome de pasta a partir do id do modelo. Nunca vazio e nunca só pontos ('.' e '..' sairiam da raiz)."""
    s = re.sub(r'[^A-Za-z0-9_.-]', '_', str(i or ''))[:120]
    if not s or set(s) <= {'.'}:
        s = '_' + s
    return s


def tipo_da_imagem(b):
    """('jpg'|'png'|'webp', 'image/...') pela assinatura do arquivo; None se não for uma dessas."""
    if b[:3] == b'\xff\xd8\xff':
        return 'jpg', 'image/jpeg'
    if b[:8] == b'\x89PNG\r\n\x1a\n':
        return 'png', 'image/png'
    if b[:4] == b'RIFF' and b[8:12] == b'WEBP':
        return 'webp', 'image/webp'
    return None


def decodificar_data_url(s):
    """data:image/...;base64,XXXX -> bytes. GaleriaErro se não for imagem em base64 ou passar do limite."""
    if not isinstance(s, str) or not _DATA_URL.match(s):
        raise GaleriaErro('imagem inválida')
    corpo = s.split(',', 1)[1]
    if len(corpo) > MAX_BYTES * 4 // 3 + 8:
        raise GaleriaErro('imagem grande demais (máximo 8 MB)')
    try:
        return base64.b64decode(corpo, validate=True)
    except ValueError:
        raise GaleriaErro('imagem inválida')


def nome_limpo(n):
    """Só o nome do arquivo (sem pasta e sem caracteres de controle), até 120 caracteres."""
    n = re.sub(r'[\x00-\x1f\x7f]', '', str(n or '')).replace('\\', '/').rsplit('/', 1)[-1].strip()
    return n[:120]


class Galeria:
    def __init__(self, raiz):
        self.raiz = raiz
        self.trava = threading.RLock()

    # ---- leitura ----
    def pasta(self, mid):
        return os.path.join(self.raiz, seguro(mid))

    def _indice_p(self, mid):
        return os.path.join(self.pasta(mid), 'index.json')

    def _ler(self, mid):
        try:
            with open(self._indice_p(mid), encoding='utf-8') as fh:
                d = json.load(fh)
            fotos = [x for x in d.get('fotos', []) if isinstance(x, dict) and x.get('f')]
        except (OSError, ValueError, AttributeError):
            return {'v': 1, 'fotos': [], 'capa': None}
        capa = d.get('capa') if any(x['f'] == d.get('capa') for x in fotos) else None
        return {'v': 1, 'fotos': fotos, 'capa': capa}

    def _gravar(self, mid, d):
        p = self.pasta(mid)
        os.makedirs(p, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=p, prefix='.index-', suffix='.tmp')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as fh:
                json.dump(d, fh, ensure_ascii=False, indent=1)
            os.replace(tmp, self._indice_p(mid))
        except BaseException:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise

    def listar(self, mid):
        """{'fotos': [...], 'capa': f|None} na ordem salva, que é a ordem mostrada."""
        with self.trava:
            return self._ler(mid)

    def contagens(self):
        """{pasta: quantidade} de todos os modelos que têm foto (para o selo do card)."""
        r = {}
        try:
            nomes = os.listdir(self.raiz)
        except OSError:
            return r
        for n in nomes:
            if os.path.isfile(os.path.join(self.raiz, n, 'index.json')):
                q = len(self._ler(n)['fotos'])
                if q:
                    r[n] = q
        return r

    def bytes_de(self, mid, f):
        """(bytes, mime) de uma foto que está no índice; None se não existir. Nunca lê fora da pasta do modelo."""
        with self.trava:
            if not any(x['f'] == f for x in self._ler(mid)['fotos']):
                return None
            try:
                with open(os.path.join(self.pasta(mid), f), 'rb') as fh:
                    b = fh.read()
            except OSError:
                return None
        t = tipo_da_imagem(b)
        return (b, t[1]) if t else None

    # ---- escrita ----
    def adicionar(self, mid, dados, origem='arquivo', nome=''):
        """Guarda uma foto. Devolve (entrada, novo): novo=False quando a mesma imagem (sha1) já estava na galeria."""
        if origem not in ORIGENS:
            raise GaleriaErro('origem inválida')
        if not isinstance(dados, (bytes, bytearray)) or not dados:
            raise GaleriaErro('imagem vazia')
        if len(dados) > MAX_BYTES:
            raise GaleriaErro('imagem grande demais (máximo 8 MB)')
        t = tipo_da_imagem(bytes(dados[:16]))
        if not t:
            raise GaleriaErro('só JPEG, PNG ou WebP')
        h = hashlib.sha1(dados).hexdigest()
        with self.trava:
            d = self._ler(mid)
            ja = next((x for x in d['fotos'] if x['h'] == h), None)
            if ja:
                return ja, False
            if len(d['fotos']) >= MAX_FOTOS:
                raise GaleriaErro(f'limite de {MAX_FOTOS} fotos por modelo')
            f = f'{h[:12]}.{t[0]}'
            p = self.pasta(mid)
            os.makedirs(p, exist_ok=True)
            with open(os.path.join(p, f), 'wb') as fh:
                fh.write(dados)
            e = {'f': f, 'o': origem, 'n': nome_limpo(nome), 'h': h, 't': time.strftime('%Y-%m-%dT%H:%M:%S')}
            d['fotos'].append(e)
            self._gravar(mid, d)
        return e, True

    def remover(self, mid, f):
        """Tira da galeria e apaga o arquivo da pasta de fotos (nunca mexe na pasta do modelo). True se existia."""
        with self.trava:
            d = self._ler(mid)
            if not any(x['f'] == f for x in d['fotos']):
                return False
            d['fotos'] = [x for x in d['fotos'] if x['f'] != f]
            if d['capa'] == f:
                d['capa'] = None
            self._gravar(mid, d)
            try:
                os.remove(os.path.join(self.pasta(mid), f))
            except OSError:
                pass
        return True

    def mover(self, mid, f, delta):
        """Anda `delta` posições na ordem salva (sem passar das pontas). True se a foto existe."""
        with self.trava:
            d = self._ler(mid)
            i = next((k for k, x in enumerate(d['fotos']) if x['f'] == f), None)
            if i is None:
                return False
            j = max(0, min(len(d['fotos']) - 1, i + int(delta)))
            d['fotos'].insert(j, d['fotos'].pop(i))
            self._gravar(mid, d)
        return True

    def definir_capa(self, mid, f):
        """Marca a foto da capa e a leva para a frente (assim a ordem mostrada é sempre a ordem salva). f=None só limpa a
        marca. False se a foto não existe."""
        with self.trava:
            d = self._ler(mid)
            if f is not None:
                i = next((k for k, x in enumerate(d['fotos']) if x['f'] == f), None)
                if i is None:
                    return False
                d['fotos'].insert(0, d['fotos'].pop(i))
            d['capa'] = f
            self._gravar(mid, d)
        return True
