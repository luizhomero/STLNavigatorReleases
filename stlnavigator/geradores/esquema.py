"""Esquema dos geradores (geradores/<id>/gerador.json) e validação dos parâmetros.

Usado pelo servidor (antes de rodar) e pelo próprio gerar.py (de novo, por segurança). A página só desenha o
esquema; nenhum valor vindo dela vira comando: cada campo é conferido contra o tipo, os limites e as escolhas.

Tipos de campo:
  numero   float com min / max / passo            bool    true / false
  inteiro  int com min / max                      escolha um dos valores de "escolhas": [[valor, rótulo], ...]
  cor      "#RRGGBB"                              cor_auto "auto" ou "#RRGGBB"
  texto    string curta (max 200)                 objeto  id de objeto do 3MF ("" = automático)
  mapa_cores  {"#RRGGBB": "#RRGGBB", ...} (no máx. 16 pares)
  catalogo id de um item do cadastro do gerador ("catalogo" no gerador.json); a página aplica os valores do item

Chaves do gerador: "entradas" (extensões aceitas) e "entrada_opcional" (true = roda sem arquivo; a capa de celular
só usa arquivo para o desenho da traseira).
"""
import json
import os
import re

AQUI = os.path.dirname(os.path.abspath(__file__))
RE_COR = re.compile(r'^#[0-9A-Fa-f]{6}$')


class ErroParametro(ValueError):
    pass


def ids():
    """Geradores instalados (pastas com gerador.json)."""
    return sorted(d for d in os.listdir(AQUI) if os.path.isfile(os.path.join(AQUI, d, 'gerador.json')))


def carregar(gid):
    if gid not in ids():
        raise ErroParametro(f'gerador desconhecido: {gid}')
    with open(os.path.join(AQUI, gid, 'gerador.json'), encoding='utf-8') as fh:
        return json.load(fh)


def campos(esq):
    for g in esq['grupos']:
        for c in g['campos']:
            yield c


def padroes(esq):
    return {c['id']: c['padrao'] for c in campos(esq)}


def _num(c, v, conv):
    try:
        x = conv(v)
    except (TypeError, ValueError):
        raise ErroParametro(f'{c["rotulo"]}: número inválido')
    if x != x or x in (float('inf'), float('-inf')):
        raise ErroParametro(f'{c["rotulo"]}: número inválido')
    if 'min' in c and x < c['min'] or 'max' in c and x > c['max']:
        raise ErroParametro(f'{c["rotulo"]}: use de {c.get("min")} a {c.get("max")}')
    return x


def validar(esq, params):
    """Devolve os parâmetros completos (padrões + os enviados), conferidos. Chaves desconhecidas são ignoradas."""
    params = params or {}
    if not isinstance(params, dict):
        raise ErroParametro('parâmetros inválidos')
    saida = {}
    for c in campos(esq):
        v = params.get(c['id'], c['padrao'])
        t = c['tipo']
        if t == 'numero':
            v = _num(c, v, float)
        elif t == 'inteiro':
            if isinstance(v, float) and not v.is_integer():
                raise ErroParametro(f'{c["rotulo"]}: use um número inteiro')
            v = int(_num(c, v, float))
        elif t == 'bool':
            if not isinstance(v, bool):
                raise ErroParametro(f'{c["rotulo"]}: use sim ou não')
        elif t == 'escolha':
            if v not in [e[0] for e in c['escolhas']]:
                raise ErroParametro(f'{c["rotulo"]}: opção inválida')
        elif t == 'cor':
            if not isinstance(v, str) or not RE_COR.match(v):
                raise ErroParametro(f'{c["rotulo"]}: cor inválida (use #RRGGBB)')
            v = v.upper()
        elif t == 'cor_auto':
            if v != 'auto' and (not isinstance(v, str) or not RE_COR.match(v)):
                raise ErroParametro(f'{c["rotulo"]}: cor inválida (use #RRGGBB ou automático)')
            v = v if v == 'auto' else v.upper()
        elif t == 'texto':
            if not isinstance(v, str) or len(v) > 200:
                raise ErroParametro(f'{c["rotulo"]}: texto inválido')
        elif t == 'objeto':
            if not isinstance(v, str) or not re.match(r'^\d{0,9}$', v):
                raise ErroParametro(f'{c["rotulo"]}: objeto inválido')
        elif t == 'catalogo':
            if not isinstance(v, str) or not re.match(r'^[a-z0-9-]{0,60}$', v):
                raise ErroParametro(f'{c["rotulo"]}: item inválido')
        elif t == 'mapa_cores':
            if not isinstance(v, dict) or len(v) > 16 or not all(
                    isinstance(a, str) and isinstance(b, str) and RE_COR.match(a) and RE_COR.match(b) for a, b in v.items()):
                raise ErroParametro(f'{c["rotulo"]}: troca de cores inválida')
            v = {a.upper(): b.upper() for a, b in v.items()}
        else:
            raise ErroParametro(f'tipo de campo desconhecido no esquema: {t}')
        saida[c['id']] = v
    return saida
