from pathlib import Path
import asyncio, subprocess, json, urllib.parse, urllib.request, re, math
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter
import edge_tts

OUT=Path("output"); OUT.mkdir(exist_ok=True)
FONT="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
W,H=1080,1920
# Each story contains three visual search angles to avoid reusing one still frame.
STORIES=[
 {"title":"المصري يمطر شباك الجونة بخماسية","tag":"الدوري المصري","script":"في واحدة من أقوى مباريات الجولة، المصري البورسعيدي يفوز على الجونة بخمسة أهداف مقابل هدفين. علي سليمان تألق وسجل هدفين، والمصري استغل المساحات بشكل ممتاز. في المقابل، استقبال خمسة أهداف يطرح علامات استفهام حول تنظيم دفاع الجونة. هل يقدر الفريق يعالج الأخطاء في المباراة القادمة؟","queries":["Al Masry SC football team players","El Gouna FC football team","Port Said football stadium match"]},
 {"title":"الزمالك يحسمها أمام طلائع الجيش","tag":"الدوري المصري","script":"الزمالك يخرج بثلاث نقاط مهمة بعد الفوز على طلائع الجيش بهدف دون رد. عدي الدباغ سجل هدف المباراة من ركلة جزاء. المباراة شهدت صراعًا تكتيكيًا، والزمالك نجح في الحفاظ على تقدمه حتى النهاية. الانتصار مهم، لكن الفريق ما زال مطالبًا بتحسين الفاعلية الهجومية وصناعة فرص أكثر.","queries":["Zamalek SC football players","Talaea El Gaish football club","Zamalek supporters stadium"]},
 {"title":"لاتسيو يتفوق على إنتر في قمة إيطالية","tag":"كرة عالمية","script":"لاتسيو يحقق فوزًا مهمًا على إنتر بهدفين مقابل هدف في مواجهة قوية بالسوبر الإيطالي. لاتسيو عرف يستغل الفرص، بينما إنتر لم ينجح في العودة رغم محاولاته. النتيجة تفتح باب النقاش حول اختيارات المدربين وإدارة اللحظات الحاسمة في المباريات الكبيرة.","queries":["SS Lazio football team","Inter Milan football team","Italian football stadium night match"]},
 {"title":"النصر يتفوق على الأهلي بثلاثية","tag":"السوبر السعودي","script":"النصر يحسم المواجهة أمام الأهلي بثلاثة أهداف مقابل هدف. الفريق ظهر بفاعلية هجومية كبيرة واستغل الفرص المتاحة، بينما الأهلي واجه صعوبة في إيقاف الهجمات. فوز يمنح النصر دفعة قوية، ويترك أمام الأهلي أسئلة مهمة قبل المواجهات القادمة.","queries":["Al Nassr FC football team","Al Ahli Saudi football team","Saudi football stadium match"]},
 {"title":"جالاتا سراي يكتسح بسباعية","tag":"كرة عالمية","script":"جالاتا سراي يحقق فوزًا عريضًا بسبعة أهداف دون رد على موش سبور. النتيجة تعكس الفارق الهجومي الكبير في المباراة، وتمنح جالاتا سراي دفعة معنوية. لكن الأهم الآن هو استمرار الأداء القوي أمام منافسين أقوى في المراحل المقبلة.","queries":["Galatasaray football team","Galatasaray fans stadium","Turkish football stadium match"]}
]

def font(n): return ImageFont.truetype(FONT,n)

def fetch_commons_images(query, prefix, limit=3):
    found=[]
    try:
        params={"action":"query","format":"json","generator":"search","gsrnamespace":6,
                "gsrsearch":query+" filetype:bitmap","gsrlimit":18,
                "prop":"imageinfo","iiprop":"url|extmetadata","iiurlwidth":1500}
        url="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode(params)
        req=urllib.request.Request(url,headers={"User-Agent":"KoraFilMalaabBot/1.0 (sports video project)"})
        data=json.loads(urllib.request.urlopen(req,timeout=25).read().decode())
        pages=list(data.get("query",{}).get("pages",{}).values())
        for page in pages:
            info=page.get("imageinfo",[{}])[0]
            u=info.get("thumburl") or info.get("url")
            if not u or u.lower().endswith(".svg"): continue
            try:
                rq=urllib.request.Request(u,headers={"User-Agent":"KoraFilMalaabBot/1.0"})
                raw=urllib.request.urlopen(rq,timeout=20).read()
                p=OUT/f"{prefix}-{len(found)+1}.jpg"; p.write_bytes(raw)
                im=Image.open(p).convert("RGB")
                if im.width<500 or im.height<300: continue
                artist=info.get("extmetadata",{}).get("Artist",{}).get("value","Wikimedia Commons")
                artist=re.sub("<[^>]+>","",artist)[:70]
                found.append((im,artist))
                if len(found)>=limit: break
            except Exception: continue
    except Exception as e: print("Commons search:",query,e)
    return found

