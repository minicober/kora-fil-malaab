from pathlib import Path
import asyncio
import subprocess
from PIL import Image, ImageDraw, ImageFont
import edge_tts

OUT = Path("output")
OUT.mkdir(exist_ok=True)
TITLE = "كورة في الملعب"
SCRIPT = "أهلاً بيكم في كورة في الملعب. هنا هتلاقوا متابعة وتحليل لأهم أخبار ومباريات كرة القدم، برسومات توضيحية وتعليق بالمصري. تابعونا."
WIDTH, HEIGHT = 1080, 1920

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
    image = Image.new("RGB", (WIDTH, HEIGHT), (12, 16, 27))
    draw = ImageDraw.Draw(image)
    draw.ellipse((650, 180, 1320, 850), outline=(190, 145, 55), width=20)
    draw.ellipse((755, 285, 1215, 745), outline=(180, 45, 45), width=10)
    draw.rounded_rectangle((65, 1020, 1015, 1570), radius=48, fill=(24, 31, 48), outline=(190, 145, 55), width=5)
    draw.text((105, 1110), TITLE, font=get_font(92), fill=(245, 205, 115), direction="rtl")
    draw.text((105, 1290), "تحليل • أخبار • تكتيك", font=get_font(54), fill=(245, 245, 245), direction="rtl")
    draw.text((105, 1740), "محتوى رياضي أصلي", font=get_font(40), fill=(190, 190, 200), direction="rtl")
    image.save(OUT / "cover.png")

async def make_voice():
    voice = edge_tts.Communicate(SCRIPT, "ar-EG-SalmaNeural")
    await voice.save(str(OUT / "voice.mp3"))

def make_video():
    # A simple vertical MP4 from original artwork and narration; no copyrighted match footage.
    command = [
        "ffmpeg", "-y", "-loop", "1", "-i", str(OUT / "cover.png"),
        "-i", str(OUT / "voice.mp3"), "-c:v", "libx264", "-tune", "stillimage",
        "-c:a", "aac", "-b:a", "192k", "-pix_fmt", "yuv420p",
        "-shortest", "-r", "30", "-vf", "scale=1080:1920,format=yuv420p",
        str(OUT / "kora-preview.mp4")
    ]
    subprocess.run(command, check=True)

if __name__ == "__main__":
    make_card()
    asyncio.run(make_voice())
    make_video()
    print("Created output/cover.png, output/voice.mp3 and output/kora-preview.mp4")
