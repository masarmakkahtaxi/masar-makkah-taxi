"""Render editable CMS content into a checked static site. No runtime server."""
from datetime import date, datetime, timezone
from hashlib import sha256
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlencode, urlsplit
import json
import re
import shutil
import sys

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from markdown_it import MarkdownIt
from markupsafe import Markup

ROOT = Path(__file__).resolve().parents[1]
CONTENT = ROOT / 'content'
OUTPUT = ROOT / 'dist'
STAGING = ROOT / '.build'
SLUG = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
# Fare columns. Each matches a "fare column" choice on a vehicle and a price field on a fare row.
FARE_COLUMNS = ('camry', 'staria', 'yukon', 'hiace', 'coaster')
RESERVED_SLUGS = ('routes', 'contact', '404', 'assets', 'admin', 'fares', 'fleet', 'services', 'blog', 'tours', 'reviews')


def load(path, default=None):
    file = CONTENT / path
    if default is not None and not file.exists():
        return dict(default)
    return json.loads(file.read_text(encoding='utf-8'))


def required(obj, *keys):
    for key in keys:
        if not isinstance(obj.get(key), str) or not obj[key].strip():
            raise ValueError(f'Missing required text field: {key}')


def with_defaults(obj, **defaults):
    """Pages CMS leaves empty optional fields out of the file, so fill them back in."""
    for key, value in defaults.items():
        if obj.get(key) is None:
            obj[key] = value
    return obj


def items(obj, key='items'):
    return [item for item in (obj.get(key) or []) if item]


def check_slug(entry, name):
    if not SLUG.fullmatch(entry['slug']):
        raise ValueError(f'{name}: use a URL slug such as jeddah-airport-transfer')


def collection(name):
    result = []
    for file in sorted((CONTENT / name).glob('*.json')):
        entry = json.loads(file.read_text(encoding='utf-8'))
        required(entry, 'slug', 'title', 'heading', 'seo_title', 'seo_description', 'body')
        check_slug(entry, file.name)
        if entry.get('published', False):
            result.append(entry)
    return result


def blog_posts():
    posts = []
    for file in sorted((CONTENT / 'blog').glob('*.json')):
        post = json.loads(file.read_text(encoding='utf-8'))
        if not post.get('published', False):
            continue
        required(post, 'slug', 'title', 'excerpt', 'date', 'seo_title', 'seo_description', 'body')
        check_slug(post, file.name)
        with_defaults(post, category='', updated='', author='', image='', image_alt='',
                      image_caption='', related_routes=[])
        for key in ('date', 'updated'):
            if post[key]:
                try:
                    post[key + '_text'] = date.fromisoformat(post[key]).strftime('%d %B %Y').lstrip('0')
                except ValueError:
                    raise ValueError(f'{file.name}: {key} must look like 2026-01-31')
        with_defaults(post, updated_text='')
        if post['image'] and not post['image_alt']:
            raise ValueError(f'{file.name}: describe the cover image')
        post['minutes'] = max(1, round(len(post['body'].split()) / 200))
        posts.append(post)
    return sorted(posts, key=lambda p: (p['date'], p['slug']), reverse=True)


markdown = MarkdownIt('commonmark', {'html': False, 'breaks': False})


def render_markdown(text):
    # Each page already has one H1. Body headings start at H2.
    tokens = markdown.parse(str(text or ''))
    for token in tokens:
        if token.type in ('heading_open', 'heading_close') and token.tag == 'h1':
            token.tag = 'h2'
        # Mark links to our own pages, so a page hidden later cannot stop the whole site updating.
        for child in token.children or []:
            if child.type == 'link_open':
                href = child.attrGet('href') or ''
                if href.startswith('/') and not href.startswith('//'):
                    child.attrSet('data-content-link', '1')
    return Markup(markdown.renderer.render(tokens, markdown.options, {}))


CONTENT_LINK = re.compile(r'<a href="(/[^"]*)"( title="[^"]*")? data-content-link="1">(.*?)</a>', re.S)


def resolve_content_links(folder, live, moved):
    """Links typed into page text: follow redirects, and show plain text if the page is gone."""
    for file in folder.rglob('*.html'):
        html = file.read_text(encoding='utf-8')

        def fix(match):
            href, title, inner = match.group(1), match.group(2) or '', match.group(3)
            path = urlsplit(href).path
            page = path if path.endswith('/') else path + '/'
            if page not in live and not (folder / unquote(path.lstrip('/'))).is_file():
                if page not in moved:
                    print('NOTE: link removed because that page is not published:', href)
                    return inner
                href = moved[page]
            return f'<a href="{href}"{title}>{inner}</a>'

        updated = CONTENT_LINK.sub(fix, html)
        if updated != html:
            file.write_text(updated, encoding='utf-8')


