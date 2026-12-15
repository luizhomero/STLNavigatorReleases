#!/usr/bin/env python3
"""
Gerador "Moeda de baioneta" do STL Navigator (veio do criar_moeda.py da capa Moto G82 v3).

Lê a ARTE de um STL ou 3MF vista de cima, com as cores: partes com filamentos diferentes, modificadores de cor e
pintura por face. Descarta o que não é arte: bandeja, placa de fundo, contorno de chaveiro e paredes altas.
Monta uma moeda nova:
  fundo de baioneta (moeda_prof − esp_arte, cor do fundo = filamento 1) + desenho de esp_arte por cima,
  encaixado num círculo do tamanho pedido.
Linhas finas demais para o bico de 0,4 mm são engrossadas.

Uso (o servidor chama assim; os parâmetros são os campos de gerador.json):
  gerar.py gerar    --entrada arte.3mf --params params.json --pasta SAIDA
  gerar.py analisar --entrada arte.3mf --params params.json --pasta SAIDA
  gerar.py autoteste --pasta SAIDA

  gerar    -> SAIDA/moeda_<nome>.3mf, SAIDA/previa.png, SAIDA/miniatura.jpg e SAIDA/resultado.json
  analisar -> o mesmo, sem o 3MF (lista objetos e cores, para preencher a página)
  autoteste -> gera uma moeda a partir de um STL sintético e confere as malhas (sem arquivos do usuário)

resultado.json: {"ok": true, ...} ou {"ok": false, "erro": "mensagem"}.
"""
import argparse
import json
import math
import re
import sys
import time
import uuid
import zipfile
from pathlib import Path

import numpy as np
import shapely
import trimesh
from shapely import affinity
from shapely.geometry import Polygon
from shapely.ops import unary_union

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(AQUI.parent))
import baioneta as bai  # noqa: E402
import esquema  # noqa: E402

GID = "moeda_baioneta"
MODELO = AQUI / "modelo.3mf"   # só perfis (Snapmaker U1, 4 filamentos); sem malhas
PAINT = {"4": 1, "8": 2}
AVISOS = []


class Erro(Exception):
    pass


def aviso(msg):
    AVISOS.append(msg)
    print("aviso:", msg)


def cor_paint(code):
    if code in PAINT:
        return PAINT[code]
    if len(code) == 2 and code[1] == "C":
        return int(code[0], 16) + 3
    return None  # pintura subdividida: usa a cor da parte


# ------------------------------------------------------------------ leitura
RE_OBJ = re.compile(r'<object id="(\d+)"([^>]*)>(.*?)</object>', re.S)
RE_V = re.compile(r'<vertex x="([^"]+)" y="([^"]+)" z="([^"]+)"')
RE_T = re.compile(r'<triangle v1="(\d+)" v2="(\d+)" v3="(\d+)"([^>]*)>')
RE_COMP = re.compile(r'<component\s([^>]*)>')


def mat(t):
    a = np.array(t.split(), float) if t else np.array([1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0], float)
    M = np.eye(4)
    M[:3, :3] = a[:9].reshape(3, 3).T  # 3MF: x' = x*m00 + y*m10 + z*m20 + m30
    M[:3, 3] = a[9:12]
    return M


