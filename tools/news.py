import json, re, hashlib, urllib.request, xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit, urlunsplit, urljoin

QUOTAS={'Психология':3,'Отношения':2,'Кино и сериалы':2,'Игры':1,'Технологии':1,'Путешествия':1,'Культура':1,'Животные и природа':1,'Интересные факты':2,'Политика':1,'Армения':1,'Тесты и викторины':3}
C=list(QUOTAS)
SOURCES=[
('Лайфхакер','https://lifehacker.ru/feed/',[0,1,5,8,11]),
('Psychologies','https://www.psychologies.ru/rss/',[0,1,11]),
('Горящая изба','https://burninghut.ru/feed/',[0,1,2,11]),
('Нож','https://knife.media/feed/',[0,6,8]),
('Кино-Театр.Ру','https://www.kino-teatr.ru/rss/news.xml',[2]),
('Film.ru','https://www.film.ru/rss.xml',[2]),
('Игромания','https://www.igromania.ru/rss/rss.xml',[3]),
('StopGame','https://stopgame.ru/rss/news',[3]),
('DTF','https://dtf.ru/rss/all',[3,2]),
('Хабр','https://habr.com/ru/rss/all/all/?fl=ru',[4]),
('Hi-Tech Mail','https://hi-tech.mail.ru/rss/all/',[4]),
('3DNews','https://3dnews.ru/news/rss/',[4]),
('РИА Новости','https://ria.ru/export/rss2/tourism/index.xml',[5]),
('Лента.ру','https://lenta.ru/rss/news/travel/',[5]),
('Культура.РФ','https://www.culture.ru/rss',[6]),
('Афиша Daily','https://daily.afisha.ru/rss/',[2,6]),
('Вокруг света','https://www.vokrugsveta.ru/rss/',[5,7,8,11]),
('Моя Планета','https://myplanet.ru/rss',[5,7,8]),
('N + 1','https://nplus1.ru/rss',[7,8]),
('Интерфакс','https://www.interfax.ru/rss.asp',[9]),
('Коммерсантъ','https://www.kommersant.ru/RSS/news.xml',[9]),
('Новости-Армения','https://newsarmenia.am/rss/',[10]),
('NEWS.am','https://news.am/rus/rss/',[10]),
('Sputnik Армения','https://am.sputniknews.ru/export/rss2/index.xml',[10]),
('Лайфхакер','https://lifehacker.ru/topics/relax/testy/feed/',[11]),
('Лента.ру','https://lenta.ru/rss',[2,5,6,7,8,9,10]),
]
feeds=[(i,s,u) for s,u,indices in SOURCES for i in indices]
patterns=[r'психолог|самооцен|эмоци|тревож|привычк|выгорани|мотивац',r'отношени|партн[её]р|любов|свидани|супруг|брак|влюбл',r'кино|фильм|сериал|акт[её]р|режисс[её]р|мультфильм',r'видеоигр|игров|гейм|steam|playstation|xbox|игра.{0,20}(релиз|студи)',r'технолог|нейросет|гаджет|смартфон|робот|программирован|искусственн.{0,15}интеллект',r'турис|путешеств|курорт|маршрут|достопримечательност',r'музе|выставк|театр|культур|концерт|литератур|фестивал',r'животн|птиц|кошк|собак|природ|растени|заповедник|кит|дельфин',r'интересн.{0,12}факт|необыч|почему|откуда|традици|происхождени|загад|любопыт',r'парламент|правительств|выбор[ыов]|депутат|законопроект|дипломат|политик|министр',r'армени|армян|ереван|гюмри|дилижан|севан',r'викторин|квиз|тест[: —]|\bтест\b|проверьте.{0,25}знани|угадайте']
BLOCK=r'войн|военн|боев.{0,8}действ|обстрел|ракетн|беспилотник|армия|армии|фронт|оружи|вооруж|мобилизац|теракт|вторжени|оккупац|сво\b|эконом|инфляц|валют|курс.{0,12}(рубл|доллар|евро)|бирж|акци[ий].{0,15}(компан|рынк)|бюджет|налог|кредит|ипотек|санкци|нефт|газопровод|торгов.{0,12}пошлин|ввп|центробанк|финанс|инвестици|банкрот|зарплат|пенси|цен[аы].{0,15}(рост|сниж)|тариф|рынок|убийств|погиб|изнасил|катастроф'
def blocked(s): return bool(re.search(BLOCK,s,re.I))
NOW=datetime.now(timezone.utc)
def clean(s): return ' '.join(unescape(re.sub(r'<[^>]*>',' ',s or '')).split())
def summary(s):
 s=re.sub(r'\s*Continue reading.*$','',clean(s),flags=re.I)
 sentences=re.split(r'(?<=[.!?])\s+',s)
 out=''
 for sentence in sentences:
  if len(out)+len(sentence)>650: break
  if sentence.endswith(('.', '!', '?')): out=(out+' '+sentence).strip()
 return out or (s if len(s)<=650 else s[:647].rsplit(" ",1)[0]+"…")

