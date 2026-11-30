import json, re, hashlib, urllib.request, xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit, urlunsplit, urljoin

C=['Психология и отношения','Технологии и искусственный интеллект','Путешествия и интересные места','Кино, сериалы и культура','Юмор и необычные события','Здоровье и образ жизни','Интересные факты','Добрые новости','Политика и мировые события']
feeds=[(0,'Лайфхакер','https://lifehacker.ru/feed/'),(0,'Psychologies','https://www.psychologies.ru/rss/'),(1,'Хабр','https://habr.com/ru/rss/all/all/?fl=ru'),(1,'Hi-Tech Mail','https://hi-tech.mail.ru/rss/all/'),(2,'Лента.ру','https://lenta.ru/rss/news/travel/'),(2,'РИА Новости','https://ria.ru/export/rss2/tourism/index.xml'),(3,'Культура.РФ','https://www.culture.ru/rss'),(3,'Лента.ру','https://lenta.ru/rss/news/culture/'),(4,'Лента.ру','https://lenta.ru/rss/news/iz_zhizni/'),(5,'Лайфхакер','https://lifehacker.ru/feed/'),(5,'Здоровье Mail','https://health.mail.ru/rss/all/'),(6,'Вокруг света','https://www.vokrugsveta.ru/rss/'),(6,'Моя Планета','https://myplanet.ru/rss'),(7,'АСИ','https://asi.org.ru/feed/'),(7,'Добро.Медиа','https://dobro.press/feed/'),(8,'РБК','https://rssexport.rbc.ru/rbcnews/news/30/full.rss'),(8,'Коммерсантъ','https://www.kommersant.ru/RSS/news.xml'),(8,'Интерфакс','https://www.interfax.ru/rss.asp')]
# Резервные общие RSS: материалы проходят тематический фильтр.
feeds += [(i,'Лента.ру','https://lenta.ru/rss') for i in (0,2,3,4,5,6,7,8)]
feeds += [(i,'Лайфхакер','https://lifehacker.ru/feed/') for i in (4,6,7)]
feeds += [(i,'РИА Новости','https://ria.ru/export/rss2/index.xml') for i in (4,6,7,8)]
feeds += [(7,'Такие дела','https://takiedela.ru/feed/'),(4,'Газета.Ru','https://www.gazeta.ru/export/rss/lenta.xml'),(6,'Газета.Ru','https://www.gazeta.ru/export/rss/lenta.xml')]
patterns=[r'отношени|партн[её]р|психолог|эмоци|любов|семь[яеи]|дружб|брак',r'искусственн.{0,15}интеллект|нейросет|\bИИ\b|робот|технолог|алгоритм|гаджет',r'турис|путешеств|курорт|маршрут|отел|достопримечательност',r'кино|фильм|сериал|театр|музе|акт[её]р|режисс[её]р|выставк|культур',r'необыч|забав|смешн|курь[её]з|удив|рекорд',r'здоров|питани|сон|сна|трениров|фитнес|врач|витамин',r'факт|необыч|истори|природ|животн|традици|загад',r'волонт[её]р|благотвор|помощ|помог|спас|доброволь|пожертв',r'президент|правительств|парламент|дипломат|министр|закон|выбор|переговор|политик|санкци']
patterns[4]=r'необыч|забав|смешн|курь[её]з|рассмеш|юмор|комич|рекорд|неожиданн'
patterns[6]=r'интересн.{0,12}факт|необыч|почему|откуда|традици|происхождени|загад|любопыт|редк.{0,12}явлени'
patterns[7]=r'волонт[её]р|благотвор|доброволь|пожертв|собрал.{0,30}средств|спасли|помогли|приют|добры[ей] дел'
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
   if not re.search(patterns[i],title+' '+desc,re.I): continue
   if re.search(r'реклама|партн[её]рский материал|промокод|спонсорский материал|на правах рекламы|erid:',title+' '+desc,re.I): continue
   if i!=8 and re.search(r'убийств|погиб|теракт|обстрел|военн|криминал|президент|санкци|изнасил|мошенник|катастроф',title,re.I): continue
   u=urlsplit(link); canonical=urlunsplit((u.scheme,u.netloc,u.path,'',''))
   out.append(dict(id='rss-'+hashlib.sha256(canonical.encode()).hexdigest()[:24],source=source,category=C[i],title=title,image=image_of(x,link),summary=summary(x.findtext('description') or x.findtext('{http://purl.org/rss/1.0/modules/content/}encoded')) or 'Подробнее в оригинальной публикации.',url=link,time=dt.strftime('%d.%m.%Y'),published=dt.isoformat()))
  print(f'OK {source} | {C[i]} | {url} | accepted={len(out)}',flush=True); return out
 except Exception as e: print(f'ERROR {source} | {C[i]} | {url} | {e}',flush=True); return []

def main():
 p=Path('news.json'); old=json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
 previous=old.get('archive',[])+old.get('items',[])