def ler_3mf(caminho, escolha=""):
    """Devolve (partes do objeto escolhido, cores dos filamentos, lista de objetos)."""
    try:
        z = zipfile.ZipFile(caminho)
    except zipfile.BadZipFile:
        raise Erro("o 3MF não abriu (arquivo corrompido ou não é 3MF)")
    nomes_zip = z.namelist()
    if "3D/3dmodel.model" not in nomes_zip:
        raise Erro("o 3MF não tem 3D/3dmodel.model")
    arqs = {n: z.read(n).decode("utf-8", "replace") for n in nomes_zip if n.endswith(".model")}
    main = arqs["3D/3dmodel.model"]
    objs = {}
    for nome, txt in arqs.items():
        for m in RE_OBJ.finditer(txt):
            objs[(nome, m.group(1))] = m.group(3)
    ms = z.read("Metadata/model_settings.config").decode("utf-8", "replace") if "Metadata/model_settings.config" in nomes_zip else ""
    info = {}  # (obj_pai, id_parte) -> dict(subtype, extruder)
    ext_obj = {}
    for o in re.finditer(r'<object id="(\d+)">(.*?)</object>', ms, re.S):
        corpo = o.group(2)
        e = re.search(r'^\s*<metadata key="extruder" value="(\d+)"', corpo, re.M)
        ext_obj[o.group(1)] = int(e.group(1)) if e else 1
        for pt in re.finditer(r'<part id="(\d+)" subtype="([^"]+)">(.*?)</part>', corpo, re.S):
            e2 = re.search(r'key="extruder" value="(\d+)"', pt.group(3))
            info[(o.group(1), pt.group(1))] = dict(subtype=pt.group(2), ext=int(e2.group(1)) if e2 else None)
    cores = []
    if "Metadata/project_settings.config" in nomes_zip:
        ps = z.read("Metadata/project_settings.config").decode("utf-8", "replace")
        mc = re.search(r'"filament_colou?r"\s*:\s*\[(.*?)\]', ps, re.S)
        if mc:
            cores = re.findall(r'"(#[0-9A-Fa-f]{6,8})"', mc.group(1))
    partes = []
    for item in re.finditer(r'<item\s([^>]*)>', main):
        at = dict(re.findall(r'([\w:]+)="([^"]*)"', item.group(1)))
        oid = at.get("objectid")
        corpo = objs.get(("3D/3dmodel.model", oid))
        if corpo is None:
            continue
        comps = RE_COMP.findall(corpo)
        lista = []
        if comps:
            for c in comps:
                ca = dict(re.findall(r'([\w:]+)="([^"]*)"', c))
                path = ca.get("p:path", "/3D/3dmodel.model").lstrip("/")
                lista.append((path, ca["objectid"], mat(ca.get("transform"))))
        else:
            lista.append(("3D/3dmodel.model", oid, np.eye(4)))
        for path, pid, Mc in lista:
            body = objs.get((path, pid))
            if body is None or "<mesh>" not in body:
                continue
            v = np.array(RE_V.findall(body), float)
            tris = RE_T.findall(body)
            if len(v) == 0 or not tris:
                continue
            f = np.array([[int(a), int(b), int(c)] for a, b, c, _ in tris])
            paint = [re.search(r'paint_color="([^"]+)"', r).group(1) if "paint_color" in r else None
                     for *_, r in tris]
            v = v @ Mc[:3, :3].T + Mc[:3, 3]
            meta = info.get((oid, pid), {})
            ext = meta.get("ext") or ext_obj.get(oid, 1)
            partes.append(dict(obj=oid, nome=f"{oid}/{pid}", v=v, f=f, paint=paint,
                               tipo=meta.get("subtype", "normal_part"), ext=ext))
    if not partes:
        raise Erro("o 3MF não tem malhas")
    # um objeto por vez (arquivos com versões alternativas do mesmo modelo)
    nomes = {}
    for o in re.finditer(r'<object id="(\d+)">(.*?)</object>', ms, re.S):
        mn = re.search(r'key="name" value="([^"]*)"', o.group(2))
        nomes[o.group(1)] = mn.group(1) if mn else ""
    objs_ids = sorted({p["obj"] for p in partes},
                      key=lambda o: -sum(1 for p in partes if p["obj"] == o and p["tipo"] == "normal_part"))
    lista_objs = [dict(id=o, nome=nomes.get(o, "") or f"objeto {o}", partes=sum(1 for p in partes if p["obj"] == o))
                  for o in objs_ids]
    if escolha and escolha not in objs_ids:
        raise Erro(f"o objeto {escolha} não existe neste arquivo")
    alvo = escolha or objs_ids[0]
    print(f"usando o objeto {alvo} ({nomes.get(alvo, '?')}) de {len(objs_ids)}")
    return [p for p in partes if p["obj"] == alvo], cores, lista_objs


def deitar(partes):
    """Se o desenho estiver em pé (eixo fino não é Z), deita na vista de frente (CAD: olhando de -Y)."""
    normais = [p["v"] for p in partes if p["tipo"] == "normal_part"]
    if not normais:
        raise Erro("o objeto não tem partes normais (só modificadores)")
    v = np.vstack(normais)
    fino = int(np.argmin(np.ptp(v, axis=0)))
    if fino == 2:
        return False
    R = {1: np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float),   # (x, z, -y)
         0: np.array([[0, 1, 0], [0, 0, 1], [1, 0, 0]], float)}[fino]  # (y, z, x)
    for p in partes:
        p["v"] = p["v"] @ R.T
    aviso("o desenho estava em pé: deitei na vista de frente (use Espelhar para o outro lado)")
    return True


