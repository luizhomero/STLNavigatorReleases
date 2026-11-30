"""Gera o ícone do STL Navigator (PNG, .icns no Mac e .ico no Windows) com Pillow.

Uso: python icone.py <pasta de saída>
"""
import os, shutil, subprocess, sys
from PIL import Image, ImageDraw

saida = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else 'icone')
os.makedirs(saida, exist_ok=True)
N = 1024
im = Image.new('RGBA', (N, N), (0, 0, 0, 0))
d = ImageDraw.Draw(im)
d.rounded_rectangle((60, 60, N - 60, N - 60), radius=210, fill=(47, 158, 110, 255))        # verde da marca
d.rounded_rectangle((60, 60, N - 60, N // 2), radius=210, fill=(64, 178, 128, 255))        # brilho em cima
d.rectangle((60, N // 2 - 210, N - 60, N // 2), fill=(64, 178, 128, 255))
d.polygon([(N // 2, 250), (N - 250, 760), (250, 760)], fill=(255, 255, 255, 255))           # ▲
d.polygon([(N // 2, 430), (N - 370, 700), (370, 700)], fill=(47, 158, 110, 255))            # recorte (camadas)
d.rectangle((300, 790, N - 300, 830), fill=(255, 255, 255, 220))                            # mesa
png = os.path.join(saida, 'icone.png'); im.save(png)

# Windows (.ico com vários tamanhos)
im.save(os.path.join(saida, 'icone.ico'), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])

# macOS (.icns via iconutil)
if sys.platform == 'darwin' and shutil.which('iconutil'):
    iconset = os.path.join(saida, 'icone.iconset'); os.makedirs(iconset, exist_ok=True)
    for t in (16, 32, 128, 256, 512):
        im.resize((t, t), Image.LANCZOS).save(os.path.join(iconset, f'icon_{t}x{t}.png'))
        im.resize((t * 2, t * 2), Image.LANCZOS).save(os.path.join(iconset, f'icon_{t}x{t}@2x.png'))
    subprocess.run(['iconutil', '-c', 'icns', iconset, '-o', os.path.join(saida, 'icone.icns')], check=True)
    shutil.rmtree(iconset)
print('ícone em', saida)
