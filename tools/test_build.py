"""Exercise real CMS edits against a disposable copy of the repository."""
from pathlib import Path
import json,re,shutil,subprocess,sys,tempfile,unittest
ROOT=Path(__file__).resolve().parents[1]

class ContentPublishingTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.repo=Path(self.temp.name)/'site'
  shutil.copytree(ROOT,self.repo,ignore=shutil.ignore_patterns('dist','.build','.git','__pycache__','.openai'))
 def tearDown(self):self.temp.cleanup()
 def edit(self,name,**values):
  file=self.repo/'content'/name;data=json.loads(file.read_text());data.update(values);file.write_text(json.dumps(data))
 def build(self,success=True):
  result=subprocess.run([sys.executable,str(self.repo/'tools/build.py')],capture_output=True,text=True)
  self.assertEqual(result.returncode,0 if success else 1,result.stdout+result.stderr)
  return result
 def output(self,name='index.html'):return (self.repo/'dist'/name).read_text()
 def test_existing_urls_and_escaped_edits(self):
  self.edit('home.json',heading='Travel <safely> & comfortably',seo_title='A "quoted" title <safe>')
  self.edit('settings.json',whatsapp_number='')
  self.build();html=self.output()
  self.assertIn('Travel &lt;Safely&gt; &amp; Comfortably',html)
  self.assertIn('<title>A &#34;quoted&#34; title &lt;safe&gt;</title>',html)
  for path in json.loads((self.repo/'content/protected-urls.json').read_text()):
   self.assertTrue((self.repo/'dist'/path.strip('/')/'index.html').exists())
  self.assertIn('"whatsappNumber": ""',self.output('config.js'))
 def test_number_and_failed_build_preserves_output(self):
  self.edit('settings.json',whatsapp_number='966500000000');self.build()
  self.assertIn('966500000000',self.output('config.js'))
  previous=self.output('config.js')
  self.edit('settings.json',whatsapp_number='123');self.build(False)
  self.assertEqual(self.output('config.js'),previous)
 def test_new_page_navigation_markdown_and_draft_cleanup(self):
  item={'slug':'travel-tips','title':'Travel tips','heading':'Before you fly','lead':'Prepare for arrival.','seo_title':'Travel tips | Masar Makkah Taxi','seo_description':'Practical transfer preparation.','published':True,'show_cta':True,'body':'## Bring your details\n\n**Flight number** and hotel name.\n\n[Contact us](/contact/)\n\n<script>alert(1)</script>'}
  file=self.repo/'content/pages/travel-tips.json';file.write_text(json.dumps(item))
  self.edit('settings.json',extra_navigation=[{'label':'Travel tips','url':'/travel-tips/'}]);self.build()
  self.assertIn('/travel-tips/',self.output('sitemap.xml'))
  self.assertIn('<strong>Flight number</strong>',self.output('travel-tips/index.html'))
  self.assertNotIn('<script>alert(1)</script>',self.output('travel-tips/index.html'))
  self.edit('settings.json',extra_navigation=[]);self.edit('pages/travel-tips.json',published=False);self.build()
  self.assertFalse((self.repo/'dist/travel-tips').exists())
 def test_new_route_and_location_prefill(self):
  data=json.loads((self.repo/'content/routes/makkah-to-madinah.json').read_text());data.update(slug='taif-to-makkah',title='Taif to Makkah',heading='Taif to Makkah Taxi',pickup='Taif hotel',destination='Makkah hotel')
  (self.repo/'content/routes/taif-to-makkah.json').write_text(json.dumps(data));self.build()
  self.assertIn('<option value="Taif hotel">Taif hotel</option>',self.output())
  self.assertIn('/routes/taif-to-makkah/',self.output('routes/index.html'))
  self.assertIn('pickup=Taif+hotel',self.output('routes/taif-to-makkah/index.html'))
 def test_broken_image_and_path_conflict_block_publication(self):
  self.edit('home.json',hero_image='/assets/missing.webp');self.build(False)
  self.edit('home.json',hero_image='/assets/hero.webp');self.edit('pages/about.json',slug='contact');self.build(False)
 def test_existing_route_requires_redirect_if_moved(self):
  self.edit('routes/makkah-to-madinah.json',slug='makkah-madinah-transfer');self.build(False)
  self.edit('settings.json',redirects=[{'from':'/routes/makkah-to-madinah/','to':'/routes/makkah-madinah-transfer/'}]);self.build()
  self.assertIn('/routes/makkah-to-madinah/ /routes/makkah-madinah-transfer/ 301',self.output('_redirects'))

 def test_fares_show_ask_until_a_price_is_entered(self):
  self.edit('fares.json',rows=[{'route':'Makkah to Madinah'}])
  self.build();self.assertIn('Get fare',self.output('fares/index.html'))
  self.assertNotIn('data-sar',self.output('fares/index.html'))
  self.edit('fares.json',rows=[{'route':'Makkah to Madinah','price_camry':350}]);self.build()
  html=self.output('fares/index.html')
  self.assertIn('data-sar="350"',html);self.assertIn('>Ask</a>',html)
 def test_optional_sections_hidden_until_filled_and_fields_omitted_by_editor(self):
  self.edit('gallery.json',items=[]);self.build()
  self.assertNotIn('id="photos"',self.output());self.assertNotIn('id="reviews"',self.output())
  self.edit('reviews.json',items=[{'name':'Test Person','text':'Test review'}])
  self.edit('gallery.json',items=[{'image':'/assets/hero.webp'}])
  self.edit('fleet.json',items=[{'name':'Test car','type':'Sedan'}]);self.build()
  html=self.output();self.assertIn('id="photos"',html);self.assertIn('Test review',html);self.assertIn('Test car',html)
  (self.repo/'content/gallery.json').write_text('{}');(self.repo/'content/reviews.json').write_text('{}');self.build()
 def test_guides_publish_and_stay_hidden_while_drafts(self):
  for file in (self.repo/'content/blog').glob('*.json'):self.edit('blog/'+file.name,published=False)
  self.build()
  self.assertNotIn('/blog/',self.output('sitemap.xml'));self.assertIn('noindex',self.output('blog/index.html'))
  self.edit('blog/what-to-share-before-booking.json',published=True);self.build()
  self.assertIn('/blog/what-to-share-before-booking/',self.output('sitemap.xml'))
  self.assertIn('href="/blog/"',self.output())
 def test_text_links_survive_a_hidden_or_moved_page(self):
  self.edit('pages/about.json',body='See [the old page](/routes/old-name/) and [a gone page](/routes/gone/).')
  self.edit('settings.json',redirects=[{'from':'/routes/old-name/','to':'/routes/makkah-to-madinah/'}]);self.build()
  html=self.output('about/index.html')
  self.assertIn('<a href="/routes/makkah-to-madinah/">the old page</a>',html)
  self.assertIn('a gone page',html);self.assertNotIn('/routes/gone/',html);self.assertNotIn('data-content-link',html)
 def test_service_cards_open_their_own_pages(self):
  self.build();html=self.output('services/index.html')
  self.assertIn('href="/services/airport-transfers/"',html);self.assertIn('href="/tours/taif-day-trip/"',html)
  self.edit('tours.json',items=[]);self.build()
  self.assertNotIn('/tours/taif-day-trip/',self.output('services/index.html'))
 def test_headings_are_title_case(self):
  self.edit('home.json',tours_heading='popular tours of al-Haram and the city');self.build()
  self.assertIn('Popular Tours of al-Haram and the City',self.output())
 def test_tracking_codes_appear_only_when_filled(self):
  self.edit('tracking.json',cookie_banner=False,google_analytics_id='',google_site_verification='',head_code='',body_code='');self.build()
  self.assertNotIn('googletagmanager',self.output());self.assertNotIn('google-site-verification',self.output())
  self.edit('tracking.json',google_analytics_id='G-ABC123XYZ',google_site_verification='<meta name="google-site-verification" content="abc123def456" />',head_code='<script>window.x=1</script>',body_code='<noscript><img height="1" width="1" src="https://example.com/p.gif"></noscript>');self.build()
  html=self.output()
  self.assertIn('gtag/js?id=G-ABC123XYZ',html);self.assertIn('content="abc123def456"',html)
  self.assertIn('window.x=1',html);self.assertIn('p.gif',html)
  privacy=self.output('privacy/index.html')
  self.assertIn('Analytics and Other Tools',privacy);self.assertNotIn('does not include advertising trackers',privacy)
  self.edit('tracking.json',head_code='<script>unfinished');self.build(False)
 def test_cookie_banner_holds_tools_until_accepted(self):
  verify='<meta name="p:domain_verify" content="abc123">'
  self.edit('tracking.json',cookie_banner=True,google_analytics_id='',google_site_verification='',head_code=verify,body_code='');self.build()
  self.assertNotIn('id="consent"',self.output());self.assertIn(verify,self.output())
  self.edit('tracking.json',google_analytics_id='G-ABC123XYZ',head_code=verify+'<script>window.x=1</script>',body_code='<script src="https://example.com/chat.js"></script>');self.build()
  html=self.output()
  for part in ('data-ga="G-ABC123XYZ"','data-consent="yes"','data-consent="no"','data-consent-open'):self.assertIn(part,html)
  outside=re.sub(r'(?s)<template data-after-consent.*?</template>','',html)
  self.assertIn(verify,outside);self.assertNotIn('googletagmanager',html)
  self.assertNotIn('window.x=1',outside);self.assertNotIn('chat.js',outside)
  self.assertIn('until you choose Accept',self.output('privacy/index.html'))
 def test_bad_video_link_blocks_publication(self):
  self.edit('home.json',video_url='https://youtu.be/abcdefghijk');self.build()
  self.assertIn('youtube-nocookie.com/embed/abcdefghijk',self.output())
  self.edit('home.json',video_url='https://example.com/video');self.build(False)

if __name__=='__main__':unittest.main(verbosity=2)
