import re
#!/usr/bin/env python3
"""Sestaví návrh webu podlahystastny.cz do složky site/ (obsah v _data/*.json)."""
import json, re, os, shutil, hashlib, html
from jinja2 import Environment, FileSystemLoader

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'site')
D = lambda n: json.load(open(os.path.join(ROOT, '_data', n), encoding='utf-8'))
S, H, PAGES = D('site.json'), D('home.json'), D('pages.json')
IMAP = D('pages_images_map.json'); IMAP.update(D('home_images_map.json'))
DOMAIN = S['domain']
# stránky, které klient nechce (značky už nevede) – nezobrazují se, stará URL přesměruje na rodiče
REMOVED = S.get('removed', {})
GONE = re.compile(r'moland|ter ?h[üu]rne|tarkett|amtico', re.I)

if os.path.exists(OUT): shutil.rmtree(OUT)
os.makedirs(OUT)
shutil.copytree(os.path.join(ROOT, 'assets'), os.path.join(OUT, 'assets'))
for n in ('style.css', 'main.js'): shutil.copy(os.path.join(ROOT, 'src', n), os.path.join(OUT, 'assets', n))
shutil.copytree(os.path.join(ROOT, 'img'), os.path.join(OUT, 'img'))
open(os.path.join(OUT, '.nojekyll'), 'w').close()
V = {k: hashlib.md5(open(os.path.join(OUT, 'assets', f), 'rb').read()).hexdigest()[:8] for k, f in (('css', 'style.css'), ('js', 'main.js'))}

by_path = {p['path']: p for p in PAGES}
by_id = {p['id']: p for p in PAGES}
kids = {}
for p in PAGES:
    if p['path'] not in REMOVED: kids.setdefault(p['parent'], []).append(p)
for v in kids.values(): v.sort(key=lambda p: (p['order'], p['title']))

def IM(u):
    m = IMAP.get(u)
    return {'p': 'img/wp/' + m['f'], 'w': m['w'], 'h': m['h']} if m else None

def make_L(R):
    def L(h):
        if not h: return '#'
        if h.startswith('@'): h = h[1:]
        if h.startswith('/'):
            path, frag = (h.split('#', 1) + [''])[:2]
            path = path.split('?')[0]
            if path in ('/', ''): return R + (('#' + frag) if frag else '') or './'
            if not path.endswith('/') and path + '/' in by_path: path += '/'
            if path in REMOVED:  # stará adresa s přesměrováním → odkaz rovnou na cíl (17. 12. 2026, SEO)
                to = REMOVED[path]
                if to.startswith('http'): return to
                if to == '/': return R or './'
                return R + to.lstrip('/') + (('#' + frag) if frag else '')
            if path in by_path: return R + path.lstrip('/') + (('#' + frag) if frag else '')
            return DOMAIN + h
        return h
    return L

def fix_inline(s, L):
    return re.sub(r'href="(@[^"]*|/[^"]*)"', lambda m: 'href="%s"' % html.escape(L(html.unescape(m.group(1)))), s)

def plain(s): return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html.unescape(s))).strip()

