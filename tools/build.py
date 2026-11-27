"""Render editable CMS content into a checked static site. No runtime server."""
from pathlib import Path
from datetime import datetime, timezone
from html import escape
from urllib.parse import urlencode, urlsplit, unquote
from html.parser import HTMLParser
import json,re,shutil,sys
from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from markupsafe import Markup
from markdown_it import MarkdownIt

ROOT=Path(__file__).resolve().parents[1]
CONTENT=ROOT/'content'
OUTPUT=ROOT/'dist'
STAGING=ROOT/'.build'
def load(path):
 return json.loads((CONTENT/path).read_text(encoding='utf-8'))
def required(obj,*keys):
 for key in keys:
  if not isinstance(obj.get(key),str) or not obj[key].strip():
   raise ValueError(f'Missing required text field: {key}')
def collection(name):
 result=[]
 for file in sorted((CONTENT/name).glob('*.json')):
  entry=json.loads(file.read_text(encoding='utf-8'))
  required(entry,'slug','title','heading','seo_title','seo_description','body')
  if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',entry['slug']):
   raise ValueError(f'{file.name}: use a URL slug such as jeddah-airport-transfer')
  if entry.get('published',False):result.append(entry)
 return result

markdown=MarkdownIt('commonmark',{'html':False,'breaks':False})
def render_markdown(text):
 # Each page already has one H1. Body headings start at H2.
 tokens=markdown.parse(str(text or ''))
 for token in tokens:
  if token.type in ('heading_open','heading_close') and token.tag=='h1':token.tag='h2'
 return Markup(markdown.renderer.render(tokens,markdown.options,{}))
env=Environment(loader=FileSystemLoader(ROOT/'templates'),autoescape=select_autoescape(['html']),undefined=StrictUndefined)
env.filters['markdown']=render_markdown
env.filters['multiline']=lambda value:Markup('<br>'.join(escape(x) for x in str(value).splitlines()))

class PageCheck(HTMLParser):
 def __init__(self):
  super().__init__();self.ids=set();self.refs=[];self.h1=0;self.title=False;self.description=False;self.canonical=None;self.schema=False;self.json_text=''
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if 'id' in a:
   if a['id'] in self.ids:raise ValueError('Duplicate element ID: '+a['id'])
   self.ids.add(a['id'])
  if tag=='h1':self.h1+=1
  if tag=='title':self.title=True
  if tag=='meta' and a.get('name')=='description':self.description=bool(a.get('content'))
  if tag=='link' and a.get('rel')=='canonical':self.canonical=a['href']
  if tag=='img' and 'alt' not in a:raise ValueError('An image needs alt text')
  for key in ('href','src'):
   if key in a:self.refs.append(a[key])
  if tag=='script' and a.get('type')=='application/ld+json':self.schema=True;self.json_text=''
 def handle_data(self,data):
  if self.schema:self.json_text+=data
 def handle_endtag(self,tag):
  if tag=='script' and self.schema:json.loads(self.json_text);self.schema=False

def check_output(folder,domain):
 parsed={}
 for file in folder.rglob('*.html'):
  parser=PageCheck();parser.feed(file.read_text());parsed[file.resolve()]=parser
  if parser.h1!=1 or not parser.title or not parser.description or not parser.canonical:
   raise ValueError(f'{file}: expected one H1, title, description and canonical URL')
 for file,parser in parsed.items():
  for ref in parser.refs:
   u=urlsplit(ref)
   if u.scheme not in ('','http','https','mailto','tel'):raise ValueError(f'Unsupported link: {ref}')
   if u.netloc and u.netloc!=urlsplit(domain).netloc:continue
   if u.scheme in ('mailto','tel'):continue
   # Canonical /404/ is intentionally not a routable page.
   if u.path=='/404/' and file.name=='404.html':continue
   target=(folder/unquote(u.path.lstrip('/'))) if u.path.startswith('/') else file.parent/unquote(u.path)
   if not u.path:target=file
   if target.is_dir():target/='index.html'
   target=target.resolve()
   if not target.is_relative_to(folder.resolve()) or not target.is_file():
    raise ValueError(f'{file.name}: broken local link or image: {ref}')
   if u.fragment and (target not in parsed or unquote(u.fragment) not in parsed[target].ids):
    raise ValueError(f'{file.name}: missing link anchor: {ref}')
 return len(parsed)