def ler_stl(caminho):
    try:
        m = trimesh.load(caminho, force="mesh")
    except Exception as e:  # noqa: BLE001 (trimesh solta vários tipos)
        raise Erro(f"o STL não abriu: {e}")
    if len(m.faces) == 0:
        raise Erro("o STL está vazio")
    # sem cores: cada altura de topo vira uma cor (fundo -> 1, relevos -> 2, 3...)
    n = m.face_normals
    top = n[:, 2] > 0.5
    zt = np.round(m.triangles_center[:, 2], 1)
    niveis = sorted(set(zt[top]))
    paint = [None] * len(m.faces)
    cod = {1: "4", 2: "8", 3: "0C", 4: "1C"}
    for i in np.where(top)[0]:
        k = min(niveis.index(zt[i]) + 1, 4)
        paint[i] = cod[k]
    return [dict(obj="1", nome="stl", v=np.asarray(m.vertices), f=np.asarray(m.faces), paint=paint,
                 tipo="normal_part", ext=1)], ["#202020", "#FFFFFF", "#C12E1F", "#F4C032"]


# ------------------------------------------------------------------ geometria 2D
def uniao_tris(v, f):
    if len(f) == 0:
        return Polygon()
    pol = [Polygon(t) for t in v[f][:, :, :2]]
    return unary_union([p for p in pol if p.is_valid and p.area > 1e-9]).buffer(0)


def regioes(parte):
    """Cores vistas de cima: {extrusora: polígono} + pegada total."""
    v, f = parte["v"], parte["f"]
    tri = v[f]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    nz = n[:, 2] / (np.linalg.norm(n, axis=1) + 1e-12)
    pegada = uniao_tris(v, f)
    por_cor = {}
    for i in np.where(nz > 0.3)[0]:
        e = cor_paint(parte["paint"][i]) if parte["paint"][i] else None
        por_cor.setdefault(e or parte["ext"], []).append(i)
    reg = {e: uniao_tris(v, f[idx]) for e, idx in por_cor.items()}
    return reg, pegada


def largura(p):
    return 2 * p.area / p.length if p.length else 0


def polys(geom):
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    return [p for p in getattr(geom, "geoms", []) if isinstance(p, Polygon)]


def hex_rgb(h):
    h = h.lstrip("#")[:6]
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], float)


def luminancia(h):
    r, g_, b = hex_rgb(h)
    return 0.2126 * r + 0.7152 * g_ + 0.0722 * b