JUNK = re.compile(r'ESSENTIAL GRID|^\s*aa\s*$', re.I)
def prep_blocks(p, L):
    out = []
    bl = [b for b in p['blocks'] if not (b['t'] == 'p' and (JUNK.search(b['h']) or not plain(b['h'])))]
    for i, b in enumerate(bl):
        b = dict(b)
        if b['t'] == 'p':
            b['h'] = fix_inline(b['h'], L); t = plain(b['h'])
            nxt = bl[i + 1] if i + 1 < len(bl) else None
            if len(t) <= 90 and '<a ' not in b['h'] and nxt and nxt['t'] in ('p', 'ul', 'ol', 'gallery', 'img') and (t.endswith('?') or t.endswith(':') or re.match(r'^\d+\.\s', t) or re.fullmatch(r'\s*<strong>.*</strong>\s*', b['h'])):
                b = {'t': 'sub', 'h': re.sub(r'</?strong>', '', b['h'])}
        elif b['t'] in ('ul', 'ol'):
            b['items'] = [fix_inline(x, L) for x in b['items']]
        elif b['t'] == 'table':
            b['rows'] = [[fix_inline(c, L) for c in r] for r in b['rows']]
        elif b['t'] == 'gallery':
            b['items'] = [it for it in b['items'] if IM(it['src'])]
            if not b['items']: continue
        elif b['t'] == 'img' and not IM(b['src']): continue
        elif b['t'] == 'cards':
            b['items'] = [c for c in b['items'] if c.get('title') and not GONE.search(c['title'] + ' ' + (c.get('href') or ''))]
        out.append(b)
    # ukázky prací bývají až pod dlouhým textem – kotva, ať se na ně dá skočit z hlavičky
    gi = next((i for i, b in enumerate(out) if b['t'] == 'gallery'), None)
    if gi is not None and gi > 6:
        hi = gi - 1 if out[gi - 1]['t'] in ('h', 'sub') else gi
        if not out[hi].get('anchor'): out[hi] = dict(out[hi], anchor='ukazky')
    return out

def first_img(p):
    for b in p['blocks']:
        if b['t'] == 'img' and IM(b['src']): return b['src']
        if b['t'] == 'gallery':
            for it in b['items']:
                if IM(it['src']): return it['src']
        if b['t'] == 'cards':
            for c in b['items']:
                if c.get('img') and IM(c['img']): return c['img']
    return None

def excerpt(p, n=150):
    for b in p['blocks']:
        if b['t'] == 'p':
            t = plain(b['h'])
            if len(t) > 50 and 'ESSENTIAL' not in t: return t[:n].rsplit(' ', 1)[0] + '…' if len(t) > n else t
    return ''

env = Environment(loader=FileSystemLoader(os.path.join(ROOT, 'src')), autoescape=True, trim_blocks=True, lstrip_blocks=True)
LD = json.dumps({"@context": "https://schema.org", "@type": "HomeAndConstructionBusiness", "name": S['name'], "url": DOMAIN + '/',
    "telephone": S['phone'], "email": S['email'], "image": DOMAIN + '/img/wp/img_6395-d573a1.webp',
    "address": {"@type": "PostalAddress", "streetAddress": S['address'], "addressLocality": "Praha 2 – Vinohrady", "postalCode": S['zip'], "addressCountry": "CZ"},
    "openingHours": ["Mo-Th 09:00-17:00"], "areaServed": "Praha a okolí",
    "logo": DOMAIN + '/assets/logo.png', "sameAs": [S['facebook']], "hasMap": S['map']}, ensure_ascii=False)

LIVE = os.environ.get('LIVE') == '1'   # LIVE=1 python3 build.py = ostré spuštění na vlastní doméně (index, robots.txt, sitemap.xml)
SITEMAP = []
env.globals['live'] = LIVE   # GA kód jen na ostré doméně (návrh na github.io nezkresluje statistiky)

def seo_head(html_, path):
    # canonical na ostrou doménu vždy; index/noindex podle LIVE (návrh na github.io zůstává noindex)
    if 'rel="canonical"' not in html_ and path != '/404/':
        html_ = html_.replace('</head>', '<link rel="canonical" href="%s">\n</head>' % (DOMAIN + path), 1)
    if 'property="og:url"' not in html_ and path != '/404/':
        html_ = html_.replace('<meta property="og:title"', '<meta property="og:url" content="%s">\n<meta property="og:title"' % (DOMAIN + path), 1)
    if LIVE and path not in ('/404/', '/odeslano/'):
        html_ = html_.replace('<meta name="robots" content="noindex, nofollow">\n', '', 1).replace('<meta name="robots" content="noindex, nofollow">', '', 1)
    return seo_dolad(html_, path)

