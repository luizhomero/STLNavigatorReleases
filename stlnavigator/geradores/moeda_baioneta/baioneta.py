"""Fundo da moeda de baioneta (encaixe da capa Moto G82 v3).

Copiado de gerar_capa_g82.py (pasta "Capa Moto G82/moto-g82") só com o lado da MOEDA. As medidas têm que
continuar iguais às da capa impressa; por isso ficam no grupo "Encaixe (avançado)" da página.

Ângulos em graus, olhando a moeda de frente: 0° = direita, 90° = topo. Na posição travada o desenho fica em pé.
Para colocar: alinhe os entalhes da moeda com as abas da capa, empurre e gire no sentido horário até o batente.
"""
import math

import numpy as np
from manifold3d import CrossSection, Manifold, OpType

# lado da moeda; os nomes são os mesmos de gerar_capa_g82.P
PADRAO = dict(
    moeda_diam=50.0,     # diâmetro da moeda
    moeda_prof=1.4,      # espessura total = profundidade do encaixe na capa
    bai_r_topo=23.6,     # raio da parte de cima (passa por dentro das abas da capa)
    bai_aba_esp=0.9,     # espessura da aba (flange) no fundo da moeda
    bai_lug_ang=45.0,    # largura angular de cada uma das 3 abas da capa
    bai_ressalto=0.15,   # ressalto da capa que cai na covinha da moeda (0 = sem trava)
)
BAI_LUGS = [68.0 + 120 * k for k in range(3)]  # início de cada aba (fora dos vértices do círculo de 128 lados)
BAI_E1, BAI_E2 = 8.0, 3.0                       # sobra do entalhe antes / depois da aba


def bai_rot(p):
    """Quanto a moeda gira (graus) da posição de inserção até travar."""
    return p["bai_lug_ang"] + BAI_E2 + 1.0


def setor(r0, r1, a0, a1, segs=48):
    """Coroa circular de r0 a r1 entre os ângulos a0 e a1 (graus)."""
    a = np.radians(np.linspace(a0, a1, segs))
    pts = [[r1 * math.cos(t), r1 * math.sin(t)] for t in a] + \
          [[r0 * math.cos(t), r0 * math.sin(t)] for t in a[::-1]]
    return CrossSection([pts])


def slab(cs, z0, z1):
    return cs.extrude(z1 - z0).translate([0, 0, z0])


def moeda_baioneta_base(esp_fundo, p=None):
    """Fundo da moeda (coordenadas da moeda, desenho em pé, z=0 = costas da moeda)."""
    p = {**PADRAO, **(p or {})}
    r_ext = p["moeda_diam"] / 2
    rot = bai_rot(p)
    # camada de baixo: disco cheio menos os entalhes; camada de cima: só o disco interno
    baixo = CrossSection.circle(r_ext, 128)
    for a in BAI_LUGS:  # entalhes na posição travada = posição de inserção girada -rot
        baixo = baixo - setor(p["bai_r_topo"], r_ext + 1, a - BAI_E1 - rot, a + p["bai_lug_ang"] + BAI_E2 - rot)
    cima = CrossSection.circle(p["bai_r_topo"], 128)
    m = slab(baixo, 0, p["bai_aba_esp"]) + slab(cima, p["bai_aba_esp"] - 0.2, esp_fundo)
    if p["bai_ressalto"] > 0:  # covinhas que recebem o ressalto da capa (moeda travada)
        cov = []
        for a in BAI_LUGS:
            c = a + p["bai_lug_ang"] / 2
            cov.append(slab(setor(p["bai_r_topo"] + 0.2, r_ext + 1, c - 4.8, c + 4.8, 10),
                            p["bai_aba_esp"] - p["bai_ressalto"] - 0.05, p["bai_aba_esp"] + 1))
        m = m - Manifold.batch_boolean(cov, OpType.Add)
    return m