# ------------------------------------------------------------------ montagem
def montar(partes, cores, a):
    """a: parâmetros validados. Devolve dict com fundo, por_hex (cor -> geometria), cores de origem e números."""
    for p in partes:
        p["reg"], p["peg"] = regioes(p)
        p["area"] = p["peg"].area
        p["alt"] = np.ptp(p["v"][:, 2])
    normais = [p for p in partes if p["tipo"] == "normal_part" and p["area"] > 0.01]
    descartadas = []
    if not a["manter_tudo"]:
        altas = [p for p in normais if p["alt"] > 3.0]
        if len(altas) < len(normais):
            descartadas += altas
            normais = [p for p in normais if p["alt"] <= 3.0]
        # agrupa partes de mesma pegada (ex.: duas camadas do mesmo contorno)
        grupos = []
        for p in sorted(normais, key=lambda q: -q["area"]):
            for gr in grupos:
                q = gr[0]
                if abs(q["area"] - p["area"]) < 0.03 * q["area"] and q["peg"].symmetric_difference(p["peg"]).area < 0.05 * q["area"]:
                    gr.append(p)
                    break
            else:
                grupos.append([p])
        if len(grupos) >= 2 and grupos[0][0]["area"] > 1.3 * grupos[1][0]["area"]:
            descartadas += grupos[0]
            fora = {id(p) for p in grupos[0]}   # por identidade: "in" compararia os dicts (arrays do numpy)
            normais = [p for p in normais if id(p) not in fora]
    if not normais:
        raise Erro("não encontrei arte no arquivo (tente Manter placas e chaveiro, ou outro objeto)")

    # pinta as cores: partes maiores primeiro, as menores (detalhes) por cima
    tela = {}

    def pinta(e, geom):
        if geom.is_empty:
            return
        for k in list(tela):
            if k != e:
                tela[k] = tela[k].difference(geom)
        tela[e] = tela.get(e, Polygon()).union(geom)

    for p in sorted(normais, key=lambda q: -q["area"]):
        base = p["reg"].get(p["ext"], Polygon()).union(p["peg"]) if p["ext"] in p["reg"] else p["peg"]
        pinta(p["ext"], base)
        for e, gm in p["reg"].items():
            if e != p["ext"]:
                pinta(e, gm)
    todo = unary_union(list(tela.values()))
    for p in sorted([q for q in partes if q["tipo"] == "modifier_part" and q["ext"]], key=lambda q: -q["area"]):
        pinta(p["ext"], p["peg"].intersection(todo))
    for p in [q for q in partes if q["tipo"] == "negative_part"]:
        for k in list(tela):
            tela[k] = tela[k].difference(p["peg"])

    troca = a["trocar_cores"]

    def cor_orig(x):
        i = int(x) - 1
        return (cores[i] if 0 <= i < len(cores) else "#202020").upper()[:7]

    def cor_de(x):
        h = cor_orig(x)
        return troca.get(h, h)

    usadas = {e: gm for e, gm in tela.items() if gm.area > 0.01}
    # cores de origem (antes da troca), para a página montar a troca de cores
    origem = {}
    for e, gm in usadas.items():
        origem[cor_orig(e)] = origem.get(cor_orig(e), 0) + gm.area
    tot = sum(origem.values()) or 1

    # cor de fundo
    fundo, fundo_de = None, "escolhida"
    if a["fundo"] != "auto":
        fundo = a["fundo"]
    elif descartadas:
        cont = {}
        for p in descartadas:
            for e, gm in p["reg"].items():
                cont[e] = cont.get(e, 0) + gm.area
        if cont:
            fundo, fundo_de = cor_de(max(cont, key=cont.get)), "placa descartada"
            origem.setdefault(cor_orig(max(cont, key=cont.get)), 0)
    if fundo is None:
        fundo, fundo_de = min((cor_de(e) for e in usadas), key=luminancia), "cor mais escura"
    fundo = fundo.upper()[:7]

    # orientação, escala, centro e deslocamento
    todo = unary_union(list(usadas.values()))
    tr = []
    if a["espelhar"]:
        tr.append(lambda gm: affinity.scale(gm, -1, 1, origin=(0, 0)))
    if a["girar"]:
        tr.append(lambda gm: affinity.rotate(gm, a["girar"], origin=(0, 0)))
    for t in tr:
        todo = t(todo)
        usadas = {e: t(gm) for e, gm in usadas.items()}
    circ = shapely.minimum_bounding_circle(todo)
    c = circ.centroid
    R = math.sqrt(circ.area / math.pi)
    if R < 1e-6:
        raise Erro("a arte é pequena demais")
    s = (a["diametro"] / 2 - (a["contorno_largura"] if a["contorno"] else 0)) / R
    dx, dy = a["deslocar_x"], a["deslocar_y"]
    usadas = {e: affinity.translate(affinity.scale(affinity.translate(gm, -c.x, -c.y), s, s, origin=(0, 0)), dx, dy)
              for e, gm in usadas.items()}

    # agrupa por cor final (dois filamentos com a mesma cor viram um só)
    por_hex = {}
    for e, gm in usadas.items():
        h = cor_de(e)
        por_hex[h] = por_hex.get(h, Polygon()).union(gm)
    contorno_cor = None
    if a["contorno"]:  # contorno em volta do desenho
        if a["contorno_cor"] != "auto":
            hc = a["contorno_cor"]
        else:  # a cor que mais contrasta com o fundo (entre os filamentos do arquivo e as do desenho)
            todas = [cor_de(e) for e in range(1, len(cores) + 1)] + list(por_hex)
            hc = max(sorted(set(todas)), key=lambda h: abs(luminancia(h) - luminancia(fundo)))
        if hc != fundo:
            arte = unary_union(list(por_hex.values()))
            cont = arte.buffer(a["contorno_largura"], 64).difference(arte)
            por_hex[hc] = por_hex.get(hc, Polygon()).union(cont)
            contorno_cor = hc
        else:
            aviso("o contorno tem a mesma cor do fundo: não aparece")
    limite = shapely.Point(0, 0).buffer(a["bai_r_topo"] - 0.3, 256)
    fora = unary_union(list(por_hex.values())).difference(limite).area
    if fora > 0.5:
        aviso(f"{fora:.0f} mm² do desenho ficaram fora da moeda e foram cortados (diminua o tamanho ou o deslocamento)")
    if a["anel"]:  # anel de 0,6 mm logo fora do desenho, sem passar da borda útil da moeda
        ha = a["anel_cor"]
        r1 = min(a["diametro"] / 2 + 0.9, a["bai_r_topo"] - 0.3)
        anel = shapely.Point(0, 0).buffer(r1, 256).difference(shapely.Point(0, 0).buffer(r1 - 0.6, 256))
        por_hex[ha] = por_hex.get(ha, Polygon()).union(anel)

    # engrossa traços finos (o bico de 0,4 não imprime linhas < ~0,5 mm)
    engrossados = []
    for h, gm in list(por_hex.items()):
        novos = []
        for p in polys(gm):
            w = largura(p)
            if w < a["traco_min"]:
                q = p.buffer(min(0.3, (a["traco_min"] - w) / 2), join_style=2, mitre_limit=2.5)
                novos.append(q)
                engrossados.append((h, q))
            else:
                novos.append(p)
        por_hex[h] = unary_union(novos) if novos else Polygon()
    for h, q in engrossados:
        for k in por_hex:
            if k != h:
                por_hex[k] = por_hex[k].difference(q)
    por_hex = {h: gm.intersection(limite).buffer(0) for h, gm in por_hex.items()}
    # tira lascas que o bico não imprime (< ~0,35 mm) e a cor igual ao fundo (o próprio fundo aparece)
    por_hex = {h: gm.buffer(-0.17, join_style=2).buffer(0.17, join_style=2).intersection(gm)
               for h, gm in por_hex.items() if h != fundo}
    por_hex = {h: unary_union([p for p in polys(gm) if p.area > 0.15]) for h, gm in por_hex.items()}
    por_hex = {h: gm for h, gm in por_hex.items() if not gm.is_empty}

    # no máximo N filamentos (contando o fundo): junta as cores de menor área na mais parecida
    juntadas = []
    while len(por_hex) + 1 > a["max_cores"]:
        h_min = min(por_hex, key=lambda h: por_hex[h].area)
        alvo = min([k for k in list(por_hex) + [fundo] if k != h_min],
                   key=lambda k: np.linalg.norm(hex_rgb(k) - hex_rgb(h_min)))
        gm = por_hex.pop(h_min)
        juntadas.append((h_min, alvo))
        if alvo != fundo:
            por_hex[alvo] = por_hex[alvo].union(gm)
    for h, alvo in juntadas:
        aviso(f"cores demais: {h} virou {alvo}")
    if not por_hex:
        aviso("o desenho ficou da mesma cor do fundo: a moeda sai lisa")
    return dict(fundo=fundo, fundo_de=fundo_de, contorno_cor=contorno_cor,
                por_hex=dict(sorted(por_hex.items(), key=lambda kv: -kv[1].area)),
                origem=[dict(cor=h, pct=round(100 * ar / tot, 1)) for h, ar in sorted(origem.items(), key=lambda kv: -kv[1])],
                descartadas=len(descartadas), escala=s, engrossados=len(engrossados))


