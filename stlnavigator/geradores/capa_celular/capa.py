"""Geometria da capa de celular (manifold3d).

Veio do gerar_capa_g82.py (pasta "Capa Moto G82/moto-g82", capa v4): mesma geometria, agora com os parâmetros
recebidos em `p` (dict) em vez de globais, para servir a qualquer telefone do cadastro.

Sistema de coordenadas (vista de FRENTE, tela para cima): X+ = lado dos botões, Y+ = topo do aparelho,
Z = 0 na face externa da traseira (a que vai na mesa), Z+ para a tela. Tudo que é desenho na traseira é feito
"visto por trás" e espelhado em X (mirror) para cair certo.
"""
import math
import sys
from pathlib import Path

import numpy as np
from manifold3d import CrossSection, JoinType, Manifold, OpType

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "moeda_baioneta"))
import baioneta as bai  # noqa: E402  (mesmas abas/entalhes da moeda: BAI_LUGS, BAI_E1, BAI_E2, setor)

SEG = 64


# ------------------------------------------------------------------ primitivas
def rrect(w, h, r, segs=SEG):
    """Retângulo arredondado centrado na origem."""
    r = max(0.01, min(r, w / 2 - 0.01, h / 2 - 0.01))
    return CrossSection.square([w - 2 * r, h - 2 * r], center=True).offset(
        r, JoinType.Round, circular_segments=segs)


def slab(cs, z0, z1):
    return cs.extrude(z1 - z0).translate([0, 0, z0])


def box(x0, x1, y0, y1, z0, z1):
    return Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])


def _posicionar(m, x0, y0, z0):
    bb = m.bounding_box()
    return m.translate([x0 - bb[0], y0 - bb[1], z0 - bb[2]])


def janela_x(y0, y1, z0, z1, r, x0, x1):
    """Furo de cantos arredondados no plano YZ, atravessando X de x0 a x1."""
    m = rrect(z1 - z0, y1 - y0, r).extrude(x1 - x0).rotate([0, 90, 0])
    return _posicionar(m, x0, y0, z0)


def janela_y(x0, x1, z0, z1, r, y0, y1):
    """Furo de cantos arredondados no plano XZ, atravessando Y de y0 a y1."""
    m = rrect(x1 - x0, z1 - z0, r).extrude(y1 - y0).rotate([90, 0, 0])
    return _posicionar(m, x0, y0, z0)


def janela_x_chanfrada(y0, y1, z0, z1, r, x_in, x_out, cf):
    """Janela na parede X+ com chanfro de 45° para fora (x_out = face externa)."""
    return Manifold.batch_hull([
        janela_x(y0, y1, z0, z1, r, x_in, x_out - cf),
        janela_x(y0 - cf, y1 + cf, z0 - cf, z1 + cf, r + cf, x_out, x_out + 1.5),
    ])


def janela_y_chanfrada(x0, x1, z0, z1, r, y_in, y_out, cf):
    """Janela na parede Y- (base) com chanfro de 45° para fora (y_out = face externa)."""
    return Manifold.batch_hull([
        janela_y(x0, x1, z0, z1, r, y_out + cf, y_in),
        janela_y(x0 - cf, x1 + cf, z0 - cf, z1 + cf, r + cf, y_out - 1.5, y_out),
    ])


# ------------------------------------------------------------------ baioneta (lado da capa)
def baioneta_capa(p):
    """(corte, acrescimo) em coordenadas de trás, centrados na moeda, z=0 na face externa."""
    rm = p["moeda_diam"] / 2 + p["moeda_folga"]
    prof = p["moeda_prof"]                                           # moeda apoiada no fundo, rente à traseira
    r_in = p["bai_r_topo"] + p["bai_folga_r"]
    h_lug = p["moeda_prof"] - p["bai_aba_esp"] - p["bai_folga_z"]    # abas da capa (canal = aba da moeda + folga)
    corte = slab(CrossSection.circle(rm, 128), -1, prof)
    pecas = []
    for a in bai.BAI_LUGS:
        pecas.append(slab(bai.setor(r_in, rm + 0.6, a, a + p["bai_lug_ang"]), 0, h_lug))               # aba
        pecas.append(slab(bai.setor(r_in, rm + 0.6, a - bai.BAI_E1 + 1.5, a - 1.0, 12), 0, prof + 0.01))  # batente
        if p["bai_ressalto"] > 0:  # ressalto em rampa sob a aba, no meio dela
            c = a + p["bai_lug_ang"] / 2
            pecas.append(Manifold.batch_hull([
                slab(bai.setor(r_in + 0.2, rm - 0.1, c - 4, c + 4, 8), h_lug - 0.01, h_lug),
                slab(bai.setor(r_in + 0.2, rm - 0.1, c - 1.5, c + 1.5, 4), h_lug + p["bai_ressalto"] - 0.01,
                     h_lug + p["bai_ressalto"]),
            ]))
    return corte, Manifold.batch_boolean(pecas, OpType.Add)


# ------------------------------------------------------------------ emblema original (fantasminha)
def emblema(altura):
    """Corpo arredondado, barra ondulada, olhos e bochechas como ilhas + estrelinhas (visto por trás)."""
    s = altura / 46.0
    corpo = CrossSection.circle(15 * s, SEG).translate([0, 8 * s])
    corpo = corpo + CrossSection.square([30 * s, 22 * s]).translate([-15 * s, -14 * s])
    for i in range(4):
        cx = (-11.25 + i * 7.5) * s
        corpo = corpo - CrossSection.circle(3.75 * s, 32).translate([cx, -14 * s])
    braco = CrossSection.circle(4 * s, 32).scale([1.0, 0.6])
    corpo = corpo + braco.translate([-15.5 * s, 0]) + braco.translate([15.5 * s, 0])
    olho = CrossSection.circle(3.0 * s, 32).scale([0.8, 1.15])
    rosto = olho.translate([-5.5 * s, 9 * s]) + olho.translate([5.5 * s, 9 * s])
    boca = (CrossSection.circle(3.2 * s, 32) - CrossSection.circle(2.0 * s, 32)) \
        ^ CrossSection.square([7 * s, 4 * s]).translate([-3.5 * s, -4 * s])
    rosto = rosto + boca.translate([0, 3.5 * s])
    bochecha = CrossSection.circle(1.6 * s, 24)
    rosto = rosto + bochecha.translate([-10 * s, 4 * s]) + bochecha.translate([10 * s, 4 * s])
    figura = corpo - rosto

    def estrela(r):
        pts = []
        for k in range(10):
            a = math.pi / 2 + k * math.pi / 5
            rr = r if k % 2 == 0 else r * 0.45
            pts.append([rr * math.cos(a), rr * math.sin(a)])
        return CrossSection([pts])

    figura = figura + estrela(4.2 * s).translate([-17 * s, 22 * s])
    figura = figura + estrela(3.0 * s).translate([19 * s, 17 * s])
    figura = figura + estrela(2.4 * s).translate([-20 * s, -10 * s])
    return figura


