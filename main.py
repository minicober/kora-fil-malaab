from pathlib import Path
import asyncio
from PIL import Image, ImageDraw, ImageFont
import edge_tts

OUT = Path("output")
OUT.mkdir(exist_ok=True)
TITLE = "كورة في الملعب"
SCRIPT = "أهلاً بيكم في كورة في الملعب. تابعونا لتحليلات كروية ورسومات تكتيكية ومتابعة لأهم أخبار الكرة."

def get_font(size):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()

def make_card():
    image = Image.new("RGB", (1080, 1920), (12, 16, 27))
    draw = ImageDraw.Draw(image)
    # Original geometric football-inspired design; no club logos or match footage.
    draw.ellipse((660, 250, 1280, 870), outline=(190, 145, 55), width=18)
    draw.ellipse((740, 330, 1200, 790), outline=(180, 45, 45), width=8)
    draw.rounded_rectangle((70, 1120, 1010, 1570), radius=42, fill=(24, 31, 48), outline=(190, 145, 55), width=5)
    draw.text((100, 1190), TITLE, font=get_font(88), fill=(245, 205, 115), direction="rtl")
    draw.text((100, 1360), "تحليل • أخبار • تكتيك", font=get_font(48), fill=(245, 245, 245), direction="rtl")
    draw.text((100, 1740), "محتوى رياضي أصلي", font=get_font(36), fill=(190, 190, 200), direction="rtl")
    image.save(OUT / "preview.png")

async def make_voice():
    voice = edge_tts.Communicate(SCRIPT, "ar-EG-SalmaNeural")
    await voice.save(str(OUT / "voice.mp3"))

if __name__ == "__main__":
    make_card()
    asyncio.run(make_voice())
    print("Created output/preview.png and output/voice.mp3")
