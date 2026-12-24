from pathlib import Path
import asyncio, subprocess
from PIL import Image, ImageDraw, ImageFont
import edge_tts
OUT=Path("output"); OUT.mkdir(exist_ok=True)
F="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
V=[
("المصري يمطر شباك الجونة بخماسية","الدوري المصري","المصري يفوز على الجونة بخمسة أهداف مقابل هدفين. انتصار هجومي كبير للفريق البورسعيدي، بينما الجونة مطالب بمراجعة أخطائه الدفاعية بعد استقبال خمسة أهداف."),
("الزمالك يخطف الفوز من طلائع الجيش","الدوري المصري","الزمالك يحصد ثلاث نقاط مهمة بالفوز على طلائع الجيش بهدف دون رد. عدي الدباغ سجل هدف المباراة من ركلة جزاء في الشوط الأول."),
("لاتسيو يهزم إنتر في السوبر الإيطالي","كرة عالمية","لاتسيو يفوز على إنتر بهدفين مقابل هدف في السوبر الإيطالي. إنتر لم ينجح في قلب النتيجة، ولاتسيو خرج بانتصار مهم في مواجهة قوية."),
("النصر يتفوق على الأهلي بثلاثية","السوبر السعودي","النصر يفوز على الأهلي بثلاثة أهداف مقابل هدف في السوبر السعودي. نتيجة كبيرة تمنح النصر دفعة قوية، بينما الأهلي يحتاج إلى رد فعل سريع."),
("جالاتا سراي يكتسح موش سبور بسباعية","كأس تركيا","جالاتا سراي يحقق فوزًا عريضًا بسبعة أهداف دون رد على موش سبور في كأس تركيا. نتيجة كبيرة تؤكد الفاعلية الهجومية للفريق.")
]
def build_card(title,tag,i):
 im=Image.new("RGB",(1080,1920),(10,16,29)); d=ImageDraw.Draw(im)
 d.rectangle((0,0,1080,24),fill=(205,160,70))
 d.ellipse((680,180,1260,760),outline=(205,160,70),width=18)
 d.rounded_rectangle((55,820,1025,1550),radius=45,fill=(25,35,54),outline=(205,160,70),width=5)
 f=lambda n:ImageFont.truetype(F,n)
 d.text((960,920),"كورة في الملعب",font=f(64),fill=(247,210,130),anchor="ra",direction="rtl")
 d.text((960,1050),tag,font=f(42),fill=(180,195,220),anchor="ra",direction="rtl")
 words=title.split(); lines=[]; line=""
 for w in words:
  t=(line+" "+w).strip()
  if d.textbbox((0,0),t,font=f(72),direction="rtl")[2]<850: line=t
  else: lines.append(line); line=w
 lines.append(line)
 y=1190
 for line in lines:
  d.text((960,y),line,font=f(72),fill="white",anchor="ra",direction="rtl"); y+=105
 d.text((960,1740),f"أخبار الكرة | {i+1}/5",font=f(36),fill=(200,200,210),anchor="ra",direction="rtl")
 return im
async def main():
 for i,(title,tag,script) in enumerate(V):
  p=OUT/f"kora-{i+1}"; build_card(title,tag,i).save(str(p)+".png")
  await edge_tts.Communicate(script,"ar-EG-SalmaNeural").save(str(p)+".mp3")
  subprocess.run(["ffmpeg","-y","-loop","1","-i",str(p)+".png","-i",str(p)+".mp3","-c:v","libx264","-tune","stillimage","-c:a","aac","-b:a","160k","-pix_fmt","yuv420p","-shortest","-r","30",str(p)+".mp4"],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  print("Created",str(p)+".mp4")
if __name__=="__main__": asyncio.run(main())