def build():
 settings=load('settings.json');home=load('home.json');faqs=load('faqs.json')
 # Pages CMS omits optional fields when the editor leaves them empty.
 settings.setdefault('extra_navigation', [])
 settings.setdefault('redirects', [])
 required(settings,'business_name','domain','logo','social_image')
 domain=settings['domain'].rstrip('/');settings['domain']=domain
 if not re.fullmatch(r'https://[a-z0-9.-]+',domain):raise ValueError('Domain must be a plain https:// domain without a path')
 phone=re.sub(r'[\s+()-]','',str(settings.get('whatsapp_number') or ''))
 if phone and not re.fullmatch(r'9665\d{8}',phone):raise ValueError('WhatsApp must be blank or a Saudi mobile number: 9665 followed by 8 digits')
 routes=sorted(collection('routes'),key=lambda r:(r.get('order',999),r['title']))
 pages=collection('pages')
 for route in routes:required(route,'image','image_alt','pickup','destination','short','lead')
 for key in ('hero_image','comfort_image','hero_image_alt','comfort_image_alt','seo_title','seo_description'):required(home,key)
 if len(home['steps'])!=3 or len(home['benefits'])!=3:raise ValueError('The homepage template uses exactly three steps and benefits')
 for item in faqs['items']:required(item,'question','answer')
 for item in settings['extra_navigation']:
  required(item,'label','url')
  if not item['url'].startswith('/') or item['url'].startswith('//'):raise ValueError('Navigation links must be local paths starting with /')
 if STAGING.exists():shutil.rmtree(STAGING)
 shutil.copytree(ROOT/'public',STAGING)
 paths=[]
 context={'settings':settings,'home':home,'faqs':faqs,'routes':routes,'year':datetime.now(timezone.utc).year,'quote':None}
 org={'@context':'https://schema.org','@type':'Organization','name':settings['business_name'],'url':domain,'logo':domain+settings['logo']}
 def write(path,title,description,template,data=None,quote=None,noindex=False):
  required({'title':title,'description':description},'title','description')
  if path in paths:raise ValueError('Duplicate page URL: '+path)
  paths.append(path)
  ctx={**context,'data':data,'quote':quote}
  content=env.get_template(template).render(**ctx)
  schema=org
  if template=='route.html':
   schema=[org,{'@context':'https://schema.org','@type':'Service','name':data['title']+' private taxi transfer','provider':{'@type':'Organization','name':settings['business_name'],'url':domain},'areaServed':{'@type':'Country','name':'Saudi Arabia'},'url':domain+path}]
  html=env.get_template('base.html').render(**ctx,content=content,title=title,description=description,path=path,schema=schema,noindex=noindex)
  dest=STAGING/('404.html' if noindex else path.strip('/')+'/index.html' if path!='/' else 'index.html')
  dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(html,encoding='utf-8')
 write('/',home['seo_title'],home['seo_description'],'home.html')
 for name in ('routes','contact'):
  data=load(name+'.json');write('/'+name+'/',data['seo_title'],data['seo_description'],name+'.html',data)
 for route in routes:
  quote='/?'+urlencode({'pickup':route['pickup'],'destination':route['destination']})+'#quote'
  write('/routes/'+route['slug']+'/',route['seo_title'],route['seo_description'],'route.html',route,quote)
 for data in pages:
  if data['slug'] in ('routes','contact','404','assets','admin'):raise ValueError('Reserved page slug: '+data['slug'])
  write('/'+data['slug']+'/',data['seo_title'],data['seo_description'],'page.html',data)
 write('/404/','Page not found | '+settings['business_name'],'Find your way back to '+settings['business_name']+'.','404.html',noindex=True)
 paths.remove('/404/')
 (STAGING/'config.js').write_text('window.MASAR_CONFIG = Object.freeze('+json.dumps({'whatsappNumber':phone,'businessName':settings['business_name']})+');\n')
 # Extend the quote form with new route locations instead of losing route prefill.
 locations=list(dict.fromkeys(x for r in routes for x in (r['pickup'],r['destination'])))
 index=(STAGING/'index.html').read_text()
 for field in ('pickup','destination'):
  pattern=r'(<select\b[^>]*\bname="'+field+r'"[^>]*>)(.*?)(</select>)'
  def options(match):
   current=match[2];extra=''.join('<option>'+escape(x)+'</option>' for x in locations if '>'+escape(x)+'</option>' not in current)
   return match[1]+current+extra+match[3]
  index=re.sub(pattern,options,index,flags=re.S)
 (STAGING/'index.html').write_text(index)
 (STAGING/'robots.txt').write_text('User-agent: *\nAllow: /\nSitemap: '+domain+'/sitemap.xml\n')
 (STAGING/'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+''.join('<url><loc>'+escape(domain+p)+'</loc></url>' for p in paths)+'</urlset>\n')
 redirects=['https://www.'+urlsplit(domain).netloc+'/* '+domain+'/:splat 301']
 sources=set()
 for r in settings['redirects']:
  source=r['from'];target=r['to']
  if not re.fullmatch(r'/(?:[a-z0-9-]+/)+',source) or source in paths or source in sources or target not in paths:
   raise ValueError('Redirect needs a unique retired path and an existing live destination')
  sources.add(source);redirects.append(source+' '+target+' 301')
 for old_path in load('protected-urls.json'):
  if old_path not in paths and old_path not in sources:
   raise ValueError('Existing published URL removed without a redirect: '+old_path)
 (STAGING/'_redirects').write_text('\n'.join(redirects)+'\n')
 count=check_output(STAGING,domain)
 if OUTPUT.exists():shutil.rmtree(OUTPUT)
 STAGING.rename(OUTPUT)
 print(f'PASS: built {len(paths)} pages plus 404; checked {count} HTML files, local links, images, metadata and structured data.')

if __name__=='__main__':
 try:build()
 except (ValueError,KeyError,TypeError) as error:
  print('Build stopped:',error,file=sys.stderr);sys.exit(1)
