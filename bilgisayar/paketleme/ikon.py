"""Program simgesini (icon.ico) çizer. Derleme sırasında çalıştırılır."""
import sys
from PIL import Image, ImageDraw

S = 4  # yumuşak kenarlar için büyük çizip küçült
size = 256 * S
img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
d = ImageDraw.Draw(img)


def r(*v):
    return [x * S for x in v]


d.rounded_rectangle(r(8, 8, 248, 248), radius=56 * S, fill=(91, 91, 214, 255))
# arka balon
d.rounded_rectangle(r(44, 52, 160, 136), radius=14 * S, fill=(255, 255, 255, 170))
d.polygon(r(70, 134, 70, 162, 98, 134), fill=(255, 255, 255, 170))
# ön balon
d.rounded_rectangle(r(96, 104, 212, 188), radius=14 * S, fill=(255, 255, 255, 255))
d.polygon(r(186, 186, 186, 214, 158, 186), fill=(255, 255, 255, 255))
# yazı çizgileri
d.rounded_rectangle(r(116, 128, 192, 140), radius=5 * S, fill=(91, 91, 214, 255))
d.rounded_rectangle(r(116, 152, 168, 164), radius=5 * S, fill=(91, 91, 214, 255))

img = img.resize((256, 256), Image.LANCZOS)
img.save(sys.argv[1] if len(sys.argv) > 1 else "icon.ico",
         sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
