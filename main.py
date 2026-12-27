from pathlib import Path
import asyncio, subprocess, json, urllib.parse, urllib.request, re, math, datetime, email.utils, html
import xml.etree.ElementTree as ET
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter, ImageOps
import edge_tts

OUT=Path("output"); OUT.mkdir(exist_ok=True)
FONT="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
W,H=1080,1920
# Each story contains three visual search angles to avoid reusing one still frame.
# Live news fetched from Google News RSS (Egypt-focused plus international football).
NEWS_SEARCHES=[
    ('الدوري المصري كرة القدم OR الأهلي OR الزمالك site:filgoal.com','الدوري المصري'),
    ('أخبار كرة القدم مصر اليوم site:kingfut.com OR site:filgoal.com OR site:يلا كورة','كرة مصرية'),
    ('كرة القدم العالمية اليوم site:bbc.com/sport OR site:skysports.com OR site:espn.com/soccer','كرة عالمية'),
    ('انتقالات كرة القدم اليوم site:goal.com OR site:theguardian.com/football','انتقالات اللاعبين'),
    ('أخبار الأهلي والزمالك وبيراميدز اليوم','أخبار الأندية'),
    ('كرة القدم اليوم أخبار عاجلة','أخبار عاجلة'),
]
TEAM_IMAGE_TERMS={
    'الأهلي':'Al Ahly SC football','الاهلي':'Al Ahly SC football',
    'الزمالك':'Zamalek SC football','المصري':'Al Masry SC football',
    'بيراميدز':'Pyramids FC football','سيراميكا':'Ceramica Cleopatra football',
    'الإسماعيلي':'Ismaily SC football','الاتحاد السكندري':'Al Ittihad Alexandria football',
    'ليفربول':'Liverpool FC football','محمد صلاح':'Mohamed Salah Liverpool football',
    'ريال مدريد':'Real Madrid football','برشلونة':'FC Barcelona football',
    'مانشستر سيتي':'Manchester City football','مانشستر يونايتد':'Manchester United football',
    'أرسنال':'Arsenal FC football','تشيلسي':'Chelsea FC football',
    'إنتر':'Inter Milan football','لاتسيو':'SS Lazio football',
    'النصر':'Al Nassr FC football','الهلال':'Al Hilal Saudi football',
    'جالاتا سراي':'Galatasaray football',
}
def fetch_live_stories(limit=5):
    stories=[]; seen=set()

    def add_items(root, tag):
        for item in root.findall('.//item'):
            raw_title=(item.findtext('title') or '').strip()
            raw_desc=(item.findtext('description') or '').strip()
            link=(item.findtext('link') or '').strip()
            pub=(item.findtext('pubDate') or '').strip()
            if not raw_title or raw_title in seen: continue
            try:
                published=email.utils.parsedate_to_datetime(pub)
                age=(datetime.datetime.now(datetime.timezone.utc)-published.astimezone(datetime.timezone.utc)).total_seconds()
                if age>72*3600: continue
            except Exception: pass
            title=html.unescape(re.sub(r'<[^>]+>','',raw_title)).strip()
            desc=html.unescape(re.sub(r'<[^>]+>',' ',raw_desc))
            desc=re.sub(r'\s+',' ',desc).strip()
            if len(title)<12: continue
            combined=(title+' '+desc).lower()
            # Avoid unrelated sports in search results.
            if any(term in combined for term in ['كرة الطائرة','الطائرة','كرة السلة','كرة اليد','تنس الطاولة','volleyball','basketball','handball']): continue
            if not any(term in combined for term in ['كرة القدم','الأهلي','الاهلي','الزمالك','بيراميدز','ليفربول','ريال مدريد','برشلونة','مانشستر','محمد صلاح','انتقالات','football','soccer','الدوري','مباراة','لاعب','مدرب','كأس']): continue
            seen.add(raw_title)
            image_terms=[]
            for ar,en in TEAM_IMAGE_TERMS.items():
                if ar in title or ar in desc: image_terms.append(en)
            if not image_terms: image_terms=[title+' football match photo','football stadium match photo']
            script='إليكم أبرز أخبار كرة القدم. '+title+'. '
            if desc and len(desc)>35:
                clean_desc=desc[:650].rstrip(' .،')
                script+='ووفقًا للتفاصيل المنشورة، '+clean_desc+'. '
            script+='نؤكد أن هذا الملخص يعتمد على ما ورد في التقرير، دون إضافة نتائج أو تصريحات غير منشورة. '
            script+='وسنوافيكم بأي تطورات جديدة فور ظهور معلومات موثوقة. '
            script+='تابعوا كورة في الملعب لأهم أخبار الكرة المصرية والعالمية، واكتبوا رأيكم في التعليقات.'
            stories.append({'title':title,'tag':tag,'script':script,
                'queries':image_terms[:3],'source_url':link,'published':pub})
            if len(stories)>=limit: return True
        return False

    # Google News RSS first, with retries for intermittent service failures.
    for query,tag in NEWS_SEARCHES:
        rss_q=query+' when:3d'
        url='https://news.google.com/rss/search?'+urllib.parse.urlencode({
            'q':rss_q,'hl':'ar','gl':'EG','ceid':'EG:ar'})
        for attempt in range(3):
            try:
                req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36'})
                root=ET.fromstring(urllib.request.urlopen(req,timeout=20).read())
                if add_items(root,tag): return stories
                break
            except Exception as e:
                print('Google News RSS attempt',attempt+1,'failed for',query,':',e)
                if attempt<2:
                    import time
                    time.sleep(3*(attempt+1))

    # Direct publisher RSS fallback.
    fallback_feeds=[
        ('https://feeds.bbci.co.uk/sport/football/rss.xml','كرة عالمية - BBC'),
        ('https://www.espn.com/espn/rss/soccer/news','كرة عالمية - ESPN'),
        ('https://www.skysports.com/rss/12040','كرة عالمية - Sky Sports'),
    ]
    for feed_url,tag in fallback_feeds:
        try:
            req=urllib.request.Request(feed_url,headers={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36'})
            root=ET.fromstring(urllib.request.urlopen(req,timeout=20).read())
            if add_items(root,tag): return stories
            print('Fallback RSS feed yielded no fresh items:',feed_url)
        except Exception as e:
            print('Fallback RSS fetch failed for',feed_url,':',e)
    return stories

def font(n): return ImageFont.truetype(FONT,n)

def commons_open(url, timeout=25):
    """Polite sequential Commons request with Retry-After and exponential backoff."""
    headers={"User-Agent":"KoraFilMalaabBot/1.1 (https://github.com/minicober/kora-fil-malaab)",
             "Api-User-Agent":"KoraFilMalaabBot/1.1 (https://github.com/minicober/kora-fil-malaab)",
             "Referer":"https://github.com/minicober/kora-fil-malaab"}
    for attempt in range(5):
        req=urllib.request.Request(url,headers=headers)
        try:
            return urllib.request.urlopen(req,timeout=timeout)
        except urllib.error.HTTPError as e:
            if e.code not in (429,503) or attempt==4: raise
            wait=e.headers.get("Retry-After")
            try: delay=max(5,int(wait)) if wait else 10*(2**attempt)
            except Exception: delay=10*(2**attempt)
            print(f"Commons throttled ({e.code}); waiting {delay}s before retry {attempt+1}/4.")
            import time
            time.sleep(min(delay,90))
    raise RuntimeError("Commons request retries exhausted")

def fetch_article_image(article_url, prefix):
    """Try to retrieve the publisher's own article hero image (Open Graph/Twitter metadata)."""
    if not article_url: return []
    try:
        req=urllib.request.Request(article_url,headers={"User-Agent":"Mozilla/5.0 (compatible; KoraFilMalaabBot/1.2)"})
        page=urllib.request.urlopen(req,timeout=18).read(2_000_000).decode("utf-8","ignore")
        candidates=[]
        for pattern in [
            r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"',
            r'<meta[^>]+content="([^"]+)"[^>]+property="og:image"',
            r'<meta[^>]+name="twitter:image"[^>]+content="([^"]+)"',
        ]:
            candidates.extend(re.findall(pattern,page,re.I))
        for url in candidates:
            url=html.unescape(urllib.parse.urljoin(article_url,url.strip()))
            if not url.startswith("https://"): continue
            try:
                rq=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; KoraFilMalaabBot/1.2)"})
                raw=urllib.request.urlopen(rq,timeout=18).read(8_000_000)
                path=OUT/f"{prefix}-publisher.jpg"; path.write_bytes(raw)
                im=Image.open(path).convert("RGB")
                if im.width>=500 and im.height>=300:
                    print("Publisher article image retrieved:",urllib.parse.urlparse(article_url).netloc)
                    return [(im,urllib.parse.urlparse(article_url).netloc+" (publisher image)")]
            except Exception as e: print("Publisher image download failed:",e)
    except Exception as e: print("Article image metadata failed:",e)
    return []

def fetch_commons_images(query, prefix, limit=3):
    found=[]
    try:
        # Search Commons directly and retrieve large, license-attributed photo thumbnails.
        params={"action":"query","format":"json","list":"search","srnamespace":6,
                "srsearch":query+" filetype:bitmap","srlimit":24}
        url="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode(params)
        req=urllib.request.Request(url,headers={"User-Agent":"KoraFilMalaabBot/1.1 (https://github.com/minicober/kora-fil-malaab)"})
        data=json.loads(commons_open(url,timeout=25).read().decode())
        hits=data.get("query",{}).get("search",[])
        titles=[hit.get("title") for hit in hits if hit.get("title")]
        if not titles: return found
        info_params={"action":"query","format":"json","prop":"imageinfo",
                     "iiprop":"url|extmetadata","iiurlwidth":1600,
                     "titles":"|".join(titles[:24])}
        info_url="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode(info_params)
        info_req=urllib.request.Request(info_url,headers={"User-Agent":"KoraFilMalaabBot/1.1 (https://github.com/minicober/kora-fil-malaab)"})
        info_data=json.loads(commons_open(info_url,timeout=25).read().decode())
        pages=list(info_data.get("query",{}).get("pages",{}).values())
        for page in pages:
            info=page.get("imageinfo",[{}])[0]
            u=info.get("thumburl") or info.get("url")
            if not u or u.lower().endswith(".svg"): continue
            try:
                rq=urllib.request.Request(u,headers={"User-Agent":"KoraFilMalaabBot/1.1 (https://github.com/minicober/kora-fil-malaab)"})
                raw=commons_open(u,timeout=20).read()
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
    # Never fabricate a football photograph: repeat an authentic photo with a
    # different crop/mirror treatment if the Commons query returns too few.
    raise RuntimeError("No authentic football photo available; refusing to publish an illustrated-only video")


def fetch_commons_video(query, prefix, duration=12):
    """Download one reusable Wikimedia Commons football video, with license metadata."""
    allowed={"CC0","Public domain","CC BY","CC BY-SA","CC BY 3.0","CC BY-SA 3.0",
             "CC BY 4.0","CC BY-SA 4.0","CC BY 2.0","CC BY-SA 2.0"}
    searches=[query+" filetype:video", "association football match filetype:video"]
    for search in searches:
        try:
            params={"action":"query","format":"json","list":"search","srnamespace":6,
                    "srsearch":search,"srlimit":30}
            url="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode(params)
            req=urllib.request.Request(url,headers={"User-Agent":"KoraFilMalaabBot/1.0"})
            data=json.loads(urllib.request.urlopen(req,timeout=25).read().decode())
            titles=[x.get("title") for x in data.get("query",{}).get("search",[]) if x.get("title")]
            if not titles: continue
            ip={"action":"query","format":"json","prop":"imageinfo","iiprop":"url|extmetadata",
                "titles":"|".join(titles[:30])}
            iu="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode(ip)
            ir=urllib.request.Request(iu,headers={"User-Agent":"KoraFilMalaabBot/1.0"})
            pages=json.loads(urllib.request.urlopen(ir,timeout=25).read().decode()).get("query",{}).get("pages",{})
            for page in pages.values():
                info=page.get("imageinfo",[{}])[0]
                source=info.get("url","")
                if not source.lower().endswith((".mp4",".webm",".ogv",".ogg")): continue
                meta=info.get("extmetadata",{})
                license_name=meta.get("LicenseShortName",{}).get("value","")
                if license_name not in allowed: continue
                raw=urllib.request.Request(source,headers={"User-Agent":"KoraFilMalaabBot/1.0"})
                data_bytes=urllib.request.urlopen(raw,timeout=45).read()
                suffix=Path(urllib.parse.urlparse(source).path).suffix or ".mp4"
                original=OUT/(prefix+"-source"+suffix); original.write_bytes(data_bytes)
                output=OUT/(prefix+"-match-clip.mp4")
                # Normalize to vertical Shorts format and use a short real match segment.
                probe=subprocess.run(["ffprobe","-v","error","-show_entries","format=duration",
                    "-of","default=noprint_wrappers=1:nokey=1",str(original)],
                    capture_output=True,text=True,check=True)
                seconds=float(probe.stdout.strip())
                if seconds<4: continue
                start=max(0,min(seconds-duration,seconds*0.15))
                subprocess.run(["ffmpeg","-y","-ss",str(start),"-i",str(original),"-t",str(min(duration,seconds-start)),
                    "-vf","scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,format=yuv420p",
                    "-an","-c:v","libx264","-preset","veryfast","-crf","23","-movflags","+faststart",str(output)],
                    check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                artist=html.unescape(re.sub("<[^>]+>","",meta.get("Artist",{}).get("value","Unknown")))
                page_url="https://commons.wikimedia.org/wiki/"+urllib.parse.quote(page.get("title","").replace(" ","_"))
                print("Reusable match video:",page_url,"license:",license_name)
                return {"path":output,"credit":artist[:120],"license":license_name,"url":page_url}
        except Exception as e:
            print("Commons video search failed:",search,e)
    return None

def crop_cover(im):
    iw,ih=im.size; scale=max(W/iw,H/ih)
    im=im.resize((int(iw*scale),int(ih*scale)),Image.Resampling.LANCZOS)
    x=(im.width-W)//2; y=(im.height-H)//2
    return im.crop((x,y,x+W,y+H))

def make_scene(im, story, idx, total, number, credit):
    im=crop_cover(im)
    im=ImageEnhance.Brightness(im).enhance(.68)
    im=ImageEnhance.Color(im).enhance(1.12)
    shade=Image.new("RGBA",(W,H),(2,8,18,45))
    im=Image.alpha_composite(im.convert("RGBA"),shade)
    d=ImageDraw.Draw(im)
    # Broadcast-style graphic package: gold accent, dark translucent panels, lower-third.
    d.rectangle((0,0,W,18),fill=(232,184,72,255))
    d.rounded_rectangle((38,58,1042,276),radius=30,fill=(5,12,25,220),outline=(232,184,72,255),width=3)
    d.text((990,92),"كورة في الملعب",font=font(54),fill=(255,220,145),anchor="ra",direction="rtl",stroke_width=1,stroke_fill=(20,20,20))
    d.text((990,190),story["tag"],font=font(36),fill=(235,240,250),anchor="ra",direction="rtl")
    # Persistent channel mark: a custom gold football badge rendered on every scene.
    d.ellipse((82,92,222,232),fill=(8,18,34,255),outline=(232,184,72,255),width=5)
    d.ellipse((122,132,182,192),outline=(255,220,145,255),width=3)
    pent=[(152,137),(169,148),(163,168),(141,168),(135,148)]
    d.polygon(pent,fill=(255,220,145,255))
    for pt in [(152,137),(169,148),(163,168),(141,168),(135,148)]:
        d.line((152,162,pt[0],pt[1]),fill=(255,220,145,255),width=3)
    d.text((990,235),"أخبار • تحليل • الكرة المصرية والعالمية",font=font(24),fill=(190,205,225),anchor="ra",direction="rtl")
    d.rounded_rectangle((38,1280,1042,1808),radius=32,fill=(4,10,22,232),outline=(232,184,72,255),width=3)
    d.rounded_rectangle((38,1280,58,1808),radius=8,fill=(232,184,72,255))
    d.text((990,1350),story["title"],font=font(60),fill="white",anchor="ra",direction="rtl",stroke_width=2,stroke_fill=(0,0,0))
    d.text((990,1480),f"تحليل كروي • المشهد {idx+1}",font=font(36),fill=(255,220,145),anchor="ra",direction="rtl")
    d.text((990,1580),"لقطات فوتوغرافية حقيقية",font=font(30),fill=(220,232,245),anchor="ra",direction="rtl")
    d.rounded_rectangle((90,1680,990,1704),radius=12,fill=(70,80,100,255))
    d.rounded_rectangle((90,1680,90+int(900*(idx+1)/total),1704),radius=12,fill=(232,184,72,255))
    d.text((990,1745),f"حقوق الصورة: {credit}",font=font(18),fill=(220,220,225),anchor="ra",direction="rtl")
    return im.convert("RGB")

def render_video(story,i,photos,audio_path,out_path,video_clip=None):
    scene_paths=[]
    # Keep the three authentic photo scenes moving for the complete narrated report.
    probe=subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(audio_path)],capture_output=True,text=True,check=True)
    # Match the visual timeline to the narration length; avoid stretching short news audio into silence.
    audio_seconds=max(1.0,float(probe.stdout.strip()))
    clip_seconds=0.0
    if video_clip and Path(video_clip['path']).exists():
        clip_seconds=min(12.0,max(4.0,audio_seconds/5.0))
    scene_seconds=max(1.0,(audio_seconds-clip_seconds)/3.0)
    for j in range(3):
        if j<len(photos): im,credit=photos[j]
        else: im,credit=fallback_scene(i,j)
        frame=make_scene(im,story,j,3,i,credit)
        png=OUT/f"scene-{i+1}-{j+1}.png"; frame.save(png); scene_paths.append(png)
    clips=[]
    if clip_seconds:
        match_clip=OUT/f"clip-{i+1}-real-match.mp4"
        subprocess.run(["ffmpeg","-y","-i",str(video_clip["path"]),"-t",str(clip_seconds),
            "-vf","scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,format=yuv420p",
            "-an","-c:v","libx264","-preset","veryfast","-crf","22",str(match_clip)],
            check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        clips.append(match_clip)
    for j,png in enumerate(scene_paths):
        clip=OUT/f"clip-{i+1}-{j+1}.mp4"
        vf=("scale=1200:2134,zoompan=z='min(zoom+0.0009,1.10)':"
            "x='iw/2-(iw/zoom/2)+sin(on/35)*22':y='ih/2-(ih/zoom/2)':"
            "d=900:s=1080x1920:fps=30,format=yuv420p")
        subprocess.run(["ffmpeg","-y","-loop","1","-i",str(png),"-vf",vf,"-t",str(scene_seconds),
                        "-an","-c:v","libx264","-preset","veryfast","-crf","22",str(clip)],
                       check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        clips.append(clip)
    listfile=OUT/f"concat-{i+1}.txt"
    listfile.write_text("\n".join(f"file '{p.resolve()}'" for p in clips))
    silent=OUT/f"silent-{i+1}.mp4"
    subprocess.run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(listfile),"-c","copy",str(silent)],
                   check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    subprocess.run(["ffmpeg","-y","-i",str(silent),"-i",str(audio_path),"-map","0:v:0","-map","1:a:0",
                    "-c:v","copy","-af","apad","-t",str(audio_seconds),"-c:a","aac","-b:a","160k","-movflags","+faststart",str(out_path)],
                   check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

async def main():
    STORIES=fetch_live_stories(limit=5)
    if not STORIES:
        raise RuntimeError('No fresh football news found in RSS feeds; refusing to publish old or fabricated stories.')
    print(f'Fetched {len(STORIES)} fresh football stories from RSS feeds.')
    metadata=[{'title':s['title'],'tag':s['tag'],'source_url':s.get('source_url',''),'published':s.get('published','')} for s in STORIES]
    (OUT/'story_metadata.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
    for i,story in enumerate(STORIES):
        photos=[]
        # Prioritize the news publisher's own article hero photo so the visuals
        # match the exact story, rather than a broad team-search result.
        photos.extend(fetch_article_image(story.get("source_url",""),f"publisher-{i+1}"))
        # Use properly attributed Wikimedia Commons photos as additional authentic
        # visuals when the publisher page does not expose enough usable images.
        if len(photos)<3:
            needed=3-len(photos)
            # Retry Commons with increasingly broad but still football-specific searches.
            search_terms=[]
            if story["queries"]: search_terms.extend(story["queries"])
            search_terms.extend([story["title"]+" association football", "association football match players stadium", "football soccer match action"])
            for query in search_terms:
                commons_photos=fetch_commons_images(query,f"src-{i+1}-{len(photos)}",limit=needed-len(photos))
                photos.extend(commons_photos)
                if len(photos)>=3: break
        # Prioritize reliable photo-based production; Commons video search is
        # disabled here because repeated API calls were throttling image retrieval.
        video_clip=None
        # De-duplicate visual content and guarantee three scene assets.
        unique=[]
        for item in photos:
            if all(item[0].size!=x[0].size or item[0].tobytes()!=x[0].tobytes() for x in unique):
                unique.append(item)
            if len(unique)==3: break
        if not unique:
            print(f"SKIP story {i+1}: no authentic photo found for: {story['title']}. Continue with other stories.")
            continue
        # Build three cinematic visual beats from real photo assets only.
        base_photos=list(unique)
        while len(unique)<3:
            source=base_photos[(len(unique)-len(base_photos)) % len(base_photos)]
            im,credit=source
            variant=im.copy()
            if len(unique)%2: variant=ImageEnhance.Contrast(ImageOps.mirror(variant)).enhance(1.08)
            else: variant=ImageEnhance.Color(variant).enhance(1.18)
            unique.append((variant,credit+" | معالجة بصرية"))
        audio=OUT/f"kora-{i+1}.mp3"
        await edge_tts.Communicate(story["script"],"ar-EG-SalmaNeural").save(str(audio))
        out=OUT/f"kora-{i+1}.mp4"
        render_video(story,i,unique,audio,out,video_clip=video_clip)
        if video_clip:
            print(f"Added reusable match footage: {video_clip['url']} | {video_clip['license']}")
        else:
            print("No reusable match footage found; authentic photos will be used.")
        print(f"Created moving video {out} with {len(unique)} photo scenes; real footage={bool(video_clip)}")
if __name__=="__main__": asyncio.run(main())

# Syntax fix for publisher-image metadata regex committed; this comment triggers a fresh Actions validation run.
,'',title).strip()
            desc=html.unescape(re.sub(r'<[^>]+>',' ',raw_desc))
            desc=re.sub(r'\\s+',' ',desc).strip()
            if len(title)<12: continue
            combined=(title+' '+desc).lower()
            # Exclude other sports that sometimes leak into football RSS search results.
            if any(term in combined for term in ['كرة الطائرة','الطائرة','كرة السلة','كرة اليد','تنس الطاولة','بطولة التنس','volleyball','basketball','handball']): continue
            if not any(term in combined for term in ['كرة القدم','الأهلي','الاهلي','الزمالك','بيراميدز','ليفربول','ريال مدريد','برشلونة','مانشستر','محمد صلاح','انتقالات','football','soccer','الدوري','مباراة','لاعب','مدرب','كأس']): continue
            seen.add(raw_title)
            image_terms=[]
            for ar,en in TEAM_IMAGE_TERMS.items():
                if ar in title or ar in desc: image_terms.append(en)
            if not image_terms: image_terms=[title+' football match photo','football stadium match photo']
            script='إليكم أبرز أخبار كرة القدم. '+title+'. '
            if desc and len(desc)>35:
                clean_desc=desc[:650].rstrip(' .،')
                script+='ووفقًا للتفاصيل المنشورة، '+clean_desc+'. '
            script+='نؤكد أن هذا الملخص يعتمد على ما ورد في التقرير، دون إضافة نتائج أو تصريحات غير منشورة. '
            script+='وسنوافيكم بأي تطورات جديدة فور ظهور معلومات موثوقة. '
            script+='تابعوا كورة في الملعب لأهم أخبار الكرة المصرية والعالمية، واكتبوا رأيكم في التعليقات.'
            stories.append({'title':title,'tag':tag,'script':script,
                'queries':image_terms[:3],'source_url':link,'published':pub})
            if len(stories)>=limit: return True
        return False

    # Google News RSS first, with short retries for intermittent 503/429 responses.
    for query,tag in NEWS_SEARCHES:
        rss_q=query+' when:3d'
        url='https://news.google.com/rss/search?'+urllib.parse.urlencode({
            'q':rss_q,'hl':'ar','gl':'EG','ceid':'EG:ar'})
        for attempt in range(3):
            try:
                req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36'})
                root=ET.fromstring(urllib.request.urlopen(req,timeout=20).read())
                if add_items(root,tag): return stories
                break
            except Exception as e:
                print('Google News RSS attempt',attempt+1,'failed for',query,':',e)
                if attempt<2:
                    import time
                    time.sleep(3*(attempt+1))

    # Independent publisher RSS feeds are the fallback if Google News is unavailable.
    fallback_feeds=[
        ('https://feeds.bbci.co.uk/sport/football/rss.xml','كرة عالمية - BBC'),
        ('https://www.espn.com/espn/rss/soccer/news','كرة عالمية - ESPN'),
        ('https://www.skysports.com/rss/12040','كرة عالمية - Sky Sports'),
    ]
    for feed_url,tag in fallback_feeds:
        try:
            req=urllib.request.Request(feed_url,headers={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36'})
            root=ET.fromstring(urllib.request.urlopen(req,timeout=20).read())
            if add_items(root,tag): return stories
            print('Fallback RSS feed yielded no fresh items:',feed_url)
        except Exception as e:
            print('Fallback RSS fetch failed for',feed_url,':',e)
    return stories

def font(n): return ImageFont.truetype(FONT,n)

def commons_open(url, timeout=25):
    """Polite sequential Commons request with Retry-After and exponential backoff."""
    headers={"User-Agent":"KoraFilMalaabBot/1.1 (https://github.com/minicober/kora-fil-malaab)",
             "Api-User-Agent":"KoraFilMalaabBot/1.1 (https://github.com/minicober/kora-fil-malaab)",
             "Referer":"https://github.com/minicober/kora-fil-malaab"}
    for attempt in range(5):
        req=urllib.request.Request(url,headers=headers)
        try:
            return urllib.request.urlopen(req,timeout=timeout)
        except urllib.error.HTTPError as e:
            if e.code not in (429,503) or attempt==4: raise
            wait=e.headers.get("Retry-After")
            try: delay=max(5,int(wait)) if wait else 10*(2**attempt)
            except Exception: delay=10*(2**attempt)
            print(f"Commons throttled ({e.code}); waiting {delay}s before retry {attempt+1}/4.")
            import time
            time.sleep(min(delay,90))
    raise RuntimeError("Commons request retries exhausted")

def fetch_article_image(article_url, prefix):
    """Try to retrieve the publisher's own article hero image (Open Graph/Twitter metadata)."""
    if not article_url: return []
    try:
        req=urllib.request.Request(article_url,headers={"User-Agent":"Mozilla/5.0 (compatible; KoraFilMalaabBot/1.2)"})
        page=urllib.request.urlopen(req,timeout=18).read(2_000_000).decode("utf-8","ignore")
        candidates=[]
        for pattern in [
            r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"',
            r'<meta[^>]+content="([^"]+)"[^>]+property="og:image"',
            r'<meta[^>]+name="twitter:image"[^>]+content="([^"]+)"',
        ]:
            candidates.extend(re.findall(pattern,page,re.I))
        for url in candidates:
            url=html.unescape(urllib.parse.urljoin(article_url,url.strip()))
            if not url.startswith("https://"): continue
            try:
                rq=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; KoraFilMalaabBot/1.2)"})
                raw=urllib.request.urlopen(rq,timeout=18).read(8_000_000)
                path=OUT/f"{prefix}-publisher.jpg"; path.write_bytes(raw)
                im=Image.open(path).convert("RGB")
                if im.width>=500 and im.height>=300:
                    print("Publisher article image retrieved:",urllib.parse.urlparse(article_url).netloc)
                    return [(im,urllib.parse.urlparse(article_url).netloc+" (publisher image)")]
            except Exception as e: print("Publisher image download failed:",e)
    except Exception as e: print("Article image metadata failed:",e)
    return []

def fetch_commons_images(query, prefix, limit=3):
    found=[]
    try:
        # Search Commons directly and retrieve large, license-attributed photo thumbnails.
        params={"action":"query","format":"json","list":"search","srnamespace":6,
                "srsearch":query+" filetype:bitmap","srlimit":24}
        url="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode(params)
        req=urllib.request.Request(url,headers={"User-Agent":"KoraFilMalaabBot/1.1 (https://github.com/minicober/kora-fil-malaab)"})
        data=json.loads(commons_open(url,timeout=25).read().decode())
        hits=data.get("query",{}).get("search",[])
        titles=[hit.get("title") for hit in hits if hit.get("title")]
        if not titles: return found
        info_params={"action":"query","format":"json","prop":"imageinfo",
                     "iiprop":"url|extmetadata","iiurlwidth":1600,
                     "titles":"|".join(titles[:24])}
        info_url="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode(info_params)
        info_req=urllib.request.Request(info_url,headers={"User-Agent":"KoraFilMalaabBot/1.1 (https://github.com/minicober/kora-fil-malaab)"})
        info_data=json.loads(commons_open(info_url,timeout=25).read().decode())
        pages=list(info_data.get("query",{}).get("pages",{}).values())
        for page in pages:
            info=page.get("imageinfo",[{}])[0]
            u=info.get("thumburl") or info.get("url")
            if not u or u.lower().endswith(".svg"): continue
            try:
                rq=urllib.request.Request(u,headers={"User-Agent":"KoraFilMalaabBot/1.1 (https://github.com/minicober/kora-fil-malaab)"})
                raw=commons_open(u,timeout=20).read()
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
    # Never fabricate a football photograph: repeat an authentic photo with a
    # different crop/mirror treatment if the Commons query returns too few.
    raise RuntimeError("No authentic football photo available; refusing to publish an illustrated-only video")


def fetch_commons_video(query, prefix, duration=12):
    """Download one reusable Wikimedia Commons football video, with license metadata."""
    allowed={"CC0","Public domain","CC BY","CC BY-SA","CC BY 3.0","CC BY-SA 3.0",
             "CC BY 4.0","CC BY-SA 4.0","CC BY 2.0","CC BY-SA 2.0"}
    searches=[query+" filetype:video", "association football match filetype:video"]
    for search in searches:
        try:
            params={"action":"query","format":"json","list":"search","srnamespace":6,
                    "srsearch":search,"srlimit":30}
            url="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode(params)
            req=urllib.request.Request(url,headers={"User-Agent":"KoraFilMalaabBot/1.0"})
            data=json.loads(urllib.request.urlopen(req,timeout=25).read().decode())
            titles=[x.get("title") for x in data.get("query",{}).get("search",[]) if x.get("title")]
            if not titles: continue
            ip={"action":"query","format":"json","prop":"imageinfo","iiprop":"url|extmetadata",
                "titles":"|".join(titles[:30])}
            iu="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode(ip)
            ir=urllib.request.Request(iu,headers={"User-Agent":"KoraFilMalaabBot/1.0"})
            pages=json.loads(urllib.request.urlopen(ir,timeout=25).read().decode()).get("query",{}).get("pages",{})
            for page in pages.values():
                info=page.get("imageinfo",[{}])[0]
                source=info.get("url","")
                if not source.lower().endswith((".mp4",".webm",".ogv",".ogg")): continue
                meta=info.get("extmetadata",{})
                license_name=meta.get("LicenseShortName",{}).get("value","")
                if license_name not in allowed: continue
                raw=urllib.request.Request(source,headers={"User-Agent":"KoraFilMalaabBot/1.0"})
                data_bytes=urllib.request.urlopen(raw,timeout=45).read()
                suffix=Path(urllib.parse.urlparse(source).path).suffix or ".mp4"
                original=OUT/(prefix+"-source"+suffix); original.write_bytes(data_bytes)
                output=OUT/(prefix+"-match-clip.mp4")
                # Normalize to vertical Shorts format and use a short real match segment.
                probe=subprocess.run(["ffprobe","-v","error","-show_entries","format=duration",
                    "-of","default=noprint_wrappers=1:nokey=1",str(original)],
                    capture_output=True,text=True,check=True)
                seconds=float(probe.stdout.strip())
                if seconds<4: continue
                start=max(0,min(seconds-duration,seconds*0.15))
                subprocess.run(["ffmpeg","-y","-ss",str(start),"-i",str(original),"-t",str(min(duration,seconds-start)),
                    "-vf","scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,format=yuv420p",
                    "-an","-c:v","libx264","-preset","veryfast","-crf","23","-movflags","+faststart",str(output)],
                    check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                artist=html.unescape(re.sub("<[^>]+>","",meta.get("Artist",{}).get("value","Unknown")))
                page_url="https://commons.wikimedia.org/wiki/"+urllib.parse.quote(page.get("title","").replace(" ","_"))
                print("Reusable match video:",page_url,"license:",license_name)
                return {"path":output,"credit":artist[:120],"license":license_name,"url":page_url}
        except Exception as e:
            print("Commons video search failed:",search,e)
    return None

def crop_cover(im):
    iw,ih=im.size; scale=max(W/iw,H/ih)
    im=im.resize((int(iw*scale),int(ih*scale)),Image.Resampling.LANCZOS)
    x=(im.width-W)//2; y=(im.height-H)//2
    return im.crop((x,y,x+W,y+H))

def make_scene(im, story, idx, total, number, credit):
    im=crop_cover(im)
    im=ImageEnhance.Brightness(im).enhance(.68)
    im=ImageEnhance.Color(im).enhance(1.12)
    shade=Image.new("RGBA",(W,H),(2,8,18,45))
    im=Image.alpha_composite(im.convert("RGBA"),shade)
    d=ImageDraw.Draw(im)
    # Broadcast-style graphic package: gold accent, dark translucent panels, lower-third.
    d.rectangle((0,0,W,18),fill=(232,184,72,255))
    d.rounded_rectangle((38,58,1042,276),radius=30,fill=(5,12,25,220),outline=(232,184,72,255),width=3)
    d.text((990,92),"كورة في الملعب",font=font(54),fill=(255,220,145),anchor="ra",direction="rtl",stroke_width=1,stroke_fill=(20,20,20))
    d.text((990,190),story["tag"],font=font(36),fill=(235,240,250),anchor="ra",direction="rtl")
    # Persistent channel mark: a custom gold football badge rendered on every scene.
    d.ellipse((82,92,222,232),fill=(8,18,34,255),outline=(232,184,72,255),width=5)
    d.ellipse((122,132,182,192),outline=(255,220,145,255),width=3)
    pent=[(152,137),(169,148),(163,168),(141,168),(135,148)]
    d.polygon(pent,fill=(255,220,145,255))
    for pt in [(152,137),(169,148),(163,168),(141,168),(135,148)]:
        d.line((152,162,pt[0],pt[1]),fill=(255,220,145,255),width=3)
    d.text((990,235),"أخبار • تحليل • الكرة المصرية والعالمية",font=font(24),fill=(190,205,225),anchor="ra",direction="rtl")
    d.rounded_rectangle((38,1280,1042,1808),radius=32,fill=(4,10,22,232),outline=(232,184,72,255),width=3)
    d.rounded_rectangle((38,1280,58,1808),radius=8,fill=(232,184,72,255))
    d.text((990,1350),story["title"],font=font(60),fill="white",anchor="ra",direction="rtl",stroke_width=2,stroke_fill=(0,0,0))
    d.text((990,1480),f"تحليل كروي • المشهد {idx+1}",font=font(36),fill=(255,220,145),anchor="ra",direction="rtl")
    d.text((990,1580),"لقطات فوتوغرافية حقيقية",font=font(30),fill=(220,232,245),anchor="ra",direction="rtl")
    d.rounded_rectangle((90,1680,990,1704),radius=12,fill=(70,80,100,255))
    d.rounded_rectangle((90,1680,90+int(900*(idx+1)/total),1704),radius=12,fill=(232,184,72,255))
    d.text((990,1745),f"حقوق الصورة: {credit}",font=font(18),fill=(220,220,225),anchor="ra",direction="rtl")
    return im.convert("RGB")

def render_video(story,i,photos,audio_path,out_path,video_clip=None):
    scene_paths=[]
    # Keep the three authentic photo scenes moving for the complete narrated report.
    probe=subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(audio_path)],capture_output=True,text=True,check=True)
    # Match the visual timeline to the narration length; avoid stretching short news audio into silence.
    audio_seconds=max(1.0,float(probe.stdout.strip()))
    clip_seconds=0.0
    if video_clip and Path(video_clip['path']).exists():
        clip_seconds=min(12.0,max(4.0,audio_seconds/5.0))
    scene_seconds=max(1.0,(audio_seconds-clip_seconds)/3.0)
    for j in range(3):
        if j<len(photos): im,credit=photos[j]
        else: im,credit=fallback_scene(i,j)
        frame=make_scene(im,story,j,3,i,credit)
        png=OUT/f"scene-{i+1}-{j+1}.png"; frame.save(png); scene_paths.append(png)
    clips=[]
    if clip_seconds:
        match_clip=OUT/f"clip-{i+1}-real-match.mp4"
        subprocess.run(["ffmpeg","-y","-i",str(video_clip["path"]),"-t",str(clip_seconds),
            "-vf","scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,format=yuv420p",
            "-an","-c:v","libx264","-preset","veryfast","-crf","22",str(match_clip)],
            check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        clips.append(match_clip)
    for j,png in enumerate(scene_paths):
        clip=OUT/f"clip-{i+1}-{j+1}.mp4"
        vf=("scale=1200:2134,zoompan=z='min(zoom+0.0009,1.10)':"
            "x='iw/2-(iw/zoom/2)+sin(on/35)*22':y='ih/2-(ih/zoom/2)':"
            "d=900:s=1080x1920:fps=30,format=yuv420p")
        subprocess.run(["ffmpeg","-y","-loop","1","-i",str(png),"-vf",vf,"-t",str(scene_seconds),
                        "-an","-c:v","libx264","-preset","veryfast","-crf","22",str(clip)],
                       check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        clips.append(clip)
    listfile=OUT/f"concat-{i+1}.txt"
    listfile.write_text("\n".join(f"file '{p.resolve()}'" for p in clips))
    silent=OUT/f"silent-{i+1}.mp4"
    subprocess.run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(listfile),"-c","copy",str(silent)],
                   check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    subprocess.run(["ffmpeg","-y","-i",str(silent),"-i",str(audio_path),"-map","0:v:0","-map","1:a:0",
                    "-c:v","copy","-af","apad","-t",str(audio_seconds),"-c:a","aac","-b:a","160k","-movflags","+faststart",str(out_path)],
                   check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

async def main():
    STORIES=fetch_live_stories(limit=5)
    if not STORIES:
        raise RuntimeError('No fresh football news found in RSS feeds; refusing to publish old or fabricated stories.')
    print(f'Fetched {len(STORIES)} fresh football stories from RSS feeds.')
    metadata=[{'title':s['title'],'tag':s['tag'],'source_url':s.get('source_url',''),'published':s.get('published','')} for s in STORIES]
    (OUT/'story_metadata.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
    for i,story in enumerate(STORIES):
        photos=[]
        # Prioritize the news publisher's own article hero photo so the visuals
        # match the exact story, rather than a broad team-search result.
        photos.extend(fetch_article_image(story.get("source_url",""),f"publisher-{i+1}"))
        # Use properly attributed Wikimedia Commons photos as additional authentic
        # visuals when the publisher page does not expose enough usable images.
        if len(photos)<3:
            query=story["queries"][0] if story["queries"] else "association football"
            commons_photos=fetch_commons_images(query,f"src-{i+1}",limit=3-len(photos))
            photos.extend(commons_photos)
        # Prioritize reliable photo-based production; Commons video search is
        # disabled here because repeated API calls were throttling image retrieval.
        video_clip=None
        # De-duplicate visual content and guarantee three scene assets.
        unique=[]
        for item in photos:
            if all(item[0].size!=x[0].size or item[0].tobytes()!=x[0].tobytes() for x in unique):
                unique.append(item)
            if len(unique)==3: break
        if not unique:
            print(f"SKIP story {i+1}: no authentic photo found for: {story['title']}. Continue with other stories.")
            continue
        # Build three cinematic visual beats from real photo assets only.
        base_photos=list(unique)
        while len(unique)<3:
            source=base_photos[(len(unique)-len(base_photos)) % len(base_photos)]
            im,credit=source
            variant=im.copy()
            if len(unique)%2: variant=ImageEnhance.Contrast(ImageOps.mirror(variant)).enhance(1.08)
            else: variant=ImageEnhance.Color(variant).enhance(1.18)
            unique.append((variant,credit+" | معالجة بصرية"))
        audio=OUT/f"kora-{i+1}.mp3"
        await edge_tts.Communicate(story["script"],"ar-EG-SalmaNeural").save(str(audio))
        out=OUT/f"kora-{i+1}.mp4"
        render_video(story,i,unique,audio,out,video_clip=video_clip)
        if video_clip:
            print(f"Added reusable match footage: {video_clip['url']} | {video_clip['license']}")
        else:
            print("No reusable match footage found; authentic photos will be used.")
        print(f"Created moving video {out} with {len(unique)} photo scenes; real footage={bool(video_clip)}")
if __name__=="__main__": asyncio.run(main())

# Syntax fix for publisher-image metadata regex committed; this comment triggers a fresh Actions validation run.