def image_of(x, link):
 for e in x.iter():
  tag=e.tag.split("}")[-1]; u=e.get("url", "")
  if tag in ("thumbnail","content","enclosure") and u and (tag=="thumbnail" or e.get("medium")=="image" or e.get("type", "").startswith("image/")):
   u=urljoin(link,u)
   if u.startswith("https://"): return u
 return ""

def get(feed):
 i,source,url=feed
 try:
  req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 OurCornerRSS/1.1'})
  with urllib.request.urlopen(req,timeout=18) as r: root=ET.fromstring(r.read(4000000).lstrip())
  out=[]
  for x in root.findall('.//item'):
   link=(x.findtext('link') or '').strip(); title=clean(x.findtext('title')); desc=clean(x.findtext('description')); date=x.findtext('pubDate')
   if not link.startswith('https://') or not title or not date or not re.search(r'[А-Яа-яЁё]',title): continue
   try: dt=parsedate_to_datetime(date).astimezone(timezone.utc)
   except (ValueError,TypeError,OverflowError): continue
   if not NOW-timedelta(days=7)<=dt<=NOW+timedelta(hours=1): continue
   if blocked(title+' '+desc+' '+' '.join(clean(e.text) for e in x.findall('category'))): continue
   if not re.search(patterns[i],title+' '+desc,re.I): continue
   if i==11 and not re.search(patterns[i],title,re.I): continue
   if re.search(r'реклама|партн[её]рский материал|промокод|спонсорский материал|на правах рекламы|erid:',title+' '+desc,re.I): continue
   if i!=8 and re.search(r'убийств|погиб|теракт|обстрел|военн|криминал|президент|санкци|изнасил|мошенник|катастроф',title,re.I): continue
   u=urlsplit(link); canonical=urlunsplit((u.scheme,u.netloc,u.path,'',''))
   out.append(dict(id='rss-'+hashlib.sha256(canonical.encode()).hexdigest()[:24],source=source,category=C[i],title=title,image=image_of(x,link),summary=summary(x.findtext('description') or x.findtext('{http://purl.org/rss/1.0/modules/content/}encoded')) or 'Подробнее в оригинальной публикации.',url=link,time=dt.strftime('%d.%m.%Y'),published=dt.isoformat()))
  print(f'OK {source} | {C[i]} | {url} | accepted={len(out)}',flush=True); return out
 except Exception as e: print(f'ERROR {source} | {C[i]} | {url} | {e}',flush=True); return []

def main():
 p=Path('news.json'); old=json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
 previous=old.get('archive',[])+old.get('items',[])
 from zoneinfo import ZoneInfo
 moscow=ZoneInfo('Europe/Moscow')
 today=NOW.astimezone(moscow).date()
 def same_day(x):
  try: return datetime.fromisoformat(x).astimezone(moscow).date()==today
  except (ValueError,TypeError): return False
 # Повторный запуск в тот же день может сохранить уже отобранные российские статьи.
 allowed_sources={source for _,source,_ in feeds}
 current=[x for x in old.get('items',[]) if same_day(old.get('updated','')) and x.get('source') in allowed_sources and x.get('category') in C and not blocked(x.get('title','')+' '+x.get('summary',''))]
 current_ids={x['id'] for x in current}
 seen={x['id'] for x in previous}-current_ids
 def norm(x): return re.sub(r'\W+',' ',x['title'].lower().replace('ё','е')).strip()
 seen_titles={norm(x) for x in previous if x['id'] not in current_ids}
 with ThreadPoolExecutor(max_workers=12) as pool: groups=list(pool.map(get,feeds))
 candidates=sorted([x for g in groups for x in g if x['id'] not in seen and norm(x) not in seen_titles]+current,key=lambda x:(x['published'],x['id']),reverse=True)
 chosen=[]; ids=set(); titles=set()
 def add(x):
  t=norm(x)
  if x['id'] in ids or t in titles: return False
  chosen.append(x); ids.add(x['id']); titles.add(t); return True
 # Приоритет тестам и Армении; затем дефицитным категориям.
 order=sorted(C,key=lambda c:(0 if c in (C[10],C[11]) else 1,len({x['id'] for x in candidates if x['category']==c})))
 for c in order:
  for _ in range(QUOTAS[c]):
   for x in sorted(candidates,key=lambda x:sum(y['source']==x['source'] for y in chosen)):
    if x['category']==c and add(x): break
   else: break
 chosen.sort(key=lambda x:C.index(x['category']))
 for c in C:
  print(f'CATEGORY {c}: {sum(x["category"]==c for x in chosen)} selected',flush=True)
 if not chosen: raise SystemExit('No new matching articles; previous file preserved')
 archive={x['id']:x for x in previous+chosen}
 result={'updated':NOW.isoformat(),'items':chosen,'archive':list(archive.values())}
 tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(p)
 print('Selected',len(chosen),'categories',len({x['category'] for x in chosen}))
if __name__=='__main__': main()