# ------------------------------------------------------------------ malhas e 3MF
def extrudar(gm, z0, z1):
    from manifold3d import CrossSection, FillRule
    aneis = []
    for p in polys(gm.simplify(0.01).buffer(-0.01, join_style=2)):  # separa formas que só se tocam num ponto
        for ring in [p.exterior, *p.interiors]:
            aneis.append(np.asarray(ring.coords)[:-1, :2])
    cs = CrossSection(aneis, FillRule.EvenOdd)
    mm = cs.extrude(z1 - z0).translate([0, 0, z0]).to_mesh()
    return trimesh.Trimesh(np.asarray(mm.vert_properties)[:, :3], np.asarray(mm.tri_verts), process=False)


def malha_xml(oid, m):
    vs = "\n".join(f'     <vertex x="{a:.5f}" y="{b:.5f}" z="{c:.5f}"/>' for a, b, c in m.vertices)
    ts = "\n".join(f'     <triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in m.faces)
    return (f'  <object id="{oid}" p:UUID="{uuid.uuid4()}" type="model">\n   <mesh>\n    <vertices>\n{vs}\n'
            f'    </vertices>\n    <triangles>\n{ts}\n    </triangles>\n   </mesh>\n  </object>')


CAB = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" '
       'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
       'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" requiredextensions="p">\n')


def xml_attr(s):
    return s.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")