def seo_dolad(html_, path):
    # SEO dolad (19. 10. 2026): meta description max ~160 znaků (po slově), og:image vždy, prázdné alt obrázků v obsahu = nadpis stránky
    import html as _h
    def _kratce(m):
        t = _h.unescape(m.group(2))
        if len(t) > 165:
            t = t[:160].rsplit(' ', 1)[0].rstrip(' ,;:-–') + '…'
        return m.group(1) + _h.escape(t, quote=True) + '"'
    html_ = re.sub(r'(<meta (?:name="description"|property="og:description") content=")([^"]*)"', _kratce, html_)
    if 'property="og:image"' not in html_ and path not in ('/404/', '/odeslano/'):
        html_ = html_.replace('<meta name="theme-color"', '<meta property="og:image" content="%s/img/wp/img_6395-18bfb3.webp">\n<meta name="theme-color"' % DOMAIN, 1)
    h1 = re.search(r'<h1[^>]*>(.*?)</h1>', html_, re.S)
    h1 = re.sub(r'<[^>]+>', '', h1.group(1)).strip() if h1 else ''
    if h1:
        html_ = re.sub(r'(<img [^>]*?)alt=""', lambda m: m.group(1) + 'alt="%s"' % _h.escape(h1, quote=True) if 'class="logo' not in m.group(1) and 'aria-hidden' not in m.group(1) else m.group(0), html_)
    return html_

def write(path, html_):
    if not html_.startswith('<!doctype html><meta'):
        html_ = seo_head(html_, path)
        if path not in ('/404/', '/odeslano/'): SITEMAP.append(path)
    fp = os.path.join(OUT, path.strip('/'), 'index.html') if path.strip('/') else os.path.join(OUT, 'index.html')
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    open(fp, 'w', encoding='utf-8').write(html_)

# homepage
R = ''; L = make_L(R)
def praha(t):
    # každý titulek obsahuje "Praha" (22. 10. 2026, UID 15211): "X - Podlahy Šťastný" -> "X Praha - Podlahy Šťastný"
    if 'Praha' in t: return t
    m = re.match(r'^(.*?)\s*([-–|])\s*Podlahy Šťastný$', t)
    return (m.group(1) + ' Praha ' + m.group(2) + ' Podlahy Šťastný') if m else t + ' Praha'

write('/', env.get_template('home.html').render(S=S, H=H, R=R, L=L, IM=IM, V=V, title=H['seo_title'], description=H['description'],
      og=DOMAIN + '/img/wp/img_6395-18bfb3.webp', ld=LD, announce=H['announce'], body_class='home', active='/'))

# etapa 2 (4. 11. 2026): úpravy členění stránek bez smazání starých textů a bez změny URL
E2 = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '_data', 'etapa2.json'), encoding='utf-8'))
def apply_e2(p):
    o = E2.get(p['path'])
    if not o: return p
    old = [dict(b) for b in p['blocks'] if not (o.get('replace') and b['t'] == 'form')]
    sec = o.get('sections', {})
    for i, b in enumerate(list(old)):
        if b['t'] in ('h', 'sub') and b.get('x') in sec:
            s_ = sec[b['x']]
            if len(s_) > 2: old[i] = [dict(t='h', l=2, x=s_[0], center=False, anchor=s_[1]), b]
            else: old[i] = dict(b, x=s_[0], l=2, anchor=s_[1])
    old = [y for x in old for y in (x if isinstance(x, list) else [x])]
    if o.get('vytopeni'):
        k = next((i for i, b in enumerate(old) if b.get('anchor') == 'preklad'), len(old))
        old[k:k] = o['vytopeni']
    mid = o.get('mid_after_cards', [])
    if mid and old and old[0]['t'] == 'cards': old[1:1] = mid; head = old[:1]; old = old[1:]
    else: head = []
    return dict(p, blocks=o.get('before', []) + head + old + o.get('after', []), title=o.get('title', p['title']), seo_title=o.get('seo_title', p['seo_title']), description=o.get('description', p['description']))

def redirect_stub(path, target):
    # GitHub Pages neumí serverové 301 → stránka s canonical + okamžitým refresh (Google bere jako trvalé přesměrování).
    # 17. 12. 2026: BEZ noindex (noindex + canonical byl rozporný signál)
    depth = len([x for x in path.split('/') if x]); R_ = '../' * depth
    ext = target.startswith('http')
    abs_ = target if ext else DOMAIN + target
    to = target if ext else (R_ + target.lstrip('/') or './')
    write(path, '<!doctype html><meta charset="utf-8"><title>Přesměrování</title><link rel="canonical" href="%s"><meta http-equiv="refresh" content="0;url=%s"><script>location.replace(%s)</script><a href="%s">Pokračovat</a>' % (abs_, to, json.dumps(to), to))

