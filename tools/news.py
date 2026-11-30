import json, re, hashlib, urllib.request, xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit, urlunsplit

G='https://www.theguardian.com/'
C=['Психология и отношения','Наука и открытия','Технологии и искусственный интеллект','Путешествия и интересные места','Кино, сериалы и культура','Юмор и необычные события','Здоровье и образ жизни','Интересные факты','Добрые новости']
feeds=[(0,'The Guardian',G+'lifeandstyle/relationships/rss'),(0,'Psychology Today','https://www.psychologytoday.com/us/front/feed'),(1,'ScienceDaily','https://www.sciencedaily.com/rss/top/science.xml'),(1,'MIT News','https://news.mit.edu/rss/topic/research'),(2,'MIT News','https://news.mit.edu/rss/topic/artificial-intelligence2'),(2,'TechCrunch','https://techcrunch.com/category/artificial-intelligence/feed/'),(3,'The Guardian',G+'travel/rss'),(4,'The Guardian',G+'film/rss'),(4,'The Guardian',G+'culture/rss'),(5,'UPI','https://rss.upi.com/news/odd_news.rss'),(5,'AP','https://apnews.com/hub/oddities.rss'),(6,'ScienceDaily','https://www.sciencedaily.com/rss/health_medicine.xml'),(6,'The Guardian',G+'lifeandstyle/health-and-wellbeing/rss'),(7,'ScienceDaily','https://www.sciencedaily.com/rss/strange_offbeat.xml'),(7,'Smithsonian','https://www.smithsonianmag.com/rss/science-nature/'),(8,'Positive News','https://www.positive.news/feed/'),(8,'Good News Network','https://www.goodnewsnetwork.org/feed/')]
patterns=[r'relation|partner|couple|marriage|friendship|psycholog|emotion|lonel|parent|love|attachment',r'study|research|scientist|discover|experiment|fossil|species|physics|astronom|planet|genetic|biology',r'artificial intelligence|\bai\b|machine learning|robot|algorithm|software|comput|technology|chip',r'travel|touris|destination|holiday|vacation|hiking|hotel|island|museum|national park',r'film|cinema|movie|series|television|actor|director|music|theatre|theater|art|festival|book',r'odd|unusual|weird|funny|record|surpris|unexpected|bizarre|strange',r'health|sleep|exercise|nutrition|diet|fitness|medical|disease|wellbeing|well-being|mental|brain',r'discover|research|study|animal|species|history|ancient|fossil|nature|unusual|scientist',r'rescu|recover|protect|restore|help|donat|volunteer|success|hope|kindness|breakthrough|save|conservation|improv']
NOW=datetime.now(timezone.utc)
def clean(s): return ' '.join(unescape(re.sub(r'<[^>]*>',' ',s or '')).split())
def summary(s):
 s=re.sub(r'\s*Continue reading.*$','',clean(s),flags=re.I)
 sentences=re.split(r'(?<=[.!?])\s+',s)
 out=''
 for sentence in sentences:
  if len(out)+len(sentence)>650: break
  if sentence.endswith(('.', '!', '?')): out=(out+' '+sentence).strip()
 return out

def get(feed):
 i,source,url=feed
 try:
  req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 OurCornerRSS/1.1'})
  with urllib.request.urlopen(req,timeout=18) as r: root=ET.fromstring(r.read(4000000))
  out=[]
  for x in root.findall('.//item'):
   link=(x.findtext('link') or '').strip(); title=clean(x.findtext('title')); desc=clean(x.findtext('description')); date=x.findtext('pubDate')
   if not link.startswith('https://') or not title or not date: continue
   try: dt=parsedate_to_datetime(date).astimezone(timezone.utc)
   except (ValueError,TypeError,OverflowError): continue
   if not NOW-timedelta(days=7)<=dt<=NOW+timedelta(hours=1): continue
   if not re.search(patterns[i],title+' '+desc,re.I): continue
   if re.search(r'gas bills|train disruption|rail disruption|traffic disruption',title,re.I): continue
   u=urlsplit(link); canonical=urlunsplit((u.scheme,u.netloc,u.path,'',''))
   out.append(dict(id='rss-'+hashlib.sha256(canonical.encode()).hexdigest()[:24],source=source,category=C[i],title=title,summary=summary(x.findtext('description')),url=link,time=dt.strftime('%d.%m.%Y'),published=dt.isoformat()))
  print(source,C[i],len(out),flush=True); return out
 except Exception as e: print(source,C[i],str(e),flush=True); return []

def main():
 p=Path('news.json'); old=json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
 previous=old.get('archive',[])+old.get('items',[]); seen={x['id'] for x in previous}
 with ThreadPoolExecutor(max_workers=12) as pool: groups=list(pool.map(get,feeds))
 candidates=sorted([x for g in groups for x in g if x['id'] not in seen],key=lambda x:x['published'],reverse=True)
 chosen=[]; ids=set(); titles=set()
 def add(x):
  t=re.sub(r'\W+',' ',x['title'].lower()).strip()
  if x['id'] in ids or t in titles: return False
  chosen.append(x); ids.add(x['id']); titles.add(t); return True
 for c in C:
  for x in candidates:
   if x['category']==c and add(x): break
 for x in candidates:
  if len(chosen)>=10: break
  add(x)
 if not chosen: raise SystemExit('No new matching articles; previous file preserved')
 import argostranslate.translate as tr
 for x in chosen:
  x['originalTitle']=x['title']; x['originalSummary']=x['summary']
  x['title']=tr.translate(x['title'],'en','ru')
  x['summary']=tr.translate(x['summary'],'en','ru') if x['summary'] else 'Описание доступно в оригинальной публикации.'
 archive={x['id']:x for x in previous+chosen}
 result={'updated':NOW.isoformat(),'items':chosen,'archive':list(archive.values())[-2000:]}
 tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(p)
 print('Selected',len(chosen),'categories',len({x['category'] for x in chosen}))
if __name__=='__main__': main()
