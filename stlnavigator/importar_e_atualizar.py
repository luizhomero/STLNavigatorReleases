"""Importa os arquivos novos (pastas de config.json › importar_de) para Pessoais e atualiza o navegador.
Funciona em Mac, Windows e Linux (substitui o "Importar Downloads.command", que é só do Mac).
Uso: python3 importar_e_atualizar.py "<biblioteca>"
"""
import os, subprocess, sys
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, AQUI)
import plataforma as P
kit = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else (P.CFG.get('biblioteca') or os.path.join(AQUI, '..')))
if not P.importar_ligado():
    print('Importar está desligado (modo “Só catalogar” ou nenhuma pasta configurada): só atualizando o navegador.', flush=True)
    sys.exit(subprocess.run([sys.executable, '-I', '-X', 'utf8', os.path.join(AQUI, 'gerar_navegador.py'), kit]).returncode)
print('== Importando de:', ', '.join(P.CFG['importar_de']), flush=True)
r = subprocess.run([sys.executable, '-I', '-X', 'utf8', os.path.join(AQUI, 'importar_pessoais.py'), kit] + P.CFG['importar_de'])
if r.returncode:
    sys.exit(r.returncode)
print('\n== Atualizando o navegador', flush=True)
sys.exit(subprocess.run([sys.executable, '-I', '-X', 'utf8', os.path.join(AQUI, 'gerar_navegador.py'), kit]).returncode)
