#!/usr/bin/env python3
"""
Gerador "Capa de celular" do STL Navigator (veio do gerar_capa_g82.py da capa Moto G82 v4).

  gerar.py gerar     --params params.json --pasta SAIDA [--entrada ARQ]   3MF + prévia + resultado.json
  gerar.py analisar  --params params.json --pasta SAIDA [--entrada ARQ]   só prévia + resultado.json
  gerar.py autoteste --pasta SAIDA                                         G82 padrão: malha fechada, medidas

Os parâmetros são os campos de gerador.json (os que faltarem usam o padrão = Moto G82/G52). --entrada é o vetor
opcional da traseira (STL/3MF/SVG/imagem; fases seguintes).
Sempre grava SAIDA/resultado.json ({"ok": true, ...} ou {"ok": false, "erro": "..."}); sai com 2 no erro.
"""
import argparse
import json
import sys
import time
import zipfile
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(AQUI.parent))
import arte  # noqa: E402
import capa  # noqa: E402
import esquema  # noqa: E402
import render  # noqa: E402
import saida3mf  # noqa: E402

GID = "capa_celular"
MODELO = AQUI / "modelo.3mf"     # só perfis (Snapmaker U1, 4 filamentos); sem malhas
DENS = {"PLA": 1.24, "PETG": 1.27}
AVISOS = []


class Erro(Exception):
    pass


def aviso(msg):
    AVISOS.append(msg)
    print("aviso:", msg)


