"""Prévia de malhas em PNG só com pillow (sem matplotlib nem OpenGL), comum aos geradores.

Projeção ortográfica, sombreamento de Lambert e algoritmo do pintor (triângulos do fundo para a frente), com
supersampling 2× para suavizar as bordas. Serve para algumas dezenas de milhares de triângulos.
"""
import math

import numpy as np

FUNDO = (43, 43, 43)
FONTES = ("/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf",
          "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf",
          "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


def fonte(tam):
    from PIL import ImageFont
    for f in FONTES:
        try:
            return ImageFont.truetype(f, tam)
        except OSError:
            continue
    return ImageFont.load_default()


def rot(ax=0.0, ay=0.0, az=0.0):
    """Matriz de rotação (graus), aplicada X, depois Y, depois Z."""
    a, b, c = (math.radians(t) for t in (ax, ay, az))
    rx = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    ry = np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]])
    rz = np.array([[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]])
    return rz @ ry @ rx


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


# vistas prontas (depois da rotação o observador olha para -Z: z maior = mais perto). A rotação de vista
# (inclinação) vem por fora: vista = inclinação @ posição.
_TRAS = rot(ay=180)                         # por trás: o desenho da traseira aparece como na mão
VISTAS = {
    "traseira": rot(ax=-16) @ _TRAS,
    "frente": rot(ax=-16),
    "3/4": rot(ax=-52) @ rot(az=-30),
    "3/4_tras": rot(ax=-50) @ rot(az=25) @ _TRAS,
    "lado": rot(ay=-90),                    # lado X+ (botões): topo para cima, tela à esquerda
    "lado_esq": rot(ay=90),
    "base": rot(ax=-90),
}


def projetar(pecas, R):
    """Vértices rotacionados de todas as peças (para medir o enquadramento)."""
    return np.vstack([np.asarray(v) @ R.T for v, _, _ in pecas])


