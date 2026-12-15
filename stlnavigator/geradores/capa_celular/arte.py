"""Desenho da traseira da capa (fase C5): arquivo (STL, SVG, PNG/JPG) ou texto -> polígonos 2D (shapely).

Tudo sai em "vista de trás" (como quem olha a traseira da capa), em mm, y para cima. Quem chama posiciona,
espelha para o sistema da frente e decide o modo (negativo, positivo, vazado ou colorido).
Só bibliotecas do venv (numpy, shapely, pillow, trimesh, manifold3d): o SVG tem um leitor próprio e pequeno.
"""
import math
import os
import re
import sys
import xml.etree.ElementTree as ET

import numpy as np
from shapely import affinity
from shapely.geometry import LineString, MultiPolygon, Polygon, box
from shapely.ops import unary_union

LADO_IMG = 420          # pixels do lado maior da imagem antes de virar polígono
MAX_BYTES = 25 * 1024 * 1024


class ErroArte(ValueError):
    pass


# ------------------------------------------------------------------ utilidades
def poligonos(g):
    if g is None or g.is_empty:
        return []
    if isinstance(g, Polygon):
        return [g]
    out = []
    for x in getattr(g, "geoms", []):
        out += poligonos(x)
    return out


def limpar(g):
    g = g.buffer(0) if not g.is_valid else g
    return MultiPolygon(poligonos(g)) if not isinstance(g, (Polygon, MultiPolygon)) else g


def de_mascara(m):
    """Máscara booleana (linhas de cima para baixo) -> polígono em pixels, y para cima."""
    h, w = m.shape
    caixas = []
    for y in range(h):
        lin = m[y]
        if not lin.any():
            continue
        d = np.diff(np.concatenate([[0], lin.astype(np.int8), [0]]))
        for a, b in zip(np.where(d == 1)[0], np.where(d == -1)[0]):
            caixas.append(box(a, h - y - 1, b, h - y))
    if not caixas:
        return Polygon()
    return limpar(unary_union(caixas).simplify(0.75).buffer(0))


# ------------------------------------------------------------------ imagem e texto
def ler_imagem(caminho, limiar=50, inverter=False):
    from PIL import Image, ImageOps
    try:
        im = Image.open(caminho)
        im = ImageOps.exif_transpose(im)
    except Exception as e:  # noqa: BLE001 (pillow solta vários tipos)
        raise ErroArte(f"a imagem não abriu: {e}")
    esc = LADO_IMG / max(im.size)
    tam = (max(1, round(im.width * esc)), max(1, round(im.height * esc)))
    rgba = im.convert("RGBA").resize(tam, Image.LANCZOS)
    arr = np.asarray(rgba)
    alfa = arr[:, :, 3]
    if (alfa < 128).mean() > 0.02:          # PNG com fundo transparente: o desenho é o que não é transparente
        m = alfa >= 128
    else:
        lum = np.asarray(rgba.convert("L"))
        m = lum < limiar / 100 * 255           # escuro = desenho
    if inverter:
        m = ~m
    if not m.any():
        raise ErroArte("a imagem não tem desenho com esse limiar (tente mudar o limiar ou inverter)")
    return de_mascara(m), float(m.mean())


