"""Перерисовка планировки в едином стиле образцов (templates/plans/sample-*.png).

Геометрия задаётся вручную по исходнику (координаты в пикселях исходной картинки),
поэтому стены, площади и номера совпадают с исходником 1:1, а чужие логотипы,
пометки и мусор в результат не попадают.

Использование из скрипта:
    from plan_svg import Plan
    p = Plan('1 этаж', 'общая площадь 183,3 м²', bbox=(x0, y0, x1, y1))
    p.shell([(...), ...])                       # контур здания (заштрихованные стены)
    p.room([(...), ...], area='24 м²', num='1', at=(x, y))      # тёплое помещение
    p.room([(...), ...], label='С/у', mop=True, at=(x, y))      # МОП — голубое
    p.stairs(x, y, w, h, n=8, vertical=True)
    p.window(x1, y1, x2, y2)                    # окно в стене (линия по оси стены)
    p.save('plan.svg', 'plan.png', width=3600)
"""
import subprocess

INK = '#1E1E1E'
WARM = '#FAF6EF'
COOL = '#DCE3EC'
F = 'font-family="Montserrat, sans-serif"'


def _pts(pts):
    return ' '.join(f'{x:.1f},{y:.1f}' for x, y in pts)


class Plan:
    def __init__(self, title, subtitle, bbox, unit=1.0):
        self.title, self.subtitle = title, subtitle
        self.x0, self.y0, self.x1, self.y1 = bbox
        self.u = unit          # масштаб шрифтов/линий относительно «стандартного» плана ~1300 px
        self.under, self.body, self.over = [], [], []

    def shell(self, pts, stroke=2.2):
        self.under.append(f'<polygon points="{_pts(pts)}" fill="url(#h)" stroke="{INK}" '
                          f'stroke-width="{stroke * self.u}" stroke-linejoin="round"/>')

    def room(self, pts, area=None, num=None, label=None, mop=False, at=None, size='m', fill=None, color=None):
        u = self.u
        self.body.append(f'<polygon points="{_pts(pts)}" fill="{fill or (COOL if mop else WARM)}" '
                         f'stroke="{INK}" stroke-width="{1.2 * u}" stroke-linejoin="round"/>')
        if at is None:
            xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
            at = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
        cx, cy = at
        ink = color or INK
        R = {'s': 13, 'm': 19, 'l': 30}[size] * u
        fs_area = {'s': 12, 'm': 17, 'l': 22}[size] * u
        if num:
            self.over.append(f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="none" stroke="{ink}" stroke-width="{1.3 * u}"/>')
            self.over.append(f'<text x="{cx}" y="{cy + R * 0.36}" {F} font-size="{R}" fill="{ink}" '
                             f'text-anchor="middle">{num}</text>')
            cy += R + fs_area * 1.15
        if label:
            self.over.append(f'<text x="{cx}" y="{cy + (0 if num else fs_area * 0.36)}" {F} font-weight="600" '
                             f'font-size="{fs_area * 0.85}" fill="{ink}" text-anchor="middle">{label}</text>')
            cy += fs_area * 1.2
        if area:
            self.over.append(f'<text x="{cx}" y="{cy + (0 if (num or label) else fs_area * 0.36)}" {F} '
                             f'font-size="{fs_area}" fill="{ink}" text-anchor="middle">{area}</text>')

    def rect(self, x, y, w, h, fill='url(#h)', sw=1.0):
        self.over.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{INK}" '
                         f'stroke-width="{sw * self.u}"/>')

    def line(self, x1, y1, x2, y2, sw=0.9):
        self.over.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{INK}" stroke-width="{sw * self.u}"/>')

    def stairs(self, x, y, w, h, n=8, vertical=True):
        self.rect(x, y, w, h, fill='#FFFFFF', sw=0.8)
        for i in range(1, n):
            if vertical:
                yy = y + h * i / n; self.line(x, yy, x + w, yy, 0.6)
            else:
                xx = x + w * i / n; self.line(xx, y, xx, y + h, 0.6)

    def window(self, x1, y1, x2, y2, t=5):
        """Окно: белый разрыв в стене + две тонкие параллельные линии (горизонт./вертик.)."""
        u = self.u
        if y1 == y2:
            self.over.append(f'<rect x="{x1}" y="{y1 - t}" width="{x2 - x1}" height="{2 * t}" fill="#fff" stroke="{INK}" stroke-width="{0.8 * u}"/>')
            self.line(x1, y1, x2, y1, 0.6)
        else:
            self.over.append(f'<rect x="{x1 - t}" y="{y1}" width="{2 * t}" height="{y2 - y1}" fill="#fff" stroke="{INK}" stroke-width="{0.8 * u}"/>')
            self.line(x1, y1, x1, y2, 0.6)

    def text(self, x, y, s, size=13, anchor='middle', weight=400, color='#6B6B6B'):
        self.over.append(f'<text x="{x}" y="{y}" {F} font-size="{size * self.u}" font-weight="{weight}" '
                         f'fill="{color}" text-anchor="{anchor}">{s}</text>')

    def svg(self):
        u = self.u
        pad_top = 110 * u
        X0, Y0 = self.x0, self.y0 - pad_top
        W, H = self.x1 - self.x0, self.y1 - Y0
        o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.0f}" height="{H:.0f}" viewBox="{X0} {Y0} {W} {H}">',
             f'<defs><pattern id="h" width="{6 * u}" height="{6 * u}" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
             f'<rect width="{6 * u}" height="{6 * u}" fill="#EDEDED"/><line x1="0" y1="0" x2="0" y2="{6 * u}" '
             f'stroke="#C9C9C9" stroke-width="{0.8 * u}"/></pattern></defs>',
             f'<rect x="{X0}" y="{Y0}" width="{W}" height="{H}" fill="#fff"/>',
             f'<text x="{self.x0 + 30 * u}" y="{Y0 + 60 * u}" {F} font-weight="700" font-size="{30 * u}" fill="{INK}">{self.title}</text>',
             f'<text x="{self.x1 - 30 * u}" y="{Y0 + 58 * u}" {F} font-size="{15 * u}" fill="#8A8A8A" text-anchor="end">{self.subtitle}</text>',
             f'<line x1="{self.x0 + 30 * u}" y1="{Y0 + 82 * u}" x2="{self.x1 - 30 * u}" y2="{Y0 + 82 * u}" stroke="#DDDDDD" stroke-width="{u}"/>']
        return '\n'.join(o + self.under + self.body + self.over + ['</svg>'])

    def save(self, svg_path, png_path=None, width=3600):
        open(svg_path, 'w').write(self.svg())
        if png_path:
            subprocess.run(['rsvg-convert', '-w', str(width), svg_path, '-o', png_path], check=True)
        return png_path or svg_path
