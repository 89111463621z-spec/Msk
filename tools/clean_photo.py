"""Уборка мусора с фото (LaMa, локально, CPU).

Использование:
    python3 clean_photo.py src.jpg dst.jpg --model big-lama.pt  x0,y0,x1,y1 [x0,y0,x1,y1 ...]

Каждый прямоугольник — область с мусором (в пикселях исходника).
Модель обрабатывает только окрестность масок, остальное фото не трогается.
Модель: big-lama.pt (TorchScript, github.com/Sanster/models, релиз add_big_lama).
"""
import argparse

import numpy as np
import torch
from PIL import Image, ImageFilter


def lama(model, img, mask):
    h, w = img.shape[:2]
    ph, pw = (8 - h % 8) % 8, (8 - w % 8) % 8
    im = np.pad(img, ((0, ph), (0, pw), (0, 0)), mode='reflect')
    mk = np.pad(mask, ((0, ph), (0, pw)), mode='constant')
    t_im = torch.from_numpy(im).permute(2, 0, 1)[None].float() / 255
    t_mk = (torch.from_numpy(mk)[None, None].float() > 127).float()
    with torch.no_grad():
        out = model(t_im, t_mk)
    out = out[0].permute(1, 2, 0).clamp(0, 1).numpy() * 255
    return out[:h, :w].astype(np.uint8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src')
    ap.add_argument('dst')
    ap.add_argument('--model', required=True)
    ap.add_argument('--margin', type=int, default=160)
    ap.add_argument('boxes', nargs='+')
    a = ap.parse_args()
    model = torch.jit.load(a.model, map_location='cpu').eval()
    pil = Image.open(a.src).convert('RGB')
    W, H = pil.size
    boxes = [tuple(int(v) for v in b.split(',')) for b in a.boxes]
    full = Image.new('L', (W, H), 0)
    for x0, y0, x1, y1 in boxes:
        full.paste(255, (x0, y0, x1, y1))
    full = full.filter(ImageFilter.MaxFilter(9))
    # общая рабочая область вокруг всех масок
    xs0 = max(0, min(b[0] for b in boxes) - a.margin)
    ys0 = max(0, min(b[1] for b in boxes) - a.margin)
    xs1 = min(W, max(b[2] for b in boxes) + a.margin)
    ys1 = min(H, max(b[3] for b in boxes) + a.margin)
    crop = np.array(pil.crop((xs0, ys0, xs1, ys1)))
    mcrop = np.array(full.crop((xs0, ys0, xs1, ys1)))
    # LaMa обучена на ~512 px: крупную область уменьшаем, потом возвращаем
    scale = min(1.0, 1024 / max(crop.shape[:2]))
    if scale < 1:
        sz = (int(crop.shape[1] * scale), int(crop.shape[0] * scale))
        res = lama(model, np.array(Image.fromarray(crop).resize(sz, Image.LANCZOS)),
                   np.array(Image.fromarray(mcrop).resize(sz, Image.NEAREST)))
        res = np.array(Image.fromarray(res).resize((crop.shape[1], crop.shape[0]), Image.LANCZOS))
    else:
        res = lama(model, crop, mcrop)
    # вклеиваем только замаскированное, с мягким краем
    soft = Image.fromarray(mcrop).filter(ImageFilter.GaussianBlur(3))
    patch = Image.composite(Image.fromarray(res), Image.fromarray(crop), soft)
    pil.paste(patch, (xs0, ys0))
    pil.save(a.dst, quality=95)


if __name__ == '__main__':
    main()
