"""Capas dos cards (lógica pura, sem servidor): a miniatura que o usuário escolheu ou que o programa gerou, em
<raiz>/<id>.jpg, com a ORIGEM guardada ao lado em <id>.json. Sem a origem não dá para regerar só as capas automáticas
(tarefa em lote) sem passar por cima das que o usuário escolheu.

Origens:  manual   (📷 Usar como capa no 3D)         foto    (⭐ numa foto da galeria / da pasta)
          foto3mf  (importada do 3MF, em lote)         3d-auto (gerada em segundo plano no navegador, verde)
          3d-cor   (a 3d-auto refeita com as cores do projeto 3MF; também é automática)
          desconhecida = capa antiga, de antes do registro de origem (não dá para saber se foi escolhida)

A capa anterior fica em <raiz>/_anteriores/ (um nível de "Desfazer"); a pasta não entra na lista de capas.
"""
import json, os, shutil, tempfile, threading, time

import galeria as G

ORIGENS = ('manual', 'foto', 'foto3mf', '3d-auto', '3d-cor')
AUTOMATICAS = ('3d-auto', '3d-cor')   # geradas pelo programa: o lote e uma foto nova podem trocá-las
MAX_BYTES = 3_000_000
ANTERIORES = '_anteriores'


class CapaErro(ValueError):
    """Entrada inválida (o servidor devolve 400)."""


class Capas:
    def __init__(self, raiz):
        self.raiz = raiz
        self.trava = threading.RLock()

    def _p(self, mid, ext='jpg', anterior=False):
        base = os.path.join(self.raiz, ANTERIORES) if anterior else self.raiz
        return os.path.join(base, G.seguro(mid) + '.' + ext)

    # ---- leitura ----
    def existe(self, mid):
        return os.path.isfile(self._p(mid))

    def origem(self, mid, anterior=False):
        """None se não há capa; a origem registrada; 'desconhecida' se há capa sem registro válido."""
        if not os.path.isfile(self._p(mid, 'jpg', anterior)):
            return None
        try:
            with open(self._p(mid, 'json', anterior), encoding='utf-8') as fh:
                o = json.load(fh).get('origem')
        except (OSError, ValueError, AttributeError):
            return 'desconhecida'
        return o if o in ORIGENS else 'desconhecida'

    def mtimes(self):
        """{pasta: data de gravação} de todas as capas (o navegador usa para trocar a miniatura e vencer o cache)."""
        try:
            return {f[:-4]: int(os.path.getmtime(os.path.join(self.raiz, f))) for f in os.listdir(self.raiz) if f.endswith('.jpg')}
        except OSError:
            return {}

    def origens(self):
        return {k: self.origem(k) for k in self.mtimes()}

    def pode_substituir(self, mid, desconhecida=False):
        """A tarefa em lote pode trocar esta capa? Sim se não há capa ou ela é automática; capa antiga de origem
        desconhecida só quando o usuário autorizar; escolhida pelo usuário, nunca."""
        o = self.origem(mid)
        return o is None or o in AUTOMATICAS or (o == 'desconhecida' and desconhecida)

    # ---- escrita ----
    def salvar(self, mid, dados, origem='manual'):
        """Grava a capa (JPEG) e a origem. A capa que existia vai para _anteriores (um nível de desfazer)."""
        if origem not in ORIGENS:
            raise CapaErro('origem inválida')
        if not isinstance(dados, (bytes, bytearray)) or not dados:
            raise CapaErro('imagem vazia')
        if len(dados) > MAX_BYTES:
            raise CapaErro('imagem grande demais')
        if G.tipo_da_imagem(bytes(dados[:16])) != ('jpg', 'image/jpeg'):
            raise CapaErro('a capa precisa ser JPEG')
        with self.trava:
            os.makedirs(self.raiz, exist_ok=True)
            if self.existe(mid):
                os.makedirs(os.path.join(self.raiz, ANTERIORES), exist_ok=True)
                shutil.copy2(self._p(mid), self._p(mid, 'jpg', True))
                if os.path.isfile(self._p(mid, 'json')):
                    shutil.copy2(self._p(mid, 'json'), self._p(mid, 'json', True))
                else:
                    self._apagar(self._p(mid, 'json', True))
            self._atomico(self._p(mid, 'json'), json.dumps({'origem': origem, 't': time.strftime('%Y-%m-%dT%H:%M:%S')}).encode())
            self._atomico(self._p(mid), bytes(dados))

    def desfazer(self, mid):
        """Volta à capa anterior (e à origem dela). False se não há anterior. É um nível só: a capa desfeita é descartada."""
        with self.trava:
            if not os.path.isfile(self._p(mid, 'jpg', True)):
                return False
            shutil.copy2(self._p(mid, 'jpg', True), self._p(mid))
            if os.path.isfile(self._p(mid, 'json', True)):
                shutil.copy2(self._p(mid, 'json', True), self._p(mid, 'json'))
            else:
                self._apagar(self._p(mid, 'json'))
            self._apagar(self._p(mid, 'jpg', True)); self._apagar(self._p(mid, 'json', True))
        return True

    def remover(self, mid):
        """Tira a capa escolhida (o card volta à miniatura do navegador). False se não havia."""
        with self.trava:
            ha = self.existe(mid)
            self._apagar(self._p(mid)); self._apagar(self._p(mid, 'json'))
            return ha

    def reverter(self, mid):
        """Desfaz a última troca: volta à capa anterior; se não havia capa antes, remove a atual. False se não havia capa."""
        with self.trava:
            return self.desfazer(mid) or self.remover(mid)

    @staticmethod
    def _apagar(p):
        try:
            os.remove(p)
        except OSError:
            pass

    @staticmethod
    def _atomico(destino, dados):
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(destino), prefix='.capa-', suffix='.tmp')
        try:
            with os.fdopen(fd, 'wb') as fh:
                fh.write(dados)
            os.replace(tmp, destino)
        except BaseException:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise
