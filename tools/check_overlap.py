"""Проверка PDF: наложение текстовых строк и текст, сжатый автоподбором.
python3 tools/check_overlap.py file.pdf  → список пересечений; код выхода 1, если есть."""
import re, subprocess, sys, html
out = subprocess.run(['pdftotext', '-bbox-layout', sys.argv[1], '-'], capture_output=True, text=True).stdout
bad = 0
for pn, page in enumerate(re.findall(r'<page.*?</page>', out, re.S), 1):
    lines = []
    for m in re.finditer(r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</line>', page, re.S):
        x0, y0, x1, y1 = map(float, m.groups()[:4])
        t = ' '.join(html.unescape(w) for w in re.findall(r'>([^<]+)</word>', m.group(5)))
        lines.append((x0, y0, x1, y1, t))
        if y1 - y0 < 17:   # мельче самых мелких подписей шаблона → текст сжат автоподбором
            bad += 1
            print(f'стр. {pn}: слишком мелкий текст «{t}» (не влез в блок, сократить)')
    for i in range(len(lines)):
        for j in range(i + 1, len(lines)):
            a, b = lines[i], lines[j]
            w = min(a[2], b[2]) - max(a[0], b[0]); h = min(a[3], b[3]) - max(a[1], b[1])
            if w > 2 and h > 0.25 * min(a[3] - a[1], b[3] - b[1]):
                bad += 1
                print(f'стр. {pn}: «{a[4]}» ⟷ «{b[4]}»')
sys.exit(1 if bad else 0)