FONTES = {
    "sans": ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "C:/Windows/Fonts/arialbd.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
    "arredondada": ["/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf", "C:/Windows/Fonts/ARLRDBD.TTF",
                    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
    "serifa": ["/System/Library/Fonts/Supplemental/Georgia Bold.ttf", "C:/Windows/Fonts/georgiab.ttf",
               "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"],
    "mono": ["/System/Library/Fonts/Supplemental/Courier New Bold.ttf", "C:/Windows/Fonts/courbd.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"],
}


def fonte(nome, px):
    from PIL import ImageFont
    for f in FONTES.get(nome, FONTES["sans"]) + FONTES["sans"]:
        if os.path.isfile(f):
            return ImageFont.truetype(f, px)
    return ImageFont.load_default(size=px)


def ler_texto(texto, nome_fonte="sans"):
    """Texto -> polígono. "|" quebra a linha."""
    from PIL import Image, ImageDraw
    txt = "\n".join(t.strip() for t in str(texto).split("|")).strip()
    if not txt:
        raise ErroArte("escreva o texto do desenho")
    f = fonte(nome_fonte, 150)
    d = ImageDraw.Draw(Image.new("L", (1, 1)))
    bb = [int(math.floor(v)) if k < 2 else int(math.ceil(v)) for k, v in enumerate(d.multiline_textbbox((0, 0), txt, font=f, align="center", spacing=24))]
    im = Image.new("L", (bb[2] - bb[0] + 24, bb[3] - bb[1] + 24), 0)
    ImageDraw.Draw(im).multiline_text((12 - bb[0], 12 - bb[1]), txt, font=f, fill=255, align="center", spacing=24)
    g = de_mascara(np.asarray(im) >= 128)
    if g.is_empty:
        raise ErroArte("o texto ficou vazio (a fonte não tem essas letras?)")
    return g


# ------------------------------------------------------------------ STL
def _aneis_para_shapely(aneis):
    """Anéis do manifold (externos anti-horários, furos horários) -> MultiPolygon."""
    ext, furos = [], []
    for a in aneis:
        a = np.asarray(a, float)
        if len(a) < 3:
            continue
        x, y = a[:, 0], a[:, 1]
        area = 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))
        (ext if area > 0 else furos).append(Polygon(a))
    ext.sort(key=lambda p: p.area)
    buracos = {i: [] for i in range(len(ext))}
    for f in furos:
        pt = f.representative_point()
        for i, e in enumerate(ext):
            if e.contains(pt):
                buracos[i].append(f.exterior.coords)
                break
    return limpar(MultiPolygon([Polygon(e.exterior.coords, buracos[i]) for i, e in enumerate(ext)]))


def _uniao_tris(v, f):
    tris = v[f][:, :, :2]
    pol = [Polygon(t) for t in tris]
    return limpar(unary_union([p for p in pol if p.is_valid and p.area > 1e-9]).buffer(0))


def ler_stl(caminho, como="auto"):
    """Silhueta vista de cima (Z) ou só as partes mais altas ("topo": o relevo de um chaveiro/placa)."""
    import trimesh
    try:
        m = trimesh.load(caminho, force="mesh")
    except Exception as e:  # noqa: BLE001
        raise ErroArte(f"o STL não abriu: {e}")
    if not hasattr(m, "faces") or len(m.faces) == 0:
        raise ErroArte("o STL está vazio")
    v, f = np.asarray(m.vertices, float), np.asarray(m.faces, np.int64)
    n = m.face_normals
    cz = m.triangles_center[:, 2]
    cima = n[:, 2] > 0.5
    niveis = np.unique(np.round(cz[cima], 1)) if cima.any() else np.array([])
    if como == "auto":
        como = "topo" if len(niveis) >= 2 and niveis[-1] - niveis[0] > 0.3 else "silhueta"
    if como == "topo" and len(niveis) >= 2:
        corte = (niveis[0] + niveis[-1]) / 2
        sel = cima & (cz > corte)
        return _uniao_tris(v, f[sel]), como
    try:   # silhueta pelo manifold (rápido); malha que não fecha cai na união dos triângulos
        from manifold3d import Manifold, Mesh
        mf = Manifold(Mesh(vert_properties=v.astype(np.float32), tri_verts=f.astype(np.uint32)))
        if mf.is_empty():
            raise ValueError
        return _aneis_para_shapely(mf.project().to_polygons()), "silhueta"
    except Exception:  # noqa: BLE001
        if len(f) > 400000:
            raise ErroArte("o STL é grande demais e não fecha: simplifique ou use SVG/PNG")
        return _uniao_tris(v, f), "silhueta"


# ------------------------------------------------------------------ SVG (leitor pequeno: path, formas, transform)
NUM = r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?"
RE_TOK = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|" + NUM)
RE_TRANSF = re.compile(r"(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^)]*)\)")
CORES_CLARAS = {"white", "#fff", "#ffffff"}


