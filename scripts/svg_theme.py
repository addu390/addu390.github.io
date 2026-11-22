#!/usr/bin/env python3
"""Give SVG diagrams a dark palette that turns on when the image URL ends in #dark.

The site loads diagrams with <img src="x.svg">. In dark mode, assets/js/theme.js and
_includes/theme-init.html change the URL to x.svg#dark. This script prepares each SVG
so that fragment switches its colours, while the light rendering stays exactly as is:

  1. draw.io `light-dark(A, B)` values become plain `A` (their light colour), so every
     diagram follows the same dark palette instead of draw.io's own.
  2. Colours inside style declarations become `var(--np-c-RRGGBB, original)`.
  3. Colours in presentation attributes (fill="#dae8fc") stay untouched and are
     overridden by attribute selectors.
  4. One <style id="np-theme"> block and an empty <g id="dark"/> are added after the
     root <svg> tag. `:root:has(#dark:target)` defines the dark colours.
  5. Embedded rasters get a dark twin (neutral pixels recoloured on the same lightness
     curve, colours kept; in colourful maps and plots only the dark ink); CSS shows one
     or the other.

Dark colours are computed from the light ones (hue kept, lightness remapped), so any
colour, including ones added later, gets a consistent dark counterpart. Neutral greys
stay neutral.

The script is idempotent: running it again on a processed file rebuilds the block.

Usage:
  python3 scripts/svg_theme.py                 # every SVG under assets/img
  python3 scripts/svg_theme.py path/a.svg ...  # selected files
  python3 scripts/svg_theme.py --check         # report files that need processing
"""
import colorsys
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_DIR = ROOT / 'assets' / 'img'

NAMED = {
    'black': (0, 0, 0), 'white': (255, 255, 255), 'red': (255, 0, 0), 'green': (0, 128, 0),
    'blue': (0, 0, 255), 'gray': (128, 128, 128), 'grey': (128, 128, 128),
    'silver': (192, 192, 192), 'yellow': (255, 255, 0), 'orange': (255, 165, 0),
}
COLOR_ATTRS = ('fill', 'stroke', 'stop-color', 'flood-color', 'lighting-color', 'color')
HEX = r'#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b'
RGB = r'rgba?\(\s*[\d.]+%?\s*,\s*[\d.]+%?\s*,\s*[\d.]+%?\s*(?:,\s*[\d.]+%?\s*)?\)'
# A colour literal not glued to a word, id or property name (url(#a1b2c3), white-space).
COLOR = re.compile(r'(?<![\w#(-])(' + HEX + '|' + RGB + r'|(?:' + '|'.join(NAMED) + r'))(?![\w-])', re.I)
MARK_START = '<style id="np-theme">'
DARK_ANCHOR = '<g id="dark"/>'


def parse(value):
    """Colour literal -> (r, g, b, a) or None."""
    v = value.strip().lower()
    if not re.fullmatch(HEX + '|' + RGB + '|' + '|'.join(NAMED), v):
        return None
    if v in NAMED:
        return NAMED[v] + (1.0,)
    if v.startswith('#'):
        h = v[1:]
        if len(h) in (3, 4):
            h = ''.join(c * 2 for c in h)
        a = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a
    m = re.match(r'rgba?\(([^)]*)\)', v)
    if m:
        parts = [p.strip() for p in m.group(1).split(',')]
        rgb = [round(float(p[:-1]) * 2.55) if p.endswith('%') else round(float(p)) for p in parts[:3]]
        a = float(parts[3].rstrip('%')) / (100 if parts[3].endswith('%') else 1) if len(parts) > 3 else 1.0
        return rgb[0], rgb[1], rgb[2], a
    return None


TEXT_TAGS = ('text', 'tspan', 'textPath')


def to_dark(rgba, role='text'):
    """Light-theme colour -> dark-theme colour. Hue kept, lightness remapped.

    Light fills (L >= 70, pastels and white) become dark tinted surfaces (L 12 to 28),
    mid tones (coloured strokes, accents) get lighter (L 55 to 71). Dark inks depend on
    the role: text becomes near-white (black -> #ededed) to stay readable, while lines,
    outlines and arrowheads become a quiet mid grey (black -> #8f8f8f), like the
    page's own borders, so diagrams do not draw bright white lines.
    """
    r, g, b, a = rgba
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    L = l * 100
    if L >= 70:
        dl, ds = 12 + (100 - L) * 0.55, s * 0.55
    elif L >= 35:
        dl, ds = 55 + (L - 35) * 0.45, s
    elif role == 'line':
        dl, ds = 56 - L * 0.4, s
    else:
        dl, ds = 93 - L * 0.9, s
    rr, gg, bb = colorsys.hls_to_rgb(h, dl / 100, min(ds, 1))
    out = '#%02x%02x%02x' % (round(rr * 255), round(gg * 255), round(bb * 255))
    if a < 1:
        out += '%02x' % round(a * 255)
    return out


def key(rgba):
    r, g, b, a = rgba
    return '%02x%02x%02x' % (r, g, b) + ('' if a >= 1 else '%02x' % round(a * 255))


