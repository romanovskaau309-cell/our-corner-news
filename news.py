"""Our Corner: RSS/Atom collector. Python 3.9+, standard library only."""
import json, os, re, hashlib, urllib.request, xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit, urlunsplit, urljoin
from zoneinfo import ZoneInfo

QUOTAS = {'Психология':3,'Отношения':2,'Тесты и викторины':7,
 'Медицина и здоровье':4,'Биология':3,'Научные исследования':3,
 'История и биографии':3,'Интересные факты':2,'Юмор и необычные события':2,
 'Кино и сериалы':2,'Культура':1,'Животные и природа':2,'Технологии':1,
 'Космос':1,'Путешествия':1,'Армения':1}
P, R, Q, M, B, S, H, F, U, K, C, N, T, A, V, E = QUOTAS
# source, URL, eligible categories, trusted category (or None).
SOURCES = [
 ('Лайфхакер','https://lifehacker.ru/feed/',(P,R,V,F,Q),None),
 ('Лайфхакер','https://lifehacker.ru/topics/relax/testy/feed/',(Q,),None),
 ('Psychologies','https://www.psychologies.ru/rss/',(P,R,Q,M),None),
 ('PsyJournals','https://psyjournals.ru/rss/news.rss',(P,S,H),P),
 ('PsyJournals: Психология и образование','https://psyjournals.ru/rss/journals/psyedu.rss',(P,S,H),P),
 ('Горящая изба','https://burninghut.ru/feed/',(P,R,K,Q,H,F),None),
 ('Нож','https://knife.media/feed/',(P,C,H,F,S),None),
 ('Кино-Театр.Ру','https://www.kino-teatr.ru/rss/news.xml',(K,),None),
 ('Film.ru','https://www.film.ru/rss.xml',(K,),None),
 ('Hi-Tech Mail','https://hi-tech.mail.ru/rss/all/',(T,S,A,F),None),
 ('Культура.РФ','https://www.culture.ru/rss',(C,H),None),
 ('Афиша Daily','https://daily.afisha.ru/rss/',(K,C,H,F,U),None),
 ('Вокруг света','https://www.vokrugsveta.ru/rss/',(V,N,F,Q,H,M,B,U,E),None),
 ('Моя Планета','https://myplanet.ru/rss',(V,N,F,H,E,U),None),
 ('N + 1','https://nplus1.ru/rss',(S,M,B,H,N,A,P,T),S),
 ('Наука и жизнь','https://www.nkj.ru/rss/iblock_rss_31.xml',(S,B,M,A,N,H,F,Q),S),
 ('Arzamas','https://arzamas.academy/feed_v1/courses.rss',(H,C),None),
 ('Новости-Армения','https://newsarmenia.am/rss/',(E,),None),
 ('NEWS.am','https://news.am/rus/rss/',(E,),None),
 ('РИА Новости','https://ria.ru/export/rss2/tourism/index.xml',(V,),None),
 ('Лента.ру','https://lenta.ru/rss/news/travel/',(V,),None),
]
for slug, cat in [('psy',P),('medicine',M),('biology',B),('history',H),
 ('anthropology',H),('paleontology',B),('astronomy',A),('physics',S),
 ('chemistry',S),('faq',F)]:
 SOURCES.append(('Naked Science',f'https://naked-science.ru/article/{slug}/feed/gn',(cat,),cat))
# Official Elements catalog publishes topic feeds; discover exact links at runtime.
# Extra sources use RSS autodiscovery. If none is advertised, skip (no scraping).
DISCOVER = [
 ('Элементы','https://elementy.ru/rss/',(S,B,M,P,A,H,F),S),
 ('Биомолекула','https://biomolecula.ru/',(B,M,S),None),
 ('МедПортал','https://medportal.ru/',(M,),None),
 ('Купрум','https://cuprum.media/',(M,P),None),
 ('ПостНаука','https://postnauka.ru/',(S,H,B,P,Q,F),None),
 ('Антропогенез','https://antropogenez.ru/',(H,B,S),None),
 ('ТехИнсайдер','https://www.techinsider.ru/',(S,T,A,F,Q,N,U,H),None),
 ('Hi-News','https://hi-news.ru/',(S,T,A,B,M,F),None),
 ('Кот Шрёдингера','https://kot.sh/',(S,B,F,Q),None),
 ('Горький','https://gorky.media/',(H,C),None),
 ('Arzamas','https://arzamas.academy/',(H,C,Q),None),
 ('Дилетант','https://diletant.media/',(H,),None),
 ('Правила жизни','https://www.pravilamag.ru/',(H,C,F,U,Q),None),
 ('ADME','https://adme.media/',(Q,U,F),None),
 ('National Geographic Россия','https://nat-geo.ru/',(N,V,B,H,F),None),
 ('Теории и практики','https://theoryandpractice.ru/',(P,H,C,S),None),
 ('Кинопоиск Медиа','https://www.kinopoisk.ru/media/',(K,H),None),
 ('Psychologies','https://www.psychologies.ru/tests/',(Q,),None),
]

