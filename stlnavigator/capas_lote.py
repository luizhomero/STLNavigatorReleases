"""Decisões do lote "Importar capas dos projetos originais" (lógica pura, sem disco e sem servidor).

Para cada modelo que tem um 3MF com foto do designer, decide se a capa do card é trocada pela foto e se as fotos entram na
galeria. Quem executa (importar_capas.py) só lê o estado, pergunta aqui e aplica.

Estado da capa (de onde veio a miniatura que o card mostra hoje):
  sem          nenhuma miniatura
  automatica   gerada pelo programa: capa 3D automática (3d-auto / 3d-cor) ou a prévia da placa do fatiador (Navegador/thumbs)
  antiga       capa de antes do registro de origem: pode ter sido escolhida por você, então só troca se você autorizar
  protegida    escolhida por você (manual, foto) ou já vinda de um 3MF (foto3mf), ou foto da própria pasta do modelo
"""

OPCOES_PADRAO = {'trocar_capa': True, 'fotos_extras': True, 'perfil': False, 'capa_antiga': False}
CATEGORIAS = ('sem_capa', 'capa_auto', 'capa_antiga', 'so_fotos', 'tratado')   # ordem em que o painel mostra


def limpar_opcoes(d):
    """Só as chaves conhecidas, só booleanos de verdade; o resto volta ao padrão (o arquivo de opções pode estar adulterado)."""
    d = d if isinstance(d, dict) else {}
    return {k: (d[k] if isinstance(d.get(k), bool) else v) for k, v in OPCOES_PADRAO.items()}


def estado_capa(origem, tem_miniatura, tem_foto_na_pasta):
    """origem = Capas.origem(id): None | manual | foto | foto3mf | 3d-auto | 3d-cor | desconhecida."""
    if origem in ('3d-auto', '3d-cor'):
        return 'automatica'
    if origem == 'desconhecida':
        return 'antiga'
    if origem is not None:
        return 'protegida'
    if tem_foto_na_pasta:
        return 'protegida'
    return 'automatica' if tem_miniatura else 'sem'


def decidir(estado, total, novas, tem_foto_capa, opcoes=None):
    """-> {'categoria', 'trocar_capa', 'importar'}.
    total / novas: fotos do 3MF e quantas ainda não estão na galeria. tem_foto_capa: há foto do designer para servir de capa."""
    o = limpar_opcoes(opcoes)
    if total <= 0:
        return {'categoria': None, 'trocar_capa': False, 'importar': False}      # 3MF sem foto: nada a fazer, nem entra na conta
    trocar = bool(o['trocar_capa'] and tem_foto_capa and (estado in ('sem', 'automatica') or (estado == 'antiga' and o['capa_antiga'])))
    importar = bool(o['fotos_extras'] and novas > 0)
    if trocar:
        cat = {'sem': 'sem_capa', 'automatica': 'capa_auto', 'antiga': 'capa_antiga'}[estado]
    elif importar:
        cat = 'so_fotos'
    else:
        cat = 'tratado'
    return {'categoria': cat, 'trocar_capa': trocar, 'importar': importar}


def somar(decisoes):
    """Conta por categoria (para o painel) e quantos projetos têm algo a fazer."""
    r = {c: 0 for c in CATEGORIAS}
    for d in decisoes:
        if d.get('categoria') in r:
            r[d['categoria']] += 1
    r['melhorar'] = sum(r[c] for c in CATEGORIAS if c != 'tratado')
    return r


def alvo_3mf(itens_soltos, arquivos_zip, pasta):
    """Qual 3MF olhar num modelo: o maior 3MF solto; senão o primeiro 3MF dentro de um .zip (RAR/7Z não: extrair o arquivo inteiro
    a cada modelo seria lento). itens_soltos = [{p, s, e}], arquivos_zip = [[membro, tamanho, zip_relativo_a_pasta]]. -> {p, m} | None"""
    soltos = sorted((f for f in itens_soltos or [] if str(f.get('e', '')).lower() == '.3mf'), key=lambda f: -(f.get('s') or 0))
    if soltos:
        return {'p': soltos[0]['p'], 'm': ''}
    for a in arquivos_zip or []:
        if len(a) >= 3 and str(a[0]).lower().endswith('.3mf') and str(a[2]).lower().endswith('.zip'):
            return {'p': f'{pasta}/{a[2]}', 'm': a[0]}
    return None


def texto_resultado(r):
    """Resumo de uma passada para o histórico: '312 capas trocadas, 468 fotos importadas, 12 sem foto utilizável, 0 erros'."""
    plural = lambda n, u, p: f'{n} {u if n == 1 else p}'
    return ', '.join([plural(r.get('capas', 0), 'capa trocada', 'capas trocadas'), plural(r.get('fotos', 0), 'foto importada', 'fotos importadas'),
                      plural(r.get('sem_foto', 0), 'sem foto utilizável', 'sem foto utilizável'), plural(r.get('erros', 0), 'erro', 'erros')])