def strip_previous(svg):
    svg = re.sub(re.escape(MARK_START) + r'.*?</style>', '', svg, flags=re.S)
    svg = svg.replace(DARK_ANCHOR, '')
    svg = re.sub(r'<image\b[^>]*data-np-dark="1"[^>]*>(?:</image>)?', '', svg)
    svg = svg.replace(' data-np-light="1"', '').replace(' data-np-invert="1"', '')
    # var(--np-c-xxxxxx, original) / var(--np-l-xxxxxx, original) -> original
    return re.sub(r'var\(--np-[cl]-[0-9a-f]+,\s*([^()]*(?:\([^()]*\))?)\)', r'\1', svg)


def light_dark_to_light(svg):
    """light-dark(A, B) -> A, allowing one level of nested parentheses in A and B."""
    pat = re.compile(r'light-dark\(\s*((?:[^(),]|\([^()]*\))+?)\s*,\s*(?:[^()]|\((?:[^()]|\([^()]*\))*\))*?\)')
    prev = None
    while prev != svg:
        prev, svg = svg, pat.sub(lambda m: m.group(1), svg)
    return svg


def _raster(tag):
    m = re.search(r'((?:xlink:)?href)="data:image/(png|gif|webp|jpeg);base64,([^"]+)"', tag)
    if not m:
        return None, None
    try:
        import base64
        import io
        from PIL import Image
        return m, Image.open(io.BytesIO(base64.b64decode(m.group(3)))).convert('RGBA')
    except Exception:
        return None, None


def _is_photo(img):
    """Colourful images (maps, plots): mostly saturated colour. Only their dark ink
    is recoloured. Real photographs are separate files, never embedded in diagrams."""
    t = img.copy()
    t.thumbnail((128, 128))
    raw = t.tobytes()
    px = [raw[i:i + 4] for i in range(0, len(raw), 4) if raw[i + 3] > 64]
    if not px:
        return True
    coloured = sum(1 for p in px if max(p[:3]) - min(p[:3]) >= 40) / len(px)
    return coloured > 0.5


def _dark_pixels(img, ink_only=False):
    """Recolour neutral (greyish) pixels on the same lightness curve as to_dark();
    coloured pixels and transparency are kept. Dark ink becomes light grey.
    ink_only (colourful images such as maps and plots): only dark ink is recoloured,
    so the picture keeps its colours and light areas."""
    import colorsys
    out = bytearray(img.tobytes())
    for i in range(0, len(out), 4):
        r, g, b, a = out[i], out[i + 1], out[i + 2], out[i + 3]
        if a == 0:
            continue
        L = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255
        if ink_only and L >= 0.3:
            continue
        chroma = max(r, g, b) - min(r, g, b)
        # true greys, plus dark ink with a slight colour cast (anti-aliased edges);
        # pastels keep their colour
        if not (chroma < 12 or (L < 0.3 and chroma < 40)):
            if L < 0.3:  # dark coloured ink: lighten, keep hue (as to_dark does)
                h, l, sat = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
                rr, gg, bb = colorsys.hls_to_rgb(h, 0.85 - l * 0.8, sat)
                out[i], out[i + 1], out[i + 2] = round(rr * 255), round(gg * 255), round(bb * 255)
            continue
        if L >= 0.70:
            d = 0.12 + (1 - L) * 0.55
        elif L >= 0.35:
            d = 0.55 + (L - 0.35) * 0.45
        else:
            d = 0.85 - L * 0.8
        v = round(d * 255)
        out[i], out[i + 1], out[i + 2] = v, v, v
    from PIL import Image
    return Image.frombytes('RGBA', img.size, bytes(out))


def _dark_nested_svg(tag):
    """Nested SVG image (data:image/svg+xml;base64): theme it with process() and make
    its dark palette unconditional, giving the dark twin's data URI."""
    import base64
    m = re.search(r'((?:xlink:)?href)="data:image/svg\+xml;base64,([^"]+)"', tag)
    if not m:
        return None, None
    inner = base64.b64decode(m.group(2)).decode('utf-8', 'replace')
    dark = process(inner).replace(':root:has(#dark:target)', ':root')
    return m, 'data:image/svg+xml;base64,' + base64.b64encode(dark.encode('utf-8')).decode()


def add_dark_rasters(svg):
    """For every embedded image (raster or nested SVG), add a dark twin right after it.
    CSS shows one or the other (data-np-light / data-np-dark)."""
    def one(m):
        tag = m.group(0)
        hit, dark_uri = _dark_nested_svg(tag)
        if hit is None:
            hit, img = _raster(tag)
            if img is None:
                return tag
            import base64
            import io
            buf = io.BytesIO()
            _dark_pixels(img, ink_only=_is_photo(img)).save(buf, format='PNG', optimize=True)
            dark_uri = 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode()
        close = '/>' if tag.endswith('/>') else '>'
        light = tag[:-len(close)].rstrip() + ' data-np-light="1"' + close
        dark = (tag[:hit.start()] + '%s="%s"' % (hit.group(1), dark_uri) + tag[hit.end():])
        dark = dark[:-len(close)].rstrip() + ' data-np-dark="1"' + ('/>' if close == '/>' else '></image>')
        return light + dark
    return re.sub(r'<image\b[^>]*>(?:</image>)?', one, svg)


