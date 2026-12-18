"""Cache em disco do que cada 3MF traz (nomes e sha1 das imagens, tamanho da foto do designer), guardado por arquivo + tamanho + data.

Para quê: a contagem de "Importar capas dos projetos originais" abria os ~780 3MF da biblioteca (139 dentro de .zip, cerca de
12 s só para extrair). Com o cache, só o que é novo ou mudou é lido de novo. Sem a assinatura (arquivo sumiu, fora da pasta),
não usa nem guarda nada. O arquivo é só um acelerador: apagar, corromper ou trocar de versão apenas faz recalcular.
Sem Qt, sem rede, sem leitura de 3MF aqui dentro: quem lê passa `calcular`.
"""
import json, os

VERSAO = 1


class CacheInventario:
    def __init__(self, caminho):
        self.caminho = caminho
        self.itens = self._ler()
        self.usados = {}                    # o que esta execução precisou (vira o arquivo ao salvar)
        self.acertos = self.falhas = 0

    def _ler(self):
        try:
            with open(self.caminho, encoding='utf-8') as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            return {}
        if not isinstance(d, dict) or d.get('versao') != VERSAO or not isinstance(d.get('itens'), dict):
            return {}
        return {k: v for k, v in d['itens'].items() if isinstance(v, dict) and 'a' in v and 'v' in v}

    def obter(self, chave, assinatura, calcular):
        """Valor guardado se a assinatura ([tamanho, data]) for a mesma; senão `calcular()` e guarda. Assinatura None = não usa o cache.
        Erro dentro de `calcular` sobe e nada é guardado."""
        if assinatura is None:
            return calcular()
        a = list(assinatura)
        e = self.itens.get(chave)
        if e is not None and e['a'] == a:
            self.acertos += 1
            self.usados[chave] = e
            return e['v']
        v = calcular()
        self.falhas += 1
        self.usados[chave] = {'a': a, 'v': v}
        return v

    def salvar(self, completo=True):
        """Grava (troca o arquivo inteiro de uma vez). `completo`: a execução viu a biblioteca toda, então o que sumiu cai fora;
        parcial (passada parada) mantém o que já havia. True se gravou."""
        final = self.usados if completo else {**self.itens, **self.usados}
        if final == self.itens:
            return False
        try:
            os.makedirs(os.path.dirname(self.caminho) or '.', exist_ok=True)
            tmp = f'{self.caminho}.{os.getpid()}.tmp'
            with open(tmp, 'w', encoding='utf-8') as fh:
                json.dump({'versao': VERSAO, 'itens': final}, fh, ensure_ascii=False, separators=(',', ':'))
            os.replace(tmp, self.caminho)
        except OSError:
            return False
        self.itens = dict(final)
        return True