# Public listing pages for new quizzes/tests. We collect only the title and link.
# The page path prefixes keep navigation links and unrelated articles out.
QUIZ_PAGES = [
 # Psychologies links to individual tests through /wellbeing/test-..., not only /tests/.
 ('Psychologies — тесты','https://www.psychologies.ru/tests/',('/tests/','/wellbeing/')),
 ('QuizzClub','https://ru.quizzclub.com/quizzes/','/quizzes/'),
 ('Factologist','https://factologist.ru/challenge','/challenge/'),
 ('Кругозавр','https://krugozavr.ru/all-tests/s/1','/all-tests/'),
]

class QuizPageParser(HTMLParser):
 def __init__(self):
  super().__init__(); self.stack=[]; self.links=[]
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag.lower()=='a':
   self.stack.append({'href':a.get('href',''),'label':a.get('aria-label') or a.get('title') or '', 'parts':[]})
  elif tag.lower()=='img' and self.stack and a.get('alt'):
   self.stack[-1]['parts'].append(a['alt'])
 def handle_data(self,data):
  # Keep text for every open anchor; this also handles nested spans/divs.
  for item in self.stack: item['parts'].append(data)
 def handle_endtag(self,tag):
  if tag.lower()=='a' and self.stack:
   item=self.stack.pop()
   title=clean(item['label'] or ' '.join(item['parts']))
   self.links.append((item['href'],title))
 def handle_startendtag(self,tag,attrs):
  self.handle_starttag(tag,attrs)
  self.handle_endtag(tag)

def get_quiz_page(spec):
 source,url,path_prefixes=spec
 if isinstance(path_prefixes,str): path_prefixes=(path_prefixes,)
 try:
  data,base=fetch(url)
  parser=QuizPageParser(); parser.feed(data.decode('utf-8','replace'))
  found=[]; seen=set()
  host=urlsplit(base).netloc.lower()
  for href,title in parser.links:
   if not href or not title or len(title)<12 or len(title)>180: continue
   full=urljoin(base,href); parts=urlsplit(full)
   if parts.scheme!='https' or parts.netloc.lower()!=host: continue
   if not any(parts.path.startswith(prefix) and parts.path.rstrip('/')!=prefix.rstrip('/') for prefix in path_prefixes): continue
   # Psychologies also publishes tests under /wellbeing/; avoid ordinary articles there.
   if source=='Psychologies — тесты' and not quiz_title(title): continue
   canonical=urlunsplit((parts.scheme,parts.netloc,parts.path,'',''))
   if canonical in seen: continue
   seen.add(canonical)
   if re.search(r'^(?:войти|регистрация|подписаться|след\.?|назад|главная|все тесты|каталог викторин)$',title,re.I): continue
   found.append(dict(
    id='html-'+hashlib.sha256(canonical.encode()).hexdigest()[:24],
    source=source,category=Q,title=title,image='',
    summary=f'Материал найден в актуальном списке тестов сайта «{source}». Дата публикации на странице не указана; откройте источник, чтобы пройти тест.',
    url=canonical,time=NOW.astimezone(MOSCOW).strftime('%d.%m.%Y'),
    published=NOW.isoformat()))
  print(f'QUIZ PAGE {source} | anchors={len(parser.links)} | accepted={len(found)}',flush=True)
  return found
 except Exception as e:
  print(f'QUIZ PAGE ERROR {source} | {e}',flush=True)
  return []