def conferir(p):
    """Confere combinações que o esquema (campo a campo) não pega. Levanta Erro com texto para a página."""
    if p["vol_ini"] >= p["vol_fim"]:
        raise Erro("o início do botão de volume tem que ser menor que o fim (medidos a partir do topo)")
    if p["pwr_ini"] >= p["pwr_fim"]:
        raise Erro("o início do botão power tem que ser menor que o fim (medidos a partir do topo)")
    if p["bot_modo"] == "flex" and p["vol_fim"] > p["pwr_ini"] - 2:
        raise Erro("o volume e o power estão encostados ou sobrepostos: confira as posições dos botões")
    if p["bot_modo"] == "fenda" and p["bot_ini"] >= p["bot_fim"]:
        raise Erro("o início da fenda dos botões tem que ser menor que o fim")
    for nome, a, b in (("2ª janela do lado dos botões", p["bot2_ini"], p["bot2_fim"]),
                       ("abertura do outro lado", p["esq_ini"], p["esq_fim"])):
        if b > 0 and a >= b:
            raise Erro(f"{nome}: o início tem que ser menor que o fim (0 e 0 = sem abertura)")
        if b > p["fone_alt"] - 3:
            raise Erro(f"{nome}: o fim passa da base do aparelho")
    if p["bot2_fim"] > 0 and p["bot_modo"] in ("flex", "janelas"):
        a, b = p["bot2_ini"], p["bot2_fim"]
        for nome, c, d in (("power", p["pwr_ini"], p["pwr_fim"]),) + ((("volume", p["vol_ini"], p["vol_fim"]),)
                                                                         if p["bot_modo"] == "flex" else ()):
            if a < d + 2 and c < b + 2:
                raise Erro(f"a 2ª janela do lado dos botões encosta no {nome}: confira as posições")
    if p["aberta"]:
        if p["magsafe"]:
            raise Erro("traseira aberta não tem onde colar o anel MagSafe: desligue um dos dois")
        if 2 * p["aberta_borda"] > p["fone_larg"] - 20:
            raise Erro("a borda da traseira aberta é larga demais: quase não sobra abertura")
        if p["textura_modo"] == "vazado" and p["textura"] != "nenhuma":
            aviso("traseira aberta com padrão vazado: a borda fica furada e fraca; prefira baixo-relevo")
    if p["bot_modo"] == "flex" and p["vol_estilo"] == "linguetas":
        real = p["parede"] + p["bot_ressalto"] - max(p["bot_salto"] + 0.4,
                                                     p["parede"] + p["bot_ressalto"] - p["bot_lingueta"])
        if real < 0.6:
            raise Erro(f"as linguetas do volume ficariam com {real:.2f} mm: aumente a parede ou o ressalto do volume")
        if real < 0.8:
            aviso("lingueta do volume abaixo de 0,8 mm: fica macia, mas pode quebrar em PLA")
    if p["pegada"] and p["pegada_larg"] > p["pegada_passo"] - 0.5:
        raise Erro("as nervuras estão mais largas que a distância entre elas: aumente a distância ou afine")
    if p["magsafe"]:
        if p["magsafe_int"] >= p["magsafe_ext"] - 2:
            raise Erro("MagSafe: o diâmetro interno tem que ser pelo menos 2 mm menor que o externo")
        if p["magsafe_prof"] > p["traseira"] - 0.6:
            raise Erro("MagSafe: o rebaixo está fundo demais para a traseira (deixe pelo menos 0,6 mm)")
        if p["magsafe_ext"] > p["fone_larg"] - 4 or abs(p["magsafe_cy"]) + p["magsafe_ext"] / 2 > p["fone_alt"] / 2 - 2:
            raise Erro("MagSafe: o anel não cabe na traseira nessa posição")
        if p["traseira_modo"] == "moeda":
            rm = p["moeda_diam"] / 2 + p["moeda_folga"] + 1.5
            if abs(p["moeda_cy"] - p["magsafe_cy"]) < rm + p["magsafe_ext"] / 2 and \
                    p["traseira"] - p["magsafe_prof"] - p["moeda_prof"] < 0.5:
                raise Erro("o anel MagSafe e o encaixe da moeda ficam um em cima do outro e a traseira fura: "
                           "use um dos dois, afaste-os ou engrosse a traseira")
        if p["textura_modo"] == "vazado" and p["textura"] != "nenhuma":
            aviso("MagSafe com padrão vazado: o anel fica sem apoio onde há furos; prefira baixo-relevo")
    if p["cam_raio"] > min(p["cam_larg"], p["cam_alt"]) / 2:
        p["cam_raio"] = min(p["cam_larg"], p["cam_alt"]) / 2
        aviso("o raio do recorte da câmera era maior que a metade da largura: usei a metade (formato pílula)")
    if p["cam_margem_lado"] + p["cam_larg"] > p["fone_larg"] - 0.5 or p["cam_margem_topo"] + p["cam_alt"] > p["fone_alt"] / 2:
        raise Erro("o recorte da câmera não cabe na traseira: confira o tamanho e as margens da câmera")
    if p["fone_raio"] > min(p["fone_larg"], p["fone_alt"]) / 2 - 1:
        raise Erro("o raio dos cantos do aparelho é grande demais para a largura")
    if p["traseira_modo"] == "moeda":
        if p["traseira"] < p["moeda_prof"] + 0.4 - 1e-6:
            raise Erro(f"a traseira ({capa.mm(p['traseira'])} mm) tem que ser pelo menos 0,4 mm mais grossa que a moeda "
                       f"({capa.mm(p['moeda_prof'])} mm)")
        r = p["moeda_diam"] / 2 + p["moeda_folga"] + 1.5
        if r * 2 > p["fone_larg"] - 2 or abs(p["moeda_cy"]) + r > p["fone_alt"] / 2:
            raise Erro("o encaixe da moeda não cabe na traseira nessa posição")
        cam_baixo = p["fone_alt"] / 2 - p["cam_margem_topo"] - p["cam_alt"]
        if p["moeda_cy"] + r > cam_baixo - 1:
            aviso("o encaixe da moeda está encostando no recorte da câmera: desça a moeda")
    if p["textura"] == "hex" and p["tex_prof"] > p["traseira"] - 0.8:
        raise Erro("a textura está funda demais para a espessura da traseira (deixe pelo menos 0,8 mm)")
    if p["arte_fonte"] != "nenhuma" and p["arte_modo"] != "vazado" and p["arte_prof"] > p["traseira"] - 0.6:
        raise Erro("o desenho está fundo demais para a espessura da traseira (deixe pelo menos 0,6 mm)")


