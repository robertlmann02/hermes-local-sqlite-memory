"""Rebuild artwork only: uv run --with cairosvg --with fonttools branding/generate_assets.py.
Requires system DejaVu Sans fonts; no application or database access.
"""
from pathlib import Path
from html import escape
import base64
import cairosvg
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen

ROOT = Path(__file__).resolve().parent
ORANGE, GRAPHITE, CHARCOAL, SILVER, WHITE = '#E87924', '#20252B', '#12161C', '#A7B0BA', '#FFFFFF'
FONT_DIR = Path('/usr/share/fonts/truetype/dejavu')


def text(value, x, y, size, color, bold=False):
    font = TTFont(FONT_DIR / ('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'))
    glyphs, cmap = font.getGlyphSet(), font.getBestCmap()
    scale = size / font['head'].unitsPerEm
    out, cursor = [], 0
    for character in value:
        name = cmap[ord(character)]
        pen = SVGPathPen(glyphs)
        glyphs[name].draw(pen)
        out.append(f'<path transform="translate({cursor},0)" d="{pen.getCommands()}"/>')
        cursor += glyphs[name].width
    return f'<g aria-label="{escape(value)}" fill="{color}" transform="translate({x},{y}) scale({scale},-{scale})">' + ''.join(out) + '</g>'


def mark(x, y, size, color=ORANGE, secondary=GRAPHITE):
    # Open hexagonal orbit + connected M: continuity, context and the MI family.
    return f'''<g transform="translate({x},{y}) scale({size/256})" fill="none" stroke-linecap="round" stroke-linejoin="round">
<path d="M128 20 L222 74 V182 L128 236 L34 182 V74 L96 38" stroke="{secondary}" stroke-width="10"/>
<path d="M70 169 V91 L128 145 L186 91 V169" stroke="{color}" stroke-width="13"/>
<path d="M70 169 L128 202 L186 169 M128 145 V202" stroke="{secondary}" stroke-width="7"/>
<g fill="{color}" stroke="none"><circle cx="70" cy="91" r="12"/><circle cx="128" cy="145" r="13"/><circle cx="186" cy="91" r="12"/><circle cx="128" cy="202" r="10"/></g>
<g fill="{secondary}" stroke="none"><circle cx="70" cy="169" r="10"/><circle cx="186" cy="169" r="10"/><circle cx="128" cy="20" r="9"/></g></g>'''


def save(relative, width, height, content, background=None):
    path = ROOT / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    bg = f'<rect width="{width}" height="{height}" fill="{background}"/>' if background else ''
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc"><title id="title">Mann Memory</title><desc id="desc">Intelligent memory. Meaningful continuity. Developed and maintained by MannIndustries.</desc>{bg}{content}</svg>'''
    path.with_suffix('.svg').write_text(svg)
    cairosvg.svg2png(bytestring=svg.encode(), write_to=str(path.with_suffix('.png')))


def horizontal(fg=GRAPHITE, accent=ORANGE, secondary=GRAPHITE, slogan=True):
    return (mark(38, 38, 224, accent, secondary)
            + text('Mann Memory', 298, 132, 62, fg, True)
            + (text('Intelligent memory. Meaningful continuity.', 300, 186, 21, fg) if slogan else '')
            + text('BY MANNINDUSTRIES', 300, 235, 15, fg))


for name in ('primary-logo', 'horizontal-wordmark', 'logo-transparent'):
    save('logos/' + name, 930, 300, horizontal())
save('logos/logo-light', 930, 300, horizontal(), WHITE)
save('logos/logo-dark', 930, 300, horizontal(WHITE, secondary=SILVER), CHARCOAL)
save('logos/logo-monochrome-black', 930, 300, horizontal('#000000', '#000000', '#000000'))
save('logos/logo-monochrome-white', 930, 300, horizontal(WHITE, WHITE, WHITE))
save('logos/vertical-wordmark', 640, 600,
     mark(180, 32, 280) + text('Mann Memory', 68, 403, 65, GRAPHITE, True)
     + text('Intelligent memory.', 171, 462, 27, GRAPHITE)
     + text('Meaningful continuity.', 149, 504, 27, GRAPHITE)
     + text('BY MANNINDUSTRIES', 202, 558, 17, GRAPHITE), WHITE)
save('icons/product-icon', 512, 512, mark(32, 32, 448))
save('icons/product-avatar', 512, 512, mark(80, 80, 352, secondary=SILVER), CHARCOAL)

for mode, bg, fg, support in [('light', WHITE, GRAPHITE, GRAPHITE), ('dark', CHARCOAL, WHITE, SILVER)]:
    composition = (f'<rect x="0" y="0" width="8" height="360" fill="{ORANGE}"/>'
        + mark(40, 55, 250, secondary=support)
        + text('Mann Memory', 328, 137, 68, fg, True)
        + text('Intelligent memory. Meaningful continuity.', 332, 196, 27, fg)
        + text('Intelligent local-first memory for AI assistants.', 332, 246, 21, support)
        + text('MANNINDUSTRIES', 334, 308, 17, support))
    save('banners/readme-banner-' + mode, 1200, 360, composition, bg)

# The corporate asset is preserved separately, not redrawn or recolored.
corporate = ROOT / 'corporate/mannindustries-logo.png'
corp = base64.b64encode(corporate.read_bytes()).decode()
social = (f'<rect x="0" y="0" width="12" height="640" fill="{ORANGE}"/>'
    + mark(66, 100, 310, secondary=GRAPHITE)
    + text('Mann Memory', 420, 223, 81, GRAPHITE, True)
    + text('Intelligent memory.', 426, 293, 35, GRAPHITE)
    + text('Meaningful continuity.', 426, 341, 35, GRAPHITE)
    + text('Intelligent local-first memory for AI assistants.', 426, 401, 24, GRAPHITE)
    + f'<path d="M80 476 H1200" stroke="{SILVER}" stroke-width="2"/>'
    + f'<image x="80" y="516" width="310" height="80" xlink:href="data:image/png;base64,{corp}"/>'
    + text('Remember. Understand. Evolve.', 700, 563, 25, GRAPHITE))
save('banners/social-preview', 1280, 640, social, WHITE)
print('Rendered 13 SVG/PNG pairs; corporate source retained.')