# osiřelé stránky (jen v sitemapě, bez odkazu) → karty „Další stránky“ na rozcestníku (17. 12. 2026, SEO)
RELATED = S.get('related', {})

# subpages
tpl = env.get_template('page.html')
for p in PAGES:
    if p['path'] == '/': continue
    if p['path'] in REMOVED: continue  # přesměrování se zapíšou níž (redirect_stub)
    depth = len([x for x in p['path'].split('/') if x])
    R = '../' * depth; L = make_L(R)
    blocks = prep_blocks(apply_e2(p), L)
    lead = None
    if blocks and blocks[0]['t'] == 'p' and 60 < len(plain(blocks[0]['h'])) < 420:
        lead = blocks.pop(0)['h']
    cover = None
    for i, b in enumerate(blocks[:4]):
        if b['t'] == 'img' and IM(b['src'])['w'] >= 1200 and IM(b['src'])['w'] > IM(b['src'])['h'] * 1.3:
            cover = b['src']; blocks.pop(i); break
    # drobečky + sekce
    crumbs, a = [], by_id.get(p['parent'])
    while a: crumbs.insert(0, a); a = by_id.get(a['parent'])
    top = crumbs[0] if crumbs else p
    section = None
    if kids.get(top['id']):
        items = [top]
        for c in kids[top['id']]:
            items.append(c)
            items += kids.get(c['id'], [])
        section = {'title': top['title'], 'items': [{'path': x['path'], 'title': x['title']} for x in items][:16]}
    if section and top['id'] == 21:  # staré menu WP: kořen „Dřevěné podlahy a parkety“ už na webu není, boční menu jen se stránkami, které existují (11. 10. 2026)
        section = {'title': 'Masivní dřevěné podlahy', 'items': [i for i in section['items'] if i['path'] != top['path'] and i['path'].rstrip('/').rsplit('/',1)[-1] in ('masivni-drevene-parkety','masivni-drevena-prkna','masivni-drevene-podlahy-prumyslove-mozaiky')]}  # jen nové parkety + Průmyslové mozaiky (11. 10. 2026, UID 10767)
    children = [{'path': c['path'], 'title': c['title'], 'thumb': first_img(c), 'excerpt': excerpt(c)} for c in kids.get(p['id'], [])]
    if any(b['t'] == 'cards' for b in blocks) or p.get('dekory'): children = []  # okénka nahoře už na podstránky vedou
    reviews = None
    reno = by_path.get('/rekonstrukce-a-renovace-podlah/')
    if p['path'] == '/ukazky-nasi-prace/':
        reviews = H['reviews']
        if reno:
            gal = next(b for b in reno['blocks'] if b['t'] == 'gallery' and any(IM(it['src']) for it in b['items']))
            thumb = next(it['src'] for it in gal['items'] if IM(it['src']))
            children.append({'path': reno['path'] + '#ukazky', 'title': 'Renovace parket a dřevěných podlah', 'thumb': thumb, 'excerpt': 'Ukázky renovací starých parket a masivních dřevěných podlah.'})
    empty_note = None
    if not blocks and not children:
        if 'teras' in p['path']:
            empty_note = 'Dřevěné a WPC terasy najdete na našem samostatném webu <a href="https://www.terasy-drevoplast.cz/">terasy-drevoplast.cz</a>.'
        elif p['parent'] in kids:
            children = [{'path': c['path'], 'title': c['title'], 'thumb': first_img(c), 'excerpt': excerpt(c)} for c in kids[p['parent']] if c['id'] != p['id']]
    desc = p['description'] or excerpt(p, 155)
    if section and section['title'] == 'Reference' and reno:
        section['items'].insert(-1 if section['items'][-1]['title'] == 'Ke stažení' else len(section['items']), {'path': '/rekonstrukce-a-renovace-podlah/#ukazky', 'title': 'Renovace parket a dřevěných podlah'})
    jump = False  # tlačítko Ukázky na podstránkách zrušeno (10. 10. 2026, přání klienta)
    p = apply_e2(p)
    related = [{'path': x, 'title': by_path[x]['title'], 'thumb': first_img(by_path[x]), 'excerpt': excerpt(by_path[x])} for x in RELATED.get(p['path'], []) if x in by_path and x not in [c['path'] for c in children]]
    P = dict(p, related=related, blocks=blocks, reviews=reviews, jump=jump, lead=lead, cover=cover, crumbs=[{'path': c['path'], 'title': c['title']} for c in crumbs], section=section, children=children, empty_note=empty_note)
    nav_active = next((n['h'] for n in S['nav'] if n['h'] != '/' and p['path'].startswith(n['h'])), '')
    bc = [{'name': 'Úvod', 'item': DOMAIN + '/'}] + [{'name': c['title'], 'item': DOMAIN + c['path']} for c in crumbs if c['path'] not in REMOVED] + [{'name': p['title'], 'item': DOMAIN + p['path']}]
    ld_page = LD + '</script>\n<script type="application/ld+json">' + json.dumps({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [dict(x, **{"@type": "ListItem", "position": i + 1}) for i, x in enumerate(bc)]}, ensure_ascii=False)
    write(p['path'], tpl.render(S=S, P=P, R=R, L=L, IM=IM, V=V, title=praha(p['seo_title'] or p['title']), description=desc,
          og=(DOMAIN + '/img/wp/' + IMAP[p['og_image']]['f']) if p.get('og_image') in IMAP else '', ld=ld_page, announce=H['announce'], body_class='sub', active=nav_active))

