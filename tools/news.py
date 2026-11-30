import json, re, hashlib, urllib.request, xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit, urlunsplit

C=['Психология и отношения','Технологии и искусственный интеллект','Путешествия и интересные места','Кино, сериалы и культура','Юмор и необычные события','Здоровье и образ жизни','Интересные факты','Добрые новости','Политика и мировые события']
feeds=[(0,'Лайфхакер','https://lifehacker.ru/feed/'),(0,'Psychologies','https://www.psychologies.ru/rss/'),(1,'Хабр','https://habr.com/ru/rss/all/all/?fl=ru'),(1,'Hi-Tech Mail','https://hi-tech.mail.ru/rss/all/'),(2,'Лента.ру','https://lenta.ru/rss/news/travel/'),(2,'РИА Новости','https://ria.ru/export/rss2/tourism/index.xml'),(3,'Культура.РФ','https://www.culture.ru/rss'),(3,'Лента.ру','https://lenta.ru/rss/news/culture/'),(4,'Лента.ру','https://lenta.ru/rss/news/iz_zhizni/'),(5,'Лайфхакер','https://lifehacker.ru/feed/'),(5,'Здоровье Mail','https://health.mail.ru/rss/all/'),(6,'Вокруг света','https://www.vokrugsveta.ru/rss/'),(6,'Моя Планета','https://myplanet.ru/rss'),(7,'АСИ','https://asi.org.ru/feed/'),(7,'Добро.Медиа','https://dobro.press/feed/'),(8,'РБК','https://rssexport.rbc.ru/rbcnews/news/30/full.rss'),(8,'Коммерсантъ','https://www.kommersant.ru/RSS/news.xml'),(8,'Интерфакс','https://www.interfax.ru/rss.asp')]
patterns=[r'отношени|партн[её]р|психолог|эмоци|любов|семь[яеи]|дружб|брак',r'искусственн.{0,15}интеллект|нейросет|\bИИ\b|робот|технолог|алгоритм|гаджет',r'турис|путешеств|курорт|маршрут|отел|достопримечательност',r'кино|фильм|сериал|театр|музе|акт[её]р|режисс[её]р|выставк|культур',r'необыч|забав|смешн|курь[её]з|удив|рекорд',r'здоров|питани|сон|сна|трениров|фитнес|врач|витамин',r'факт|необыч|истори|природ|животн|традици|загад',r'волонт[её]р|благотвор|помощ|помог|спас|доброволь|пожертв',r'президент|правительств|парламент|дипломат|министр|закон|выбор|переговор|политик|санкци']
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
   if not link.startswith('https://') or not title or not date or not re.search(r'[А-Яа-яЁё]',title): continue
   try: dt=parsedate_to_datetime(date).astimezone(timezone.utc)
   except (ValueError,TypeError,OverflowError): continue
   if not NOW-timedelta(days=7)<=dt<=NOW+timedelta(hours=1): continue
   if not re.search(patterns[i],title+' '+desc,re.I): continue
   if re.search(r'реклама|партн[её]рский материал|промокод',title+' '+desc,re.I): continue
   if i!=8 and re.search(r'убийств|погиб|теракт|обстрел|военн|криминал|президент|санкци',title,re.I): continue
   u=urlsplit(link); canonical=urlunsplit((u.scheme,u.netloc,u.path,'',''))
   out.append(dict(id='rss-'+hashlib.sha256(canonical.encode()).hexdigest()[:24],source=source,category=C[i],title=title,summary=summary(x.findtext('description')) or 'Подробнее в оригинальной публикации.',url=link,time=dt.strftime('%d.%m.%Y'),published=dt.isoformat()))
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
 if len(chosen)<10:
  for x in candidates:
   if x['category']==C[0] and add(x): break
 for x in candidates:
  if len(chosen)>=10: break
  add(x)
 if not chosen: raise SystemExit('No new matching articles; previous file preserved')
 archive={x['id']:x for x in previous+chosen}
 result={'updated':NOW.isoformat(),'items':chosen,'archive':list(archive.values())[-2000:]}
 tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(p)
 print('Selected',len(chosen),'categories',len({x['category'] for x in chosen}))
if __name__=='__main__': main()
