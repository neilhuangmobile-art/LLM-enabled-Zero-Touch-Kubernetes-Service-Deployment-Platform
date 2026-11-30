"""產生 PWA 圖示與 favicon。換 logo 後重跑：python scripts/make_icons.py

2026-11-30 換成 Hyperion 新 logo（組員設計，原檔在 static/brand/）：
- favicon.ico：直接用設計檔附的 static/brand/favicon.ico（深藍圖形、透明底）。
- PWA 圖示：白色圖形放在 logo 的深藍底（#13294B）上，手機桌面上才看得清楚。
- maskable 版本的圖案縮在中間 60% 安全區，讓 Android 裁成圓形或圓角方形時不會被切掉。
舊版（10-22 的「0」字環）由這支腳本畫出來，已經不用。
"""
import os
import shutil

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRAND = os.path.join(ROOT, "static", "brand")
OUT = os.path.join(ROOT, "static", "icons")
NAVY = (19, 41, 75)  # logo 的深藍 #13294B


def _mark() -> Image.Image:
    """白色圖形，裁掉透明邊。"""
    im = Image.open(os.path.join(BRAND, "hyperion-mark-white-1024.png")).convert("RGBA")
    return im.crop(im.getbbox())


def draw(size: int, scale: float, rounded: bool) -> Image.Image:
    s = size * 4  # 先畫大張再縮小，邊緣才平滑
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if rounded:
        d.rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * 0.22), fill=NAVY)
    else:
        d.rectangle([0, 0, s, s], fill=NAVY)
    mark = _mark()
    box = int(s * 0.64 * scale)  # 圖形最長邊佔畫面的比例
    w, h = mark.size
    r = box / max(w, h)
    mark = mark.resize((max(1, int(w * r)), max(1, int(h * r))), Image.LANCZOS)
    img.alpha_composite(mark, ((s - mark.width) // 2, (s - mark.height) // 2))
    return img.resize((size, size), Image.LANCZOS)


def main():
    os.makedirs(OUT, exist_ok=True)
    draw(192, 1.0, True).save(os.path.join(OUT, "icon-192.png"))
    draw(512, 1.0, True).save(os.path.join(OUT, "icon-512.png"))
    draw(512, 0.8, False).save(os.path.join(OUT, "maskable-512.png"))  # 0.64×0.8≈51%，在 60% 安全區內
    draw(180, 0.95, False).convert("RGB").save(os.path.join(OUT, "apple-touch-180.png"))
    draw(96, 1.0, True).save(os.path.join(OUT, "badge-96.png"))
    shutil.copyfile(os.path.join(BRAND, "favicon.ico"), os.path.join(ROOT, "static", "favicon.ico"))
    print("已產生：", sorted(os.listdir(OUT)), "＋ static/favicon.ico")


if __name__ == "__main__":
    main()