def _mat(t):
    M = np.eye(3)
    for nome, args in RE_TRANSF.findall(t or ""):
        a = [float(x) for x in re.findall(NUM, args)]
        if nome == "matrix" and len(a) == 6:
            T = np.array([[a[0], a[2], a[4]], [a[1], a[3], a[5]], [0, 0, 1]])
        elif nome == "translate":
            T = np.array([[1, 0, a[0]], [0, 1, a[1] if len(a) > 1 else 0], [0, 0, 1]])
        elif nome == "scale":
            sx = a[0]
            sy = a[1] if len(a) > 1 else sx
            T = np.diag([sx, sy, 1.0])
        elif nome == "rotate":
            r = math.radians(a[0])
            R = np.array([[math.cos(r), -math.sin(r), 0], [math.sin(r), math.cos(r), 0], [0, 0, 1]])
            if len(a) == 3:
                T = np.array([[1, 0, a[1]], [0, 1, a[2]], [0, 0, 1]]) @ R @ np.array([[1, 0, -a[1]], [0, 1, -a[2]], [0, 0, 1]])
            else:
                T = R
        elif nome == "skewX":
            T = np.array([[1, math.tan(math.radians(a[0])), 0], [0, 1, 0], [0, 0, 1]])
        elif nome == "skewY":
            T = np.array([[1, 0, 0], [math.tan(math.radians(a[0])), 1, 0], [0, 0, 1]])
        else:
            continue
        M = M @ T
    return M


def _arco(p0, rx, ry, rot, grande, horario, p1, n=24):
    """Arco elíptico do SVG (pontos de início/fim) -> pontos."""
    if rx == 0 or ry == 0:
        return [p1]
    phi = math.radians(rot)
    c, s = math.cos(phi), math.sin(phi)
    dx, dy = (p0[0] - p1[0]) / 2, (p0[1] - p1[1]) / 2
    x1, y1 = c * dx + s * dy, -s * dx + c * dy
    rx, ry = abs(rx), abs(ry)
    lam = x1 * x1 / (rx * rx) + y1 * y1 / (ry * ry)
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num = rx * rx * ry * ry - rx * rx * y1 * y1 - ry * ry * x1 * x1
    den = rx * rx * y1 * y1 + ry * ry * x1 * x1
    k = math.sqrt(max(0.0, num / den)) if den else 0.0
    if grande == horario:
        k = -k
    cx1, cy1 = k * rx * y1 / ry, -k * ry * x1 / rx
    cx = c * cx1 - s * cy1 + (p0[0] + p1[0]) / 2
    cy = s * cx1 + c * cy1 + (p0[1] + p1[1]) / 2
    a0 = math.atan2((y1 - cy1) / ry, (x1 - cx1) / rx)
    a1 = math.atan2((-y1 - cy1) / ry, (-x1 - cx1) / rx)
    da = a1 - a0
    if horario and da < 0:
        da += 2 * math.pi
    elif not horario and da > 0:
        da -= 2 * math.pi
    pts = []
    for i in range(1, n + 1):
        a = a0 + da * i / n
        pts.append((cx + rx * math.cos(a) * c - ry * math.sin(a) * s, cy + rx * math.cos(a) * s + ry * math.sin(a) * c))
    return pts


