"""Ajudante dos instaladores (.exe/.dmg): para o servidor desta instalação e, se pedido, limpa configuração e dados.

Uso: python desinstalar_ajuda.py [--parar] [--config] [--gerados] [--pessoais]
  --parar     encerra o STL Navigator (e tarefas) que rodam a partir DESTA pasta do programa
  --config    apaga a configuração (o assistente volta a aparecer)
  --gerados   apaga os dados gerados na biblioteca (_stlnavigator, Navegador, INDICE.md) — refeitos sozinhos
  --pessoais  apaga os modelos importados (pasta Pessoais da biblioteca — cópias; os originais continuam onde estavam)
Nunca apaga _meus_dados (avaliações, vendas, custos, menu, capas) nem os seus modelos originais.
"""
import os, shutil, sys
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, AQUI)
import plataforma as P

RAIZ = os.path.realpath(os.path.join(AQUI, '..'))
args = set(sys.argv[1:])
bib = P.CFG.get('biblioteca') or ''          # lida antes de apagar a configuração


def _mesmo(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


if '--parar' in args:
    try:
        import psutil
        alvo = os.path.normcase(RAIZ)
        for p in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                if p.pid == os.getpid() or 'python' not in (p.info['name'] or '').lower():
                    continue
                if any(alvo in os.path.normcase(x) for x in (p.info['cmdline'] or [])):
                    for f in p.children(recursive=True) + [p]:
                        try:
                            f.kill()
                        except psutil.Error:
                            pass
                    print(f'parado: PID {p.pid}')
            except psutil.Error:
                pass
    except ImportError:
        print('psutil ausente; feche o STL Navigator manualmente')

if '--config' in args:
    for f in (P.CFG_P, P.CFG_P + '.tmp'):
        if os.path.exists(f):
            os.remove(f); print('apagado:', f)
    if P.EMPACOTADO and os.path.isdir(P.pasta_usuario()) and not os.listdir(P.pasta_usuario()):
        os.rmdir(P.pasta_usuario())

# trava: nunca a raiz de um disco, a pasta do usuário nem a do programa
if bib and (os.path.dirname(os.path.abspath(bib)) == os.path.abspath(bib) or _mesmo(bib, P.H) or _mesmo(bib, RAIZ)):
    bib = ''
if bib and os.path.isdir(bib):
    if '--gerados' in args:
        for n in ('_stlnavigator', 'Navegador', 'INDICE.md'):
            p = os.path.join(bib, n)
            if os.path.isdir(p):
                shutil.rmtree(p, ignore_errors=True); print('apagado:', p)
            elif os.path.isfile(p):
                os.remove(p); print('apagado:', p)
    if '--pessoais' in args:
        p = os.path.join(bib, 'Pessoais')
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True); print('apagado:', p)
