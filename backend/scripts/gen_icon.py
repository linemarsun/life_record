"""生成 PWA 应用图标（192/512）：粉底 + 白色爱心。"""
from pathlib import Path

from PIL import Image, ImageDraw

PROJECT_DIR = Path(__file__).resolve().parent.parent.parent   # scripts -> backend -> 项目根
OUT_DIR = PROJECT_DIR / "frontend" / "static" / "icons"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def draw_heart(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # 圆角粉底
    draw.rounded_rectangle([0, 0, size, size], radius=int(size * 0.22), fill=(255, 143, 163, 255))

    # 爱心 = 两个圆 + 一个旋转方块
    s = size
    heart_color = (255, 255, 255, 255)
    cx, cy = s * 0.5, s * 0.52
    r = s * 0.185
    draw.ellipse([cx - 2 * r, cy - r, cx, cy + r], fill=heart_color)
    draw.ellipse([cx, cy - r, cx + 2 * r, cy + r], fill=heart_color)
    # 三角（方块旋转45°）
    tri = [(cx - r * 1.42, cy + r * 0.28), (cx + r * 1.42, cy + r * 0.28), (cx, cy + r * 1.75)]
    draw.polygon(tri, fill=heart_color)
    return img


for px in (192, 512):
    draw_heart(px).save(OUT_DIR / f"icon-{px}.png")
    print(f"生成 {OUT_DIR / f'icon-{px}.png'}")