def gravar_3mf(saida, nome, partes, cores_fil, ferro):
    """partes: lista de (nome, malha, extrusora)."""
    nome = xml_attr(nome)
    obj_txt = CAB + ' <metadata name="Snapmaker_Orca:3mfVersion">1</metadata>\n <resources>\n'
    obj_txt += "\n".join(malha_xml(i + 1, m) for i, (_, m, _) in enumerate(partes))
    obj_txt += "\n </resources>\n <build/>\n</model>\n"
    pid = len(partes) + 1
    comps = "\n".join(f'    <component p:path="/3D/Objects/moeda.model" objectid="{i + 1}" p:UUID="{uuid.uuid4()}" '
                      f'transform="1 0 0 0 1 0 0 0 1 0 0 0"/>' for i in range(len(partes)))
    main = (CAB + ' <metadata name="Application">Snapmaker_Orca-2.4.2</metadata>\n'
            ' <metadata name="Snapmaker_Orca:3mfVersion">1</metadata>\n'
            f' <metadata name="Title">{nome}</metadata>\n <resources>\n'
            f'  <object id="{pid}" p:UUID="{uuid.uuid4()}" type="model">\n   <components>\n{comps}\n   </components>\n  </object>\n'
            f' </resources>\n <build p:UUID="{uuid.uuid4()}">\n'
            f'  <item objectid="{pid}" p:UUID="{uuid.uuid4()}" transform="1 0 0 0 1 0 0 0 1 135 135 0" printable="1"/>\n'
            ' </build>\n</model>\n')
    pts = "\n".join(
        f'    <part id="{i + 1}" subtype="normal_part">\n      <metadata key="name" value="{xml_attr(n)}"/>\n'
        f'      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n'
        f'      <metadata key="extruder" value="{e}"/>\n    </part>' for i, (n, _, e) in enumerate(partes))
    ferro_txt = ('    <metadata key="ironing_inset" value="0.2"/>\n'
                 '    <metadata key="ironing_pattern" value="concentric"/>\n'
                 '    <metadata key="ironing_type" value="topmost"/>\n') if ferro else ''
    cfg = ('<?xml version="1.0" encoding="UTF-8"?>\n<config>\n'
           f'  <object id="{pid}">\n    <metadata key="name" value="moeda_{nome}"/>\n'
           '    <metadata key="extruder" value="1"/>\n'
           f'{ferro_txt}'
           f'{pts}\n  </object>\n  <plate>\n    <metadata key="plater_id" value="1"/>\n'
           '    <model_instance>\n'
           f'      <metadata key="object_id" value="{pid}"/>\n      <metadata key="instance_id" value="0"/>\n'
           '    </model_instance>\n  </plate>\n</config>\n')
    tmp = Path(str(saida) + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
                   ' <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
                   ' <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
                   ' <Default Extension="png" ContentType="image/png"/>\n</Types>\n')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
                   ' <Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n</Relationships>\n')
        z.writestr("3D/_rels/3dmodel.model.rels", '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
                   ' <Relationship Target="/3D/Objects/moeda.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n</Relationships>\n')
        z.writestr("3D/3dmodel.model", main)
        z.writestr("3D/Objects/moeda.model", obj_txt)
        z.writestr("Metadata/model_settings.config", cfg)
        if MODELO.exists():  # perfis da U1 (4 filamentos), só com as cores trocadas
            tpl = zipfile.ZipFile(MODELO)
            ps = tpl.read("Metadata/project_settings.config").decode()
            for chave in ("filament_colour", "filament_multi_colors"):
                mm = re.search(rf'"{chave}"\s*:\s*\[(.*?)\]', ps, re.S)
                if mm:
                    atuais = re.findall(r'"([^"]*)"', mm.group(1))
                    novas = [cores_fil[i] if i < len(cores_fil) else atuais[i] for i in range(len(atuais))]
                    corpo = ",\n".join(f'        "{c}"' for c in novas)
                    ps = ps[:mm.start(1)] + "\n" + corpo + "\n    " + ps[mm.end(1):]
            z.writestr("Metadata/project_settings.config", ps)
            z.writestr("Metadata/slice_info.config", tpl.read("Metadata/slice_info.config"))
    tmp.replace(saida)


# ------------------------------------------------------------------ prévia (pillow)
def previa(caminho, fundo, por_hex, base, legenda):
    """PNG 640×(640+faixa): moeda vista de frente na posição travada + legenda dos filamentos."""
    from PIL import Image, ImageDraw, ImageFont
    L, SS, MM = 640, 3, 54.0          # lado, supersampling, mm mostrados
    k = L * SS / MM

    def px(c):
        return [((x + MM / 2) * k, (MM / 2 - y) * k) for x, y in c]

    img = Image.new("RGB", (L * SS, L * SS), "#2b2b2b")

    def desenha(gm, cor, borda=None):
        for p in polys(gm):
            mask = Image.new("L", img.size, 0)
            d = ImageDraw.Draw(mask)
            d.polygon(px(p.exterior.coords), fill=255)
            for r in p.interiors:
                d.polygon(px(r.coords), fill=0)
            img.paste(cor, (0, 0), mask)
            if borda:
                ImageDraw.Draw(img).line(px(p.exterior.coords), fill=borda, width=SS)

    desenha(base, fundo, borda="#000000")
    for h, gm in por_hex.items():
        desenha(gm, h)
    img = img.resize((L, L), Image.LANCZOS)
    faixa = 34 + 22 * len(legenda)
    out = Image.new("RGB", (L, L + faixa), "#1e1e1e")
    out.paste(img, (0, 0))
    d = ImageDraw.Draw(out)
    fonte = None
    for f in ("/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf",   # Mac
              "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf",                  # Windows
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):                           # Linux
        try:
            fonte = ImageFont.truetype(f, 15)
            break
        except OSError:
            continue
    if fonte is None:  # fonte embutida do pillow não tem "²"
        fonte = ImageFont.load_default()
        legenda = [(c, t.replace("²", "2")) for c, t in legenda]
    y = L + 10
    for i, (cor, texto) in enumerate(legenda):
        d.rectangle([14, y + 1, 30, y + 17], fill=cor, outline="#888888")
        d.text((40, y), f"{i + 1}  {cor}  {texto}", fill="#e8e8e8", font=fonte)
        y += 22
    out.save(caminho, optimize=True)
    # miniatura para o catálogo (Navegador/thumbs): só a moeda, sem a legenda
    img.crop((20, 20, L - 20, L - 20)).resize((300, 300), Image.LANCZOS).save(Path(caminho).with_name("miniatura.jpg"), quality=88)


