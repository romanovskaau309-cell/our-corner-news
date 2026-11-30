import json, re, hashlib, urllib.request, xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from concurrent.futures import ThreadPoolExecutor
BASE='https://www.theguardian.com/'
feeds=[('Психология и отношения','The Guardian',BASE+'lifeandstyle/relationships/rss'),('Наука и открытия','BBC','https://feeds.bbci.co.uk/news/science_and_environment/rss.xml'),('Технологии и искусственный интеллект','MIT News','https://news.mit.edu/rss/topic/artificial-intelligence2'),('Путешествия и интересные места','The Guardian',BASE+'travel/rss'),('Кино, сериалы и культура','The Guardian',BASE+'film/rss'),('Юмор и необычные события','UPI','https://rss.upi.com/news/odd_news.rss'),('Здоровье и образ жизни','The Guardian',BASE+'lifeandstyle/health-and-wellbeing/rss'),('Интересные факты','ScienceDaily','https://www.sciencedaily.com/rss/all.xml'),('Добрые новости','Positive News','https://www.positive.news/feed/')]
def clean(s): return ' '.join(unescape(re.sub(r'<[^>]*>',' ',s or '')).split())
def get(feed):
 c,source,url=feed
 try:
  req=urllib.request.Request(url,headers={'User-Agent':'OurCornerRSS/1.0'})
  with urllib.request.urlopen(req,timeout=20) as r: root=ET.fromstring(r.read(4000000))
  out=[]
  for x in root.findall('.//item'):
   link=(x.findtext('link') or '').strip(); title=clean(x.findtext('title')); date=x.findtext('pubDate')
   if not link.startswith('https://') or not title or not date: continue
   try: dt=parsedate_to_datetime(date).astimezone(timezone.utc)
   except (ValueError,TypeError,OverflowError): continue
   if not datetime.now(timezone.utc)-timedelta(days=30)<=dt<=datetime.now(timezone.utc)+timedelta(hours=1): continue
   out.append(dict(id='rss-'+hashlib.sha256(link.split('?')[0].encode()).hexdigest()[:24],source=source,category=c,title=title,summary=clean(x.findtext('description'))[:350],url=link,time=dt.strftime('%d.%m.%Y'),published=dt.isoformat()))
  return sorted(out,key=lambda x:x['published'],reverse=True)
 except Exception as e: print(source,c,str(e)); return []
with ThreadPoolExecutor(max_workers=9) as pool: groups=list(pool.map(get,feeds))
chosen=[]; seen=set()
for group in groups:
 for x in group:
  if x['id'] not in seen: chosen.append(x);seen.add(x['id']);break
for x in sorted([x for g in groups for x in g],key=lambda x:x['published'],reverse=True):
 if len(chosen)>=10: break
 if x['id'] not in seen: chosen.append(x);seen.add(x['id'])
if not chosen: raise SystemExit('No fresh items; previous file preserved')
p=Path('news.json'); old=json.loads(p.read_text()) if p.exists() else {}; archive={x['id']:x for x in old.get('archive',[])+old.get('items',[])+chosen};p.write_text(json.dumps({'updated':datetime.now(timezone.utc).isoformat(),'items':chosen,'archive':list(archive.values())[-2000:]},ensure_ascii=False),encoding='utf-8')