def textura_hex(p, ow, oh):
    """Hexágonos (vistos de trás e de frente são iguais) cobrindo a traseira inteira."""
    r = p["hex_r"]
    dx = math.sqrt(3) * r
    dy = 1.5 * r
    hr = r - p["hex_parede"] / math.sqrt(3)
    hexpts = [[hr * math.cos(math.pi / 6 + k * math.pi / 3), hr * math.sin(math.pi / 6 + k * math.pi / 3)]
              for k in range(6)]
    base_hex = CrossSection([hexpts])
    rows = int(oh / dy) + 2
    cols = int(ow / dx) + 2
    hexs = []
    for j in range(-rows // 2, rows // 2 + 1):
        for i in range(-cols // 2, cols // 2 + 1):
            hexs.append(base_hex.translate([i * dx + (dx / 2 if j % 2 else 0), j * dy]))
    return CrossSection.batch_boolean(hexs, OpType.Add)


def _grade_hex(dx, dy, ow, oh, forma):
    """Cópias de `forma` em grade hexagonal (linhas alternadas deslocadas), cobrindo ow × oh."""
    rows, cols = int(oh / dy) + 3, int(ow / dx) + 3
    return CrossSection.batch_boolean([forma.translate([i * dx + (dx / 2 if j % 2 else 0), j * dy])
                                       for j in range(-rows // 2, rows // 2 + 1)
                                       for i in range(-cols // 2, cols // 2 + 1)], OpType.Add)


def de_shapely(geo):
    """Polígonos do shapely -> CrossSection (externo anti-horário, furos horários)."""
    from shapely.geometry import MultiPolygon, Polygon
    from shapely.geometry.polygon import orient
    if geo.is_empty:
        return CrossSection()
    polys = [geo] if isinstance(geo, Polygon) else [g for g in getattr(geo, "geoms", []) if isinstance(g, (Polygon, MultiPolygon))]
    aneis = []
    for pg in polys:
        for q in ([pg] if isinstance(pg, Polygon) else pg.geoms):
            q = orient(q, 1.0)
            aneis.append([list(c) for c in q.exterior.coords[:-1]])
            aneis += [[list(c) for c in r.coords[:-1]] for r in q.interiors]
    return CrossSection(aneis) if aneis else CrossSection()


def _ondas(p, ow, oh, vazado):
    """Ondas paralelas um pouco irregulares (fase e amplitude variam devagar), como listras."""
    from shapely.geometry import LineString
    r, w = p["hex_r"], p["hex_parede"]
    passo = 2 * r + w
    xs = np.linspace(-ow / 2 - 5, ow / 2 + 5, 160)
    linhas = []
    n = int(oh / passo) + 4
    for j in range(-n // 2, n // 2 + 1):
        y0 = j * passo
        amp = r * (1.1 + 0.35 * math.sin(y0 / 23.0))
        fase = y0 / 17.0
        linhas.append(LineString(np.column_stack([xs, y0 + amp * np.sin(2 * math.pi * xs / (ow * 0.85) + fase)])))
    return _rede(linhas, w, ow, oh, vazado)


def _celulas(p, ow, oh, vazado):
    """Células irregulares (Voronoi de pontos numa grade sacudida, semente fixa), como a pele da girafa."""
    from shapely.geometry import MultiPoint, box as sbox
    from shapely.ops import voronoi_diagram
    r, w = p["hex_r"], p["hex_parede"]
    passo = 3.2 * r
    rng = np.random.RandomState(int(p.get("semente", 7)))
    nx, ny = int(ow / passo) + 4, int(oh / passo) + 4
    pts = [((i - nx / 2) * passo + rng.uniform(-0.3, 0.3) * passo + (passo / 2 if j % 2 else 0),
            (j - ny / 2) * passo + rng.uniform(-0.3, 0.3) * passo) for j in range(ny) for i in range(nx)]
    caixa = sbox(-ow / 2 - passo, -oh / 2 - passo, ow / 2 + passo, oh / 2 + passo)
    cel = [c.intersection(caixa) for c in voronoi_diagram(MultiPoint(pts), envelope=caixa).geoms]
    return _rede([c.exterior for c in cel if not c.is_empty], w, ow, oh, vazado)


def _rede(linhas, w, ow, oh, vazado):
    """Padrão de sulcos: as linhas engrossadas (baixo-relevo / colorido) ou, no vazado, o que sobra entre elas
    (as células viram furos e as linhas ficam como a rede que segura a traseira)."""
    from shapely.geometry import box as sbox
    rede = _uniao([l.buffer(w / 2, cap_style="flat", join_style="round") for l in linhas])
    if not vazado:
        return de_shapely(rede)
    return de_shapely(sbox(-ow / 2 - 5, -oh / 2 - 5, ow / 2 + 5, oh / 2 + 5).difference(rede))


def _kumiko(p, ow, oh, vazado):
    """Asanoha (kumiko japonês): grade de triângulos e, em cada um, linhas do centro aos 3 vértices."""
    from shapely.geometry import LineString
    r, w = p["hex_r"], p["hex_parede"]
    L = 3.4 * r
    h = L * math.sqrt(3) / 2
    linhas = []
    nx, ny = int(ow / L) + 4, int(oh / h) + 4
    for j in range(-ny // 2, ny // 2 + 1):
        y0 = j * h
        dx = (L / 2) if j % 2 else 0.0
        for i in range(-nx // 2, nx // 2 + 1):
            a = (i * L + dx, y0); b = (a[0] + L, y0); c = (a[0] + L / 2, y0 + h)
            d = (a[0] + L / 2, y0 + h); e = (a[0] + L, y0); f_ = (a[0] + 1.5 * L, y0 + h)
            for t in ((a, b, c), (d, e, f_)):
                cx, cy = sum(q[0] for q in t) / 3, sum(q[1] for q in t) / 3
                linhas.append(LineString([t[0], t[1], t[2], t[0]]))
                linhas += [LineString([(cx, cy), q]) for q in t]
    return _rede(linhas, w, ow, oh, vazado)


def _aneis(p, ow, oh, vazado):
    """Shippo: anéis que se cruzam (raio R, centros numa grade de passo R·√2)."""
    from shapely.geometry import Point
    r, w = p["hex_r"], p["hex_parede"]
    R = 2.2 * r
    passo = R * math.sqrt(2)
    nx, ny = int(ow / passo) + 4, int(oh / passo) + 4
    linhas = [Point(i * passo, j * passo).buffer(R, 8).exterior
              for i in range(-nx // 2, nx // 2 + 1) for j in range(-ny // 2, ny // 2 + 1)]
    return _rede(linhas, w, ow, oh, vazado)


def _uniao(geoms):
    from shapely.ops import unary_union
    return unary_union(geoms)


def padrao_2d(p, ow, oh, centro=(0.0, 0.0), vazado=False):
    """Células do padrão da traseira (o que é rebaixado, vazado ou preenchido de outra cor).
    hex_r = tamanho da célula (raio / meio passo), hex_parede = parede entre células."""
    nome, r, w = p["textura"], p["hex_r"], p["hex_parede"]
    if nome == "hex":
        return textura_hex(p, ow, oh)
    if nome == "circulos":
        passo = 2 * r + w
        return _grade_hex(passo, passo * math.sqrt(3) / 2, ow, oh, CrossSection.circle(r, 32))
    if nome == "diamantes":
        lado = 2 * r
        d = CrossSection.square([lado, lado], center=True).rotate(45)
        passo = lado * math.sqrt(2) + w * math.sqrt(2)
        return _grade_hex(passo, passo / 2, ow, oh, d)
    if nome == "quadrados":    # grade ajustada à área: as células esticam um pouco para caber inteiras
        aw, ah = p.get("_aw", ow), p.get("_ah", oh)
        n = max(1, round((aw + w) / (2 * r + w)))
        m = max(1, round((ah + w) / (2 * r + w)))
        cw, chh = (aw - (n - 1) * w) / n, (ah - (m - 1) * w) / m
        return CrossSection.batch_boolean([CrossSection.square([cw, chh]).translate([-aw / 2 + i * (cw + w), -ah / 2 + j * (chh + w)])
                                           for i in range(n) for j in range(m)], OpType.Add)
    if nome == "cruzes":       # sinais de + em grade alternada
        braco = max(r * 0.55, 0.8)
        cruz = CrossSection.square([2 * r, braco], center=True) + CrossSection.square([braco, 2 * r], center=True)
        passo = 2 * r + w
        return _grade_hex(passo, passo * 0.75, ow, oh, cruz)
    if nome == "blocos":       # tijolos (retângulos 2:1 em fiadas desencontradas)
        tij = CrossSection.square([2 * r, r], center=True)
        return _grade_hex(2 * r + w, r + w, ow, oh, tij)
    if nome == "linhas":       # sulcos horizontais (como as capas "banded")
        passo = r + w
        n = int(oh / passo) + 3
        return CrossSection.batch_boolean([CrossSection.square([ow + 10, r], center=True).translate([0, j * passo])
                                           for j in range(-n // 2, n // 2 + 1)], OpType.Add)
    if nome == "ranhuras":     # ranhuras finas e regulares na face da mesa (acabamento + pegada), tamanho fixo
        passo, larg = 2.2, 1.1
        n = int(oh / passo) + 3
        return CrossSection.batch_boolean([CrossSection.square([ow + 10, larg], center=True).translate([0, j * passo])
                                           for j in range(-n // 2, n // 2 + 1)], OpType.Add)
    if nome == "fendas":       # fendas verticais arredondadas, em linhas alternadas
        larg, comp = r, 4 * r
        f = rrect(larg, comp, larg / 2 - 0.01, 24)
        return _grade_hex(larg + w + r * 0.6, comp + w, ow, oh, f)
    if nome == "paineis":      # poucas janelas grandes (2 colunas desencontradas), como as capas "bento"
        aw, ah = p.get("_aw", ow), p.get("_ah", oh)
        cam = p.get("_cam")
        g = w + 1.0
        cw = (aw - g) / 2
        def col(x0, alturas):
            topo = ah / 2
            if cam and x0 < cam[1] and x0 + cw > cam[0]:      # a câmera está nesta coluna: começa abaixo dela
                topo = min(topo, cam[2] - g)
            alt = topo + ah / 2
            tot, y, out = sum(alturas), topo, []
            for a in alturas:
                hh = (alt - g * (len(alturas) - 1)) * a / tot
                out.append(CrossSection.square([cw, hh]).translate([x0, y - hh]))
                y -= hh + g
            return out
        return CrossSection.batch_boolean(col(-aw / 2, [3, 1]) + col(g / 2, [1, 3]), OpType.Add)
    if nome == "ondas":
        return _ondas(p, ow, oh, vazado)
    if nome == "kumiko":
        return _kumiko(p, ow, oh, vazado)
    if nome == "aneis":
        return _aneis(p, ow, oh, vazado)
    if nome == "celulas":
        return _celulas(p, ow, oh, vazado)
    if nome == "polar":        # anéis cortados por raios, em volta do centro
        pecas, raio, k = [], r, 0
        rmax = math.hypot(ow, oh) / 2 + r
        while raio < rmax:
            n = max(6, int(2 * math.pi * (raio + r) / (3 * r)))
            ang = 360.0 / n
            gap = math.degrees(w / max(raio + r / 2, 1))
            anel = CrossSection.circle(raio + r, 96) - CrossSection.circle(raio, 96)
            for i in range(n):
                a0 = i * ang + (ang / 2 if k % 2 else 0)
                pecas.append(anel ^ _setor_cs(raio + r + 1, a0 + gap / 2, a0 + ang - gap / 2))
            raio += r + w
            k += 1
        return CrossSection.batch_boolean(pecas, OpType.Add).translate(list(centro))
    raise ValueError(nome)


def _setor_cs(r, a0, a1, segs=16):
    pts = [[0.0, 0.0]] + [[r * math.cos(math.radians(a0 + (a1 - a0) * t / segs)),
                           r * math.sin(math.radians(a0 + (a1 - a0) * t / segs))] for t in range(segs + 1)]
    return CrossSection([pts])


def mm(x, casas=1):
    return f"{x:.{casas}f}".replace(".", ",")


def ajustar(p):
    """Ajustes que dependem de outros campos. Devolve (p ajustado, avisos)."""
    p, avisos = dict(p), []
    cr = p.get("cam_ressalto", 0) or 0
    if cr > p["traseira"] - 0.2:
        if p.get("proteger_camera"):
            nova = round(cr + 0.4, 2)
            avisos.append(f"traseira engrossada de {mm(p['traseira'])} para {mm(nova)} mm para a câmera "
                          f"(que sai {mm(cr)} mm) não encostar na mesa")
            p["traseira"] = nova
        elif cr > p["traseira"]:
            avisos.append(f"a câmera sai {mm(cr)} mm e a traseira tem {mm(p['traseira'])} mm: ela fica "
                          f"{mm(cr - p['traseira'])} mm para fora (ligue Proteger a câmera)")
    return p, avisos


# ------------------------------------------------------------------ medidas derivadas
def medidas(p):
    """Medidas derivadas usadas por todas as partes (dict)."""
    iw = p["fone_larg"] + 2 * p["folga_xy"]
    ih = p["fone_alt"] + 2 * p["folga_xy"]
    ir = p["fone_raio"] + p["folga_xy"]
    m = dict(iw=iw, ih=ih, ir=ir, ow=iw + 2 * p["parede"], oh=ih + 2 * p["parede"], orr=ir + p["parede"])
    m["z_cav0"] = p["traseira"]
    m["z_tela"] = m["z_cav0"] + p["fone_esp"] + p["folga_z"]
    m["z_top"] = m["z_tela"] + p["aba_alt"]
    m["zc"] = m["z_cav0"] + (p["fone_esp"] + p["folga_z"]) / 2   # meio da espessura do aparelho
    # câmera (X+ = lado dos botões, visto de frente; Y+ = topo)
    m["cam_x"] = iw / 2 - p["folga_xy"] - p["cam_margem_lado"] - p["cam_larg"] / 2
    m["cam_y"] = ih / 2 - p["folga_xy"] - p["cam_margem_topo"] - p["cam_alt"] / 2
    return m


# ------------------------------------------------------------------ capa
def construir(p):
    """Devolve {"corpo": Manifold, "desenho": {...contornos 2D da traseira para a prévia}}."""
    versao = p["tipo"]
    m = medidas(p)
    iw, ih, ir, ow, oh, orr = m["iw"], m["ih"], m["ir"], m["ow"], m["oh"], m["orr"]
    z_cav0, z_tela, z_top, zc = m["z_cav0"], m["z_tela"], m["z_top"], m["zc"]
    ch = 0.8  # chanfro externo

    # casca externa com chanfros em cima e embaixo
    casca = Manifold.batch_hull([
        slab(rrect(ow - 2 * ch, oh - 2 * ch, orr - ch), 0, 0.01),
        slab(rrect(ow, oh, orr), ch, z_top - ch),
        slab(rrect(ow - 2 * ch, oh - 2 * ch, orr - ch), z_top - 0.01, z_top),
    ])

    # reforço nos cantos (anti-impacto)
    ce = p["canto_extra"]
    if ce > 0:
        cantos = []
        for sx in (-1, 1):
            for sy in (-1, 1):
                cx = sx * (ow / 2 - orr)
                cy = sy * (oh / 2 - orr)
                c = Manifold.batch_hull([
                    slab(CrossSection.circle(orr + ce - ch, SEG).translate([cx, cy]), 0.6, 0.61),
                    slab(CrossSection.circle(orr + ce, SEG).translate([cx, cy]), 0.6 + ch, z_top - ch),
                    slab(CrossSection.circle(orr + ce - ch, SEG).translate([cx, cy]), z_top - 0.01, z_top),
                ])
                q = box(cx if sx > 0 else -200, 200 if sx > 0 else cx,
                        cy if sy > 0 else -200, 200 if sy > 0 else cy, -1, z_top + 1)
                cantos.append(c ^ q)
        casca = Manifold.batch_boolean([casca] + cantos, OpType.Add)

    # nervuras de pegada nas laterais (como as capas "rugged"): fora das aberturas e dos cantos
    y_top_fone = p["fone_alt"] / 2
    if p.get("pegada"):
        livres = {1: [], -1: []}          # faixas em Y ocupadas por aberturas, por lado
        def ocupa(lado, ini, fim, folga=2.5):
            if fim > ini:
                livres[lado].append((y_top_fone - fim - folga, y_top_fone - ini + folga))
        if p["bot_modo"] == "flex":
            ocupa(1, p["vol_ini"], p["vol_fim"], 2.5 if p.get("vol_estilo") == "janela"
                  else 2.5 + p["bot_ressalto"] + 1.2 + p.get("bot_flex_ext", 0.0))
            ocupa(1, p["pwr_ini"], p["pwr_fim"])
        elif p["bot_modo"] == "janelas":
            ocupa(1, p["pwr_ini"], p["pwr_fim"])
        else:
            ocupa(1, p["bot_ini"], p["bot_fim"])
        ocupa(1, p.get("bot2_ini", 0), p.get("bot2_fim", 0))
        ocupa(-1, p.get("esq_ini", 0), p.get("esq_fim", 0))
        pa, pl, pp = p["pegada_alt"], p["pegada_larg"], p["pegada_passo"]
        z0, z1 = ch + 0.3, z_top - ch - 0.3
        zc0, zc1 = z0 + max(pa, 1.0), z1 - max(pa, 1.0)          # crista mais curta: rampas de 45° em cima e embaixo
        ylim = oh / 2 - orr - max(ce, 0) - 1.0
        nerv = []
        for lado in (1, -1):
            n = int(ylim * 2 / pp)
            for k in range(n + 1):
                y = -ylim + pl / 2 + k * pp + (ylim * 2 - pl - n * pp) / 2
                if abs(y) > ylim - pl / 2 or any(a - pl / 2 < y < b + pl / 2 for a, b in livres[lado]):
                    continue
                if zc1 <= zc0:
                    continue
                xb = ow / 2 - 0.3
                n_ = Manifold.batch_hull([box(xb, ow / 2 + 0.01, y - pl / 2, y + pl / 2, z0, z1),
                                          box(ow / 2 + pa - 0.01, ow / 2 + pa, y - pl / 4, y + pl / 4, zc0, zc1)])
                nerv.append(n_ if lado > 0 else n_.mirror([1, 0, 0]))
        if nerv:
            casca = Manifold.batch_boolean([casca] + nerv, OpType.Add)

    # botões (lateral X+)
    flex = p["bot_modo"] == "flex"
    vol_janela = flex and p.get("vol_estilo", "linguetas") == "janela"   # volume vazado como o power
    lingueta = flex and not vol_janela
    rb = p["bot_ressalto"]
    if lingueta:
        yv0, yv1 = y_top_fone - p["vol_fim"], y_top_fone - p["vol_ini"]
        zb0, zb1 = zc - p["bot_alt"] / 2, zc + p["bot_alt"] / 2
        ext = p.get("bot_flex_ext", 0.0)    # fendas passam das pontas do botão: linguetas mais longas e macias
        mg, my = 1.2, 1.2 + ext
        if rb > 0:  # ressalto externo chanfrado sobre o volume
            casca = casca + Manifold.batch_hull([
                box(ow / 2 - 0.5, ow / 2, yv0 - my - rb, yv1 + my + rb, zb0 - mg - rb, zb1 + mg + rb),
                box(ow / 2 + rb - 0.01, ow / 2 + rb, yv0 - my, yv1 + my, zb0 - mg, zb1 + mg),
            ])

    # cavidade: prisma + aba chanfrada (45°) + abertura da tela
    aw, ah, ar = iw - 2 * p["aba"], ih - 2 * p["aba"], ir - p["aba"]
    if p.get("aba_perfil", "chanfro") == "degrau" and p["aba"] > 0 and z_top > z_tela + 0.2:
        # aba com a face de baixo plana (segura o aparelho) e chanfro de 45° só em cima, para encaixar
        ch_a = min(p["aba"], z_top - z_tela - 0.2)
        cav = Manifold.batch_boolean([
            slab(rrect(iw, ih, ir), z_cav0, z_tela),
            slab(rrect(aw, ah, ar), z_tela - 0.01, z_top + 1),
            Manifold.batch_hull([
                slab(rrect(aw, ah, ar), z_top - ch_a - 0.01, z_top - ch_a),
                slab(rrect(aw + 2 * ch_a, ah + 2 * ch_a, ar + ch_a), z_top, z_top + 0.01),
            ]),
            slab(rrect(aw + 2 * ch_a, ah + 2 * ch_a, ar + ch_a), z_top, z_top + 1),
        ], OpType.Add)
    else:
        cav = Manifold.batch_boolean([
            slab(rrect(iw, ih, ir), z_cav0, z_tela),
            Manifold.batch_hull([
                slab(rrect(iw, ih, ir), z_tela - 0.01, z_tela),
                slab(rrect(aw, ah, ar), z_tela + p["aba"] - 0.01, z_tela + p["aba"]),
            ]),
            slab(rrect(aw, ah, ar), z_tela, z_top + 1),
        ], OpType.Add)
    corpo = casca - cav

    cortes = []
    # câmera
    cx, cy = m["cam_x"], m["cam_y"]
    cam = rrect(p["cam_larg"], p["cam_alt"], p["cam_raio"]).translate([cx, cy])
    cortes.append(slab(cam, -1, z_cav0 + 0.5))
    bc = p.get("cam_bolsao", 0)
    if bc > 0:  # platô da câmera (iPhone): bolsão por dentro maior que o furo; sobra uma borda de 0,8 mm por fora
        cortes.append(slab(cam.offset(bc, JoinType.Round, circular_segments=SEG), min(0.8, z_cav0 - 0.4), z_cav0 + 0.5))
    cc = p["cam_chanfro"]
    if cc > 0:  # moldura: chanfro de 45° alargando para fora (face da mesa)
        cortes.append(Manifold.batch_hull([
            slab(cam.offset(cc, JoinType.Round, circular_segments=SEG), -1, 0),
            slab(cam, cc, cc + 0.01),
        ]))

    # cantos: bolsão de ar fechado dentro da parede (zona de amassamento)
    bol = p["canto_bolsao"]
    if bol > 0 and ce > 0:
        for sx in (-1, 1):
            for sy in (-1, 1):
                if versao == "lateral" and sy < 0:
                    continue  # cantos de baixo ficam abertos na versão lateral
                kx, ky = sx * (iw / 2 - ir), sy * (ih / 2 - ir)
                anel_c = (CrossSection.circle(ir + 0.6 + bol, SEG) -
                          CrossSection.circle(ir + 0.6, SEG)).translate([kx, ky])
                q = CrossSection.square([60, 60]).translate([kx + 0.5 if sx > 0 else kx - 60.5,
                                                             ky + 0.5 if sy > 0 else ky - 60.5])
                z_bol = z_tela - 0.6 if not p.get("alivio_cantos") else min(z_tela - 0.6, z_top - 3.0)
                if z_bol > z_cav0 + 1.6:
                    cortes.append(slab(anel_c ^ q, z_cav0 + 0.8, z_bol))

    xw_in, xw_out = iw / 2 - 1, ow / 2
    if vol_janela:
        hv = p.get("vol_alt", p["pwr_alt"])
        cortes.append(janela_x_chanfrada(y_top_fone - p["vol_fim"], y_top_fone - p["vol_ini"], zc - hv / 2, zc + hv / 2,
                                         hv / 2 - 0.01, xw_in, xw_out, 0.8))
    if lingueta:
        # volume: duas linguetas presas no meio, pontas livres nas extremidades
        g = p["bot_fresta"]
        ym = (yv0 + yv1) / 2
        raiz = p.get("bot_raiz", 4.0)
        x_corte = (xw_in, ow / 2 + rb + 1)
        l0, l1 = yv0 - ext, yv1 + ext       # pontas livres das linguetas
        for ya, yb in ((l0, ym - raiz / 2), (ym + raiz / 2, l1)):
            cortes.append(box(*x_corte, ya, yb, zb0 - g, zb0))
            cortes.append(box(*x_corte, ya, yb, zb1, zb1 + g))
        cortes.append(box(*x_corte, l0 - g, l0, zb0 - g, zb1 + g))
        cortes.append(box(*x_corte, l1, l1 + g, zb0 - g, zb1 + g))
        # rebaixo interno onde o botão do aparelho se aloja; com "espessura da lingueta" ele afina a lingueta toda
        rec = p["bot_salto"] + 0.4
        if p.get("bot_lingueta"):
            rec = max(rec, p["parede"] + rb - p["bot_lingueta"])
        cortes.append(box(iw / 2 - 0.01, iw / 2 + rec, l0 - 0.5, l1 + 0.5, zb0, zb1))
    if flex:
        # power/digital: janela aberta com chanfro para o dedo
        yp0, yp1 = y_top_fone - p["pwr_fim"], y_top_fone - p["pwr_ini"]
        hp = p["pwr_alt"]
        cortes.append(janela_x_chanfrada(yp0, yp1, zc - hp / 2, zc + hp / 2, hp / 2 - 0.01,
                                         xw_in, xw_out, 0.8))
    elif p["bot_modo"] == "janelas":
        # só janelas abertas no lado dos botões (iPhone: botão lateral; a 2ª janela é o Camera Control)
        yp0, yp1 = y_top_fone - p["pwr_fim"], y_top_fone - p["pwr_ini"]
        hp = p["pwr_alt"]
        cortes.append(janela_x_chanfrada(yp0, yp1, zc - hp / 2, zc + hp / 2, hp / 2 - 0.01, xw_in, xw_out, 0.8))
    else:
        # botões: fenda com cantos arredondados, do meio da espessura para cima
        b0 = y_top_fone - p["bot_fim"]
        b1 = y_top_fone - p["bot_ini"]
        zf0 = z_cav0 + 1.2
        fenda = rrect(2 * (z_top + 2 - zf0), b1 - b0, 3.0).extrude(20).rotate([0, 90, 0])
        bb = fenda.bounding_box()
        fenda = fenda.translate([iw / 2 - 2 - bb[0], (b0 + b1) / 2 - (bb[1] + bb[4]) / 2,
                                 zf0 - (bb[2] + bb[5]) / 2 + (z_top + 2 - zf0)])
        cortes.append(fenda)

    # 2ª janela no lado dos botões e abertura no outro lado (X-), medidas a partir do topo do aparelho
    for ini, fim, alt, lado in ((p.get("bot2_ini", 0), p.get("bot2_fim", 0), p.get("bot2_alt", 5), 1),
                                (p.get("esq_ini", 0), p.get("esq_fim", 0), p.get("esq_alt", 6), -1)):
        if fim > ini:
            alt = min(alt, z_tela - z_cav0 + 1)
            j = janela_x_chanfrada(y_top_fone - fim, y_top_fone - ini, zc - alt / 2, zc + alt / 2, alt / 2 - 0.01,
                                   xw_in, xw_out, 0.8)
            cortes.append(j if lado > 0 else j.mirror([1, 0, 0]))

    # topo: fenda para microfone / P2
    tw = p["topo_furo"]
    if tw > 0:
        fz0 = z_cav0 + 1.5
        t = rrect(tw, 2 * (z_top + 2 - fz0), 3.0).extrude(20).rotate([90, 0, 0])
        bb = t.bounding_box()
        t = t.translate([p.get("topo_x", 0) - (bb[0] + bb[3]) / 2, ih / 2 - 2 - bb[1],
                         fz0 - (bb[2] + bb[5]) / 2 + (z_top + 2 - fz0)])
        cortes.append(t)

    # fendas de alívio: separam as paredes do topo e da base dos cantos, que ficam flexíveis para pôr e tirar
    if p.get("alivio_cantos"):
        al = p["alivio_larg"]
        xs = iw / 2 - ir - al / 2 - 0.3
        for sy in ((1, -1) if versao == "bumper" else (1,)):
            for sx in (-1, 1):
                y0 = sy * (ih / 2 - 1.0)
                y1 = sy * (oh / 2 + 3.0)
                cortes.append(box(sx * xs - al / 2, sx * xs + al / 2, min(y0, y1), max(y0, y1),
                                  z_cav0 + p["alivio_base"], z_top + 1))

    if versao == "bumper" and p["base_modo"] == "furos":
        y_in, y_out = -ih / 2 + 1, -oh / 2
        uw, uh = p["usb_larg"], p["usb_alt"]
        cortes.append(janela_y_chanfrada(-uw / 2, uw / 2, zc - uh / 2, zc + uh / 2, uh / 2 - 0.01,
                                         y_in, y_out, 0.8))
        gw, gh = p["grade_larg"], p["grade_alt"]
        if gw > 0:
            for sx in {"ambos": (-1, 1), "botoes": (1,), "outro": (-1,)}[p.get("grade_lado", "ambos")]:
                gx = sx * p["grade_x"]
                cortes.append(janela_y(gx - gw / 2, gx + gw / 2, zc - gh / 2, zc + gh / 2, gh / 2 - 0.01,
                                       y_out - 1, y_in))
    elif versao == "bumper":
        bw = p["base_furo"]
        bz0 = z_cav0 + 1.0
        b = rrect(bw, 2 * (z_top + 2 - bz0), 4.0).extrude(20).rotate([90, 0, 0])
        bb = b.bounding_box()
        b = b.translate([-(bb[0] + bb[3]) / 2, -ih / 2 - 18 - bb[1],
                         bz0 - (bb[2] + bb[5]) / 2 + (z_top + 2 - bz0)])
        cortes.append(b)
    else:
        # lateral: base inteira aberta acima da traseira (o aparelho entra deslizando)
        cortes.append(box(-ow, ow, -oh, -ih / 2 + 0.01, z_cav0 + 0.01, z_top + 2))
        # cavidade estendida para trás sem aba na base (o aparelho passa)
        cortes.append(slab(rrect(iw, ih, ir), z_cav0, z_tela).translate([0, -ir, 0]))

    corpo = Manifold.batch_boolean([corpo] + cortes, OpType.Subtract)

    if lingueta:
        # pinos internos nas pontas das linguetas, encostando no botão do aparelho
        pino = rec + p["folga_xy"] - p["bot_salto"] - 0.05
        xi = iw / 2 + rec
        for ya, yb in ((yv0 + 1.5, yv0 + 4.5), (yv1 - 4.5, yv1 - 1.5)):
            corpo = corpo + box(xi - pino, xi + 0.05, ya, yb, zc - 1.0, zc + 1.0)

    if versao == "lateral" and p["trava_alt"] > 0:
        # ressalto suave na traseira, perto da abertura, segura o aparelho
        trava = Manifold.batch_hull([
            slab(CrossSection.square([iw - 16, 3.0], center=True), z_cav0 - 0.01, z_cav0),
            slab(CrossSection.square([iw - 18, 0.8], center=True), z_cav0 + p["trava_alt"] - 0.01,
                 z_cav0 + p["trava_alt"]),
        ]).translate([0, -ih / 2 + 3.5, 0])
        corpo = corpo + trava

    # ---------------- traseira: textura, emblema / moeda (face externa, z=0)
    margem = p.get("textura_margem", 4.0)
    area = rrect(ow - 2 * (margem + 1), oh - 2 * (margem + 1), orr - margem)
    cam_zona = rrect(p["cam_larg"] + 6, p["cam_alt"] + 6, p["cam_raio"] + 3).translate([cx, cy])
    modo = p["traseira_modo"]
    if modo == "moeda":
        rm = p["moeda_diam"] / 2 + p["moeda_folga"]
        emb = CrossSection.circle(rm, 128).translate([0, p["moeda_cy"]])
        anel = CrossSection()
        emb_zona = CrossSection.circle(rm + 1.0, 128).translate([0, p["moeda_cy"]])
        emb_prof = p["moeda_prof"]
    elif modo == "emblema":
        emb = emblema(p["emb_alt"])
        emb_cy = -18.0
        emb = emb.mirror([1, 0]).translate([0, emb_cy])       # espelha p/ ler certo por trás
        emb_zona = CrossSection.circle(p["emb_alt"] * 0.68, SEG).translate([0, emb_cy + 2])
        anel = (CrossSection.circle(p["emb_alt"] * 0.68, SEG) -
                CrossSection.circle(p["emb_alt"] * 0.68 - 1.4, SEG)).translate([0, emb_cy + 2])
        emb_prof = p["emb_prof"]
    else:
        emb = anel = emb_zona = CrossSection()
        emb_prof = 0

    # desenho da traseira (C5): o gerar entrega pronto, no sistema da frente, em p["_arte"] (+ moldura do positivo)
    a_cs, arte_zona, avisos_arte = p.get("_arte"), CrossSection(), []
    amodo = p.get("arte_modo", "negativo")
    if a_cs is not None and not a_cs.is_empty():
        livre = area - cam_zona - emb_zona.offset(1.0, JoinType.Round)
        if amodo in ("positivo", "colorido_fundo"):
            mold = p["_arte_moldura"] ^ livre
            desenho_a = a_cs ^ mold
            fundo_a = mold - desenho_a
            arte_zona = mold
            perdido = 1 - desenho_a.area() / max(a_cs.area(), 1e-9)
        else:
            desenho_a = a_cs ^ livre
            fundo_a = None
            arte_zona = (p.get("_arte_cheia") or desenho_a).offset(1.5, JoinType.Round) ^ livre
            perdido = 1 - desenho_a.area() / max(a_cs.area(), 1e-9)
        if perdido > 0.02:
            avisos_arte.append(f"{perdido * 100:.0f}% do desenho ficou de fora (borda, câmera ou moeda): "
                               "mude a posição ou diminua")
        if desenho_a.is_empty():
            a_cs = None
            avisos_arte.append("o desenho ficou todo fora da área livre da traseira")

    textura = CrossSection()
    inlay = modificador = None
    tmodo = p.get("textura_modo", "baixo")
    if tmodo == "trama":
        # o fatiador faz o vazado: um modificador sem paredes nem topo/fundo deixa o preenchimento à mostra
        textura = area - cam_zona - emb_zona.offset(1.2, JoinType.Round) - arte_zona
        if not textura.is_empty():
            modificador = slab(textura, 0.0, z_cav0 + 0.01)
    elif p["textura"] != "nenhuma" and (p["tex_prof"] > 0 or tmodo == "vazado"):
        centro = (0.0, p["moeda_cy"]) if modo == "moeda" else (0.0, 0.0)
        pp = dict(p, _aw=ow - 2 * (margem + 1), _ah=oh - 2 * (margem + 1),
                  _cam=(cx - p["cam_larg"] / 2 - 3, cx + p["cam_larg"] / 2 + 3, cy - p["cam_alt"] / 2 - 3, cy + p["cam_alt"] / 2 + 3))
        if p.get("textura_angulo", 0) and p["textura"] not in ("paineis", "quadrados"):
            ext = math.hypot(ow, oh)   # gira em volta do centro do padrão; a grade cobre a diagonal
            cel = padrao_2d(pp, ext, ext, centro, vazado=(tmodo == "vazado")).rotate(p["textura_angulo"])
        else:
            cel = padrao_2d(pp, ow, oh, centro, vazado=(tmodo == "vazado"))
        textura = (cel ^ area) - cam_zona - emb_zona.offset(1.2, JoinType.Round) - arte_zona
        if p.get("textura_raio", 0) > 0:   # arredonda os cantos das células (e da borda do padrão)
            rr = p["textura_raio"]
            textura = textura.offset(-rr, JoinType.Round, circular_segments=24).offset(rr, JoinType.Round,
                                                                                         circular_segments=24)
        if tmodo != "baixo" or p["textura"] != "hex":
            # tira lascas finas (< 0,8 mm) e pedacinhos das células cortadas na borda: furo ou inlay limpos
            textura = textura.offset(-0.4, JoinType.Round, circular_segments=16).offset(0.4, JoinType.Round,
                                                                                        circular_segments=16)
            if not textura.is_empty():
                comps = [c for c in textura.decompose() if c.area() >= 2.0]
                if p["textura"] not in ("linhas", "ranhuras", "polar", "ondas", "celulas", "paineis", "kumiko", "aneis") and comps:
                    # células iguais: só as quase inteiras (sem meias-células cortadas na borda)
                    med = float(np.median([c.area() for c in comps]))
                    comps = [c for c in comps if c.area() >= 0.9 * med]
                textura = CrossSection.compose(comps) if comps else CrossSection()
        if tmodo == "vazado" and p["textura"] in ("linhas", "ondas"):
            # pontes verticais a cada 18 mm: sem elas as costelas entre as linhas ficam soltas no meio
            pw = max(p["hex_parede"] * 1.5, 1.6)
            n = int(ow / 18) + 2
            pontes = CrossSection.batch_boolean([CrossSection.square([pw, oh + 10], center=True).translate([k * 18.0, 0])
                                                 for k in range(-n // 2, n // 2 + 1)], OpType.Add)
            textura = textura - pontes
        if tmodo == "vazado":
            corpo = corpo - slab(textura, -1, z_cav0 + 0.01)
        else:
            corpo = corpo - slab(textura, -1, p["tex_prof"])
            if tmodo == "inlay" and not textura.is_empty():
                inlay = slab(textura, 0, p["tex_prof"])

    if p.get("aberta"):
        # traseira aberta (como as capas "aired"): borda em volta, aro na câmera e, com moeda/emblema, uma ilha
        # presa por uma barra de lado a lado
        b = p["aberta_borda"]
        jan = rrect(iw - 2 * b, ih - 2 * b, max(ir - b, 2.0))
        jan = jan - rrect(p["cam_larg"] + 2 * p["aberta_aro"], p["cam_alt"] + 2 * p["aberta_aro"],
                          p["cam_raio"] + p["aberta_aro"]).translate([cx, cy])
        if modo in ("moeda", "emblema"):
            ilha_cy = p["moeda_cy"] if modo == "moeda" else -18.0 + 2
            ilha_r = (p["moeda_diam"] / 2 + p["moeda_folga"] if modo == "moeda" else p["emb_alt"] * 0.68) + p["aberta_aro"]
            jan = jan - CrossSection.circle(ilha_r, 128).translate([0, ilha_cy]) \
                - CrossSection.square([ow + 10, p["aberta_ponte"]], center=True).translate([0, ilha_cy])
        jan = jan.offset(-1.0, JoinType.Round, circular_segments=SEG).offset(1.0, JoinType.Round, circular_segments=SEG)
        if not jan.is_empty():
            corpo = corpo - slab(jan, -1, z_cav0 + 0.01)

    if p.get("magsafe"):
        anel_m = (CrossSection.circle(p["magsafe_ext"] / 2, 128) - CrossSection.circle(p["magsafe_int"] / 2, 128)) \
            .translate([0, p.get("magsafe_cy", 0)])
        corpo = corpo - slab(anel_m, z_cav0 - p["magsafe_prof"], z_cav0 + 0.01)

    if a_cs is not None and not a_cs.is_empty():
        prof = p["arte_prof"]
        alvo = fundo_a if amodo in ("positivo", "colorido_fundo") else desenho_a
        if amodo == "vazado":
            corpo = corpo - slab(alvo, -1, z_cav0 + 0.01)
        elif not alvo.is_empty():
            corpo = corpo - slab(alvo, -1, prof)
            if amodo in ("colorido", "colorido_fundo"):
                peca = slab(alvo, 0, prof)
                inlay = peca if inlay is None else inlay + peca

    if modo == "moeda" and p["moeda_fixacao"] == "baioneta":
        corte, acresc = baioneta_capa(p)
        # geometria feita vista de trás -> espelha X para o sistema da frente
        corte = corte.mirror([1, 0, 0]).translate([0, p["moeda_cy"], 0])
        acresc = acresc.mirror([1, 0, 0]).translate([0, p["moeda_cy"], 0])
        corpo = corpo - (corte - acresc)   # um corte só: rebaixo menos abas/batentes/ressaltos
    elif modo != "nenhum":
        corpo = corpo - slab(emb + anel, -1, emb_prof)

    desenho = dict(textura=textura, emblema=emb + anel, camera=cam, contorno=rrect(ow, oh, orr))
    return {"corpo": corpo, "inlay": inlay, "modificador": modificador, "desenho": desenho, "medidas": m,
            "avisos": avisos_arte}


def peca_teste(p, corpo):
    """Só o topo da capa (câmera e botões), para conferir o encaixe gastando pouco filamento."""
    m = medidas(p)
    y_corte = p["fone_alt"] / 2 + p["folga_xy"] + p["parede"] + 5 - p["teste_alt"]
    return corpo ^ box(-100, 100, y_corte, 200, -5, 50), m


def teste_moeda(p, corpo):
    """Só a traseira em volta da baioneta (~66 × 66 × traseira mm)."""
    r = p["moeda_diam"] / 2 + 8
    return corpo ^ box(-r, r, p["moeda_cy"] - r, p["moeda_cy"] + r, -1, p["traseira"])


def para_malha(man):
    """Manifold -> (vertices N×3, faces M×3) numpy."""
    mesh = man.to_mesh()
    return np.asarray(mesh.vert_properties)[:, :3].astype(float), np.asarray(mesh.tri_verts).astype(np.int64)