def _caminho(d):
    """Atributo d -> lista de (pontos, fechado)."""
    tok = RE_TOK.findall(d or "")
    subs, cur, ini = [], None, (0.0, 0.0)
    x = y = 0.0
    cmd, i = None, 0
    ctrl = None    # último ponto de controle (para S e T)

    def num():
        nonlocal i
        v = float(tok[i])
        i += 1
        return v

    def fecha(fechado):
        nonlocal cur
        if cur and len(cur) >= 2:
            subs.append((cur, fechado))
        cur = None

    while i < len(tok):
        if re.match(r"[A-Za-z]", tok[i]):
            cmd = tok[i]
            i += 1
            if cmd in "Zz":
                if cur:
                    fecha(True)
                x, y = ini
                ctrl = None
                continue
        if cmd is None:
            raise ErroArte("SVG com caminho inválido")
        rel = cmd.islower()
        C = cmd.upper()
        try:
            if C == "M":
                fecha(False)
                nx, ny = num(), num()
                x, y = (x + nx, y + ny) if rel else (nx, ny)
                cur, ini = [(x, y)], (x, y)
                cmd = "l" if rel else "L"    # pares seguintes do M são L
                ctrl = None
            elif C == "L":
                nx, ny = num(), num()
                x, y = (x + nx, y + ny) if rel else (nx, ny)
                cur = (cur or [(x, y)]) + [(x, y)]
                ctrl = None
            elif C == "H":
                nx = num()
                x = x + nx if rel else nx
                cur = (cur or [(x, y)]) + [(x, y)]
                ctrl = None
            elif C == "V":
                ny = num()
                y = y + ny if rel else ny
                cur = (cur or [(x, y)]) + [(x, y)]
                ctrl = None
            elif C in "CSQT":
                if C == "C":
                    a = [num() for _ in range(6)]
                    p1, p2, p3 = a[0:2], a[2:4], a[4:6]
                elif C == "S":
                    a = [num() for _ in range(4)]
                    p2, p3 = a[0:2], a[2:4]
                    p1 = None
                elif C == "Q":
                    a = [num() for _ in range(4)]
                    p1, p3 = a[0:2], a[2:4]
                else:
                    p3 = [num(), num()]
                    p1 = None
                if rel:
                    if p1 is not None:
                        p1 = [p1[0] + x, p1[1] + y]
                    if C in "CS":
                        p2 = [p2[0] + x, p2[1] + y]
                    p3 = [p3[0] + x, p3[1] + y]
                if p1 is None:   # reflexo do controle anterior
                    p1 = [2 * x - ctrl[0], 2 * y - ctrl[1]] if ctrl else [x, y]
                cur = cur or [(x, y)]
                n = 16
                for k in range(1, n + 1):
                    t = k / n
                    if C in "CS":
                        px = (1 - t) ** 3 * x + 3 * (1 - t) ** 2 * t * p1[0] + 3 * (1 - t) * t * t * p2[0] + t ** 3 * p3[0]
                        py = (1 - t) ** 3 * y + 3 * (1 - t) ** 2 * t * p1[1] + 3 * (1 - t) * t * t * p2[1] + t ** 3 * p3[1]
                    else:
                        px = (1 - t) ** 2 * x + 2 * (1 - t) * t * p1[0] + t * t * p3[0]
                        py = (1 - t) ** 2 * y + 2 * (1 - t) * t * p1[1] + t * t * p3[1]
                    cur.append((px, py))
                ctrl = p2 if C in "CS" else p1
                x, y = p3
            elif C == "A":
                rx, ry, rot, g_, h_, nx, ny = [num() for _ in range(7)]
                if rel:
                    nx, ny = x + nx, y + ny
                cur = (cur or [(x, y)]) + _arco((x, y), rx, ry, rot, bool(g_), bool(h_), (nx, ny))
                x, y = nx, ny
                ctrl = None
            else:
                i += 1
        except (IndexError, ValueError):
            break
    fecha(False)
    return subs


def _estilo(el, herdado):
    e = dict(herdado)
    for k in ("fill", "stroke", "stroke-width", "fill-rule", "display", "visibility", "opacity", "fill-opacity"):
        if el.get(k) is not None:
            e[k] = el.get(k).strip()
    for parte in (el.get("style") or "").split(";"):
        if ":" in parte:
            k, v = parte.split(":", 1)
            e[k.strip()] = v.strip()
    return e


def _clara(cor):
    c = (cor or "").strip().lower()
    if c in CORES_CLARAS:
        return True
    m = re.match(r"^#([0-9a-f]{6})$", c)
    if m:
        r, g, b = (int(m.group(1)[k:k + 2], 16) for k in (0, 2, 4))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b > 235
    return False