def process(svg):
    svg = strip_previous(svg)
    svg = light_dark_to_light(svg)
    svg = add_dark_rasters(svg)
    colours = {}     # var name -> dark hex
    attr_rules = {}  # (selector, attr, literal) -> var name

    def var_for(literal, role):
        rgba = parse(literal)
        if rgba is None:
            return None
        name = '--np-%s-%s' % ('l' if role == 'line' else 'c', key(rgba))
        colours[name] = to_dark(rgba, role)
        return name

    def role_of(prop, tag):
        if prop == 'stroke':
            return 'line'
        if prop == 'fill':
            return 'text' if tag in TEXT_TAGS else 'line'
        return 'text'

    def rewrite_decls(decls, tag):
        """Colour literals in 'prop: value; ...' -> var(--np-?-xxxxxx, literal)."""
        def one(d):
            if ':' not in d:
                return d
            prop, val = d.split(':', 1)
            role = role_of(prop.strip().lower(), tag)
            return prop + ':' + COLOR.sub(
                lambda c: 'var(%s, %s)' % (var_for(c.group(1), role), c.group(1)) if parse(c.group(1)) else c.group(1),
                val)
        return ';'.join(one(d) for d in decls.split(';'))

    def rewrite_tag(m):
        tag, attrs = m.group(1), m.group(2)
        attrs = re.sub(r'style="([^"]*)"', lambda a: 'style="%s"' % rewrite_decls(a.group(1), tag), attrs)
        attrs = re.sub(r"style='([^']*)'", lambda a: "style='%s'" % rewrite_decls(a.group(1), tag), attrs)
        for attr in COLOR_ATTRS:
            for a in re.finditer(r'\s' + re.escape(attr) + r'="([^"]+)"', attrs):
                role = role_of(attr, tag)
                name = var_for(a.group(1), role)
                if name:
                    sel = tag if (role == 'text' and attr == 'fill') else ''
                    attr_rules[(sel, attr, a.group(1))] = name
        return '<' + tag + attrs + '>'

    # Leave embedded raster payloads alone.
    pieces = re.split(r'(<image\b[^>]*>)', svg)
    for i in range(0, len(pieces), 2):
        part = pieces[i]
        part = re.sub(r'<([A-Za-z][\w:.-]*)(\s[^<>]*)?>', lambda m: rewrite_tag(m) if m.group(2) else m.group(0), part)
        part = re.sub(r'(<style\b[^>]*>)(.*?)(</style>)',
                      lambda m: m.group(1) + re.sub(r'\{([^{}]*)\}', lambda d: '{' + rewrite_decls(d.group(1), '') + '}',
                                                    m.group(2)) + m.group(3),
                      part, flags=re.S)
        pieces[i] = part
    svg = ''.join(pieces)

    # Root: drop the forced light scheme so nothing pins the colours.
    svg = re.sub(r'(<svg\b[^>]*?)color-scheme:\s*light;?\s*', r'\1', svg, count=1)

    ink = to_dark((0, 0, 0, 1.0))
    rules = [':root:has(#dark:target){color-scheme:dark;fill:%s;color:%s;%s}' % (
        ink, ink, ''.join('%s:%s;' % (k, v) for k, v in sorted(colours.items())))]
    # Generic attribute rules first, element-specific (text fill) after: equal or higher specificity wins.
    for (sel, attr, literal), name in sorted(attr_rules.items(), key=lambda kv: (kv[0][0] != '', kv[0])):
        rules.append(':root:has(#dark:target) %s[%s="%s"]{%s:var(%s)}' % (sel, attr, literal, attr, name))
    if 'data-np-dark="1"' in svg:
        rules.append('[data-np-dark]{display:none}'
                     ':root:has(#dark:target) [data-np-light]{display:none}'
                     ':root:has(#dark:target) [data-np-dark]{display:inline}')
    block = MARK_START + ''.join(rules) + '</style>' + DARK_ANCHOR

    m = re.search(r'<svg\b[^>]*>', svg)
    if not m:
        raise ValueError('no <svg> root')
    return svg[:m.end()] + block + svg[m.end():]


def files(args):
    if args:
        return [pathlib.Path(a) for a in args]
    return sorted(DEFAULT_DIR.rglob('*.svg'))


def main(argv):
    check = '--check' in argv
    paths = files([a for a in argv if a != '--check'])
    changed = 0
    for p in paths:
        src = p.read_text(encoding='utf-8')
        out = process(src)
        if out != src:
            changed += 1
            if check:
                print('needs processing:', p.relative_to(ROOT) if p.is_absolute() else p)
            else:
                p.write_text(out, encoding='utf-8')
    print(('%d of %d files need processing' if check else '%d of %d files updated') % (changed, len(paths)))
    return 1 if check and changed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