def fallback_scene(i,j):
    # Distinct illustrated football scene when a licensed photo is unavailable.
    palettes=[[(8,45,65),(12,75,85)],[(50,18,35),(95,30,35)],[(18,25,70),(30,55,105)],[(65,35,8),(120,70,12)],[(15,55,35),(25,95,55)]]
    a,b=palettes[i]
    im=Image.new("RGB",(W,H),a); d=ImageDraw.Draw(im)
    for y in range(0,H,8):
        t=y/H
        c=tuple(int(a[k]*(1-t)+b[k]*t) for k in range(3))
        d.line((0,y,W,y),fill=c,width=8)
    # stadium lights and pitch motif
    for x in (110,970):
        d.ellipse((x-90,230,x+90,410),fill=(225,205,140))
        d.ellipse((x-62,258,x+62,382),fill=(255,245,205))
    d.rounded_rectangle((110,650,970,1370),radius=65,outline=(235,235,235),width=8)
    d.line((540,650,540,1370),fill=(235,235,235),width=6)
    d.ellipse((390,920,690,1220),outline=(235,235,235),width=6)
    d.ellipse((490,960,590,1060),fill=(245,245,245))
    return im,"رسم توضيحي"

def crop_cover(im):
    iw,ih=im.size; scale=max(W/iw,H/ih)
    im=im.resize((int(iw*scale),int(ih*scale)),Image.Resampling.LANCZOS)
    x=(im.width-W)//2; y=(im.height-H)//2
    return im.crop((x,y,x+W,y+H))

def make_scene(im, story, idx, total, number, credit):
    im=crop_cover(im)
    im=ImageEnhance.Brightness(im).enhance(.56)
    shade=Image.new("RGBA",(W,H),(2,8,18,75))
    im=Image.alpha_composite(im.convert("RGBA"),shade)
    d=ImageDraw.Draw(im)
    d.rectangle((0,0,W,20),fill=(226,180,85,255))
    d.rounded_rectangle((45,80,1035,300),radius=36,fill=(5,14,27,215),outline=(226,180,85,255),width=3)
    d.text((980,112),"كورة في الملعب",font=font(50),fill=(255,218,145),anchor="ra",direction="rtl")
    d.text((980,205),story["tag"],font=font(34),fill=(220,230,245),anchor="ra",direction="rtl")
    d.rounded_rectangle((45,1320,1035,1790),radius=38,fill=(4,12,24,230),outline=(226,180,85,255),width=3)
    d.text((980,1380),story["title"],font=font(58),fill="white",anchor="ra",direction="rtl")
    d.text((980,1500),f"تحليل ونتائج | المشهد {idx+1}",font=font(34),fill=(255,218,145),anchor="ra",direction="rtl")
    # Animated progress motif; every scene has a different progress state.
    d.rounded_rectangle((90,1680,990,1702),radius=11,fill=(80,90,110,255))
    d.rounded_rectangle((90,1680,90+int(900*(idx+1)/total),1702),radius=11,fill=(226,180,85,255))
    d.text((980,1740),f"صورة: {credit}",font=font(18),fill=(220,220,225),anchor="ra",direction="rtl")
    return im.convert("RGB")

def render_video(story,i,photos,audio_path,out_path):
    scene_paths=[]
    for j in range(3):
        if j<len(photos): im,credit=photos[j]
        else: im,credit=fallback_scene(i,j)
        frame=make_scene(im,story,j,3,i,credit)
        png=OUT/f"scene-{i+1}-{j+1}.png"; frame.save(png); scene_paths.append(png)
    # Ken Burns zoom/pan on each visual + short dissolves; not a static slideshow.
    clips=[]
    for j,png in enumerate(scene_paths):
        clip=OUT/f"clip-{i+1}-{j+1}.mp4"
        vf=("scale=1200:2134,zoompan=z='min(zoom+0.0009,1.10)':"
            "x='iw/2-(iw/zoom/2)+sin(on/35)*22':y='ih/2-(ih/zoom/2)':"
            "d=150:s=1080x1920:fps=30,format=yuv420p")
        subprocess.run(["ffmpeg","-y","-loop","1","-i",str(png),"-vf",vf,"-t","5",
                        "-an","-c:v","libx264","-preset","veryfast","-crf","22",str(clip)],
                       check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        clips.append(clip)
    listfile=OUT/f"concat-{i+1}.txt"
    listfile.write_text("\n".join(f"file '{p.resolve()}'" for p in clips))
    silent=OUT/f"silent-{i+1}.mp4"
    subprocess.run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(listfile),"-c","copy",str(silent)],
                   check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    subprocess.run(["ffmpeg","-y","-i",str(silent),"-i",str(audio_path),"-map","0:v:0","-map","1:a:0",
                    "-c:v","copy","-c:a","aac","-b:a","160k","-shortest","-movflags","+faststart",str(out_path)],
                   check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

async def main():
    for i,story in enumerate(STORIES):
        photos=[]
        for q in story["queries"]:
            photos.extend(fetch_commons_images(q,f"src-{i+1}",limit=1))
        # De-duplicate visual content and guarantee three scene assets.
        unique=[]
        for item in photos:
            if all(item[0].size!=x[0].size or item[0].tobytes()!=x[0].tobytes() for x in unique):
                unique.append(item)
            if len(unique)==3: break
        while len(unique)<3:
            unique.append(fallback_scene(i,len(unique)))
        audio=OUT/f"kora-{i+1}.mp3"
        await edge_tts.Communicate(story["script"],"ar-EG-SalmaNeural").save(str(audio))
        out=OUT/f"kora-{i+1}.mp4"
        render_video(story,i,unique,audio,out)
        print(f"Created moving video {out} with {len(unique)} visual scenes")
if __name__=="__main__": asyncio.run(main())
