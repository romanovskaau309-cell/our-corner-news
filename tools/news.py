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
 p=Path('news.json'); old=json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
 previous=old.get('archive',[])+old.get('items',[])
 # In GitHub Actions, FORCE_REFRESH=1 requests a completely new daily selection.
 # Existing articles remain in the archive and are excluded from the new selection.
 force_refresh = os.getenv('FORCE_REFRESH', '').strip().lower() in ('1', 'true', 'yes')
 current=[] if force_refresh else [
  x for x in old.get('items',[])
  if same_day(old.get('updated')) and allowed(x)
 ]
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
 candidates=sorted([x for g in groups for x in g if allowed(x) and x['id'] not in seen and norm(x) not in seen_titles],key=lambda x:(x['published'],x['id']),reverse=True)
 chosen=select(candidates,current)
 for c in QUOTAS: print(f'CATEGORY {c}: {sum(x["category"]==c for x in chosen)}/{QUOTAS[c]}',flush=True)
 if not chosen: raise SystemExit('No matching articles; previous file preserved')
 # Remove disallowed legacy entries from public archive, retaining IDs of allowed entries.
 archive={x['id']:x for x in previous+chosen if allowed(x)}
 result={'updated':NOW.isoformat(),'items':chosen,'archive':list(archive.values())}
 tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(p)
 print(f'Selected {len(chosen)} articles; {len(archive)} archived; {len(merged)} feed URLs',flush=True)

if __name__=='__main__': main()