def base_2d(m):
    """Contorno do fundo de baioneta visto de frente (para a prévia)."""
    g = Polygon()
    for anel in m.slice(0.3).to_polygons():
        g = g.symmetric_difference(Polygon(np.asarray(anel)))
    return g


# ------------------------------------------------------------------ execução
def nome_de(ent):
    return re.sub(r"[^\w\-]+", "_", ent.stem).strip("_").lower() or "moeda"


def rodar(modo, entrada, params, pasta):
    t0 = time.time()
    esq = esquema.carregar(GID)
    a = esquema.validar(esq, params)
    esp_fundo = a["moeda_prof"] - a["esp_arte"]
    if esp_fundo < a["bai_aba_esp"] + 0.1 - 1e-6:
        raise Erro(f"a moeda ficou fina demais: espessura − altura do desenho ({esp_fundo:.2f} mm) "
                   f"tem que passar a aba ({a['bai_aba_esp']:.2f} mm) em pelo menos 0,1 mm")
    if a["bai_r_topo"] >= a["moeda_diam"] / 2 - 0.5:
        raise Erro("o raio do topo tem que ser pelo menos 0,5 mm menor que o raio da moeda")
    ent = Path(entrada)
    if not ent.is_file():
        raise Erro("arquivo de entrada não encontrado")
    if ent.suffix.lower() == ".stl":
        partes, cores = ler_stl(ent)
        objetos = [dict(id="1", nome=ent.stem, partes=1)]
        if a["objeto"] not in ("", "1"):
            raise Erro("STL só tem um objeto")
    elif ent.suffix.lower() == ".3mf":
        partes, cores, objetos = ler_3mf(ent, a["objeto"])
    else:
        raise Erro("use um arquivo STL ou 3MF")
    deitado = deitar(partes)
    r = montar(partes, cores, a)
    fundo, por_hex = r["fundo"], r["por_hex"]

    pbai = {k: a[k] for k in bai.PADRAO}
    base = bai.moeda_baioneta_base(esp_fundo, pbai)
    cores_fil = [fundo] + list(por_hex)
    nome = nome_de(ent)
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)

    cores_info = []
    for h, gm in por_hex.items():
        ws = [largura(p) for p in polys(gm)]
        cores_info.append(dict(cor=h, area_mm2=round(gm.area, 1), pecas=len(ws), traco_min_mm=round(min(ws), 2)))
    legenda = [(fundo, f"fundo ({r['fundo_de']})")] + [
        (c["cor"], f"desenho · {c['area_mm2']:.0f} mm²" + (" · contorno" if c["cor"] == r["contorno_cor"] else ""))
        for c in cores_info]
    previa(pasta / "previa.png", fundo, por_hex, base_2d(base), legenda)

    res = dict(ok=True, modo=modo, gerador=GID, versao=esq["versao"], entrada=ent.name, nome=nome,
               objetos=objetos, objeto=partes[0]["obj"], cores_origem=r["origem"],
               filamentos=[dict(n=i + 1, cor=c, uso="fundo" if i == 0 else "desenho") for i, c in enumerate(cores_fil)],
               cores=cores_info, partes_descartadas=r["descartadas"], tracos_engrossados=r["engrossados"],
               escala=round(r["escala"], 3), deitado=deitado, medidas=dict(diametro=a["moeda_diam"], espessura=a["moeda_prof"]),
               params=a, previa="previa.png", miniatura="miniatura.jpg", avisos=AVISOS)
    if modo == "gerar":
        malhas = []
        bm = base.to_mesh()
        bt = trimesh.Trimesh(np.asarray(bm.vert_properties)[:, :3], np.asarray(bm.tri_verts))
        malhas.append(("Fundo baioneta", bt, 1))
        for i, h in enumerate(por_hex):
            malhas.append((f"Desenho {h}", extrudar(por_hex[h], esp_fundo, a["moeda_prof"]), i + 2))
        fechadas = all(m.is_watertight for _, m, _ in malhas)
        if not fechadas:
            aviso("alguma malha não ficou fechada: confira no fatiador")
        saida = pasta / f"moeda_{nome}.3mf"
        gravar_3mf(saida, nome, malhas, cores_fil, a["ferro"])
        res.update(arquivo_3mf=saida.name, malhas_fechadas=fechadas,
                   volumes_mm3={n: round(float(m.volume), 2) for n, m, _ in malhas})
    res["segundos"] = round(time.time() - t0, 2)
    return res


