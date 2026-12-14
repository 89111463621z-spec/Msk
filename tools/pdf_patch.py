"""Точечная замена текста в готовой презентации (PDF) без пересборки.

python3 tools/pdf_patch.py in.pdf out.pdf edits.json
edits.json: [["старый текст", "новый текст"(, номер_страницы)], ...] — без номера (или 0) замена на всех страницах.
Четвёртый элемент — шрифт (напр. "Montserrat-Bold"), если в PDF шрифт Type 3 и его имя врёт.
Старый текст ищется внутри строк (span); «=текст» — строка должна совпасть целиком. Фон (фото, плашки) не трогается:
удаляется только сам текст, новый пишется тем же шрифтом Montserrat,
тем же размером и цветом в ту же точку. Если строка не найдена — ошибка.
"""
import sys, json, glob
import pymupdf as fz

FONTS = {p.split('/')[-1][:-4]: p for p in glob.glob('/usr/share/fonts/truetype/montserrat/Montserrat-*.ttf')}

def font_file(name):
    base = name.split('+')[-1].replace('MontserratThin-', 'Montserrat-')
    return FONTS.get(base) or FONTS['Montserrat-Regular']

def ink_color(pix, bbox):
    """Цвет текста: самый далёкий от фона пиксель внутри рамки строки."""
    x0, y0, x1, y1 = [int(v * 3) for v in bbox]
    px = [pix.pixel(x, y) for x in range(max(x0, 0), min(x1, pix.width)) for y in range(max(y0, 0), min(y1, pix.height))]
    if not px:
        return 0
    bg = sorted(px, key=sum)[len(px) // 2]
    c = max(px, key=lambda p: sum(abs(a - b) for a, b in zip(p, bg)))
    return (c[0] << 16) | (c[1] << 8) | c[2]

def main(src, dst, edits):
    doc = fz.open(src)
    found = set()
    for page in doc:
        todo = []
        for b in page.get_text('dict')['blocks']:
            for l in b.get('lines', []):
                spans = l['spans']
                if len(spans) > 1 and any(sp['font'].endswith('Thin') for sp in spans):
                    # Type 3 из конвертера: слова разбиты на куски — работаем со строкой целиком
                    whole = dict(spans[0]); whole['text'] = ''.join(sp['text'] for sp in spans)
                    whole['bbox'] = tuple(l['bbox']); spans = [whole]
                for s in spans:
                    t = s['text']
                    for i, (old, new, *opt) in enumerate(edits):
                        if opt and opt[0] and opt[0] != page.number + 1: continue
                        if old.startswith('='):          # «=текст» — только точное совпадение строки
                            if t.strip() == old[1:]:
                                t = new; found.add(i)
                            if len(opt) > 1: s['force_font'] = opt[1]
                        elif old in t:
                            t = t.replace(old, new); found.add(i)
                            if len(opt) > 1: s['force_font'] = opt[1]
                    if t != s['text']:
                        todo.append((s, t))
        if not todo:
            continue
        pix = page.get_pixmap(matrix=fz.Matrix(3, 3))
        for s, _ in todo:
            if s.get('force_font'):
                s['color'] = ink_color(pix, s['bbox'])
                f = fz.Font(fontfile=font_file(s['force_font']))
                w = f.text_length(s['text'], fontsize=1)
                if w > 0:
                    s['size'] = (s['bbox'][2] - s['bbox'][0]) / w
        for s, _ in todo:
            page.add_redact_annot(fz.Rect(s['bbox']), fill=False)
        page.apply_redactions(images=fz.PDF_REDACT_IMAGE_NONE,
                              graphics=fz.PDF_REDACT_LINE_ART_NONE,
                              text=fz.PDF_REDACT_TEXT_REMOVE)
        for k, (s, text) in enumerate(todo):
            c = s['color']
            rgb = ((c >> 16) & 255) / 255, ((c >> 8) & 255) / 255, (c & 255) / 255
            fname = f'f{k}'
            page.insert_font(fontname=fname, fontfile=font_file(s.get('force_font') or s['font']))
            page.insert_text(s['origin'], text, fontname=fname, fontsize=s['size'], color=rgb)
    miss = [e[0] for i, e in enumerate(edits) if i not in found]
    if miss:
        sys.exit('НЕ НАЙДЕНО: ' + '; '.join(miss))
    doc.save(dst, garbage=3, deflate=True)

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], json.load(open(sys.argv[3])))