def desenhar(pecas, R, escala, tam, centro=None, ss=2, luz=(-0.45, 0.55, 0.70)):
    """Imagem RGB tam=(w, h) da vista R; escala em px/mm (antes do supersampling). Z-buffer por triângulo."""
    from PIL import Image
    w, h = tam
    W, H = w * ss, h * ss
    todos = projetar(pecas, R)
    if centro is None:
        centro = (todos.min(0) + todos.max(0)) / 2
    zmin, zmax = float(todos[:, 2].min()), float(todos[:, 2].max())
    luz = np.asarray(luz, float) / np.linalg.norm(luz)
    zbuf = np.full((H, W), -np.inf)
    cor = np.zeros((H, W, 3), float)
    k = escala * ss
    for v, f, c in pecas:
        vr = np.asarray(v, float) @ R.T
        t = vr[np.asarray(f)]
        n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        nn = np.linalg.norm(n, axis=1)
        ok = (nn > 1e-12) & (n[:, 2] > 0)                       # só faces voltadas para quem olha
        t, n = t[ok], n[ok] / nn[ok, None]
        sh = 0.30 + 0.70 * np.clip(n @ luz, 0, 1)
        base = np.array(hex_rgb(c) if isinstance(c, str) else c, float)
        cores = np.clip(base[None, :] * sh[:, None], 0, 255)
        X = (t[:, :, 0] - centro[0]) * k + W / 2
        Y = H / 2 - (t[:, :, 1] - centro[1]) * k
        Z = t[:, :, 2]
        x0 = np.clip(np.floor(X.min(1)).astype(int), 0, W - 1)
        x1 = np.clip(np.ceil(X.max(1)).astype(int), 0, W - 1)
        y0 = np.clip(np.floor(Y.min(1)).astype(int), 0, H - 1)
        y1 = np.clip(np.ceil(Y.max(1)).astype(int), 0, H - 1)
        for i in range(len(t)):
            if x1[i] < x0[i] or y1[i] < y0[i]:
                continue
            xs = np.arange(x0[i], x1[i] + 1) + 0.5
            ys = np.arange(y0[i], y1[i] + 1) + 0.5
            gx, gy = np.meshgrid(xs, ys)
            (ax_, bx, cx), (ay_, by, cy) = X[i], Y[i]
            den = (by - cy) * (ax_ - cx) + (cx - bx) * (ay_ - cy)
            if abs(den) < 1e-12:
                continue
            l1 = ((by - cy) * (gx - cx) + (cx - bx) * (gy - cy)) / den
            l2 = ((cy - ay_) * (gx - cx) + (ax_ - cx) * (gy - cy)) / den
            l3 = 1 - l1 - l2
            dentro = (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
            if not dentro.any():
                continue
            zz = l1 * Z[i, 0] + l2 * Z[i, 1] + l3 * Z[i, 2]
            sub = zbuf[y0[i]:y1[i] + 1, x0[i]:x1[i] + 1]
            m = dentro & (zz > sub)
            sub[m] = zz[m]
            cor[y0[i]:y1[i] + 1, x0[i]:x1[i] + 1][m] = cores[i]
    # dica de profundidade por pixel: o que está mais longe escurece um pouco
    vis = np.isfinite(zbuf)
    prof = np.where(vis, (zbuf - zmin) / max(zmax - zmin, 1e-6), 0)
    cor *= (0.80 + 0.20 * prof)[:, :, None]
    # contorno onde a profundidade salta (> ~0,12 mm): baixo-relevo raso aparece mesmo de frente
    zf = np.where(vis, zbuf, zmin - 50.0)
    salto = np.zeros_like(vis)
    lim = 0.12
    salto[:, 1:] |= np.abs(np.diff(zf, axis=1)) > lim
    salto[:, :-1] |= np.abs(np.diff(zf, axis=1)) > lim
    salto[1:, :] |= np.abs(np.diff(zf, axis=0)) > lim
    salto[:-1, :] |= np.abs(np.diff(zf, axis=0)) > lim
    cor[salto & vis] *= 0.62
    cor[~vis] = FUNDO
    return Image.fromarray(np.clip(cor, 0, 255).astype(np.uint8)).resize((w, h), Image.LANCZOS)


def painel(pecas, vistas, caminho, titulo="", legenda=(), altura=560, miniatura=None, miniatura_vista="3/4"):
    """PNG com as vistas na MESMA escala (px/mm), título em cima e legenda embaixo.
    vistas: [(rótulo, chave de VISTAS ou matriz 3×3)] numa linha, ou [[...], [...]] em várias linhas (altura = de cada
    linha: as linhas usam a escala da primeira). miniatura: caminho de um JPG 300×300 da vista miniatura_vista."""
    from PIL import Image, ImageDraw
    linhas = vistas if vistas and isinstance(vistas[0], list) else [vistas]
    linhas = [[(r, VISTAS[k] if isinstance(k, str) else k) for r, k in ln] for ln in linhas]
    ext = [[projetar(pecas, R) for _, R in ln] for ln in linhas]
    escala = altura / (max(float(np.ptp(e[:, 1])) for e in ext[0]) * 1.06)
    blocos = []   # (imagens, larguras, altura px) por linha
    for ln, ex in zip(linhas, ext):
        alt = int(max(float(np.ptp(e[:, 1])) for e in ex) * escala * 1.06) + 10
        lws = [max(int(np.ptp(e[:, 0]) * escala * 1.06) + 20, 110) for e in ex]
        blocos.append(([desenhar(pecas, R, escala, (lw, alt)) for (_, R), lw in zip(ln, lws)], lws, alt))
    largura = max(sum(lws) + 10 * (len(lws) + 1) for _, lws, _ in blocos)
    topo = 34 if titulo else 8
    faixa = 12 + 22 * len(legenda) if legenda else 8
    out = Image.new("RGB", (largura, topo + sum(alt + 26 for _, _, alt in blocos) + faixa), (30, 30, 30))
    dr = ImageDraw.Draw(out)
    f15, f13 = fonte(15), fonte(13)
    if titulo:
        dr.text((12, 9), titulo, fill=(232, 232, 232), font=f15)
    y = topo
    for (ims, lws, alt), ln in zip(blocos, linhas):
        x = (largura - sum(lws) - 10 * (len(lws) - 1)) // 2      # linha centrada
        for im, lw, (rot_, _) in zip(ims, lws, ln):
            out.paste(im, (x, y))
            dr.text((x + 4, y + alt + 3), rot_, fill=(190, 190, 190), font=f13)
            x += lw + 10
        y += alt + 26
    y += 2
    for cor, texto in legenda:
        dr.rectangle([12, y + 2, 28, y + 18], fill=cor, outline=(136, 136, 136))
        dr.text((38, y + 1), f"{cor}  {texto}", fill=(232, 232, 232), font=f15)
        y += 22
    out.save(caminho, optimize=True)
    if miniatura:
        R = VISTAS[miniatura_vista] if isinstance(miniatura_vista, str) else miniatura_vista
        e = projetar(pecas, R)
        esc = 280 / max(float(np.ptp(e[:, 0])), float(np.ptp(e[:, 1])))
        desenhar(pecas, R, esc, (300, 300)).save(miniatura, quality=88)