PATTERNS = {
 P:r'психолог|самооцен|эмоци|тревож|привычк|выгорани|мотивац|когнитив|психик|личност|стресс|мышлени',
 R:r'отношени|партн[её]р|любов|свидани|супруг|брак|влюбл|близост|семейн',
 Q:r'викторин|квиз|головолом|\bтест\b|угадайте|проверьте.{0,30}(знани|себя|память|внимательност)|найдите.{0,25}(ошибк|отличи|слов)',
 M:r'медицин|здоров|врач|болезн|лечени|терапи|диагност|пациент|клиническ|иммун|вакцин|сердеч|онколог|лекарств|микробиом|сон\b',
 B:r'биологи|генетик|геном|\bднк\b|\bрнк\b|эволюц|клетк|белок|белк|бактери|микроб|вирус|организм|палеонтолог|ископаем|нейрон|гриб',
 S:r'уч[её]н|исследован|эксперимент|научн|открыти|физик|хими|лаборатор|математик',
 H:r'истори|биограф|археолог|древн|средневек|античн|прошл[оы]|изобретател|родилс|жил[аи]?\b|цивилизац|рукопис|антрополог',
 F:r'интересн.{0,12}факт|необыч|почему|откуда|традици|происхождени|загад|любопыт|удивительн|как устроен',
 U:r'забав|смешн|курь[её]з|юмор|необычн.{0,25}(случа|событи|истори)|рассмеш|улыб',
 K:r'кино|фильм|сериал|акт[её]р|режисс[её]р|мультфильм',
 C:r'музе|выставк|театр|культур|концерт|литератур|фестивал|искусств|художник|писател',
 N:r'животн|птиц|кошк|собак|природ|растени|заповедник|кит|дельфин|насеком|лес|океан',
 T:r'технолог|нейросет|гаджет|смартфон|робот|программирован|искусственн.{0,15}интеллект',
 A:r'космос|астроном|галактик|планет|телескоп|астероид|звезд[аыу]|зв[её]здн|космонавт|марс\b',
 V:r'турис|путешеств|курорт|маршрут|достопримечательност|отдых|национальн.{0,10}парк',
 E:r'армени|армян|ереван|гюмри|дилижан|севан|та[тт]ев',
}
COMPILED={c:re.compile(v,re.I) for c,v in PATTERNS.items()}
POLITICS=r'политик|политическ|геополит|парламент|правительств|депутат|законопроект|дипломат|президент|премьер-министр|министерств|министр\b|избиратель|выборн|выборы\b|референдум|оппозици|кремл[ьяе]|госдум|санкци|нато\b|саммит|митинг|протестн|госбюджет'
ECONOMY=r'экономик|экономическ|инфляц|девальвац|валют|бирж|фондов.{0,10}рын|бюджет|налог|кредит|ипотек|торгов.{0,12}пошлин|\bввп\b|центробанк|финанс|инвестици|банкрот|зарплат|пенси|цен[аы].{0,20}(рост|сниж)|(?:рост|снижени|повышени).{0,20}цен|тариф|рынок|рынка|нефтепровод|газопровод|курс.{0,12}(рубл|доллар|евро)'
GAMES=r'видеоигр|компьютерн.{0,12}игр|мобильн.{0,12}игр|игров.{0,20}(индустри|консол|студи|релиз|приставк|рын|ноутбук|компьютер|процессор|монитор)|гейм(?:ер|плей|дев)|киберспорт|\bsteam\b|playstation|\bxbox\b|nintendo|super mario|\bminecraft\b|\bfortnite\b|\broblox\b|игромани|stopgame|(?:релиз|патч|трейлер).{0,25}игр|игр.{0,20}(релиз|студи|разработчик)|\b(?:gaming|videogames?|esports|gameplay|politics|economy|inflation|election)\b'
NEGATIVE=r'войн|военн|боев.{0,8}действ|обстрел|беспилотник|армия|армии|фронт|оружи|вооруж|мобилизац|теракт|вторжени|оккупац|убийств|изнасил|катастроф|криминал|мошенник|\bсво\b'
ADS=r'\bреклама\b|партн[её]рский материал|промокод|спонсорский материал|на правах рекламы|erid:'
BLOCK=re.compile('|'.join((POLITICS,ECONOMY,GAMES,NEGATIVE,ADS)),re.I)
BAD_CATEGORIES=re.compile(r'^(?:игры|политика|экономика|финансы|бизнес|видеоигры|gaming|politics|economy|games)$',re.I)
NOW=datetime.now(timezone.utc)
MOSCOW=ZoneInfo('Europe/Moscow')
EVERGREEN={Q,H,F,U,C}

def clean(s):
 return ' '.join(re.sub(r'<[^>]*>',' ',unescape(s or '')).split())
def blocked(s): return bool(BLOCK.search(clean(s)))
def allowed(x):
 return x.get('category') in QUOTAS and not blocked(' '.join(str(x.get(k) or '') for k in ('title','summary','url')))
def summary(s):
 s=clean(s); s=re.sub(r'\s*Continue reading.*$','',s,flags=re.I)
 return s if len(s)<=650 else s[:647].rsplit(' ',1)[0]+'…'
