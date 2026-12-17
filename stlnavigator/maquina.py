"""Dados da máquina (hardware e uso ao vivo) e limites automáticos do fatiador.

- Usado por fatiar_u1.py (limites de RAM, linha "Máquina:" no log, status ao vivo) e, via linha de comando,
  pelo servidor (Painel › Tarefas › 💻 Esta máquina), que não depende do psutil:

    python maquina.py [biblioteca]          -> {"hw": …, "auto": …, "uso": …}
    python maquina.py [biblioteca] --uso    -> só o uso ao vivo

- Só leitura: não mexe em nada no computador.
"""
import json, os, platform, subprocess, sys, time

try:
    import psutil
except ImportError:   # o servidor não exige o psutil; sem ele só vêm os dados básicos
    psutil = None

GB = 2 ** 30


def limites_auto(ram_total):
    """Limites padrão a partir da RAM total (bytes): máquina pequena não pode esperar 3 GB livres nem dar 4 GB ao Orca.
    Perto de 16 GB ou mais fica quase como sempre foi (Orca até 4 GB, pausa abaixo de 3 GB livres)."""
    t = (ram_total or 16 * GB) / GB
    return {'ram_gb': round(min(4.0, max(1.5, t * 0.25)), 1),
            'ram_livre_gb': round(min(3.0, max(0.8, t * 0.15)), 1),
            'tempo_max': 900}


def _cpu_nome():
    try:
        if sys.platform.startswith('win'):
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as k:
                return winreg.QueryValueEx(k, 'ProcessorNameString')[0].strip()
        if sys.platform == 'darwin':
            return subprocess.run(['sysctl', '-n', 'machdep.cpu.brand_string'], capture_output=True, text=True, timeout=5).stdout.strip()
        for linha in open('/proc/cpuinfo', encoding='utf-8', errors='ignore'):
            if linha.lower().startswith('model name'):
                return linha.split(':', 1)[1].strip()
    except Exception:
        pass
    return platform.processor() or platform.machine()


def _so_nome():
    s = platform.system()
    try:
        if s == 'Windows':
            ver = platform.version()   # 10.0.22631
            build = int(ver.split('.')[-1])
            return f'Windows {"11" if build >= 22000 else platform.release()} ({ver})'
        if s == 'Darwin':
            return f'macOS {platform.mac_ver()[0]}'
        if hasattr(platform, 'freedesktop_os_release'):
            return platform.freedesktop_os_release().get('PRETTY_NAME') or f'Linux {platform.release()}'
    except Exception:
        pass
    return f'{s} {platform.release()}'


def hardware(pasta=None):
    """Dados que não mudam durante a execução. Valores em bytes (RAM, disco) e MHz (frequência)."""
    h = {'so': _so_nome(), 'arq': platform.machine(), 'python': platform.python_version(), 'cpu': _cpu_nome(),
         'nucleos': os.cpu_count(), 'nucleos_fisicos': None, 'mhz': None, 'ram_total': None, 'swap_total': None,
         'disco_livre': None, 'disco_total': None, 'bateria': None}
    if not psutil:
        return h
    try:
        h['nucleos'] = psutil.cpu_count(logical=True) or h['nucleos']
        h['nucleos_fisicos'] = psutil.cpu_count(logical=False)
        f = psutil.cpu_freq()
        h['mhz'] = round(f.max or f.current) if f else None
        h['ram_total'] = psutil.virtual_memory().total
        h['swap_total'] = psutil.swap_memory().total
    except Exception:
        pass
    try:
        if pasta and os.path.isdir(pasta):
            d = psutil.disk_usage(pasta); h['disco_livre'], h['disco_total'] = d.free, d.total
    except Exception:
        pass
    try:
        b = psutil.sensors_battery()
        if b:
            h['bateria'] = {'pct': round(b.percent), 'tomada': bool(b.power_plugged)}
    except Exception:
        pass
    return h


def uso(intervalo=0.3):
    """O que muda a cada instante: RAM livre, CPU, swap. intervalo > 0 mede a CPU na hora (CLI); 0 usa a medida desde a última chamada."""
    u = {'em': time.time(), 'ram_livre': None, 'ram_total': None, 'cpu': None, 'swap_usada': None}
    if not psutil:
        return u
    try:
        vm = psutil.virtual_memory()
        u['ram_livre'], u['ram_total'] = vm.available, vm.total
        u['cpu'] = round(psutil.cpu_percent(interval=intervalo or None))
        u['swap_usada'] = psutil.swap_memory().used
    except Exception:
        pass
    return u


def gb(b, casas=1):
    """Bytes -> "3,1 GB" (vírgula decimal, como no resto do programa)."""
    return '?' if b is None else f'{b / GB:.{casas}f}'.replace('.', ',') + ' GB'


def resumo(h, lim=None):
    """Uma linha para o log: máquina e, se vierem, os limites em uso."""
    p = [h['so'], h['cpu'] or '?']
    if h['nucleos']:
        p.append(f'{h["nucleos_fisicos"]} núcleos ({h["nucleos"]} threads)' if h['nucleos_fisicos'] else f'{h["nucleos"]} threads')
    p.append(f'RAM {gb(h["ram_total"])}')
    if h['disco_livre'] is not None:
        p.append(f'disco livre {gb(h["disco_livre"], 0)}')
    if h['bateria']:
        p.append(f'bateria {h["bateria"]["pct"]}%{"" if h["bateria"]["tomada"] else " (sem tomada)"}')
    if lim:
        v = lambda x: f'{x:g}'.replace('.', ',')
        p.append(f'limites: Orca ≤ {v(lim["ram_gb"][0])} GB ({lim["ram_gb"][1]}), RAM livre ≥ {v(lim["ram_livre_gb"][0])} GB ({lim["ram_livre_gb"][1]}), '
                 f'{v(lim["tempo_max"][0])} s por arquivo ({lim["tempo_max"][1]})')
    return ' · '.join(p)


if __name__ == '__main__':
    pasta = next((a for a in sys.argv[1:] if not a.startswith('--')), None)
    if '--uso' in sys.argv:
        print(json.dumps(uso()))
    else:
        h = hardware(pasta)
        print(json.dumps({'hw': h, 'auto': limites_auto(h['ram_total']), 'uso': uso()}))