def preparar_arte(p, entrada):
    """Desenho da traseira (arquivo ou texto) -> p["_arte"] e p["_arte_moldura"] (CrossSection, sistema da frente)."""
    if p["arte_fonte"] == "nenhuma":
        return
    try:
        if p["arte_fonte"] == "texto":
            g, notas = arte.ler_texto(p["texto"], p["texto_fonte"]), []
        else:
            g, notas = arte.ler(entrada, p)
    except arte.ErroArte as e:
        raise Erro(str(e))
    for n in notas:
        aviso(n)
    # vista de trás: x para a direita de quem olha a traseira; o sistema da frente é o espelho
    g = arte.posicionar(g, p["arte_tam"], p["arte_x"], p["arte_y"], p["arte_rot"])
    antes = g.area
    g = arte.limpar(g.buffer(-0.35, 8).buffer(0.35, 8))      # some com o que é mais fino que 0,7 mm
    if antes > 0 and g.area < antes * 0.95:
        aviso("detalhes do desenho mais finos que 0,7 mm sumiram: aumente o tamanho do desenho")
    if g.is_empty:
        raise Erro("o desenho ficou fino demais para imprimir: aumente o tamanho")
    if p["arte_modo"] == "vazado":
        g, n = arte.pontes(g, p["arte_ponte"])
        if n:
            aviso(f"vazado: {n} ponte(s) de {capa.mm(p['arte_ponte'])} mm seguram as ilhas do desenho")
    p["_arte"] = capa.de_shapely(g).mirror([1, 0])
    p["_arte_moldura"] = capa.de_shapely(arte.moldura(g, p["arte_margem"])).mirror([1, 0])
    p["_arte_cheia"] = capa.de_shapely(arte.sem_furos(g)).mirror([1, 0])   # o padrão não entra nem nos furos do desenho


def montar(p, entrada=None):
    """Gera a(s) peça(s) pedida(s). Devolve dict com malhas e números para o resultado."""
    p2, avs = capa.ajustar(p)
    p.update(p2)
    for a_ in avs:
        aviso(a_)
    conferir(p)
    preparar_arte(p, entrada)
    r = capa.construir(p)
    for a_ in r.get("avisos", []):
        aviso(a_)
    corpo, inlay = r["corpo"], r["inlay"]
    saida = p["saida"]

    def cortar(m):
        if m is None:
            return None
        if saida == "teste":
            return capa.peca_teste(p, m)[0]
        if saida == "teste_moeda":
            return capa.teste_moeda(p, m)
        return m

    if saida == "teste_moeda" and p["traseira_modo"] != "moeda":
        raise Erro("o teste da moeda só existe com a traseira em modo moeda")
    corpo = cortar(corpo).simplify(0.005)
    if corpo.is_empty():
        raise Erro("a geometria ficou vazia: confira as medidas")
    v, f = capa.para_malha(corpo)
    pecas = [("Capa", v, f, 1)]
    vol_inlay = 0.0
    if inlay is not None:
        inlay = cortar(inlay).simplify(0.005)
        if not inlay.is_empty():
            vi, fi = capa.para_malha(inlay)
            pecas.append(("Padrão (2ª cor)", vi, fi, 2))
            vol_inlay = inlay.volume()
    if p.get("textura_modo") == "vazado" and p["textura"] != "nenhuma":
        lim = 1.2 if p["material"] == "PLA" else 1.0
        if p["hex_parede"] < lim:
            aviso(f"parede de {capa.mm(p['hex_parede'])} mm entre os furos é fina para o vazado em {p['material']}: "
                  f"use {capa.mm(lim)} mm ou mais")
    todos = np.vstack([x[1] for x in pecas])
    modif = None
    if r.get("modificador") is not None:
        mo = cortar(r["modificador"])
        if mo is not None and not mo.is_empty():
            vm, fm = capa.para_malha(mo)
            modif = ("Trama vazada (modificador)", vm, fm, 1,
                     {"subtipo": "modifier_part",
                      "ajustes": {"wall_loops": "0", "top_shell_layers": "0", "bottom_shell_layers": "0",
                                  "sparse_infill_pattern": p["trama_padrao"],
                                  "sparse_infill_density": f"{p['trama_densidade']:g}%"}})
    return dict(pecas=pecas, volume=corpo.volume(), volume_inlay=vol_inlay, genus=corpo.genus(), modif=modif,
                medidas=r["medidas"], bounds=(todos.min(0), todos.max(0)))


