"""开发用：生成带 EXIF 拍摄时间的测试照片（不同日期不同颜色），验证时间线排序。"""
import sys
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "test_photos")
OUT.mkdir(parents=True, exist_ok=True)

# (文件名, 拍摄时间, 颜色, 标注文字)
CASES = [
    ("photo_a.jpg", "2027:03:15 10:30:20", (255, 200, 210), "2027-03-15"),
    ("photo_b.jpg", "2027:03:15 18:05:00", (200, 220, 255), "2027-03-15 evening"),
    ("photo_c.jpg", "2027:04:02 09:15:33", (200, 255, 210), "2027-04-02"),
    ("photo_d.jpg", datetime.now().strftime("%Y:%m:%d %H:%M:%S"), (255, 240, 180), "today"),
]


def gen(name: str, taken: str, color, label: str) -> None:
    img = Image.new("RGB", (1600, 1200), color)
    draw = ImageDraw.Draw(img)
    draw.text((80, 80), label, fill=(40, 40, 40))

    exif = img.getexif()
    exif_ifd = exif.get_ifd(0x8769)
    exif_ifd[0x9003] = taken  # DateTimeOriginal
    exif_ifd[0x9004] = taken  # CreateDate
    exif[0x010F] = "TestCam"  # Make
    exif[0x0110] = "Phone X"  # Model
    img.save(OUT / name, "JPEG", quality=88, exif=exif.tobytes())


for case in CASES:
    gen(*case)
print("生成到", OUT.resolve())