def fetch(url):
 req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 OurCornerRSS/2.0','Accept':'application/rss+xml, application/atom+xml, application/xml, text/xml, text/html, */*'})
 with urllib.request.urlopen(req,timeout=18) as r: return r.read(4_000_000),r.geturl()

class FeedLinks(HTMLParser):
 def __init__(self,base,catalog=False):
  super().__init__(); self.base=base; self.catalog=catalog; self.urls=[]
 def handle_starttag(self,tag,attrs):
  a=dict(attrs); href=a.get('href','')
  if not href: return
  is_feed=tag=='link' and 'alternate' in a.get('rel','').lower().split() and a.get('type','').lower() in ('application/rss+xml','application/atom+xml','application/rdf+xml')
  if self.catalog and tag=='a' and re.search(r'/rss/(?:news|articles|pictures|library|children)(?:/|$)',href): is_feed=True
  if is_feed:
   u=urljoin(self.base,href); parts=urlsplit(u)
   if parts.scheme=='https' and u not in self.urls: self.urls.append(u)

def discover(spec):
 source,url,cats,trust=spec
 try:
  data,base=fetch(url); parser=FeedLinks(base,source=='Элементы'); parser.feed(data.decode('utf-8','replace'))
  urls=parser.urls[:12] if source=='Элементы' else parser.urls[:3]
  print(f'DISCOVERY {source}: {len(urls)} feed(s)',flush=True)
  return [(source,u,cats,trust) for u in urls]
 except Exception as e:
  print(f'DISCOVERY ERROR {source}: {e}',flush=True); return []

def tag(e): return e.tag.rsplit('}',1)[-1]
def child(x,*names):
 for n in names:
  for e in x:
   if tag(e)==n and (e.text or '').strip(): return e.text
 return ''
def link_of(x):
 for e in x:
  if tag(e)=='link' and e.get('rel','alternate')=='alternate':
   u=(e.get('href') or e.text or '').strip()
   if u: return u
 return ''
def image_of(x,link):
 for e in x.iter():
  t=tag(e); u=e.get('url','')
  if t in ('thumbnail','content','enclosure') and u and (t=='thumbnail' or e.get('medium')=='image' or e.get('type','').startswith('image/')):
   u=urljoin(link,u)
   if u.startswith('https://'): return u
 return ''
def parse_date(raw):
 try: dt=parsedate_to_datetime(raw)
 except (ValueError,TypeError,OverflowError):
  try: dt=datetime.fromisoformat(raw.replace('Z','+00:00'))
  except (ValueError,TypeError,AttributeError): return None
 if dt is None: return None
 return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
def quiz_title(title):
 # Do not mistake clinical tests or device reviews for entertainment quizzes.
 return bool(COMPILED[Q].search(title)) and not re.search(r'тест.{0,25}(?:крови|на вирус|на вич|на ковид|днк|препарат|лекарств|смартфон|процессор|ноутбук|автомобил|на беременность)',title,re.I)
def classify(title,desc,tags,cats,trust):
 text=' '.join((title,desc,tags))
 if Q in cats and quiz_title(title): return [Q]
 result=[]
 for c in cats:
  if c==Q: continue
  if c==E:
   if COMPILED[E].search(text) and any(COMPILED[k].search(text) for k in (H,C,V,N,F)) and not re.search(r'суд\b|судебн|задержан|арест|полици|чиновник',title,re.I): result.append(c)
  elif COMPILED[c].search(text) or c==trust: result.append(c)
 return result

def parse_feed(data,spec):
 source,url,cats,trust=spec; root=ET.fromstring(data.lstrip()); out=[]
 if tag(root).lower() not in ('rss','feed','rdf'): raise ValueError('Not RSS/Atom')
 for x in root.iter():
  if tag(x) not in ('item','entry'): continue
  link=link_of(x); title=clean(child(x,'title')); raw=child(x,'description','summary','encoded','content'); desc=clean(raw)
  tags=' '.join(clean(e.get('term') or e.text) for e in x if tag(e)=='category')
  if not link.startswith('https://') or not title or not re.search(r'[А-Яа-яЁё]',title): continue
  if any(BAD_CATEGORIES.fullmatch(clean(e.get('term') or e.text)) for e in x if tag(e)=='category'): continue
  if blocked(' '.join((title,desc,tags,urlsplit(link).path))): continue
  dt=parse_date(child(x,'pubDate','published','date','updated'))
  if not dt or dt>NOW+timedelta(hours=1): continue
  u=urlsplit(link); canonical=urlunsplit((u.scheme,u.netloc,u.path,'',''))
  for c in classify(title,desc,tags,cats,trust):
   age=365 if c in EVERGREEN else 14 if c in (P,R,M,B,S,N,E) else 7
   if dt<NOW-timedelta(days=age): continue
   out.append(dict(id='rss-'+hashlib.sha256(canonical.encode()).hexdigest()[:24],source=source,category=c,title=title,image=image_of(x,link),summary=summary(raw) or 'Подробнее в оригинальной публикации.',url=link,time=dt.strftime('%d.%m.%Y'),published=dt.isoformat()))
 return out

def get(spec):
 source,url,_,_=spec
 try:
  data,_=fetch(url); out=parse_feed(data,spec)
  print(f'OK {source} | {url} | candidates={len(out)}',flush=True); return out
 except Exception as e:
  print(f'ERROR {source} | {url} | {e}',flush=True); return []
def norm(x): return re.sub(r'\W+',' ',x['title'].lower().replace('ё','е')).strip()
def same_day(value):
 dt=parse_date(value or ''); return bool(dt and dt.astimezone(MOSCOW).date()==NOW.astimezone(MOSCOW).date())

def select(candidates,current):
 chosen=[]; ids=set(); titles=set(); counts={}; sources={}
 def add(x):
  c=x['category']; t=norm(x)
  if x['id'] in ids or t in titles or counts.get(c,0)>=QUOTAS[c]: return False
  chosen.append(x); ids.add(x['id']); titles.add(t); counts[c]=counts.get(c,0)+1; sources[x['source']]=sources.get(x['source'],0)+1; return True
 # Keep the existing daily selection on a repeat run; fill gaps only.
 for x in current: add(x)
 order=sorted(QUOTAS,key=lambda c:(c!=Q,c!=E,len({x['id'] for x in candidates if x['category']==c})))
 for c in order:
  pool=[x for x in candidates if x['category']==c]
  while counts.get(c,0)<QUOTAS[c]:
   options=[x for x in pool if x['id'] not in ids and norm(x) not in titles]
   if not options: break
   # candidates are already newest first; prefer source diversity.
   add(min(options,key=lambda x:sources.get(x['source'],0)))
 return sorted(chosen,key=lambda x:list(QUOTAS).index(x['category']))

def main():
 print(f'RUN UTC={NOW.isoformat()} | Moscow={NOW.astimezone(MOSCOW).isoformat()}',flush=True)
 p=Path('news.json'); old=json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
 previous=old.get('archive',[])+old.get('items',[])
 force_refresh = os.getenv('FORCE_REFRESH', '').lower() in ('1', 'true', 'yes')
 current=[] if force_refresh else [x for x in old.get('items',[]) if same_day(old.get('updated')) and allowed(x)]
 current_ids={x['id'] for x in current}
 seen={x['id'] for x in previous}-current_ids
 seen_titles={norm(x) for x in previous if x['id'] not in current_ids}
 with ThreadPoolExecutor(max_workers=12) as pool:
  discovered=list(pool.map(discover,DISCOVER))
  specs=list(SOURCES)+[s for group in discovered for s in group]
  # Merge identical source URLs so each feed is downloaded only once.
  merged={}
  for source,url,cats,trust in specs:
   key=(source,url)
   if key in merged:
    _,_,oldcats,oldtrust=merged[key]; cats=tuple(dict.fromkeys(oldcats+cats)); trust=oldtrust or trust
   merged[key]=(source,url,cats,trust)
  groups=list(pool.map(get,merged.values()))
  quiz_groups=list(pool.map(get_quiz_page,QUIZ_PAGES))
 candidates=sorted([x for g in (groups+quiz_groups) for x in g if allowed(x) and x['id'] not in seen and norm(x) not in seen_titles],key=lambda x:(x['published'],x['id']),reverse=True)
 chosen=select(candidates,current)
 for c in QUOTAS: print(f'CATEGORY {c}: {sum(x["category"]==c for x in chosen)}/{QUOTAS[c]}',flush=True)
 if not chosen: raise SystemExit('No matching articles; previous file preserved')
 # Remove disallowed legacy entries from public archive, retaining IDs of allowed entries.
 archive={x['id']:x for x in previous+chosen if allowed(x)}
 result={'updated':NOW.isoformat(),'items':chosen,'archive':list(archive.values())}
 tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(p)
 source_counts={}
 for x in chosen: source_counts[x['source']]=source_counts.get(x['source'],0)+1
 print('SOURCES '+json.dumps(source_counts,ensure_ascii=False,sort_keys=True),flush=True)
 print(f'Selected {len(chosen)} articles; {len(archive)} archived; {len(merged)} feed URLs; {len(QUIZ_PAGES)} quiz pages',flush=True)

if __name__=='__main__': main()