def malha_fechada(v, f):
    """Toda aresta aparece exatamente em 2 triângulos (uma em cada sentido)."""
    e = np.sort(np.vstack([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
    _, cont = np.unique(e, axis=0, return_counts=True)
    return bool(len(cont)) and bool(np.all(cont == 2))


def rodar(modo, entrada, params, pasta):
    t0 = time.time()
    AVISOS.clear()
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    esq = esquema.carregar(GID)
    p = esquema.validar(esq, params)
    a = dict(p)
    g = montar(a, entrada)
    lo, hi = g["bounds"]
    ext = (hi - lo).round(2).tolist()
    nome = {"capa": "capa", "teste": "teste", "teste_moeda": "teste_moeda"}[a["saida"]]
    tipo_txt = {"bumper": "bumper", "lateral": "deslizar"}[a["tipo"]]
    tel = a.get("telefone_nome") or "celular"
    mat = a["material"]
    res = dict(ok=True, modo=modo, params=p, avisos=AVISOS, tamanho_mm=ext,
               volume_cm3=round(g["volume"] / 1000, 2),
               peso_macico_g=round(g["volume"] / 1000 * DENS[mat], 1),
               triangulos=int(sum(len(x[2]) for x in g["pecas"])),
               malha_fechada=all(malha_fechada(x[1], x[2]) for x in g["pecas"]),
               genus=g["genus"],
               filamentos=[{"n": 1, "cor": a["cor"], "uso": "capa",
                            "desc": f"{mat} · ≈ {g['volume'] / 1000 * DENS[a['material']]:.0f} g maciço"}]
               + ([{"n": 2, "cor": a["cor2"], "uso": "padrão",
                    "desc": f"padrão colorido · ≈ {g['volume_inlay'] / 1000 * DENS[a['material']]:.1f} g"}]
                  if len(g["pecas"]) > 1 else []),
               nome=tel)
    if not res["malha_fechada"]:
        aviso("a malha não ficou fechada (estanque): o fatiador pode reclamar")
    cor = a["cor"]
    cores_fil = [cor, a["cor2"]]
    pecas_r = [(v - (lo + hi) / 2 * [1, 1, 0], f, cores_fil[e - 1]) for _, v, f, e in g["pecas"]]
    legenda = [(cor, f"{nome} {tipo_txt} · {mat} · {ext[0]:.1f} × {ext[1]:.1f} × {ext[2]:.1f} mm · "
                     f"{res['volume_cm3']:.1f} cm³")]
    if len(g["pecas"]) > 1:
        legenda.append((a["cor2"], "padrão colorido (2º filamento)"))
    if g["modif"]:   # a área da trama aparece cinza na prévia: quem faz o vazado é o fatiador
        pecas_r.append((g["modif"][1] - (lo + hi) / 2 * [1, 1, 0] - [0, 0, 0.06], g["modif"][2], "#9a9a9a"))
        legenda.append(("#9a9a9a", f"trama {a['trama_padrao']} {a['trama_densidade']}% (o fatiador vaza esta área)"))
        aviso("modo trama: o vazado só aparece ao fatiar (modificador no 3MF); a prévia mostra a área em cinza")
    lados = [("lado dos botões", "lado")] + ([("outro lado", "lado_esq")] if a["esq_fim"] > 0 else [])
    if a["saida"] == "capa":     # 2 linhas: traseira, frente e lado(s) na escala real; embaixo, as duas 3/4
        vistas, alt = [[("traseira", "traseira"), ("frente", "frente")] + lados,
                       [("3/4 de trás", "3/4_tras"), ("3/4 de frente", "3/4")]], 470
    elif a["saida"] == "teste":
        vistas, alt = [[("traseira", "traseira"), ("frente", "frente")] + lados,
                       [("3/4 de trás", "3/4_tras"), ("3/4 de frente", "3/4")]], 300
    else:
        vistas, alt = [[("traseira", "traseira"), ("3/4 de trás", "3/4_tras")]], 420
    render.painel(pecas_r, vistas, pasta / "previa.png", titulo=f"{tel} — {nome} {tipo_txt}",
                  legenda=legenda, altura=alt, miniatura=pasta / "miniatura.jpg", miniatura_vista="3/4_tras")
    if modo == "gerar":
        arq = pasta / f"{nome}_{_seguro(tel)}_{tipo_txt}.3mf"
        desl = (lo + hi) / 2 * [1, 1, 0] + [0, 0, lo[2]]
        partes = [(n, v - desl, f, e) for n, v, f, e in g["pecas"]]
        if g["modif"]:
            n, v, f, e, extra = g["modif"]
            partes.append((n, v - desl, f, e, extra))
        objs = [{"nome": f"{nome} {tel}", "partes": partes}]
        saida3mf.gravar(arq, f"{tel} — {nome}", objs, MODELO, cores=cores_fil[:len(g["pecas"])], tipos=[mat] * 4)
        res["arquivo_3mf"] = arq.name
    res["segundos"] = round(time.time() - t0, 2)
    return res


def _seguro(s):
    import re
    return re.sub(r"[^\w.-]+", "_", s, flags=re.UNICODE).strip("_")[:60] or "celular"


def autoteste(pasta):
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    res = rodar("gerar", None, {}, pasta)
    assert res["malha_fechada"], "malha aberta"
    x, y, z = res["tamanho_mm"]
    # G82 padrão: 74,46 + 2×0,25 + 2×1,6 + 2×1,8 (reforço dos cantos) ≈ 81,76; altura 168,19
    assert abs(x - 81.76) < 0.05 and abs(y - 168.19) < 0.05, res["tamanho_mm"]
    assert (pasta / res["arquivo_3mf"]).exists() and (pasta / "previa.png").exists()
    v, f = saida3mf.ler_malhas(pasta / res["arquivo_3mf"])[0]
    assert malha_fechada(v, f) and abs(v[:, 2].min()) < 1e-6, "3MF relido: malha aberta ou fora da mesa"
    for erro in ({"vol_ini": 50, "vol_fim": 40}, {"traseira": 1.6}, {"fone_larg": 999}):
        try:
            rodar("analisar", None, erro, pasta / "x")
            raise AssertionError(f"devia recusar {erro}")
        except (Erro, esquema.ErroParametro):
            pass
    # cada telefone do cadastro embutido gera a capa e a peça de teste sem erro
    cat = json.loads((AQUI / "telefones.json").read_text(encoding="utf-8"))
    for t in cat["telefones"]:
        for saida in ("capa", "teste"):
            r = rodar("analisar", None, dict(t["valores"], telefone=t["id"], telefone_nome=t["nome"], saida=saida),
                      pasta / ("tel_" + t["id"]))
            assert r["malha_fechada"], (t["id"], saida)
    # padrões da traseira: vazado e colorido (2 partes, 2 filamentos no 3MF)
    r = rodar("gerar", None, {"textura": "circulos", "textura_modo": "inlay", "saida": "teste"}, pasta / "inlay")
    assert r["malha_fechada"] and len(r["filamentos"]) == 2, r["filamentos"]
    assert len(saida3mf.ler_malhas(pasta / "inlay" / r["arquivo_3mf"])) == 2
    r = rodar("gerar", None, {"textura_modo": "trama", "saida": "teste"}, pasta / "trama")
    with zipfile.ZipFile(pasta / "trama" / r["arquivo_3mf"]) as z:
        cfg = z.read("Metadata/model_settings.config").decode()
    assert 'subtype="modifier_part"' in cfg and 'key="wall_loops" value="0"' in cfg, "modificador da trama"
    r2 = rodar("analisar", None, {"textura": "circulos", "textura_modo": "vazado", "saida": "teste"}, pasta / "vaz")
    assert r2["malha_fechada"] and r2["volume_cm3"] < r["volume_cm3"] - 1, (r2["volume_cm3"], r["volume_cm3"])
    # proteger a câmera: câmera de 2,7 mm engrossa a traseira de 2,2 para 3,1 mm
    r3 = rodar("analisar", None, {"cam_ressalto": 2.7, "saida": "teste"}, pasta / "cam")
    assert abs(r3["tamanho_mm"][2] - (res["tamanho_mm"][2] + 0.9)) < 0.05 and r3["avisos"], r3["tamanho_mm"]
    # C6: aberturas do outro lado, 2ª janela, bolsão da câmera, MagSafe (iPhone 18 Pro Max do cadastro)
    ip = json.loads((AQUI / "telefones.json").read_text(encoding="utf-8"))["telefones"]
    ip = next(t for t in ip if t["id"] == "apple-iphone-18-pro-max")["valores"]
    base_ip = rodar("analisar", None, dict(ip, saida="teste", traseira_modo="nenhum", textura="nenhuma"), pasta / "ip")
    sem = rodar("analisar", None, dict(ip, saida="teste", traseira_modo="nenhum", textura="nenhuma", esq_fim=0, bot2_fim=0,
                                       cam_bolsao=0), pasta / "ip0")
    assert base_ip["malha_fechada"] and base_ip["volume_cm3"] < sem["volume_cm3"] - 0.1, (base_ip["volume_cm3"], sem["volume_cm3"])
    ms = rodar("analisar", None, dict(ip, saida="teste", traseira_modo="nenhum", textura="nenhuma", magsafe=True,
                                      magsafe_cy=20), pasta / "ipm")
    assert ms["malha_fechada"] and ms["volume_cm3"] < base_ip["volume_cm3"], (ms["volume_cm3"], base_ip["volume_cm3"])
    for errado in ({"magsafe": True, "magsafe_int": 55}, {"esq_ini": 50, "esq_fim": 40}, {"bot2_ini": 50, "bot2_fim": 60}):
        try:
            rodar("analisar", None, dict(ip, **errado), pasta / "iperr")   # anel MagSafe sem largura; abertura invertida; encosta no power
            raise AssertionError(f"devia recusar {errado}")
        except Erro:
            pass
    # impressão de 13/12: linguetas do volume mais macias e aba em degrau (o chanfro deixava o aparelho sair)
    r_dura = rodar("analisar", None, {"saida": "teste", "bot_lingueta": 1.4, "bot_flex_ext": 0, "bot_raiz": 4,
                                      "aba_perfil": "chanfro"}, pasta / "flex_antigo")
    r_macia = rodar("analisar", None, {"saida": "teste", "aba_perfil": "chanfro"}, pasta / "flex_novo")
    r_degrau = rodar("analisar", None, {"saida": "teste"}, pasta / "degrau")
    assert r_macia["volume_cm3"] < r_dura["volume_cm3"] and r_degrau["volume_cm3"] > r_macia["volume_cm3"]
    assert r_degrau["tamanho_mm"][2] == r_dura["tamanho_mm"][2], "a aba em degrau não pode mudar a altura"
    try:
        rodar("analisar", None, {"saida": "teste", "parede": 1.2, "bot_ressalto": 0, "bot_lingueta": 0.6}, pasta / "errado")
        raise AssertionError("devia recusar lingueta de 0,2 mm")
    except Erro:
        pass

    # volume vazado (janela como a do power): sem linguetas, sem ressalto; aceita parede fina
    r_vj = rodar("analisar", None, {"saida": "teste", "vol_estilo": "janela"}, pasta / "vol_janela")
    assert r_vj["malha_fechada"] and r_vj["volume_cm3"] < r_degrau["volume_cm3"], (r_vj["volume_cm3"], r_degrau["volume_cm3"])
    rodar("analisar", None, {"saida": "teste", "vol_estilo": "janela", "parede": 1.2, "bot_ressalto": 0,
                             "bot_lingueta": 0.6}, pasta / "vol_janela_fina")

    # estilos das capas de referência (aired, rugged, banded): traseira aberta, nervuras, ranhuras
    liso = {"saida": "teste", "traseira_modo": "nenhum", "textura": "nenhuma"}
    r_liso = rodar("analisar", None, liso, pasta / "liso")
    r_ab = rodar("analisar", None, dict(liso, aberta=True), pasta / "aberta")
    r_ng = rodar("analisar", None, dict(liso, pegada=True), pasta / "pegada")
    r_rn = rodar("analisar", None, dict(liso, textura="ranhuras", tex_prof=0.3), pasta / "ranhuras")
    r_am = rodar("analisar", None, {"saida": "teste", "aberta": True}, pasta / "aberta_moeda")
    assert all(x["malha_fechada"] for x in (r_ab, r_ng, r_rn, r_am))
    assert r_ab["volume_cm3"] < r_liso["volume_cm3"] - 1 < r_ng["volume_cm3"] - 1, (r_ab["volume_cm3"], r_liso["volume_cm3"], r_ng["volume_cm3"])
    assert r_rn["volume_cm3"] < r_liso["volume_cm3"] and r_am["volume_cm3"] > r_ab["volume_cm3"]
    for errado in ({"aberta": True, "magsafe": True, "traseira_modo": "nenhum"}, {"pegada": True, "pegada_larg": 7, "pegada_passo": 7}):
        try:
            rodar("analisar", None, errado, pasta / "errado")
            raise AssertionError(f"devia recusar {errado}")
        except Erro:
            pass
    # desenho da traseira: texto nos 5 modos, SVG com arco/curva/furo e PNG transparente
    for m in ("negativo", "positivo", "vazado", "colorido", "colorido_fundo"):
        rt = rodar("analisar", None, {"arte_fonte": "texto", "texto": "OI|2026", "arte_modo": m, "saida": "teste",
                                      "arte_y": 0, "arte_tam": 30, "traseira_modo": "nenhum"}, pasta / f"arte_{m}")
        assert rt["malha_fechada"], m
        assert (len(rt["filamentos"]) == 2) == m.startswith("colorido"), m
        assert m != "vazado" or any("ponte" in a for a in rt["avisos"]), rt["avisos"]
    svg = pasta / "t.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 60"><g transform="translate(5 5)">'
                   '<path d="M10 40 C0 20 10 0 25 10 A10 10 0 0 1 40 10 Q55 20 25 50 z"/><circle cx="25" cy="22" r="5" '
                   'fill="#fff"/></g><rect x="60" y="10" width="30" height="30" rx="6"/></svg>', encoding="utf-8")
    rs = rodar("analisar", str(svg), {"arte_fonte": "arquivo", "saida": "teste", "arte_y": 0, "traseira_modo": "nenhum"},
               pasta / "arte_svg")
    r0 = rodar("analisar", None, {"saida": "teste", "traseira_modo": "nenhum"}, pasta / "arte_base")
    assert rs["malha_fechada"] and rs["volume_cm3"] < r0["volume_cm3"], (rs["volume_cm3"], r0["volume_cm3"])
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (120, 120), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((10, 10, 110, 110), fill=(200, 0, 0, 255))
    im.save(pasta / "t.png")
    rp = rodar("analisar", str(pasta / "t.png"), {"arte_fonte": "arquivo", "arte_modo": "vazado", "saida": "teste",
                                                  "arte_y": 0, "arte_tam": 20, "traseira_modo": "nenhum"}, pasta / "arte_png")
    assert rp["malha_fechada"], rp
    try:
        rodar("analisar", None, {"arte_fonte": "arquivo"}, pasta / "arte_sem")
        raise AssertionError("desenho sem arquivo devia dar erro")
    except Erro:
        pass
    print("autoteste ok:", json.dumps({k: res[k] for k in ("tamanho_mm", "volume_cm3", "segundos")}))
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modo", choices=["gerar", "analisar", "autoteste"])
    ap.add_argument("--entrada")
    ap.add_argument("--params")
    ap.add_argument("--pasta", required=True)
    a = ap.parse_args()
    pasta = Path(a.pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    try:
        if a.modo == "autoteste":
            res = autoteste(pasta)
        else:
            params = json.loads(Path(a.params).read_text(encoding="utf-8")) if a.params else {}
            res = rodar(a.modo, a.entrada, params, pasta)
    except (Erro, esquema.ErroParametro) as e:
        res = dict(ok=False, erro=str(e), avisos=AVISOS)
    except Exception as e:  # noqa: BLE001
        res = dict(ok=False, erro=f"erro interno do gerador ({type(e).__name__}: {e})", avisos=AVISOS)
        import traceback
        traceback.print_exc()
    (pasta / "resultado.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    if res.get("ok"):
        print(f"ok em {res.get('segundos')} s -> {pasta}")
    else:
        print("ERRO:", res["erro"])
        sys.exit(2)


if __name__ == "__main__":
    main()