def autoteste(pasta):
    """Arte sintética (fundo + estrela + traço fino) em STL temporário; confere moeda gerada."""
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    placa = trimesh.creation.box([40, 40, 1.0])
    placa.apply_translation([0, 0, 0.5])
    estrela = Polygon([(math.cos(t) * (12 if i % 2 == 0 else 5), math.sin(t) * (12 if i % 2 == 0 else 5))
                       for i, t in enumerate(np.linspace(0, 2 * math.pi, 11)[:-1])])
    est = trimesh.creation.extrude_polygon(estrela, 0.6)
    est.apply_translation([0, 0, 1.0])
    traco = trimesh.creation.box([20, 0.3, 0.6])
    traco.apply_translation([0, -15, 1.3])
    stl = pasta / "autoteste.stl"
    trimesh.util.concatenate([placa, est, traco]).export(stl)
    res = rodar("gerar", stl, {"contorno": False}, pasta)
    assert res["malhas_fechadas"], "malhas abertas"
    assert len(res["filamentos"]) >= 2, res["filamentos"]
    assert res["tracos_engrossados"] >= 1, "o traço fino de 0,3 mm devia ter sido engrossado"
    z = zipfile.ZipFile(pasta / res["arquivo_3mf"])
    assert {"3D/3dmodel.model", "3D/Objects/moeda.model", "Metadata/model_settings.config"} <= set(z.namelist())
    # relê o 3MF com o próprio leitor (ida e volta): 1 objeto, fundo + desenho, Ø50 × moeda_prof (1,6 na v4)
    partes, _, objs = ler_3mf(pasta / res["arquivo_3mf"])
    v = np.vstack([p["v"] for p in partes])
    ext = np.ptp(v, axis=0)
    assert len(objs) == 1 and len(partes) == len(res["filamentos"]), (objs, len(partes))
    raio = np.hypot(v[:, 0], v[:, 1]).max()   # os entalhes cortam o círculo: mede o raio, não a largura
    assert abs(raio - 25.0) < 0.05 and abs(ext[2] - bai.PADRAO["moeda_prof"]) < 1e-3, (raio, ext)
    try:
        esquema.validar(esquema.carregar(GID), {"diametro": 999})
        raise AssertionError("validação deixou passar diâmetro 999")
    except esquema.ErroParametro:
        pass
    print("autoteste ok:", json.dumps({k: res[k] for k in ("filamentos", "volumes_mm3", "segundos")}, ensure_ascii=False))
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modo", choices=["gerar", "analisar", "autoteste"])
    ap.add_argument("--entrada")
    ap.add_argument("--params", help="JSON com os parâmetros (campos de gerador.json); faltando = padrão")
    ap.add_argument("--pasta", required=True, help="pasta de saída (3MF, previa.png, resultado.json)")
    a = ap.parse_args()
    pasta = Path(a.pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    try:
        if a.modo == "autoteste":
            res = autoteste(pasta)
        else:
            if not a.entrada:
                raise Erro("falta --entrada")
            params = json.loads(Path(a.params).read_text(encoding="utf-8")) if a.params else {}
            res = rodar(a.modo, a.entrada, params, pasta)
    except (Erro, esquema.ErroParametro) as e:
        res = dict(ok=False, erro=str(e), avisos=AVISOS)
    except Exception as e:  # noqa: BLE001 — a página precisa de uma resposta; o log guarda o traceback
        import traceback
        traceback.print_exc()
        res = dict(ok=False, erro=f"erro interno do gerador ({type(e).__name__}: {e})", avisos=AVISOS)
    (pasta / "resultado.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    if not res.get("ok"):
        print("erro:", res["erro"], file=sys.stderr)
        sys.exit(2)
    print(f"ok em {res['segundos']} s -> {pasta}")


if __name__ == "__main__":
    main()
