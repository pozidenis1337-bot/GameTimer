from PIL import Image, ImageDraw, ImageFilter
from pathlib import Path
import math
out=Path(__file__).parent
for size in (16,24,32,48,64,128,256,512):
    im=Image.new("RGBA",(size,size),(7,16,31,255)); d=ImageDraw.Draw(im)
    s=size/512
    def p(v): return int(round(v*s))
    d.rounded_rectangle((p(12),p(12),p(500),p(500)),radius=p(112),fill=(13,27,49,255),outline=(56,189,248,110),width=max(1,p(3)))
    # Neon hourglass silhouette
    d.line((p(170),p(112),p(342),p(112)),fill=(56,189,248,255),width=max(2,p(19)))
    d.line((p(170),p(400),p(342),p(400)),fill=(56,189,248,255),width=max(2,p(19)))
    d.line((p(190),p(125),p(190),p(145)),fill=(125,211,252,255),width=max(2,p(14)))
    d.line((p(322),p(125),p(322),p(145)),fill=(125,211,252,255),width=max(2,p(14)))
    poly=[(200,148),(312,148),(304,176),(282,208),(256,256),(230,208),(208,176)]
    d.polygon([(p(x),p(y)) for x,y in poly],fill=(56,189,248,255))
    poly2=[(200,364),(312,364),(304,336),(282,304),(256,256),(230,304),(208,336)]
    d.polygon([(p(x),p(y)) for x,y in poly2],fill=(34,211,238,255))
    d.ellipse((p(246),p(246),p(266),p(266)),fill=(224,251,255,255))
    if size==512: im.save(out/"GameTimer.png")
im=Image.open(out/"GameTimer.png")
im.save(out/"GameTimer.ico",format="ICO",sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