for old, target in REMOVED.items():
    redirect_stub(old, target)
# staré adresy PDF ze starého webu (katalogy, které na webu pořád jsou) – soubor musí ležet na původní cestě
for f in ('PEDROSS-katalog.pdf', 'brozura-afirmax-biclick.pdf', 'cenik-podlahy-CZ-korek.pdf'):
    if os.path.exists(os.path.join(ROOT, 'img', 'files', f)): shutil.copy(os.path.join(ROOT, 'img', 'files', f), os.path.join(OUT, f))

# soubory do kořene webu (ověření Google Search Console – klient ho potřebuje, 19. 12. 2026)
for f in os.listdir(os.path.join(ROOT, 'koren')): shutil.copy(os.path.join(ROOT, 'koren', f), os.path.join(OUT, f))

# 404
R = '/' if LIVE else '/podlahystastny/'; L = make_L(R)
P404 = {'path': '/404/', 'title': 'Stránka nenalezena', 'blocks': [{'t': 'p', 'h': 'Tuto stránku jsme nenašli. Zkuste prosím <a href="' + R + '">úvodní stránku</a> nebo nás kontaktujte.'}], 'lead': None, 'cover': None, 'crumbs': [], 'section': None, 'children': [], 'empty_note': None}
open(os.path.join(OUT, '404.html'), 'w', encoding='utf-8').write(tpl.render(S=S, P=P404, R=R, L=L, IM=IM, V=V, title='Stránka nenalezena – Podlahy Šťastný', description='', og='', ld=LD, announce=H['announce'], body_class='sub', active=''))
import datetime
LASTMOD = datetime.date.today().isoformat()
if LIVE:
    open(os.path.join(OUT, 'robots.txt'), 'w').write('User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n' % DOMAIN)
else:
    open(os.path.join(OUT, 'robots.txt'), 'w').write('User-agent: *\nDisallow: /\n')
open(os.path.join(OUT, 'sitemap.xml'), 'w').write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + ''.join('<url><loc>%s%s</loc><lastmod>%s</lastmod></url>\n' % (DOMAIN, p, LASTMOD) for p in sorted(set(SITEMAP))) + '</urlset>\n')
print('hotovo:', len(PAGES), 'stránek →', OUT)
