from pathlib import Path
import asyncio, subprocess, json, urllib.parse, urllib.request
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter
import edge_tts

OUT=Path("output"); OUT.mkdir(exist_ok=True)
F="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
V=[
("المصري يمطر شباك الجونة بخماسية","الدوري المصري","المصري يفوز على الجونة بخمسة أهداف مقابل هدفين. انتصار هجومي كبير للفريق البورسعيدي، بينما الجونة مطالب بمراجعة أخطائه الدفاعية بعد استقبال خمسة أهداف.","Al Masry SC football"),
("الزمالك يخطف الفوز من طلائع الجيش","الدوري المصري","الزمالك يحصد ثلاث نقاط مهمة بالفوز على طلائع الجيش بهدف دون رد. عدي الدباغ سجل هدف المباراة من ركلة جزاء في الشوط الأول.","Zamalek SC football"),
("لاتسيو يهزم إنتر في السوبر الإيطالي","كرة عالمية","لاتسيو يفوز على إنتر بهدفين مقابل هدف في السوبر الإيطالي. إنتر لم ينجح في قلب النتيجة، ولاتسيو خرج بانتصار مهم في مواجهة قوية.","Lazio Inter Milan football"),
("النصر يتفوق على الأهلي بثلاثية","السوبر السعودي","النصر يفوز على الأهلي بثلاثة أهداف مقابل هدف في السوبر السعودي. نتيجة كبيرة تمنح النصر دفعة قوية، بينما الأهلي يحتاج إلى رد فعل سريع.","Al Nassr Al Ahli football"),
("جالاتا سراي يكتسح موش سبور بسباعية","كأس تركيا","جالاتا سراي يحقق فوزًا عريضًا بسبعة أهداف دون رد على موش سبور في كأس تركيا. نتيجة كبيرة تؤكد الفاعلية الهجومية للفريق.","Galatasaray football")
]

def get_photo(query, index):
    """Fetch a relevant freely licensed photo from Wikimedia Commons."""
    try:
        params={"action":"query","format":"json","generator":"search","gsrnamespace":6,
                "gsrsearch":query+" filetype:bitmap","gsrlimit":12,
                "prop":"imageinfo","iiprop":"url|extmetadata","iiurlwidth":1400}
        url="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode(params)
        req=urllib.request.Request(url,headers={"User-Agent":"KoraFilMalaabBot/1.0 (video news project)"})
        data=json.loads(urllib.request.urlopen(req,timeout=25).read().decode("utf-8"))
        pages=list(data.get("query",{}).get("pages",{}).values())
        pages.sort(key=lambda p: (p.get("imageinfo",[{}])[0].get("thumburl","").lower().endswith((".svg",".gif")), p.get("title","")))
        for page in pages:
            info=page.get("imageinfo",[{}])[0]
            photo_url=info.get("thumburl") or info.get("url")
            if not photo_url: continue
            req=urllib.request.Request(photo_url,headers={"User-Agent":"KoraFilMalaabBot/1.0"})
            raw=urllib.request.urlopen(req,timeout=30).read()
            tmp=OUT/f"photo-{index+1}.jpg"
            tmp.write_bytes(raw)
            im=Image.open(tmp).convert("RGB")
            if im.width>=500 and im.height>=300:
                meta=info.get("extmetadata",{})
                credit=meta.get("Artist",{}).get("value","Wikimedia Commons")
                import re
                credit=re.sub("<[^>]+>","",credit)
                return im, credit[:90]
    except Exception as e:
        print(f"Photo search failed for {query}: {e}")
    return None, "صورة توضيحية"

def build_card(title,tag,i,photo,credit):
    W,H=1080,1920
    if photo:
        iw,ih=photo.size
        scale=max(W/iw,H/ih)
        photo=photo.resize((int(iw*scale),int(ih*scale)),Image.Resampling.LANCZOS)
        left=(photo.width-W)//2; top=(photo.height-H)//2
        im=photo.crop((left,top,left+W,top+H)).filter(ImageFilter.GaussianBlur(1))
        im=ImageEnhance.Brightness(im).enhance(0.48)
    else:
        # Distinct fallback artwork for each story, never reuse one generic card.
        palettes=[(15,45,65),(50,20,30),(20,25,65),(65,40,10),(20,55,40)]
        im=Image.new("RGB",(W,H),palettes[i])
    overlay=Image.new("RGBA",(W,H),(3,9,20,105))
    im=Image.alpha_composite(im.convert("RGBA"),overlay)
    d=ImageDraw.Draw(im)
    f=lambda n:ImageFont.truetype(F,n)
    d.rectangle((0,0,W,22),fill=(224,177,83))
    d.rounded_rectangle((45,1050,1035,1785),radius=42,fill=(7,14,28,225),outline=(224,177,83,255),width=4)
    d.text((960,1130),"كورة في الملعب",font=f(62),fill=(247,210,130),anchor="ra",direction="rtl")
    d.text((960,1250),tag,font=f(42),fill=(190,205,225),anchor="ra",direction="rtl")
    words=title.split(); lines=[]; line=""
    for w in words:
        t=(line+" "+w).strip()
        if d.textbbox((0,0),t,font=f(68),direction="rtl")[2]<860: line=t
        else:
            if line: lines.append(line)
            line=w
    if line: lines.append(line)
    y=1380
    for line in lines:
        d.text((960,y),line,font=f(68),fill="white",anchor="ra",direction="rtl"); y+=100
    d.text((960,1700),f"أخبار الكرة | {i+1}/5",font=f(32),fill=(210,215,225),anchor="ra",direction="rtl")
    d.text((960,1870),f"الصورة: {credit}",font=f(18),fill=(220,220,220),anchor="ra",direction="ra")
    return im.convert("RGB")

async def main():
    for i,(title,tag,script,query) in enumerate(V):
        p=OUT/f"kora-{i+1}"
        photo,credit=get_photo(query,i)
        if photo: print(f"Using a distinct Wikimedia photo for story {i+1}: {query}")
        else: print(f"No matching photo found for story {i+1}; using distinct designed background.")
        build_card(title,tag,i,photo,credit).save(str(p)+".png",quality=92)
        await edge_tts.Communicate(script,"ar-EG-SalmaNeural").save(str(p)+".mp3")
        subprocess.run(["ffmpeg","-y","-loop","1","-i",str(p)+".png","-i",str(p)+".mp3","-c:v","libx264","-tune","stillimage","-c:a","aac","-b:a","160k","-pix_fmt","yuv420p","-shortest","-r","30",str(p)+".mp4"],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        print("Created",str(p)+".mp4")
if __name__=="__main__": asyncio.run(main())
