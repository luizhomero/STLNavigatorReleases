"""Segredos do usuário (hoje: a chave da API do Gemini), guardados FORA do config.json e fora da biblioteca.

Onde fica, por sistema:
  - macOS:   Chaves do macOS (Keychain), item "STL Navigator" / conta "<nome>" — criptografado pelo sistema.
  - Windows: arquivo segredos.json na pasta do usuário (%APPDATA%/STL Navigator), com o valor criptografado pelo
             DPAPI do Windows (só o mesmo usuário, no mesmo computador, consegue abrir).
  - Outros / se o cofre do sistema falhar: o mesmo arquivo, com o valor embaralhado (XOR com uma chave derivada do
             usuário e do computador + base64). Não é criptografia forte: só impede leitura "a olho" e cópia para
             outro computador.
O valor nunca vai para o navegador, para o repositório nem para logs. Testes (STLNAV_TESTE=1) usam o item
"STL Navigator (teste)" e a pasta de STLNAV_SEGREDOS_DIR, sem tocar nos segredos reais.
"""
import base64, ctypes, getpass, hashlib, json, os, platform, re, subprocess, uuid

import plataforma as P

TESTE = os.environ.get('STLNAV_TESTE') == '1'
SERVICO = 'STL Navigator (teste)' if TESTE else 'STL Navigator'
OK_VALOR = re.compile(r'^[A-Za-z0-9_\-.]{16,200}$')   # chaves de API: sem espaços nem aspas (seguro no Keychain)


def _arquivo():
    pasta = os.environ.get('STLNAV_SEGREDOS_DIR') if TESTE else None
    pasta = pasta or P.pasta_usuario()
    os.makedirs(pasta, exist_ok=True)
    return os.path.join(pasta, 'segredos_teste.json' if TESTE else 'segredos.json')


# ---------- macOS: Keychain (pelo utilitário "security"; o valor vai pela entrada padrão, não pela linha de comando)
def _mac_gravar(nome, valor):
    r = subprocess.run(['security', '-i'], input=f'add-generic-password -U -s "{SERVICO}" -a "{nome}" -l "{SERVICO} — {nome}" -w {valor}\n',
                       capture_output=True, text=True, timeout=20)
    return r.returncode == 0 and 'error' not in (r.stderr or '').lower()


def _mac_ler(nome):
    r = subprocess.run(['security', 'find-generic-password', '-s', SERVICO, '-a', nome, '-w'], capture_output=True, text=True, timeout=20)
    return r.stdout.strip() if r.returncode == 0 else None


def _mac_apagar(nome):
    subprocess.run(['security', 'delete-generic-password', '-s', SERVICO, '-a', nome], capture_output=True, timeout=20)


# ---------- Windows: DPAPI (CryptProtectData / CryptUnprotectData)
class _BLOB(ctypes.Structure):
    _fields_ = [('cbData', ctypes.c_uint32), ('pbData', ctypes.POINTER(ctypes.c_char))]


def _dpapi(dados, proteger):
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(dados, len(dados))
    ent, sai = _BLOB(len(dados), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), _BLOB()
    f = crypt32.CryptProtectData if proteger else crypt32.CryptUnprotectData
    if not f(ctypes.byref(ent), None, None, None, None, 0x01, ctypes.byref(sai)):   # 0x01 = sem janela
        raise OSError('DPAPI falhou')
    try:
        return ctypes.string_at(sai.pbData, sai.cbData)
    finally:
        kernel32.LocalFree(sai.pbData)


# ---------- reserva: embaralhado (XOR + base64), preso ao usuário e ao computador
def _fluxo(n):
    semente = f'stlnavigator|{getpass.getuser()}|{platform.node()}|{uuid.getnode()}'.encode()
    out, i = b'', 0
    while len(out) < n:
        out += hashlib.sha256(semente + i.to_bytes(4, 'big')).digest(); i += 1
    return out[:n]


def _embaralha(b):
    return bytes(x ^ y for x, y in zip(b, _fluxo(len(b))))


def _arq_ler():
    try:
        return json.load(open(_arquivo(), encoding='utf-8'))
    except Exception:
        return {}


def _arq_gravar(d):
    p = _arquivo(); tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, p)


def _cod(valor):
    b = valor.encode()
    if P.WIN:
        try:
            return 'dpapi:' + base64.b64encode(_dpapi(b, True)).decode()
        except Exception:
            pass
    return 'x1:' + base64.b64encode(_embaralha(b)).decode()


def _dec(s):
    tipo, _, corpo = (s or '').partition(':')
    b = base64.b64decode(corpo)
    return (_dpapi(b, False) if tipo == 'dpapi' else _embaralha(b)).decode()


# ---------- interface
def gravar(nome, valor):
    """Guarda o segredo; devolve onde ficou (texto para a tela)."""
    valor = (valor or '').strip()
    if not OK_VALOR.match(valor):
        raise ValueError('formato inválido (esperado algo como AIza…, sem espaços)')
    apagar(nome)
    if P.MAC and _mac_gravar(nome, valor):
        return onde()
    d = _arq_ler(); d[nome] = _cod(valor); _arq_gravar(d)
    return onde(d[nome])


def ler(nome):
    if P.MAC:
        v = _mac_ler(nome)
        if v:
            return v
    s = _arq_ler().get(nome)
    try:
        return _dec(s) if s else None
    except Exception:
        return None


def apagar(nome):
    if P.MAC:
        _mac_apagar(nome)
    d = _arq_ler()
    if nome in d:
        del d[nome]; _arq_gravar(d)


def onde(cod=None):
    if P.MAC and cod is None:
        return 'Chaves do macOS (Keychain)'
    cod = cod or ''
    if cod.startswith('dpapi:') or (P.WIN and not cod):
        return 'arquivo do usuário, criptografado pelo Windows (DPAPI)'
    return 'arquivo do usuário, embaralhado (não é criptografia forte)'


def onde_de(nome):
    if P.MAC and _mac_ler(nome):
        return onde()
    return onde(_arq_ler().get(nome) or '')