def _forma(el, tag):
    """Elemento -> lista de (pontos, fechado)."""
    def f(k, d=0.0):
        n = re.findall(NUM, el.get(k) or "")
        return float(n[0]) if n else d
    if tag == "path":
        return _caminho(el.get("d"))
    if tag == "rect":
        x, y, w, h = f("x"), f("y"), f("width"), f("height")
        rx = f("rx", f("ry", 0))
        if w <= 0 or h <= 0:
            return []
        rx = min(rx, w / 2 - 1e-6, h / 2 - 1e-6)
        if rx > 0:
            pg = box(x + rx, y + rx, x + w - rx, y + h - rx).buffer(rx, 16)
            return [(list(pg.exterior.coords), True)]
        return [([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], True)]
    if tag in ("circle", "ellipse"):
        cx, cy = f("cx"), f("cy")
        rx = f("r") if tag == "circle" else f("rx")
        ry = f("r") if tag == "circle" else f("ry")
        if rx <= 0 or ry <= 0:
            return []
        a = np.linspace(0, 2 * math.pi, 72, endpoint=False)
        return [(list(zip(cx + rx * np.cos(a), cy + ry * np.sin(a))), True)]
    if tag in ("polygon", "polyline"):
        n = [float(v) for v in re.findall(NUM, el.get("points") or "")]
        pts = list(zip(n[0::2], n[1::2]))
        return [(pts, tag == "polygon")] if len(pts) >= 2 else []
    if tag == "line":
        return [([(f("x1"), f("y1")), (f("x2"), f("y2"))], False)]
    return []


def _geom_elemento(subs, M, est):
    """Subcaminhos já com a matriz -> área pintada (preenchimento e/ou contorno)."""
    def tr(pts):
        a = np.asarray(pts, float)
        b = np.c_[a, np.ones(len(a))] @ M.T
        return b[:, :2]
    escala = math.sqrt(abs(np.linalg.det(M[:2, :2]))) or 1.0
    fill = est.get("fill", "black").lower()
    stroke = est.get("stroke", "none").lower()
    partes = []
    if fill != "none":
        pols = [Polygon(tr(p)).buffer(0) for p, _ in subs if len(p) >= 3]
        pols = [p for p in pols if not p.is_empty]
        if pols:
            if est.get("fill-rule", "nonzero") == "evenodd" or len(pols) > 1:
                g = Polygon()
                for p in pols:      # par/ímpar: furos de letras e anéis (no SVG comum dá o mesmo que o nonzero)
                    g = g.symmetric_difference(p)
            else:
                g = pols[0]
            partes.append(g)
    if stroke != "none":
        try:
            sw = float(re.findall(NUM, est.get("stroke-width", "1"))[0])
        except (IndexError, ValueError):
            sw = 1.0
        for p, fechado in subs:
            q = tr(p)
            if fechado:
                q = np.vstack([q, q[:1]])
            if len(q) >= 2:
                partes.append(LineString(q).buffer(sw * escala / 2, 8))
    return unary_union(partes) if partes else Polygon(), _clara(fill) and fill != "none"


IGNORAR = {"defs", "clipPath", "mask", "symbol", "title", "desc", "metadata", "style", "pattern", "marker",
           "linearGradient", "radialGradient", "filter", "text", "image", "script", "foreignObject"}


def ler_svg(caminho):
    dados = open(caminho, "rb").read()
    if len(dados) > MAX_BYTES:
        raise ErroArte("SVG grande demais")
    if b"<!ENTITY" in dados:
        raise ErroArte("SVG com entidades XML (não aceitas por segurança)")
    try:
        raiz = ET.fromstring(dados)
    except ET.ParseError as e:
        raise ErroArte(f"o SVG não abriu: {e}")
    tem_texto = [False]
    acum = [Polygon()]

    def tag_de(el):
        return el.tag.split("}")[-1] if isinstance(el.tag, str) else ""

    def anda(el, M, est):
        t = tag_de(el)
        if t in IGNORAR:
            if t == "text":
                tem_texto[0] = True
            return
        est = _estilo(el, est)
        if est.get("display") == "none" or est.get("visibility") == "hidden" or est.get("opacity") in ("0", "0.0"):
            return
        M = M @ _mat(el.get("transform"))
        subs = _forma(el, t)
        if subs:
            g, clara = _geom_elemento(subs, M, est)
            if not g.is_empty:
                # pintura em ordem: forma clara por cima apaga o que estava embaixo (fundo branco não conta)
                acum[0] = acum[0].difference(g) if clara else acum[0].union(g)
        for filho in el:
            anda(filho, M, est)

    anda(raiz, np.eye(3), {})
    g = limpar(acum[0])
    if g.is_empty:
        raise ErroArte("o SVG não tem formas preenchidas" + (" (texto do SVG não é lido: converta em curvas)"
                                                             if tem_texto[0] else ""))
    return affinity.scale(g, 1, -1, origin=(0, 0)), tem_texto[0]    # SVG tem y para baixo