env = Environment(loader=FileSystemLoader(ROOT / 'templates'),
                  autoescape=select_autoescape(['html']), undefined=StrictUndefined)
env.filters['markdown'] = render_markdown
env.filters['multiline'] = lambda value: Markup('<br>'.join(escape(x) for x in str(value).splitlines()))


def youtube_id(url):
    url = str(url or '').strip()
    if not url:
        return ''
    parsed = urlsplit(url)
    host = parsed.netloc.lower().removeprefix('www.').removeprefix('m.')
    parts = parsed.path.strip('/').split('/')
    video = ''
    if host == 'youtu.be':
        video = parts[0]
    elif host == 'youtube.com':
        if parts[0] == 'watch':
            video = parse_qs(parsed.query).get('v', [''])[0]
        elif parts[0] in ('shorts', 'embed', 'live') and len(parts) > 1:
            video = parts[1]
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}', video):
        raise ValueError('Video link must be a YouTube address, or left blank')
    return video


def price(value):
    if value in (None, ''):
        return None
    number = float(value)
    if number <= 0:
        return None
    return int(number) if number.is_integer() else round(number, 2)


class PageCheck(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.refs = []
        self.h1 = 0
        self.title = self.description = self.schema = False
        self.canonical = None
        self.json_text = ''

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if 'id' in a:
            if a['id'] in self.ids:
                raise ValueError('Duplicate element ID: ' + a['id'])
            self.ids.add(a['id'])
        if tag == 'h1':
            self.h1 += 1
        if tag == 'title':
            self.title = True
        if tag == 'meta' and a.get('name') == 'description':
            self.description = bool(a.get('content'))
        if tag == 'link' and a.get('rel') == 'canonical':
            self.canonical = a['href']
        if tag == 'img' and 'alt' not in a:
            raise ValueError('An image needs alt text')
        for key in ('href', 'src'):
            if key in a:
                self.refs.append(a[key])
        if tag == 'script' and a.get('type') == 'application/ld+json':
            self.schema = True
            self.json_text = ''

    def handle_data(self, data):
        if self.schema:
            self.json_text += data

    def handle_endtag(self, tag):
        if tag == 'script' and self.schema:
            json.loads(self.json_text)
            self.schema = False


def check_output(folder, domain):
    parsed = {}
    for file in folder.rglob('*.html'):
        parser = PageCheck()
        parser.feed(file.read_text(encoding='utf-8'))
        parsed[file.resolve()] = parser
        if parser.h1 != 1 or not parser.title or not parser.description or not parser.canonical:
            raise ValueError(f'{file}: expected one H1, title, description and canonical URL')
    for file, parser in parsed.items():
        for ref in parser.refs:
            u = urlsplit(ref)
            if u.scheme not in ('', 'http', 'https', 'mailto', 'tel'):
                raise ValueError(f'Unsupported link: {ref}')
            if u.netloc and u.netloc != urlsplit(domain).netloc:
                continue
            if u.scheme in ('mailto', 'tel'):
                continue
            # Canonical /404/ is intentionally not a routable page.
            if u.path == '/404/' and file.name == '404.html':
                continue
            target = (folder / unquote(u.path.lstrip('/'))) if u.path.startswith('/') else file.parent / unquote(u.path)
            if not u.path:
                target = file
            if target.is_dir():
                target /= 'index.html'
            target = target.resolve()
            if not target.is_relative_to(folder.resolve()) or not target.is_file():
                raise ValueError(f'{file.name}: broken local link or image: {ref}')
            if u.fragment and (target not in parsed or unquote(u.fragment) not in parsed[target].ids):
                raise ValueError(f'{file.name}: missing link anchor: {ref}')
    return len(parsed)


def check_faqs(entry):
    entry['faqs'] = items(entry, 'faqs')
    for faq in entry['faqs']:
        required(faq, 'question', 'answer')


MINOR_WORDS = frozenset('a an and as at but by for from in into nor of on or per the to via with'.split())
WORD = re.compile(r"(?<![A-Za-z0-9'’])[A-Za-z][A-Za-z'’]*")
HEADING = re.compile(r'(<(h[1-4])\b[^>]*>)(.*?)(</\2>)', re.S)


def title_case(text):
    """'Popular tours' becomes 'Popular Tours'. It only adds capitals, so names keep their own."""
    def fix(match):
        word = match.group(0)
        if not word.islower() or (word == 'al' and text[match.end():match.end() + 1] == '-'):
            return word
        before = text[:match.start()].rstrip(' \t\r\n\x00')
        in_middle = (re.search(r'[A-Za-z0-9]', before) and not before.endswith(('.', '?', '!', ':', '('))
                     and re.search(r'[A-Za-z0-9]', text[match.end():]))
        if word in MINOR_WORDS and in_middle:
            return word
        return word[0].upper() + word[1:]
    return WORD.sub(fix, text)


def title_headings(html):
    """Apply Title Case to every heading on a finished page."""
    def fix(match):
        parts = re.split(r'(<[^>]+>)', match.group(3))
        words = title_case('\x00'.join(unescape(x) for x in parts[::2])).split('\x00')
        parts[::2] = [escape(x, quote=False) for x in words]
        return match.group(1) + ''.join(parts) + match.group(4)
    return HEADING.sub(fix, html)


def tracking_codes():
    """Analytics and verification codes from the dashboard. A whole pasted tag is accepted too."""
    codes = with_defaults(load('tracking.json', default={}), google_analytics_id='', google_site_verification='',
                          bing_site_verification='', head_code='', body_code='', privacy_note='', cookie_banner=True)
    for key, fallback in (('cookie_message', 'We use cookies to see how visitors use our website so we can improve it. They are only switched on if you accept.'),
                          ('cookie_accept', 'Accept'), ('cookie_decline', 'Decline')):
        codes[key] = str(codes.get(key) or '').strip() or fallback
    value = codes['google_analytics_id'].strip()
    found = re.search(r'\bG-[A-Z0-9]{4,20}\b', value.upper())
    if value and not found:
        raise ValueError('Google Analytics ID should look like G-AB12CD34EF')
    codes['google_analytics_id'] = found.group(0) if found else ''
    for key, name in (('google_site_verification', 'Google Search Console'), ('bing_site_verification', 'Bing')):
        value = codes[key].strip()
        tag = re.search(r'content\s*=\s*["\']([^"\']+)["\']', value)
        value = (tag.group(1) if tag else value).strip()
        if value and not re.fullmatch(r'[A-Za-z0-9_=+/.-]{8,200}', value):
            raise ValueError(f'{name} code: paste the HTML tag, or only the code inside content=""')
        codes[key] = value
    for key in ('head_code', 'body_code'):
        value = codes[key].strip()
        # An unclosed tag would swallow the whole page, so refuse it and keep the last good website.
        for tag in ('script', 'style', 'noscript', 'template'):
            if len(re.findall(rf'<{tag}\b', value, re.I)) != len(re.findall(rf'</{tag}\s*>', value, re.I)):
                raise ValueError(f'Extra code: a <{tag}> tag is not closed. Paste the complete code')
        if value.count('<!--') != value.count('-->'):
            raise ValueError('Extra code: a comment is not closed. Paste the complete code')
        codes[key] = value
    codes['head_always'], codes['head_held'] = split_head(codes['head_code'])
    active = lambda code: bool(re.sub(r'(?s)<!--.*?-->', '', code).strip())
    codes['uses_tools'] = bool(codes['google_analytics_id']) or active(codes['head_held']) or active(codes['body_code'])
    codes['banner'] = bool(codes['cookie_banner']) and codes['uses_tools']
    return codes


def split_head(code):
    """Verification <meta> and <link> tags set no cookies and must stay readable, so only the rest waits."""
    always = []

    def take(match):
        if not match.group('tag'):
            return match.group(0)
        always.append(match.group('tag'))
        return ''
    held = re.sub(r'(?is)<(script|style|noscript|template)\b.*?</\1\s*>|<!--.*?-->|(?P<tag><(?:meta|link)\b[^>]*>)',
                  take, code)
    return '\n'.join(always), held.strip()


def extra_code(tracking):
    """With the banner on, the browser keeps added scripts inside <template> until the visitor accepts."""
    if not tracking['banner']:
        return tracking['head_code'], tracking['body_code']
    head, held, body = tracking['head_always'], tracking['head_held'], tracking['body_code']
    if held:
        head += '\n<template data-after-consent="head">' + held + '</template>'
    if body:
        body = '<template data-after-consent="body">' + body + '</template>'
    return head.strip(), body


def add_extra_code(folder, head, body):
    """Added after the page checks, so another company's snippet is not judged by our own page rules."""
    if not head and not body:
        return
    for file in folder.rglob('*.html'):
        html = file.read_text(encoding='utf-8')
        if head:
            html = html.replace('</head>', head + '\n</head>', 1)
        if body:
            end = html.rfind('</body>')
            html = html[:end] + body + '\n' + html[end:]
        file.write_text(html, encoding='utf-8')


def slugify(text):
    return re.sub(r'[^a-z0-9]+', '-', str(text).lower()).strip('-')


# Button labels and small wording. Editable in the dashboard under "Buttons and small text".
TEXTS = {
    'quote_button': 'Get a quote', 'form_button': 'Request a quote on WhatsApp',
    'form_note': 'We confirm availability and the total fare before your booking.',
    'popular_label': 'Popular requests', 'service_link': 'Ask about this', 'service_more': 'Read more', 'vehicle_button': 'Book this vehicle',
    'vehicle_link': 'View details', 'tour_button': 'Ask about this tour', 'fare_button': 'Get fare',
    'route_link': 'View route', 'route_box_title': 'Your journey, clearly agreed.',
    'route_box_text': 'Share your route and travel date. We will check availability and send your quote on WhatsApp.',
    'route_box_button': 'Request this transfer',
    'route_box_points': ['Pickup location confirmed', 'Vehicle and capacity checked', 'Fare agreed before booking'],
    'extra_places': [],
    'vehicle_note': 'Fare agreed before booking', 'vehicle_fares_heading': 'Fares for this vehicle',
    'review_empty_heading': 'Have you travelled with us?', 'review_empty_text': 'Send us your feedback on WhatsApp.',
    'review_button': 'Share feedback', 'booking_soon': 'WhatsApp booking opens soon',
    'contact_button': 'Enquire on WhatsApp',
    'faq_title': 'Common questions', 'other_routes': 'Other routes', 'tour_link': 'What is included',
    'all_routes': 'See all routes',
}


def load_settings():
    settings = load('settings.json')
    required(settings, 'business_name', 'domain', 'logo', 'social_image')
    with_defaults(settings, extra_navigation=[], redirects=[], show_translate=True, phone_number='',
                  email='', address='', facebook_url='', instagram_url='', tiktok_url='',
                  google_reviews_url='', whatsapp_number='')
    settings['domain'] = settings['domain'].rstrip('/')
    if not re.fullmatch(r'https://[a-z0-9.-]+', settings['domain']):
        raise ValueError('Domain must be a plain https:// domain without a path')
    for key in ('facebook_url', 'instagram_url', 'tiktok_url', 'google_reviews_url'):
        settings[key] = settings[key].strip()
        if settings[key] and not settings[key].startswith('https://'):
            raise ValueError(f'{key} must start with https://, or be left blank')
    settings['phone_number'] = settings['phone_number'].strip()
    if settings['phone_number'] and not re.fullmatch(r'\+?[0-9 ]{8,18}', settings['phone_number']):
        raise ValueError('Phone number may contain only digits, spaces and a leading +')
    settings['phone_link'] = settings['phone_number'].replace(' ', '')
    for item in settings['extra_navigation']:
        required(item, 'label', 'url')
        if not item['url'].startswith('/') or item['url'].startswith('//'):
            raise ValueError('Navigation links must be local paths starting with /')
    return settings


def build():
    settings = load_settings()
    domain = settings['domain']
    phone = re.sub(r'[\s+()-]', '', str(settings['whatsapp_number']))
    if phone and not re.fullmatch(r'9665\d{8}', phone):
        raise ValueError('WhatsApp must be blank or a Saudi mobile number: 9665 followed by 8 digits')

    home = load('home.json')
    for key in ('hero_image', 'comfort_image', 'hero_image_alt', 'comfort_image_alt', 'seo_title', 'seo_description'):
        required(home, key)
    if len(home['steps']) != 3 or len(home['benefits']) != 3:
        raise ValueError('The homepage template uses exactly three steps and benefits')
    texts = with_defaults(load('texts.json', {}), **TEXTS)
    with_defaults(home, popular=[], video_url='', image_note='', comfort_caption='',
                  tours_heading='Popular tours', tours_intro='', video_heading='See our service',
                  services_heading='How we can help', services_intro='',
                  fares_heading='Routes and fares', fares_intro='',
                  fleet_heading='Choose your vehicle', fleet_intro='',
                  gallery_heading='Photos', reviews_heading='What our passengers say')
    faqs = load('faqs.json')
    for item in faqs['items']:
        required(item, 'question', 'answer')

    routes = sorted(collection('routes'), key=lambda r: (r.get('order', 999), r['title']))
    for route in routes:
        required(route, 'image', 'image_alt', 'pickup', 'destination', 'short', 'lead')
        check_faqs(route)
        route['facts'] = items(route, 'facts')
        for fact in route['facts']:
            required(fact, 'label', 'value')
    pages = collection('pages')
    tracking = tracking_codes()
    if tracking['uses_tools']:
        # Keep the privacy policy truthful while these tools are switched on.
        for page in pages:
            if page['slug'] == 'privacy' and tracking['privacy_note'].strip():
                text = page['body'].replace('This site does not include advertising trackers. ', '')
                note = tracking['privacy_note'].strip()
                if tracking['banner']:
                    note += (f"\n\nThese tools stay switched off until you choose {tracking['cookie_accept']} on the "
                             'cookie message. Your choice is saved in your browser, and you can change it at any time '
                             'with Cookie settings at the bottom of any page.')
                section = '## Analytics and other tools\n\n' + note + '\n\n'
                marker = '## Changes to this notice'
                page['body'] = (text.replace(marker, section + marker, 1) if marker in text
                                else text + '\n\n' + section)
    posts = blog_posts()

    services = load('services.json')
    services['items'] = items(services)
    for item in services['items']:
        required(item, 'title', 'text')
        with_defaults(item, icon='car', slug='', heading='', body='', seo_title='', seo_description='',
                      image='', image_alt='', page_link='')
        check_faqs(item)
        item['slug'] = slugify(item['slug'] or item['title'])
        item['has_page'] = bool(item['body'] and item['slug'])
        item['anchor'] = 'service-' + slugify(item['title'])

    fleet = load('fleet.json')
    fleet['items'] = [v for v in items(fleet) if v.get('published', True)]
    for vehicle in fleet['items']:
        required(vehicle, 'name', 'type')
        with_defaults(vehicle, image='', art='sedan', passengers='', bags='', description='', fare_column='', slug='', body='')
        check_faqs(vehicle)
        vehicle['slug'] = slugify(vehicle['slug'] or vehicle['name'])
        if not vehicle['slug']:
            raise ValueError('Each vehicle needs a name in English letters')

    fares = load('fares.json')
    with_defaults(fares, note='', show_on_home=True)
    fare_columns = []
    for key in FARE_COLUMNS:
        vehicle = next((v for v in fleet['items'] if v['fare_column'] == key), None)
        if vehicle:
            fare_columns.append({'key': key, 'name': vehicle['name'], 'passengers': vehicle['passengers']})
    fare_rows = []
    for row in items(fares, 'rows'):
        required(row, 'route')
        cells = [{'vehicle': c['name'], 'price': price(row.get('price_' + c['key']))} for c in fare_columns]
        fare_rows.append({'route': row['route'], 'cells': cells})
    has_prices = any(cell['price'] for row in fare_rows for cell in row['cells'])

    gallery = load('gallery.json', {'items': []})
    gallery['items'] = [with_defaults(g, caption='', alt='') for g in items(gallery) if g.get('image')]
    reviews = load('reviews.json', {'items': []})
    reviews['items'] = items(reviews)
    with_defaults(reviews, title='Reviews', heading='Passenger reviews',
                  lead='Feedback from people who have travelled with us.',
                  seo_title='Reviews | ' + settings['business_name'],
                  seo_description='Passenger reviews of ' + settings['business_name'] + '.')
    for review in reviews['items']:
        required(review, 'name', 'text')
        with_defaults(review, source='', stars=0)
        review['stars'] = max(0, min(5, int(review['stars'] or 0)))

    tours = load('tours.json', {'items': []})
    tours['items'] = items(tours)
    for tour in tours['items']:
        required(tour, 'title', 'text')
        with_defaults(tour, image='', image_alt='', slug='', body='', seo_title='', seo_description='')
        check_faqs(tour)
        tour['slug'] = slugify(tour['slug'] or tour['title'])
        tour['has_page'] = bool(tour['body'] and tour['slug'])

    blog = with_defaults(load('blog-settings.json', {}),
                         heading='Travel guides', intro='Practical help for planning your journey.',
                         seo_title='Travel guides | ' + settings['business_name'],
                         seo_description='Practical guides for planning private transfers in Saudi Arabia.',
                         empty_heading='Guides are on the way',
                         empty_text='In the meantime, send us your journey details.')

    locations = list(dict.fromkeys(
        ['Jeddah Airport', 'Makkah hotel', 'Madinah hotel', 'Madinah Airport', 'Jeddah city']
        + [x for r in routes for x in (r['pickup'], r['destination'])]
        + ['Makkah Ziyarat', 'Madinah Ziyarat', 'Taif'] + texts['extra_places'] + ['Other location']))

    asset_version = sha256(b''.join((ROOT / 'public/assets' / name).read_bytes()
                                    for name in ('style.css', 'app.js'))).hexdigest()[:10]

    config_js = ('window.MASAR_CONFIG = Object.freeze('
                 + json.dumps({'whatsappNumber': phone, 'businessName': settings['business_name']}) + ');\n')
    config_version = sha256(config_js.encode('utf-8')).hexdigest()[:10]
    phone_display = f'+{phone[:3]} {phone[3:5]} {phone[5:8]} {phone[8:]}' if phone else ''

    if STAGING.exists():
        shutil.rmtree(STAGING)
    shutil.copytree(ROOT / 'public', STAGING)

    # Page and card names are used as headings, so capitalise them the same way in menus too.
    for entry in routes + services['items'] + tours['items'] + posts + pages:
        entry['title'] = title_case(entry['title'])

    # Where each service card leads: its own page, or an existing page named in "page_link".
    known = ({'/routes/', '/fleet/', '/tours/', '/fares/', '/contact/', '/blog/'}
             | {'/routes/' + x['slug'] + '/' for x in routes} | {'/fleet/' + x['slug'] + '/' for x in fleet['items']}
             | {'/tours/' + x['slug'] + '/' for x in tours['items'] if x['has_page']}
             | {'/blog/' + x['slug'] + '/' for x in posts} | {'/' + x['slug'] + '/' for x in pages})
    for item in services['items']:
        item['url'] = ('/services/' + item['slug'] + '/' if item['has_page']
                       else item['page_link'] if item['page_link'] in known else '')
        item['menu_url'] = item['url'] or '/services/#' + item['anchor']

    paths = []
    hidden = set()
    lastmod = {}
    context = {
        'tracking': tracking, 'texts': texts, 'tours': tours, 'settings': settings, 'home': home, 'faqs': faqs, 'routes': routes, 'services': services,
        'fleet': fleet, 'fares': fares, 'fare_rows': fare_rows, 'fare_columns': fare_columns,
        'has_prices': has_prices, 'gallery': gallery, 'reviews': reviews, 'blog': blog, 'posts': posts,
        'locations': locations, 'video_id': youtube_id(home['video_url']),
        'asset_version': asset_version, 'config_version': config_version, 'phone_display': phone_display,
        'year': datetime.now(timezone.utc).year,
    }
    org_id = domain + '/#organization'
    org = {'@context': 'https://schema.org', '@type': 'Organization', '@id': org_id,
           'name': settings['business_name'], 'url': domain + '/', 'logo': domain + settings['logo'],
           'areaServed': [{'@type': 'City', 'name': n} for n in ('Jeddah', 'Makkah', 'Madinah', 'Taif')]}
    if phone:
        org['contactPoint'] = {'@type': 'ContactPoint', 'contactType': 'reservations',
                               'telephone': '+' + phone, 'areaServed': 'SA'}
    socials = [settings[k] for k in ('facebook_url', 'instagram_url', 'tiktok_url') if settings[k]]
    if socials:
        org['sameAs'] = socials

    def faq_schema(entries):
        return {'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [
            {'@type': 'Question', 'name': f['question'],
             'acceptedAnswer': {'@type': 'Answer',
                                'text': str(render_markdown(f['answer'])).replace(' data-content-link="1"', '')}}
            for f in entries]}

    def service_schema(name, path, description):
        return {'@context': 'https://schema.org', '@type': 'Service', 'name': name,
                'serviceType': 'Private taxi transfer', 'description': description, 'url': domain + path,
                'provider': {'@id': org_id}, 'areaServed': {'@type': 'Country', 'name': 'Saudi Arabia'}}

    def write(path, title, description, template, data=None, quote=None, noindex=False, schema=None,
              filename=None, parent=None):
        required({'title': title, 'description': description}, 'title', 'description')
        if path in paths:
            raise ValueError('Duplicate page URL: ' + path)
        paths.append(path)
        ctx = {**context, 'data': data, 'quote': quote, 'path': path}
        content = env.get_template(template).render(**ctx)
        extra = [schema] if schema else []
        if path == '/':
            extra.append({'@context': 'https://schema.org', '@type': 'WebSite', 'url': domain + '/',
                          'name': settings['business_name'], 'publisher': {'@id': org_id}})
            extra.append(faq_schema(faqs['items']))
        elif data:
            if data.get('faqs'):
                extra.append(faq_schema(data['faqs']))
            trail = [('Home', '/')] + ([parent] if parent else [])
            trail.append((data.get('title') or data.get('name') or data.get('heading'), path))
            extra.append({'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
                {'@type': 'ListItem', 'position': i, 'name': name, 'item': domain + url}
                for i, (name, url) in enumerate(trail, 1)]})
        html = env.get_template('base.html').render(
            **ctx, content=content, title=title, description=description, schema=[org] + extra,
            noindex=noindex, og_image=(data or {}).get('image') or settings['social_image'])
        dest = STAGING / (filename or (path.strip('/') + '/index.html' if path != '/' else 'index.html'))
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(title_headings(html), encoding='utf-8')
        if noindex:
            hidden.add(path)

    write('/', home['seo_title'], home['seo_description'], 'home.html')
    for name, template in (('routes', 'routes.html'), ('contact', 'contact.html'), ('fares', 'fares.html'),
                           ('fleet', 'fleet.html'), ('services', 'services.html')):
        data = load(name + '.json')
        required(data, 'heading', 'lead')
        with_defaults(data, title=name.title(), body='')
        check_faqs(data)
        write('/' + name + '/', data['seo_title'], data['seo_description'], template, data)
    required(tours, 'heading', 'lead', 'seo_title', 'seo_description')
    with_defaults(tours, title='Tours', body='')
    check_faqs(tours)
    write('/tours/', tours['seo_title'], tours['seo_description'], 'tours.html', tours)
    write('/reviews/', reviews['seo_title'], reviews['seo_description'], 'reviews.html', reviews,
          noindex=not reviews['items'])
    for vehicle in fleet['items']:
        path = '/fleet/' + vehicle['slug'] + '/'
        summary = (vehicle['name'] + ' with driver for private Umrah and airport transfers in Makkah, Madinah '
                   'and Jeddah. Capacity, luggage and how to book.')
        write(path, vehicle['name'] + ' with Driver | ' + settings['business_name'], summary, 'vehicle.html',
              vehicle, schema=service_schema(vehicle['name'] + ' with driver', path, summary),
              parent=('Vehicles', '/fleet/'))
    for tour in tours['items']:
        if tour['has_page']:
            path = '/tours/' + tour['slug'] + '/'
            summary = tour['seo_description'] or tour['text']
            write(path, tour['seo_title'] or tour['title'] + ' | ' + settings['business_name'], summary,
                  'tour.html', tour, schema=service_schema(tour['title'], path, summary),
                  parent=('Tours', '/tours/'))
    for item in services['items']:
        if item['has_page']:
            path = '/services/' + item['slug'] + '/'
            summary = item['seo_description'] or item['text']
            write(path, item['seo_title'] or item['title'] + ' | ' + settings['business_name'], summary,
                  'service.html', item, schema=service_schema(item['title'], path, summary),
                  parent=('Services', '/services/'))
    for route in routes:
        path = '/routes/' + route['slug'] + '/'
        quote = '/?' + urlencode({'pickup': route['pickup'], 'destination': route['destination']}) + '#quote'
        write(path, route['seo_title'], route['seo_description'], 'route.html', route, quote,
              schema=service_schema(route['title'] + ' private taxi', path, route['seo_description']),
              parent=('Routes', '/routes/'))
    write('/blog/', blog['seo_title'], blog['seo_description'], 'blog.html', blog, noindex=not posts)
    for post in posts:
        path = '/blog/' + post['slug'] + '/'
        post['related'] = [r for r in routes if r['slug'] in (post['related_routes'] or [])]
        article = {'@context': 'https://schema.org', '@type': 'BlogPosting', 'headline': post['title'],
                   'datePublished': post['date'], 'dateModified': post['updated'] or post['date'],
                   'author': {'@type': 'Person' if post['author'] else 'Organization',
                              'name': post['author'] or settings['business_name']},
                   'url': domain + path}
        if post['image']:
            article['image'] = domain + post['image']
        lastmod[path] = post['updated'] or post['date']
        write(path, post['seo_title'], post['seo_description'], 'post.html', post, schema=article,
              parent=('Travel guides', '/blog/'))
    for data in pages:
        if data['slug'] in RESERVED_SLUGS:
            raise ValueError('Reserved page slug: ' + data['slug'])
        write('/' + data['slug'] + '/', data['seo_title'], data['seo_description'], 'page.html', data)
    write('/404/', 'Page not found | ' + settings['business_name'],
          'Find your way back to ' + settings['business_name'] + '.', '404.html', noindex=True,
          filename='404.html')
    paths.remove('/404/')

    (STAGING / 'config.js').write_text(config_js, encoding='utf-8')

    # A plain-text summary some AI tools read. Google Search ignores it.
    def listing(heading, entries):
        return ''.join(['\n## ' + heading + '\n\n'] + [f'- [{name}]({domain}{url}): {text}\n'
                                                       for name, url, text in entries]) if entries else ''

    llms = ['# ' + settings['business_name'] + '\n\n> ' + home['seo_description'] + '\n\n'
            'Private, pre-booked taxi transfers in Saudi Arabia: Jeddah, Makkah, Madinah and Taif. '
            'The fare is agreed in writing before a booking; sending an enquiry does not confirm it.'
            + (' Book on WhatsApp: ' + phone_display + '.' if phone else '') + '\n',
            listing('Routes', [(r['title'], '/routes/' + r['slug'] + '/', r['seo_description']) for r in routes]),
            listing('Services', [(x['title'], '/services/' + x['slug'] + '/', x['text'])
                                 for x in services['items'] if x['has_page']]),
            listing('Vehicles', [(v['name'], '/fleet/' + v['slug'] + '/', ', '.join(
                x for x in (v['type'], v['passengers'] and v['passengers'] + ' passengers') if x)) for v in fleet['items']]),
            listing('Tours', [(x['title'], '/tours/' + x['slug'] + '/', x['text']) for x in tours['items'] if x['has_page']]),
            listing('Travel guides', [(x['title'], '/blog/' + x['slug'] + '/', x['excerpt']) for x in posts]),
            listing('Information', [('Fares', '/fares/', fares.get('seo_description', '')),
                                    ('Contact', '/contact/', 'How to reach us.')])]
    (STAGING / 'llms.txt').write_text(''.join(llms), encoding='utf-8')
    (STAGING / 'robots.txt').write_text(
        'User-agent: *\nAllow: /\nSitemap: ' + domain + '/sitemap.xml\n', encoding='utf-8')
    urls = ''.join(
        '<url><loc>' + escape(domain + p) + '</loc>'
        + ('<lastmod>' + lastmod[p] + '</lastmod>' if p in lastmod else '') + '</url>'
        for p in paths if p not in hidden)
    (STAGING / 'sitemap.xml').write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + urls + '</urlset>\n', encoding='utf-8')

    redirects = ['https://www.' + urlsplit(domain).netloc + '/* ' + domain + '/:splat 301']
    sources = set()
    moved = {}
    for r in settings['redirects']:
        source, target = r['from'], r['to']
        if (not re.fullmatch(r'/(?:[a-z0-9-]+/)+', source) or source in paths or source in sources
                or target not in paths):
            raise ValueError('Redirect needs a unique retired path and an existing live destination')
        sources.add(source)
        moved[source] = target
        redirects.append(source + ' ' + target + ' 301')
    for old_path in load('protected-urls.json'):
        if old_path not in paths and old_path not in sources:
            raise ValueError('Existing published URL removed without a redirect: ' + old_path)
    (STAGING / '_redirects').write_text('\n'.join(redirects) + '\n', encoding='utf-8')

    resolve_content_links(STAGING, set(paths) | {'/404/'}, moved)
    count = check_output(STAGING, domain)
    add_extra_code(STAGING, *extra_code(tracking))
    if OUTPUT.exists():
        shutil.rmtree(OUTPUT)
    STAGING.rename(OUTPUT)
    print(f'PASS: built {len(paths)} pages plus 404; checked {count} HTML files, local links, images, '
          'metadata and structured data.')


if __name__ == '__main__':
    try:
        build()
    except (ValueError, KeyError, TypeError) as error:
        print('Build stopped:', error, file=sys.stderr)
        sys.exit(1)
