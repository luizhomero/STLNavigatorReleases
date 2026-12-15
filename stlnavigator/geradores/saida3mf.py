"""Gravação de 3MF no formato do Snapmaker Orca, comum aos geradores.

Cada objeto pode ter várias partes (uma por filamento). Os perfis (impressora, processo, filamentos) vêm de um
3MF modelo do gerador, que só tem os perfis, sem malhas; aqui trocamos as cores (e, se pedido, o tipo) dos
filamentos.
"""
import re
import uuid
import zipfile
from pathlib import Path

import numpy as np

CAB = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" '
       'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
       'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" '
       'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/1415/06" requiredextensions="p">\n')


def xml_attr(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("\n", " "))


def malha_xml(oid, v, f):
    vs = "\n".join(f'     <vertex x="{a:.5f}" y="{b:.5f}" z="{c:.5f}"/>' for a, b, c in np.asarray(v))
    ts = "\n".join(f'     <triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in np.asarray(f))
    return (f'  <object id="{oid}" p:UUID="{uuid.uuid4()}" type="model">\n   <mesh>\n    <vertices>\n{vs}\n'
            f'    </vertices>\n    <triangles>\n{ts}\n    </triangles>\n   </mesh>\n  </object>')


def _trocar_lista(ps, chave, valores):
    """Troca os primeiros itens de uma lista do project_settings (JSON em texto), mantendo o resto."""
    mm = re.search(rf'"{chave}"\s*:\s*\[(.*?)\]', ps, re.S)
    if not mm:
        return ps
    atuais = re.findall(r'"([^"]*)"', mm.group(1))
    novas = [valores[i] if i < len(valores) and valores[i] else atuais[i] for i in range(len(atuais))]
    corpo = ",\n".join(f'        "{c}"' for c in novas)
    return ps[:mm.start(1)] + "\n" + corpo + "\n    " + ps[mm.end(1):]


def gravar(saida, titulo, objetos, modelo, cores=(), tipos=(), centro=(135.0, 135.0)):
    """objetos: [{"nome", "partes": [(nome, v, f, extrusora[, extra])], "pos": (dx, dy), "meta": {chave: valor}}].
    extra (opcional): {"subtipo": "modifier_part", "ajustes": {chave do fatiador: valor}} para um modificador.
    Todos vão na placa 1; "pos" desloca o objeto a partir do centro da mesa."""
    malhas, comps_obj = [], []
    oid = 0
    for o in objetos:
        ids = []
        for pt in o["partes"]:
            v, f = pt[1], pt[2]
            oid += 1
            malhas.append(malha_xml(oid, v, f))
            ids.append(oid)
        comps_obj.append(ids)
    obj_txt = (CAB + ' <metadata name="Snapmaker_Orca:3mfVersion">1</metadata>\n <resources>\n'
               + "\n".join(malhas) + "\n </resources>\n <build/>\n</model>\n")
    recursos, itens, cfg_objs, inst = [], [], [], []
    pid = oid
    for o, ids in zip(objetos, comps_obj):
        pid += 1
        comps = "\n".join(f'    <component p:path="/3D/Objects/objetos.model" objectid="{i}" p:UUID="{uuid.uuid4()}" '
                          f'transform="1 0 0 0 1 0 0 0 1 0 0 0"/>' for i in ids)
        recursos.append(f'  <object id="{pid}" p:UUID="{uuid.uuid4()}" type="model">\n   <components>\n{comps}\n'
                        f'   </components>\n  </object>')
        dx, dy = o.get("pos", (0, 0))
        itens.append(f'  <item objectid="{pid}" p:UUID="{uuid.uuid4()}" '
                     f'transform="1 0 0 0 1 0 0 0 1 {centro[0] + dx:.4f} {centro[1] + dy:.4f} 0" printable="1"/>')
        def parte(i, pt):
            n, e = pt[0], pt[3]
            extra = pt[4] if len(pt) > 4 else {}
            aj = "".join(f'      <metadata key="{xml_attr(k)}" value="{xml_attr(v)}"/>\n'
                         for k, v in (extra.get("ajustes") or {}).items())
            return (f'    <part id="{i}" subtype="{extra.get("subtipo", "normal_part")}">\n'
                    f'      <metadata key="name" value="{xml_attr(n)}"/>\n'
                    f'      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n'
                    f'      <metadata key="extruder" value="{e}"/>\n{aj}    </part>')
        pts = "\n".join(parte(i, pt) for i, pt in zip(ids, o["partes"]))
        meta = "".join(f'    <metadata key="{xml_attr(k)}" value="{xml_attr(v)}"/>\n' for k, v in (o.get("meta") or {}).items())
        cfg_objs.append(f'  <object id="{pid}">\n    <metadata key="name" value="{xml_attr(o["nome"])}"/>\n'
                        f'    <metadata key="extruder" value="{o["partes"][0][3]}"/>\n{meta}{pts}\n  </object>')
        inst.append('    <model_instance>\n'
                    f'      <metadata key="object_id" value="{pid}"/>\n      <metadata key="instance_id" value="0"/>\n'
                    '    </model_instance>')
    main = (CAB + ' <metadata name="Application">Snapmaker_Orca-2.4.2</metadata>\n'
            ' <metadata name="Snapmaker_Orca:3mfVersion">1</metadata>\n'
            f' <metadata name="Title">{xml_attr(titulo)}</metadata>\n <resources>\n' + "\n".join(recursos) +
            f'\n </resources>\n <build p:UUID="{uuid.uuid4()}">\n' + "\n".join(itens) + '\n </build>\n</model>\n')
    cfg = ('<?xml version="1.0" encoding="UTF-8"?>\n<config>\n' + "\n".join(cfg_objs) +
           '\n  <plate>\n    <metadata key="plater_id" value="1"/>\n' + "\n".join(inst) + '\n  </plate>\n</config>\n')
    saida = Path(saida)
    tmp = Path(str(saida) + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
                   ' <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
                   ' <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
                   ' <Default Extension="png" ContentType="image/png"/>\n</Types>\n')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
                   ' <Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n</Relationships>\n')
        z.writestr("3D/_rels/3dmodel.model.rels", '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
                   ' <Relationship Target="/3D/Objects/objetos.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n</Relationships>\n')
        z.writestr("3D/3dmodel.model", main)
        z.writestr("3D/Objects/objetos.model", obj_txt)
        z.writestr("Metadata/model_settings.config", cfg)
        if modelo and Path(modelo).exists():
            tpl = zipfile.ZipFile(modelo)
            ps = tpl.read("Metadata/project_settings.config").decode()
            if cores:
                for chave in ("filament_colour", "filament_multi_colors"):
                    ps = _trocar_lista(ps, chave, list(cores))
            if tipos:
                ps = _trocar_lista(ps, "filament_type", list(tipos))
            z.writestr("Metadata/project_settings.config", ps)
            z.writestr("Metadata/slice_info.config", tpl.read("Metadata/slice_info.config"))
    tmp.replace(saida)


def ler_malhas(caminho):
    """Lê as malhas de um 3MF gravado por gravar() (ou parecido): [(v, f)], sem transformações."""
    RV = re.compile(rb'<vertex x="([^"]+)" y="([^"]+)" z="([^"]+)"')
    RT = re.compile(rb'<triangle v1="(\d+)" v2="(\d+)" v3="(\d+)"')
    RO = re.compile(rb'<object id="(\d+)"[^>]*>(.*?)</object>', re.S)
    z = zipfile.ZipFile(caminho)
    res = []
    for n in z.namelist():
        if n.endswith(".model"):
            for _, corpo in RO.findall(z.read(n)):
                v = np.array(RV.findall(corpo), float)
                f = np.array(RT.findall(corpo), int)
                if len(v) and len(f):
                    res.append((v, f))
    return res