# ------------------------------------------------------------------ entrada única
def ler(caminho, p):
    """Arquivo -> (polígono, notas)."""
    if not caminho or not os.path.isfile(caminho):
        raise ErroArte("escolha ou envie o arquivo do desenho (STL, SVG, PNG ou JPG)")
    if os.path.getsize(caminho) > MAX_BYTES * 4:
        raise ErroArte("arquivo grande demais para o desenho")
    ext = os.path.splitext(caminho)[1].lower()
    notas = []
    if ext == ".stl":
        g, como = ler_stl(caminho, p.get("arte_stl", "auto"))
        notas.append("STL: " + ("só as partes mais altas (o relevo)" if como == "topo" else "silhueta vista de cima"))
    elif ext == ".svg":
        g, tinha_texto = ler_svg(caminho)
        if tinha_texto:
            notas.append("o SVG tem texto que não foi lido: converta o texto em curvas no editor")
    elif ext in (".png", ".jpg", ".jpeg"):
        g, cheio = ler_imagem(caminho, p.get("arte_limiar", 50), p.get("arte_inverter", False))
        if cheio > 0.6:
            notas.append("o desenho ocupa quase toda a imagem: talvez precise de Inverter claro/escuro")
    else:
        raise ErroArte("o desenho aceita STL, SVG, PNG ou JPG")
    if g.is_empty or g.area <= 0:
        raise ErroArte("o desenho ficou vazio")
    return g, notas


def posicionar(g, larg, x=0.0, y=0.0, rot=0.0):
    """Centra no meio do retângulo envolvente, escala para a largura pedida (mm), gira e leva para (x, y)."""
    x0, y0, x1, y1 = g.bounds
    g = affinity.translate(g, -(x0 + x1) / 2, -(y0 + y1) / 2)
    k = larg / max(x1 - x0, 1e-9)
    g = affinity.scale(g, k, k, origin=(0, 0))
    if rot:
        g = affinity.rotate(g, rot, origin=(0, 0))
    return limpar(affinity.translate(g, x, y))


def pontes(g, larg):
    """Vazado: cada ilha (furo dentro do desenho) ganha uma ponte para cima, senão cai ao imprimir."""
    cortes = []
    for pg in poligonos(g):
        topo = pg.bounds[3] + 1
        for anel in pg.interiors:
            pt = Polygon(anel).representative_point()
            cortes.append(box(pt.x - larg / 2, pt.y, pt.x + larg / 2, topo))
    return (limpar(g.difference(unary_union(cortes))), len(cortes)) if cortes else (g, 0)


def sem_furos(g):
    return limpar(unary_union([Polygon(pg.exterior) for pg in poligonos(g)]))


def moldura(g, margem, raio=3.0):
    """Retângulo arredondado em volta do desenho (fundo do positivo)."""
    x0, y0, x1, y1 = g.bounds
    r = min(raio, (x1 - x0) / 2 + margem, (y1 - y0) / 2 + margem)
    return box(x0 - margem + r, y0 - margem + r, x1 + margem - r, y1 + margem - r).buffer(r, 16)


if __name__ == "__main__":   # conferência rápida: python arte.py arquivo
    gg, nn = ler(sys.argv[1], {})
    print(gg.bounds, gg.area, nn)
