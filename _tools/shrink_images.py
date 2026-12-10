"""Shrink photos in images/ so the site stays fast on phones.

Phone cameras upload 24-megapixel photos (3-7 MB each). Browsers decode them at full size,
which makes rooms with many photos (Save Point) stutter while they open. This script:
- turns each photo upright (applies the camera's rotation tag),
- scales it so the long edge is at most 1920 px,
- removes the camera metadata, including the GPS location where the photo was taken,
- keeps the same file name, so posts that point to it keep working.

Run: python3 _tools/shrink_images.py   (needs Pillow). Files that are already small are left alone.
"""
import os
import sys
from PIL import Image, ImageOps

MAX = 1920
QUALITY = 82
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'images')
EXT = {'.jpg': 'JPEG', '.jpeg': 'JPEG', '.png': 'PNG', '.webp': 'WEBP'}


def needs_work(im):
    return max(im.size) > MAX or len(im.getexif()) > 0


def shrink(path):
    fmt = EXT.get(os.path.splitext(path)[1].lower())
    if not fmt:
        return None
    with Image.open(path) as im:
        if getattr(im, 'is_animated', False) or not needs_work(im):
            return None
        icc = im.info.get('icc_profile')
        out = ImageOps.exif_transpose(im)
        out.thumbnail((MAX, MAX), Image.LANCZOS)
        if fmt == 'JPEG' and out.mode not in ('RGB', 'L'):
            out = out.convert('RGB')
        kw = {'icc_profile': icc} if icc else {}
        if fmt == 'JPEG':
            kw.update(quality=QUALITY, optimize=True, progressive=True)
        elif fmt == 'WEBP':
            kw.update(quality=QUALITY, method=6)
        else:
            kw.update(optimize=True)
        before = os.path.getsize(path)
        tmp = path + '.tmp'
        out.save(tmp, fmt, **kw)
    os.replace(tmp, path)
    return before, os.path.getsize(path)


def main():
    total_before = total_after = 0
    for name in sorted(os.listdir(ROOT)):
        p = os.path.join(ROOT, name)
        if not os.path.isfile(p):
            continue
        r = shrink(p)
        if r:
            total_before += r[0]
            total_after += r[1]
            print(f'{name}: {r[0] // 1024} KB -> {r[1] // 1024} KB')
    if total_before:
        print(f'total: {total_before / 1e6:.1f} MB -> {total_after / 1e6:.1f} MB')
    else:
        print('nothing to shrink')


if __name__ == '__main__':
    sys.exit(main())
