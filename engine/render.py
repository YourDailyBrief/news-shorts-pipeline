import json, math, wave, subprocess, sys, os
import numpy as np
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from story import load_story
import re
STORY_DIR = Path(os.environ.get('STORY_DIR', '..')).resolve()
SLUG = sys.argv[1]
C = load_story(STORY_DIR / 'story.json', SLUG)
OUT = str(STORY_DIR / 'out' / SLUG)
os.makedirs(STORY_DIR / 'out', exist_ok=True)
W, H, FPS = 1080, 1920, 30
LEAD, GAP, TAIL = 0.42, 0.45, 3.49
ACC = C['acc']; ACC_D = tuple(int(v * 0.72) for v in ACC); ACC_BG = tuple(int(v * 0.22) for v in ACC)
WHITE = (245, 247, 250); GRAY = (150, 160, 178); YEL = (255, 214, 0); CARD = (22, 28, 42); LINE = (44, 54, 74)
CX = 500; XL, XR = 70, 930
segs = json.load(open('segs.json'))
starts = []; t = LEAD
for s in segs: starts.append(t); t += s['dur'] + GAP
TOTAL = float(C.get('duration', os.environ.get('SHORT_DURATION', 61.0)))
sr = 48000
audio = np.zeros(int(TOTAL * sr) + sr, dtype=np.float32)
for i, s in enumerate(segs):
    with wave.open(f'seg{i}.wav') as w:
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    o = int(starts[i] * sr); audio[o:o + len(a)] += a
audio = audio[:int(TOTAL * sr)]
with wave.open('vo_full.wav', 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
# captions: TTS tokens + recovered trailing punctuation
DM = C.get('disp', {})
words = []
for i, s in enumerate(segs):
    txt = s['text']; pos = 0
    for (a, b, tk) in s['words']:
        j = txt.find(tk, pos)
        if j >= 0:
            pos = j + len(tk)
            while pos < len(txt) and txt[pos] in '.,?!': pos += 1
            tail = txt[j + len(tk):pos]
        else: tail = ''
        dt = DM.get(tk)
        if dt is None:
            m = re.match(r'^([\d.,]+) (billion|trillion|million) dollars?$', tk)
            m2 = re.match(r'^([\d.,]+) dollars?$', tk)
            dt = ('$' + m.group(1) + {'billion': 'B', 'trillion': 'T', 'million': 'M'}[m.group(2)]) if m else ('$' + m2.group(1) if m2 else tk)
        if dt == '': continue
        words.append((starts[i] + a, starts[i] + b, dt + tail, i))
# Caption-only acronym normalization; original TTS word timings remain intact.
merged=[]; wi=0
patterns=[(['C','N','B','C'],'CNBC'),(['C','E','Os'],'CEOs'),(['C','E','O'],'CEO'),(['D','C'],'DC'),(['N','B','C'],'NBC'),(['C','B','S'],'CBS'),(['N','F','L'],'NFL'),(['C','D','C'],'CDC'),(['A','I'],'A.I.'),(['U','S'],'U.S.'),(['W','H','O'],'WHO'),(['P','A','H','O'],'PAHO')]
while wi < len(words):
    found=False
    for tokens,label in patterns:
        g=words[wi:wi+len(tokens)]
        if len(g)==len(tokens) and [w[2].strip('.,:?!') for w in g]==tokens and len({w[3] for w in g})==1:
            merged.append((g[0][0],g[-1][1],label,g[0][3]));wi+=len(tokens);found=True;break
    if not found: merged.append(words[wi]);wi+=1
words=merged
# Edge-TTS sometimes emits co-C / E / Os for "co-CEOs"
fixed=[]; wi=0
while wi < len(words):
    g=words[wi:wi+3]
    if len(g)==3 and g[0][2].strip('.,:?!')=='co-C' and g[1][2].strip('.,:?!')=='E' and g[2][2].strip('.,:?!')=='Os' and len({w[3] for w in g})==1:
        fixed.append((g[0][0],g[-1][1],'co-CEOs',g[0][3])); wi+=3
    else:
        fixed.append(words[wi]); wi+=1
words=fixed
# Phrase-chunk captions: 3-5 words per chunk, natural phrase breaks, each chunk
# stays for its full spoken span (min ~0.6s). Active word highlighted in draw_caption.
BREAK_AFTER = {
    'reports', 'September', 'comments', 'follow', 'loss', 'yen', 'dollars', 'results', 'line', 'money', 'estimates', 'spot',
    'SoftBank', 'U.S.', 'it', 'October', 'month', 'food', 'energy', 'increase', 'said', 'data', 'table', 'expected',
    'forecast', 'report', 'percent', 'Tuesday', 'pick', 'season', 'years',
    'stake', 'Friday', 'months', 'year', 'unknown', 'hospitalized', 'officials', 'status', 'again',
    'poll', 'opposed', 'murderers', '1971', '1994', 'split', 'Democrats', 'supportive', '1966',
    'know', 'life', 'threats', 'stage', 'August', 'financially', 'deterred', 'campaign',
    'housing', 'bases', 'alone', 'Bessent', 'Iran',
    'China', 'know', 'Musk', 'Megaspeed', 'list', 'done', 'imposed', 'place',
    'morning', 'others', 'House', 'condition', 'apartment', 'name', 'association', 'inside', 'noon', 'motive',
    'votes', 'Reconstruction', 'seats', 'voters', 'ballots', 'evening', 'country', 'majority',
    'order', 'year', 'Thursday', 'chips', 'back', 'confrontation',
    'erased', 'Revisions', 'combined',
}


BREAK_BEFORE = {
    'according', 'because', 'tell', "here's", 'after', 'and', 'but', 'beating', 'about',
    'core', 'food', 'energy', 'shelter', 'will', 'fed',
    'international', 'about', 'eleven', 'pennsylvania', 'should',
    'gallup', 'forty-five', 'adults',
    'here\'s', 'fox', 'with', 'should', 'secretary',
    'axios', 'afterward', 'sources', 'including',
}


def _norm(tok):
    return tok.rstrip('.,!?;:').lower()
def _is_break(prev, nxt=None):
    if prev[2][-1:] in '.!?;:':
        return True
    if _norm(prev[2]) in {x.lower() for x in BREAK_AFTER}:
        return True
    if nxt is not None and _norm(nxt[2]) in BREAK_BEFORE:
        return True
    return False
KEEP_PAIRS = {
    ('data', 'centers'), ('associated', 'press'), ('trillion', 'yen'), ('billion', 'dollars'), ('billion', 'dollar'),
    ('net', 'loss'), ('bottom', 'line'), ('intel', 'shares'), ('power', 'equipment'), ('real', 'money'), ('ai', 'bet'),
    ('christopher', 'waller'), ('labor', 'department'), ('labor', 'statistics'), ('consumer', 'prices'),
    ('consumer', 'price'), ('price', 'index'), ('inflation', 'report'), ('inflation', 'rate'),
    ('core', 'prices'), ('core', 'reading'), ('half', 'point'), ('december', 'hike'),
    ('yearly', 'inflation'), ('twenty', 'five'), ('twenty', 'twenty'),
    ('zero', 'point'), ('point', 'four'), ('point', 'three'), ('point', 'five'), ('point', 'seven'),
    ('point', 'two'), ('point', 'six'),
    ('four', 'percent'), ('three', 'percent'), ('five', 'percent'), ('seven', 'percent'),
    ('tell', 'me'), ('fed', 'governor'), ('fed', 'hike'),
    ('keenan', 'allen'), ('san', 'francisco'), ('francisco', '49ers'), ('pro', 'bowler'), ('mike', 'evans'), ('deebo', 'samuel'),
    ('ricky', 'pearsall'), ('quenton', 'nelson'), ('deforest', 'buckner'), ('nfl', 'network'), ('indianapolis', 'colts'),
    ('usa', 'today'), ('fox', 'sports'), ('p.m.', 'eastern'), ('four', 'p.m.'), ('sixth-round', 'pick'), ('wide', 'receiver'),
    ('washington', 'post'), ('public', 'health'), ('health', 'experts'),
    ('health', 'officials'), ('health', 'organization'), ('state', 'health'),
    ('united', 'states'), ('measles-free', 'status'), ('measles-free', 'title'),
    ('pan', 'american'), ('american', 'health'), ('12', 'months'),
    ('this', 'year'), ('this', 'week'), ('confirmed', 'deaths'), ('confirmed', 'cases'),
    ('death', 'penalty'), ('fifty', 'years'), ('fifty', 'percent'),
    ('forty-nine', 'percent'), ('forty-five', 'percent'),
    ('49', 'percent'), ('45', 'percent'), ('50', 'percent'),
    ('80', 'percent'), ('73', 'percent'), ('28', 'percent'),
    ('39', 'percent'), ('42', 'percent'),
    ('convicted', 'murderers'), ('u.s.', 'adults'),
    ('party', 'split'), ('october', 'poll'),
    ('twelve', 'hundred'), ('under', '30'), ('under', 'thirty'),
    ('since', '1971'), ('in', '1994'), ('in', '1966'),
    ('new', 'poll'), ('the', 'comments'), ('been', 'below'),
    ('below', '50 percent'), ('50 percent', 'since 1971'), ('fallen', 'below'),
    ('80 percent', 'in 1994'), ('at', '80 percent'), ('peaked', 'at'),
    ('42 percent', 'in 1966'), ('was', '42 percent'),
    ('at', '39 percent'), ('under', '30'),
    ('73 percent', 'of'), ('28 percent', 'of'),
    ('new', 'poll'), ('compared', 'with'),
    ('treasury', 'secretary'), ('scott', 'bessent'),
    ('military', 'base'), ('military', 'bases'),
    ('u.s.', 'military'), ('u.s', 'military'), ('a', 'u.s'), ('a', 'u.s.'), ('his', 'life'),
    ('new', 'york'), ('york', 'times'),
    ('fox', 'news'), ('washington', 'home'),
    ('iranian', 'threats'), ('advanced', 'stage'),
    ('more', 'than'), ('senior', 'official'),
    ('economic', 'pressure'), ('pressure', 'campaign'),
    ('since', 'august'), ('tighter', 'sanctions'),
    ('treasury', 'spokesperson'), ('be', 'deterred'),
    ('will', 'not'), ('not', 'be'),
    ('marco', 'rubio'), ('stephen', 'miller'),
    ('of', 'state'), ('of', 'staff'),
    ('chief', 'of'), ('protected', 'housing'),
    ('cabinet', 'officials'), ('what', 'we'),
    ('we', 'know'), ('the', 'comments'),

    ('commerce', 'secretary'), ('howard', 'lutnick'),
    ('vida', 'fitness'), ('logan', 'circle'), ('white', 'house'),
    ('homeowners', 'association'), ('seventh-floor', 'apartment'),
    ('critical', 'condition'), ('construction', 'workers'),
    ('shelter-in-place', 'order'), ('this', 'morning'),
    ('four', 'others'), ('just', 'before'), ('eight', 'a.m.'),
    ('washington', 'd.c.'), ('d.c.', 'gym'), ('one', 'person'),
    ('opened', 'fire'), ('gunman', 'opened'), ('through', 'the'),
    ('the', 'door'), ('shot', 'himself'), ('during', 'negotiations'),
    ('his', 'name'), ('not', 'released'), ('before', 'noon'),
    ('across', 'the'), ('the', 'street'), ('the', 'gym'),
    ('the', 'lobby'), ('the', 'white'), ('about', 'a'),
    ('a', 'mile'), ('mile', 'north'),
    ('nvidia', 'chips'), ('nvidia', 'customer'),
    ('bound', 'for'), ('for', 'china'),
    ('what', 'we'), ('we', 'know'),
    ('axios', 'and'), ('and', 'reuters'),
    ('last', 'thursday'), ('third', 'time'),
    ('this', 'year'), ('elon', 'musk'),
    ('a.i.', 'chips'), ('ai', 'chips'), ('advanced', 'a.i.'),
    ('singapore-based', 'nvidia'),
    ('situation', 'room'), ('treasury', 'secretary'),
    ('entity', 'list'), ('trade', 'war'),
    ('with', 'china'), ("let's", 'get'), ('get', 'it'), ('it', 'done'),
    ('come', 'back'), ('have', 'not'), ('not', 'been'), ('been', 'imposed'),
    ('any', 'confrontation'), ('took', 'place'),
    ('cabinet', 'secretary'), ('presidential', 'order'),
    ('the', 'comments'), ('tell', 'me'),
    ('president', "trump's"),

    ('scott', 'colom'), ('cindy', 'hyde-smith'),
    ('hyde-smith', 'the'), ('republican', 'senator'),
    ('u.s.', 'senate'), ('u.s.', 'senator'),
    ('associated', 'press'), ('wednesday', 'evening'),
    ('more', 'than'), ('a', 'week'),
    ('provisional', 'ballots'), ('absentee', 'and'),
    ('closest', 'senate'), ('senate', 'race'),
    ('the', 'country'), ('few', 'thousand'),
    ('thousand', 'votes'), ('a', 'few'),
    ('shortly', 'after'), ('the', 'call'),
    ('district', 'attorney'), ('first', 'black'),
    ('black', 'u.s.'), ('since', 'reconstruction'),
    ('first', 'democrat'), ('forty', 'years'),
    ('40', 'years'), ('deep', 'south'),
    ('what', 'we'), ('we', 'know'),
    ('the', 'comments'), ('tell', 'me'),
    ('incoming', 'senate'), ('senate', 'majority'),
    ('fifty-five', 'seats'), ('55', 'seats'),
    ('highest', 'share'), ('black', 'voters'),
    ('the', 'country'), ('mississippi', "voters"),
    ('mississippi\'s', 'u.s.'),
    ('democrat', 'scott'), ('republican', 'sen.'),
    ('political', 'shift'),

}

def _is_pair(a, b):
    return (_norm(a[2]), _norm(b[2])) in KEEP_PAIRS
KEEP_RUNS = {
    ('zero', 'point', 'four', 'percent'), ('zero', 'point', 'three', 'percent'),
    ('zero', 'point', 'five', 'percent'), ('zero', 'point', 'seven', 'percent'),
    ('zero', 'point', 'two', 'percent'), ('zero', 'point', 'six', 'percent'),
    ('zero', 'point', 'four'), ('zero', 'point', 'three'), ('zero', 'point', 'five'),
    ('zero', 'point', 'seven'), ('zero', 'point', 'two'), ('zero', 'point', 'six'),
    ('twenty', 'twenty', 'five'), ('bureau', 'of', 'labor'), ('san', 'francisco', '49ers'), ('four', 'p.m.', 'eastern'), ('two', 'and', 'seven'), ('seven', 'and', 'one'), ('three', 'years'),
    ('pan', 'american', 'health', 'organization'), ('the', 'washington', 'post'),
    ('united', 'states'), ('state', 'health', 'officials'), ('public', 'health'),
    ('12', 'months'), ('measles-free', 'status'),
    ('the', 'death', 'penalty'), ('fewer', 'than', 'half'),
    ('more', 'than', 'fifty', 'years'), ('u.s.', 'adults'),
    ('convicted', 'murderers'), ('forty-five', 'percent'),
    ('forty-nine', 'percent'), ('50', 'percent'),
    ('below', '50', 'percent'), ('since', '1971'),
    ('80', 'percent'), ('in', '1994'),
    ('twelve', 'hundred', 'adults'), ('the', 'october', 'poll'),
    ('wide', 'party', 'split'), ('under', '30'), ('under', 'thirty'),
    ('39', 'percent'), ('42', 'percent'), ('in', '1966'),
    ('tell', 'me', 'in', 'the', 'comments'),
    ('below', '50 percent', 'since 1971'),
    ('fallen', 'below', '50 percent', 'since 1971'),
    ('at', '80 percent', 'in 1994'),
    ('peaked', 'at', '80 percent', 'in 1994'),
    ('was', '42 percent', 'in 1966'),
    ('at', '39 percent'),
    ('adults', 'under', '30'),
    ('here\'s', 'the', 'new', 'poll'),
    ('the', 'last', 'lower', 'reading'),
    ('compared', 'with', '28 percent', 'of', 'Democrats'),
    ('treasury', 'secretary', 'scott', 'bessent'),
    ('scott', 'bessent'),
    ('a', 'u.s.', 'military', 'base'),
    ('a', 'u.s', 'military', 'base'),
    ('u.s.', 'military', 'base'),
    ('u.s', 'military', 'base'),
    ('the', 'new', 'york', 'times'),
    ('new', 'york', 'times'),
    ('fox', 'news'),
    ('washington', 'home'),
    ('iranian', 'threats'),
    ('more', 'than', 'an', 'advanced', 'stage'),
    ('an', 'advanced', 'stage'),
    ('advanced', 'stage'),
    ('economic', 'pressure', 'campaign'),
    ('since', 'august'),
    ('tighter', 'sanctions'),
    ('will', 'not', 'be', 'deterred'),
    ('not', 'be', 'deterred'),
    ('secretary', 'of', 'state', 'marco', 'rubio'),
    ('secretary', 'of', 'state'),
    ('marco', 'rubio'),
    ('chief', 'of', 'staff'),
    ('stephen', 'miller'),
    ('protected', 'housing'),
    ("here's", 'what', 'we', 'know'),
    ('what', 'we', 'know'),
    ('tell', 'me', 'in', 'the', 'comments'),
    ('cabinet', 'officials'),
    ('military', 'bases'),
    ('against', 'his', 'life'),

}

KEEP_PAIRS |= {('ground','stop'),('eight','fifteen'),('eight','thousand'),('eighty','five'),('five','hundred'),('fifty','billion'),('sean','duffy'),('markwayne','mullin'),('homeland','security'),('air','traffic'),('traffic','control'),('more','than'),('a','few'),('few','days'),('still','have')}
KEEP_RUNS |= {('nationwide','ground','stop'),('eight','fifteen','eastern'),('eight','thousand','flights'),('eighty','five','hundred'),('fifty','billion','dollars'),('air','traffic','control'),('homeland','security','secretary'),('secretary','sean','duffy'),('markwayne','mullin'),('more','than','four','hours')}

KEEP_PAIRS |= {('xi','jinping'),('vladimir','putin'),('three','way'),('white','house'),('asia','pacific'),('nuclear','weapons'),('nuclear','arms'),('nuclear','treaty'),('no','deal'),('more','than'),('fifty','years'),('new','deal'),('next','week')}
KEEP_RUNS |= {('xi','jinping'),('vladimir','putin'),('three','way','meeting'),('the','white','house'),('the','asia','pacific','summit'),('november','nineteenth'),('nuclear','weapons'),('more','than','fifty','years')}

KEEP_PAIRS |= {('new','orleans'),('cruise','ship'),('mississippi','river'),('american','heritage'),('twelve','thirty'),('eighty','seven'),('one','hundred'),('thirty','two'),('police','officers'),('coast','guard'),('sixteen','thousand'),('lost','steering')}
KEEP_RUNS |= {('new','orleans'),('the','mississippi','river'),('american','heritage'),('twelve','thirty'),('eighty','seven','people'),('one','hundred','people'),('thirty','two','people'),('sixteen','thousand','gallons'),('coast','guard')}
KEEP_PAIRS |= {('saturday','afternoon'),('twenty','two'),('south','texas'),('flight','fifteen'),('twenty','six'),('starlink','satellites'),('upper','stage'),('super','heavy'),('low','fuel'),('fuel','alarm'),('gulf','of'),('of','mexico'),('holy','grail'),('fully','reusable'),('double','catch'),('future','flight'),('mechanical','arms'),('launch','pad'),('texas','launch')}
KEEP_RUNS |= {('saturday','afternoon'),('twenty','two','hours'),('south','texas'),('flight','fifteen'),('twenty','six','starlink','satellites'),('upper','stage'),('super','heavy','booster'),('low','fuel','alarm'),('gulf','of','mexico'),('holy','grail','of','spaceflight'),('fully','reusable','rocket'),('double','catch'),('mechanical','arms'),('texas','launch','pad')}
KEEP_PAIRS |= {('southern','gaza'),('samir','abu'),('abu','younis'),('fifty','three'),('rafah','brigade'),('october','seventh'),('twenty','twenty'),('twenty','three'),('two','months'),('israeli','military'),('shin','bet'),('khan','younis'),('al','jazeera'),('sixteen','hundred'),('five','thousand'),('twenty','five'),('on','israel')}
KEEP_RUNS |= {('southern','gaza'),('samir','abu','younis'),('fifty','three','years'),('rafah','brigade'),('october','seventh'),('attack','in','twenty','twenty','three'),('two','months'),('israeli','military'),('shin','bet'),('khan','younis','area'),('al','jazeera'),('sixteen','hundred','palestinians'),('five','thousand'),('twenty','twenty','five')}
KEEP_PAIRS |= {('ten','minutes'),('cape','canaveral'),('united','launch'),('launch','alliance'),('lockheed','martin'),('twelve','forty'),('nine','months'),('solid','rocket'),('rocket','boosters'),('upper','stage'),('stage','burn'),('thirty','eight'),('return','to')}
KEEP_RUNS |= {('ten','minutes'),('cape','canaveral'),('united','launch','alliance'),('boeing','and','lockheed','martin'),('twelve','forty'),('nine','months'),('solid','rocket','boosters'),('during','the','upper','stage','burn'),('thirty','eight','vulcan','flights'),('return','to','flight')}
KEEP_PAIRS |= {('middle','east'),('theodore','roosevelt'),('george','washington'),('george','bush'),('aircraft','carrier'),('five','thousand'),('sixty','aircraft'),('nuclear','powered'),('locked','and'),('and','loaded'),('on','condition'),('condition','of'),('of','anonymity'),('formal','public'),('public','statement'),('quite','unlikely'),('conditions','change')}
KEEP_RUNS |= {('middle','east'),('uss','theodore','roosevelt'),('uss','george washington'),('uss','george','bush'),('five','thousand','sailors'),('sixty','aircraft'),('this','nuclear','powered','aircraft','carrier'),('locked','and','loaded'),('on','condition','of','anonymity'),('formal','public','statement'),('quite','unlikely'),('if','conditions','change')}
KEEP_PAIRS |= {('a.i.','trade'),('i.p.o.','are'),('and','a'),('s','and'),('and','p'),('p','500'),('seven','hundred'),('hundred','points'),('fifty','one'),('one','thousand'),('six','hundred'),('hundred','eight'),('closing','bell'),('one','hundred'),('nine','billion'),('ninety','percent'),('colette','kress'),('twenty','four'),('four','percent'),('claude','chatbot'),('one','point'),('point','four'),('four','trillion'),('trillion','dollars')}
KEEP_RUNS |= {('the','a.i.','trade'),('s','and','p','500'),('seven','hundred','points'),('fifty','one','thousand'),('six','hundred','eight'),('after','the','closing','bell'),('one','hundred','nine','billion','dollars'),('ninety','percent'),('colette','kress'),('twenty','four','percent'),('one','point','four','trillion','dollars')}
KEEP_PAIRS |= {('emergency','alert'),('alert','system'),('f.c.c.','say'),('two','twenty'),('eastern','time'),('this','afternoon'),('regular','programming'),('cell','phones'),('weather','radios'),('only','a'),('a','test'),('no','action'),('action','is'),('is','required'),('december','third'),('three','years'),('real','emergency')}
KEEP_RUNS |= {('emergency','alert','system'),('two','twenty','eastern','time'),('this','afternoon'),('regular','programming'),('cell','phones'),('weather','radios'),('only','a','test'),('no','action','is','required'),('december','third'),('every','three','years'),('a','real','emergency')}
KEEP_PAIRS |= {('closing','bell'),('one','hundred'),('hundred','three'),('three','percent'),('hundred','nine'),('sixty','eight'),('forty','eight'),('hundred','ten'),('thirty','billion'),('twenty','five'),('data','center'),('after-hours','trading'),('jensen','huang'),('colette','kress'),('harvey','jones'),('wall','street'),('next','quarter')}
KEEP_RUNS |= {('the','closing','bell'),('one','hundred','fifteen'),('point','eight','billion'),('hundred','three','percent'),('one','hundred','nine'),('sixty','eight','cents'),('forty','eight','cents'),('one','hundred','seven'),('point','six','billion'),('hundred','ten','percent'),('one','hundred','thirty'),('twenty','five','billion'),('data','center'),('colette','kress'),('jensen','huang'),('after-hours','trading'),('does','not','intend')}
KEEP_PAIRS |= {('crimean','bridge'),('president','zelensky'),('road','span'),('security','service'),('metal','arches'),('completely','destroyed'),('no','vehicle'),('rail','bridge'),('weeks-long','operation'),('air','defenses'),('cruise','missiles'),('twelve-mile','bridge'),('occupied','crimea'),('two','thousand'),('no','casualties'),('one','track'),('better','than'),('supply','lines')}
KEEP_RUNS |= {('the','crimean','bridge'),('president','zelensky'),('road','span'),('completely','destroyed'),('no','vehicle'),('rail','bridge'),('weeks-long','operation'),('air','defenses'),('cruise','missiles'),('twelve-mile','bridge'),('occupied','crimea'),('two','thousand','fourteen'),('two','thousand','eighteen'),('no','casualties'),('one','track'),('better','than','before'),('supply','lines')}
KEEP_PAIRS |= {('xi','jinping'),('president','trump'),('president','xi'),('asia-pacific','summit'),('red','carpet'),('honor','guard'),('foreign','leader'),('vice','president'),('vladimir','putin'),('three-way','talks'),('state','news')}
KEEP_RUNS |= {('xi','jinping'),('president','trump'),('asia-pacific','summit'),('red','carpet'),('honor','guard'),('foreign','leader'),('vice','president'),('vladimir','putin'),('three-way','talks'),('goodwill','with','goodwill')}
KEEP_PAIRS |= {('eighty-three','dollars'),('seventy-eight','dollars'),('one','point'),('point','five'),('five','trillion'),('claude','chatbot'),('nine','hundred'),('eighty','million'),('fifty-six','million'),('seventy-nine','billion'),('a.n.t.','companies'),('initial','public'),('public','offering')}
KEEP_RUNS |= {('eighty-three','dollars'),('seventy-eight','dollars'),('one','point','five','trillion'),('claude','chatbot'),('nine','hundred','eighty','million'),('nine','hundred','fifty-six','million'),('seventy-nine','billion'),('initial','public','offering')}










KEEP_PAIRS |= {('ocean','liner'),('ss','united'),('united','states'),('nineteen','fifty'),('fifty','two'),('forty','five'),('one','hundred'),('hundred','eighty'),('twenty','two'),('nautical','miles'),('artificial','reef'),('sea','life'),('high','winds'),('the','comments'),('its','thirteen')}
KEEP_RUNS |= {('the','ss','united','states'),('nine','hundred','ninety','feet'),('in','nineteen','fifty','two'),('about','forty','five','minutes'),('one','hundred','eighty','feet'),('twenty','two','nautical','miles'),('thirteen','and','a','half','million')}
BREAK_AFTER |= {'yet','Dhabi','months','discussed','Thursday','ceasefire','region','Putin','Zelensky','peace'}



KEEP_PAIRS |= {
    ('army', 'sentinel'), ('defense', 'secretary'), ('pete', "hegseth's"),
    ("hegseth's", 'group'), ('the', 'tomb'),
    ('tomb', 'of'), ('veterans', 'day'), ('arlington', 'national'),
    ('national', 'cemetery'), ('wreath-laying', 'ceremony'),
    ('posed', 'for'), ('for', 'photos'), ('walked', 'away'),
    ('someone', 'in'), ('the', 'group'), ('called', 'out'),
    ('all', 'visitors'), ('sean', 'parnell'),
    ('pentagon', 'spokesman'), ('maintain', 'decorum'),
    ('around', 'the'), ('the', 'clock'), ('routinely', 'correct'),
    ('tell', 'me'), ('the', 'comments'), ('what', 'we'), ('we', 'know'),
    ("here's", 'what'), ('a', 'lapse'), ('routine', 'reminder'),
    ('pete', 'hegseth'), ('the', 'unknown'),
}
KEEP_RUNS |= {
    ('an', 'army', 'sentinel', 'just', 'reprimanded'),
    ('defense', 'secretary', 'pete', "hegseth's", 'group'),
    ('at', 'the', 'tomb', 'of', 'the', 'unknown'),
    ('soldier', "here's", 'what', 'we', 'know'),
    ('it', 'happened', 'wednesday', 'on', 'veterans', 'day'),
    ('after', 'a', 'wreath-laying', 'ceremony'),
    ('at', 'arlington', 'national', 'cemetery'),
    ('hegseth', 'his', 'wife', 'and', 'several', 'aides'),
    ('posed', 'for', 'photos', 'on', 'the', 'steps'),
    ('in', 'front', 'of', 'the', 'tomb', 'as', 'they', 'walked', 'away'),
    ('someone', 'in', 'the', 'group', 'laughed'),
    ('the', 'sentinel', 'stopped', 'and', 'called', 'out'),
    ('all', 'visitors', 'will', 'maintain', 'an', 'atmosphere'),
    ('of', 'silence', 'and', 'respect', 'at', 'all', 'times'),
    ('pentagon', 'spokesman', 'sean', 'parnell', 'said'),
    ('the', 'soldier', 'correctly', 'and', 'respectfully'),
    ('reminded', 'everyone', 'to', 'maintain', 'decorum'),
    ('sentinels', 'guard', 'the', 'tomb', 'around', 'the', 'clock'),
    ('and', 'they', 'routinely', 'correct', 'visitors'),
    ('was', 'this', 'a', 'lapse', 'in', 'decorum'),
    ('or', 'a', 'routine', 'reminder'),
    ('tell', 'me', 'in', 'the', 'comments', 'and', 'follow', 'for', 'more'),
}
BREAK_AFTER |= {'know','cemetery','laughed','times','visitors','reminder','more','group','tomb','Wednesday','Day','photos','decorum','clock','out','away','correctly','reprimanded','Parnell','said','aides','steps','atmosphere'}


KEEP_PAIRS |= {
    ('jensen', 'huang'), ('colette', 'kress'), ('harvey', 'jones'),
    ('board', 'member'), ('finance', 'chief'), ('interim', 'c e o'),
    ('interim', 'ceo'), ('first-ever', 'chair'), ('no', 'reason'),
    ('two', 'affairs'), ('new', 'york'), ('york', 'times'),
    ('the', 'guardian'), ('thirteen', 'percent'), ('seven', 'percent'),
    ('morning', 'trading'), ('three', 'hundred'),
    ('twenty', 'billion'), ('keep', 'its'), ('its', 'lead'),
    ('the', 'comments'), ('chinese', 'intelligence'), ('intelligence', 'asset'),
    ('suspected', 'chinese'), ('u.s.', 'officials'), ('stepped', 'down'),
    ('longtime', 'ceo'), ('effective', 'immediately'), ('gave', 'no'),
    ('built', 'it'), ('tell', 'me'), ('who', 'built'), ('on', 'the'), ('the', 'day'),
    ('three', 'hundred'),
}
KEEP_RUNS |= {
    ('tell', 'me', 'in', 'the', 'comments'),
    ('today', 'effective', 'immediately'),
    ('resignation', 'on', 'wednesday'),
    ('thirteen', 'percent', 'at', 'the', 'open'),
    ('by', 'mid-morning', 'they', 'were', 'down'),
    ('a', 'loss', 'of', 'more', 'than', 'three', 'hundred'),
    ('twenty', 'billion', 'dollars'),
    ('about', 'seven', 'percent', 'on', 'the', 'day'),
    ('on', 'the', 'day'),
    ('suspected', 'chinese', 'intelligence', 'asset'),
    ('jensen', 'huang'),
    ('colette', 'kress'),
    ('harvey', 'jones'),
    ('first-ever', 'chair'),
    ('keep', 'its', 'lead'),
    ('u.s.', 'officials', 'call'),
    ('who', 'built', 'it'),
}
BREAK_AFTER |= {'out','immediately','today','Thursday','Wednesday','member','chair','reason','asset','open','trading','value','more','it','affairs','successor','job','thirteen','seven'}
BREAK_BEFORE |= {'jensen','finance','the','this','can','tell','including'}


KEEP_PAIRS |= {
    ('chris', 'van'), ('van', 'hollen'), ('chuck', 'schumer'),
    ('majority', 'leader'), ('senate', 'majority'), ('senate', 'democrats'),
    ('twenty', 'seventeen'), ('status', 'quo'), ('working', 'people'),
    ('new', 'leadership'), ('the', 'votes'), ('the', 'favorite'),
    ('the', 'underdog'), ('more', 'than'), ('than', 'ten'), ('ten', 'senators'),
    ('bernie', 'sanders'), ('angus', 'king'), ('world', 'series'),
    ('secret', 'ballot'), ('december', 'first'), ('the', 'comments'),
    ('tell', 'me'), ('maryland', 'senator'),
}
KEEP_RUNS |= {
    ('chris', 'van', 'hollen'),
    ('chuck', 'schumer'),
    ('senate', 'majority', 'leader'),
    ('senate', 'democrats'),
    ('twenty', 'seventeen'),
    ('status', 'quo'),
    ('working', 'people'),
    ('bernie', 'sanders'),
    ('angus', 'king'),
    ('the', 'world', 'series'),
    ('world', 'series'),
    ('secret', 'ballot'),
    ('december', 'first'),
    ('more', 'than', 'ten', 'senators'),
    ('simple', 'majority'),
    ('to', 'keep', 'the', 'job'),
    ('tell', 'me', 'in', 'the', 'comments', 'and', 'follow', 'for', 'more'),
    ('maryland', 'senator', 'chris', 'van', 'hollen'),
}
KEEP_PAIRS |= {
    ('fox','news'),('president','trump'),('shenzhen','china'),('jacqui','heinrich'),('midterm','elections'),('health','care'),('this','month'),
    ('pretty','amazing'),('amazing','level'),('white','house'),
    ('unbelievably','productive'),('do','better'),('they','won'),
    ('nasty','game'),('make','deals'),('the','veto'),('the','pardon'),
    ('the','senate'),('the','house'),('the','presidency'),
    ('the','comments'),('tell','me'),('hit','follow'),
}
KEEP_RUNS |= {
    ('fox','news'),
    ('president','trump'),
    ('shenzhen','china'),
    ('jacqui','heinrich'),
    ('midterm','elections'),
    ('health','care'),
    ('pretty','amazing','level'),
    ('the','white','house'),
    ('unbelievably','productive'),
    ('they','won'),
    ('nasty','game'),
    ('make','deals'),
    ('the','house','and','the','senate'),
    ('tell','me','in','the','comments'),
    ('hit','follow','for','more','news'),
}
KEEP_PAIRS |= {
    ('grand','theft'),('theft','auto'),('d.e.','cix'),
    ('thirty-three','terabits'),('twenty-five','percent'),
    ('two','hundred'),('hundred','twelve'),('twelve','gigabytes'),
    ('seven','point'),('point','nine'),('nine','million'),
    ('three','point'),('point','three'),('point','two'),
    ('one','point'),('point','five'),('five','million'),
    ('streams','charts'),('playstation','5'),('local','time'),
    ('wednesday','evening'),('game-category','peak'),('worldwide','rollout'),('close','behind'),('p.c.','version'),
    ('the','comments'),('tell','me'),('hit','follow'),
}
KEEP_RUNS |= {
    ('grand','theft','auto'),
    ('d.e.','cix'),
    ('thirty-three','terabits'),
    ('twenty-five','percent'),
    ('two','hundred','twelve','gigabytes'),
    ('seven','point','nine','million'),
    ('three','point','three','million'),
    ('three','point','two','million'),
    ('one','point','five','million'),
    ('streams','charts'),
    ('playstation','5'),
    ('wednesday','evening'),
    ('worldwide','rollout','began'),
    ('close','behind'),
    ('p.c.','version'),
    ('tell','me','in','the','comments'),
}
KEEP_PAIRS |= {
    ('stock','markets'),('wall','street'),('a.i.','boom'),('a.i.','companies'),
    ('nikkei','two'),('two','twenty-five'),('five','percent'),('six','percent'),
    ('south','korea'),('more','than'),('softbank','sank'),
    ('fourteen','point'),('point','five'),('five','percent'),
    ('two','years'),('eleven','hundred'),('hundred','points'),
    ('two','point'),('point','two'),('point','three'),('three','percent'),
    ('s','and'),('and','p'),('p','500'),('two','percent'),
    ('stock','market'),('market','debut'),('two','thousand'),('thousand','twenty'),
    ('worst','week'),('worst','day'),('tell','me'),('hit','follow'),
}
KEEP_RUNS |= {
    ('wall','street'),
    ('a.i.','boom'),
    ('nikkei','two','twenty-five'),
    ('five','percent'),
    ('more','than','five','percent'),
    ('more','than','six','percent'),
    ('south','korea'),
    ('fourteen','point','five','percent'),
    ('more','than','two','years'),
    ('eleven','hundred','points'),
    ('two','point','two','percent'),
    ('two','point','three','percent'),
    ('s','and','p','500'),
    ('two','percent'),
    ('stock','market','debut'),
    ('two','thousand','twenty'),
    ('worst','week'),
    ('tell','me','in','the','comments'),
}
KEEP_PAIRS |= {
    ('cruise','missile'),('nato','member'),('early','friday'),
    ('defense','minister'),('thirty-one','miles'),('ukrainian','border'),
    ('suspected','missile'),('jet-powered','drone'),('nobody','was'),
    ('donald','tusk'),('intentional','provocation'),('no','coincidence'),
    ('military','exercises'),('western','military'),
    ('secretary','general'),('mark','rutte'),('polish','airspace'),
    ('nato','jets'),('were','scrambled'),
    ('four','hundred'),('hundred','drones'),('one','hundred'),
    ('hundred','ten'),('ten','missiles'),('twenty-seven','ballistic'),
    ('ballistic','missiles'),('largest','attacks'),
    ('eight','people'),('were','killed'),('dnipro','river'),
    ('vladimir','putin'),('painful','retaliation'),('crimean','bridge'),
    ('tell','me'),('hit','follow'),
}
KEEP_RUNS |= {
    ('cruise','missile'),
    ('nato','member','poland'),
    ('early','friday'),
    ('defense','minister'),
    ('thirty-one','miles'),
    ('ukrainian','border'),
    ('jet-powered','drone'),
    ('donald','tusk'),
    ('intentional','provocation'),
    ('no','coincidence'),
    ('western','military','exercises'),
    ('secretary','general'),
    ('mark','rutte'),
    ('polish','airspace'),
    ('nato','jets','were','scrambled'),
    ('four','hundred','drones'),
    ('one','hundred','ten','missiles'),
    ('twenty-seven','ballistic','missiles'),
    ('eight','people','were','killed'),
    ('dnipro','river'),
    ('vladimir','putin'),
    ('crimean','bridge'),
    ('tell','me','in','the','comments'),
}
KEEP_PAIRS |= {
    ('president','trump'),('tremendous','tax'),('data','centers'),
    ('a.i.','data'),('white','house'),('news','conference'),
    ('trip','to'),('to','asia'),('our','country'),
    ('build','data'),('outside','of'),('of','our'),
    ('own','officials'),('tax','rate'),('would','be'),
    ('american','firms'),('fifteen','billion'),('billion','dollar'),
    ('in','finland'),
    ('singled','out'),('midterm','issue'),('cnbc','survey'),
    ('sixty-four','percent'),('ten','miles'),('of','home'),
    ('shut','them'),('them','off'),('a.i.','boom'),
    ('raise','costs'),('tell','me'),('hit','follow'),
}
KEEP_RUNS |= {
    ('president','trump'),
    ('tremendous','tax'),
    ('a.i.','data','centers'),
    ('data','centers'),
    ('white','house'),
    ('news','conference'),
    ('trip','to','asia'),
    ('own','officials'),
    ('tax','rate'),
    ('fifteen','billion','dollar'),
    ('singled','out'),
    ('midterm','issue'),
    ('cnbc','survey'),
    ('sixty-four','percent'),
    ('ten','miles','of','home'),
    ('shut','them','off'),
    ('a.i.','boom'),
    ('tell','me','in','the','comments'),
}
KEEP_PAIRS |= {
    ('special','forces'),('cartel','boss'),('chapo','isidro'),
    ('f.b.i.','s'),('ten','most'),('most','wanted'),
    ('wanted','fugitives'),('defense','ministry'),('friday','night'),
    ('in','guasave'),('of','sinaloa'),('second','in'),
    ('in','command'),('financial','operator'),
    ('gunfire','and'),('and','explosives'),('mexico','city'),
    ('air','force'),('force','plane'),('fausto','isidro'),
    ('isidro','meza'),('meza','flores'),('five','million'),
    ('million','dollars'),('twenty','years'),
    ('trump','administration'),('baseball','game'),
    ('burned','vehicles'),('nearby','towns'),
    ('tell','me'),('hit','follow'),
}
KEEP_RUNS |= {
    ('special','forces'),
    ('chapo','isidro'),
    ('ten','most','wanted'),
    ('most','wanted','fugitives'),
    ('defense','ministry'),
    ('friday','night'),
    ('state','of','sinaloa'),
    ('second','in','command'),
    ('financial','operator'),
    ('gunfire','and','explosives'),
    ('mexico','city'),
    ('air','force','plane'),
    ('fausto','isidro','meza','flores'),
    ('five','million','dollars'),
    ('twenty','years'),
    ('trump','administration'),
    ('baseball','game'),
    ('burned','vehicles'),
    ('tell','me','in','the','comments'),
}
KEEP_PAIRS |= {
    ('president','trump'),('said','saturday'),('credit','card'),
    ('card','interest'),('interest','rates'),('ten','percent'),
    ('fox','news'),('news','interview'),('would','do'),
    ('credit','card'),('card','companies'),('too','high'),
    ('one-year','cap'),('back','in'),('in','january'),
    ('took','effect'),('take','control'),('elizabeth','warren'),
    ('banking','committee'),('ready','to'),('to','go'),
    ('twenty-two','percent'),('last','quarter'),('federal','reserve'),
    ('one','point'),('point','three'),
    ('trillion','dollars'),('card','balances'),
    ('less','credit'),('credit','scores'),('free','enterprise'),
    ('all','for'),('ten','percent'),('credit','cards'),
    ('all','into'),('into','it'),('more','than'),('than','twice'),
    ('proposed','cap'),('signed','into'),('into','law'),
    ('tell','me'),('hit','follow'),
}
KEEP_RUNS |= {
    ('president','trump'),
    ('credit','card','interest','rates'),
    ('ten','percent'),
    ('fox','news'),
    ('credit','card','companies'),
    ('too','high'),
    ('one-year','cap'),
    ('back','in','january'),
    ('elizabeth','warren'),
    ('banking','committee'),
    ('ready','to','go'),
    ('twenty-two','percent'),
    ('federal','reserve'),
    ('one','point','three'),
    ('trillion','dollars','in','card','balances'),
    ('card','balances'),
    ('credit','scores'),
    ('free','enterprise'),
    ('ten','percent','cap'),
    ('credit','cards'),
    ('all','into','it'),
    ('more','than','twice'),
    ('proposed','cap'),
    ('signed','into','law'),
    ('tell','me','in','the','comments'),
}
KEEP_PAIRS |= {
    ('climate','talks'),('in','turkey'),('european','union'),
    ('main','deal'),('on','sunday'),('fossil','fuels'),
    ('climate','minister'),('the','e.u.'),('would','not'),
    ('marshall','islands'),('climate','change'),
    ('also','objected'),
    ('in','antalya'),('on','friday'),('forty-four','hours'),
    ('into','overtime'),('no','consensus'),('main','text'),
    ('not','adopted'),
    ('two','hundred'),('hundred','countries'),('two','weeks'),
    ('move','away'),('carbon','capture'),
    ('smaller','decisions'),('cover','deal'),('climate','summit'),
    ('two','thousand'),('thousand','nine'),
    ('tell','me'),('hit','follow'),
}
KEEP_RUNS |= {
    ('climate','talks'),
    ('european','union'),
    ('main','deal'),
    ('fossil','fuels'),
    ('climate','minister'),
    ('the','e.u.'),
    ('marshall','islands'),
    ('climate','change'),
    ('also','objected'),
    ('forty-four','hours'),
    ('into','overtime'),
    ('no','consensus'),
    ('not','adopted'),
    ('two','hundred','countries'),
    ('two','weeks'),
    ('carbon','capture'),
    ('cover','deal'),
    ('two','thousand','nine'),
    ('tell','me','in','the','comments'),
}
KEEP_PAIRS |= {
    ('f.b.i.','is'),('apparent','hack'),('national','crime'),
    ('crime','database'),('police','departments'),('the','country'),
    ('stolen','property'),('criminal','histories'),
    ('traffic','stops'),('and','investigations'),
    ('just','heard'),('not','good'),('declined','to'),
    ('to','comment'),('if','any'),('was','taken'),
    ('recent','months'),('hacking','group'),
    ('thirty-eight','thousand'),('f.b.i.','employees'),
    ('two','cases'),('are','connected'),
    ('a.b.c.','news'),('coming','back'),('their','safety'),
    ('agencies','nationwide'),('police','databases'),
    ('tell','me'),('hit','follow'),
}
KEEP_RUNS |= {
    ('national','crime','database'),
    ('police','departments'),
    ('stolen','property'),
    ('criminal','histories'),
    ('traffic','stops'),
    ('just','heard'),
    ('not','good'),
    ('declined','to','comment'),
    ('was','taken'),
    ('recent','months'),
    ('thirty-eight','thousand'),
    ('f.b.i.','employees'),
    ('two','cases'),
    ('a.b.c.','news'),
    ('their','safety'),
    ('agencies','nationwide'),
    ('police','databases'),
    ('tell','me','in','the','comments'),
}
KEEP_PAIRS |= {
    ('russian','warship'),('early','sunday'),('sea','drones'),
    ('in','libya'),('in','benghazi'),('the','merkury'),
    ('russian','navy'),('navy','corvette'),('back','to'),
    ('to','russia'),('satellite','images'),('still','visible'),
    ('the','a.p.'),('were','launched'),('at','least'),
    ('were','intercepted'),('the','warship'),('an','explosion'),
    ('no','casualties'),('claimed','responsibility'),
    ('not','commented'),('western','libya'),
    ('independently','confirmed'),('a','claim'),
    ('eastern','government'),("libya's",'sovereignty'),
    ('a','thousand'),('thousand','miles'),('from','ukraine'),
    ('beyond','europe'),('tell','me'),('hit','follow'),
}
KEEP_RUNS |= {
    ('russian','warship'),
    ('early','sunday'),
    ('sea','drones'),
    ('the','merkury'),
    ('russian','navy','corvette'),
    ('back','to','russia'),
    ('satellite','images'),
    ('still','visible'),
    ('the','a.p.'),
    ('were','intercepted'),
    ('no','casualties'),
    ('claimed','responsibility'),
    ('not','commented'),
    ('western','libya'),
    ('independently','confirmed'),
    ('thousand','miles'),
    ('from','ukraine'),
    ('tell','me','in','the','comments'),
}
KEEP_PAIRS |= {
    ('house','democrats'),('fifty-eight','seats'),('nineteen','ninety-two'),
    ('was','hit'),('in','north'),('north','carolina'),
    ('chuck','hubbard'),('virginia','foxx'),
    ('the','recount'),('elections','board'),
    ('thirty','votes'),('later','conceded'),
    ('gained','forty-four'),('house','seats'),('so','far'),
    ('picked','up'),('two','thousand'),('thousand','eighteen'),
    ('still','uncalled'),('louisiana','runoffs'),('in','december'),
    ('at','least'),('seventy-three','seats'),
    ('two','hundred'),('hundred','eighteen'),
    ('a','majority'),('democratic','house'),
    ('this','century'),('house','historian'),
    ('in','january'),('close','votes'),
    ('washington','works'),('tell','me'),('hit','follow'),
}
KEEP_RUNS |= {
    ('house','democrats'),
    ('nineteen','ninety-two'),
    ('north','carolina'),
    ('chuck','hubbard'),
    ('virginia','foxx'),
    ('thirty','votes'),
    ('house','seats'),
    ('gained','forty-four'),
    ('two','thousand','eighteen'),
    ('still','uncalled'),
    ('louisiana','runoffs'),
    ('seventy-three','seats'),
    ('two','hundred','eighteen'),
    ('this','century'),
    ('house','historian'),
    ('in','january'),
    ('tell','me','in','the','comments'),
}
KEEP_PAIRS |= {
    ("nvidia's",'board'),('jensen','huang'),('as','c.e.o.'),
    ('surprise','reversal'),('announced','monday'),
    ('thirty-one','percent'),('broad','rally'),
    ('this','month'),('chinese','spy'),
    ('rejected','his'),('to','return'),('reversed','course'),
    ('senior','levels'),('u.s.','government'),
    ('national','security'),('security','risk'),
    ('still','underway'),('will','cooperate'),
    ('c.n.b.c.','that'),('the','board'),
    ('nothing','wrong'),('effective','immediately'),
    ('five','hundred'),('four','point'),('point','seven'),
    ('seven','percent'),('a','half'),('half','percent'),
    ('a','trillion'),('trillion','dollars'),('market','value'),
    ('single','day'),('still','open'),
    ('tell','me'),('hit','follow'),
}
KEEP_RUNS |= {
    ('jensen','huang'),
    ('thirty-one','percent'),
    ('chinese','spy'),
    ('reversed','course'),
    ('u.s.','government'),
    ('national','security','risk'),
    ('will','cooperate'),
    ('nothing','wrong'),
    ('effective','immediately'),
    ('four','point','seven','percent'),
    ('six','and','a','half','percent'),
    ('trillion','dollars'),
    ('tell','me','in','the','comments'),
}
KEEP_PAIRS |= {
    ('u.s.','jury'),('tech','giant'),('trade','secrets'),
    ('bank','fraud'),('came','tuesday'),('federal','court'),
    ('twelve','counts'),('two','months'),
    ('to','obstruct'),('obstruct','justice'),
    ('to','banks'),('in','iran'),('american','companies'),
    ('justice','department'),('the','u.s.'),
    ('factual','basis'),('it','lost'),
    ('company','lawyer'),('significant','overreach'),
    ('twenty','eighteen'),('twenty','twenty-seven'),
    ('large','fines'),('appeals','courts'),
    ('tech','firms'),('tell','me'),('hit','follow'),
}
KEEP_RUNS |= {
    ('trade','secrets'),
    ('bank','fraud'),
    ('federal','court'),
    ('twelve','counts'),
    ('two','months'),
    ('to','obstruct','justice'),
    ('american','companies'),
    ('justice','department'),
    ('factual','basis'),
    ('significant','overreach'),
    ('twenty','eighteen'),
    ('twenty','twenty-seven'),
    ('appeals','courts'),
    ('tell','me','in','the','comments'),
}
BREAK_AFTER |= {'leader','seventeen','job','leadership','support','change','Series','favorite','underdog','Thursday','first','majority'}
BREAK_BEFORE |= {'Van','Schumer','Senator','Democratic','Who','Tell','Independent'}


KEEP_PAIRS |= {('chuck','schumer'),('majority','leader'),('next','congress'),('secret','ballot'),('closed','doors'),('chris','van'),('van','hollen'),('thirty','eight'),('progressive','groups'),('new','face'),('fifty','six'),('newly','elected'),('already','united')}
KEEP_RUNS |= {('sticking','with','chuck','schumer'),('chuck','schumer'),('majority','leader'),('next','congress'),('secret','ballot'),('behind','closed','doors'),('chris','van','hollen'),('van','hollen'),('thirty','eight','to','twelve'),('progressive','groups'),('new','face'),('fifty','six','seats'),('newly','elected','senators'),('already','united'),('weeks','long','public','campaign')}


KEEP_PAIRS |= {('southern','california'),('torrential','rain'),('flood','watches'),('weather','service'),('life-threatening','flooding'),('stay','off'),('karen','bass'),('work','from'),('from','home'),('santa','clarita'),('ventura','county'),('debris','flow'),('eight','inches'),('universal','studios'),('berry','farm'),('late','afternoon'),('flooding','risks')}
KEEP_RUNS |= {('southern','california'),('torrential','rain'),('flood','watches'),('life-threatening','flooding'),('stay','off','the','roads'),('karen','bass'),('work','from','home'),('santa','clarita'),('ventura','county'),('debris','flow'),('eight','inches','of','rain'),('universal','studios'),('late','afternoon'),('flooding','risks','remained')}


KEEP_PAIRS |= {('jeffrey','epstein'),('four','hundred'),('hundred','nineteen'),('nineteen','to'),('attorneys','general'),('justice','department'),('thomas','massie'),('house','leadership'),('last','year'),('deeply','flawed'),('victims','names'),('the','senate'),('the','president'),('lopsided','vote')}
KEEP_RUNS |= {('jeffrey','epstein'),('four','hundred','nineteen','to','four'),('attorneys','general'),('justice','department'),('thomas','massie'),('house','leadership'),('deeply','flawed'),('victims','names'),('the','senate')}


KEEP_PAIRS |= {('warren','buffett'),('ninety','six'),('berkshire','hathaway'),('chairman','emeritus'),('cause','of'),('of','death'),('greg','abel'),('howard','buffett'),('excellent','hands'),('nineteen','thirty'),('sixty','five'),('textile','mill'),('sixty','billion'),('thanksgiving','message'),('charlie','munger')}
KEEP_RUNS |= {('warren','buffett'),('ninety','six'),('berkshire','hathaway'),('chairman','emeritus'),('cause','of','death'),('greg','abel'),('howard','buffett'),('excellent','hands'),('nineteen','thirty'),('nineteen','sixty','five'),('sixty','billion','dollars'),('thanksgiving','message'),('charlie','munger')}

KEEP_PAIRS |= {('new','jersey'),('police','officer'),('late','tuesday'),('early','wednesday'),('three','towns'),('stafford','township'),('gunshot','wounds'),('fifteen','year'),('year','old'),('seven','year'),('barnegat','township'),('evan','sands'),('lacey','township'),('returned','fire'),('life','threatening'),('ocean','county'),('forty','year'),('acevedo','rodriguez'),('ongoing','threat'),('the','public'),('the','comments'),('hit','follow')}
KEEP_RUNS |= {('new','jersey'),('police','officer'),('late','tuesday'),('early','wednesday'),('three','towns'),('stafford','township'),('gunshot','wounds'),('fifteen','year','old'),('seven','year','old'),('barnegat','township'),('evan','sands'),('lacey','township'),('returned','fire'),('ocean','county'),('forty','year','old'),('the','public'),('hit','follow','for','more','news')}

KEEP_PAIRS |= {('supreme','court'),('ar-15','style'),('style','rifles'),('cook','county'),('dozen','states'),('trump','administration'),('common','use'),('solicitor','general'),('cannot','be'),('unusually','dangerous'),('john','roberts'),('elena','kagan'),('machine','guns'),('sonia','sotomayor'),('many','people'),('sandy','hook'),('next','june'),('in','effect'),('the','constitution'),('the','comments'),('hit','follow')}
KEEP_RUNS |= {('supreme','court'),('ar-15','style','rifles'),('cook','county'),('dozen','states'),('trump','administration'),('common','use'),('solicitor','general'),('unusually','dangerous'),('john','roberts'),('elena','kagan'),('machine','guns'),('sonia','sotomayor'),('sandy','hook'),('next','june'),('the','constitution'),('hit','follow','for','more','news')}

KEEP_PAIRS |= {('jeffrey','epstein'),('president','trump'),('voice','vote'),('no','objections'),('attorneys','general'),('more','records'),('four','hundred'),('hundred','nineteen'),('nineteen','to'),('white','house'),('justice','department'),('deeply','flawed'),('required','by'),('senate','gallery'),('the','president'),('the','comments'),('hit','follow')}
KEEP_RUNS |= {('jeffrey','epstein'),('president','trump'),('voice','vote'),('no','objections'),('attorneys','general'),('four','hundred','nineteen','to','four'),('white','house'),('justice','department'),('deeply','flawed'),('senate','gallery'),('hit','follow','for','more','news')}

KEEP_PAIRS |= {('warming','were'),('were','both'),('both','factors'),('they','helped'),('helped','drive'),('drive','the'),('the','spike'),('unless','emissions'),('emissions','fall'),('fall','quickly'),('tell','me'),('me','in'),('in','the'),('comments','and'),('pre-industrial','levels'),('climate','service'),('two','point'),('point','zero'),('zero','five'),('eighteen','fifty'),('nineteen','hundred'),('three','point'),('point','seven'),('twenty','twenty'),('twenty','three'),('seven','or'),('or','eight'),('eight','years'),('el','nino'),('one','point'),('point','seven'),('seven','eight'),('point','three'),('paris','climate'),('climate','goal'),('longer','period'),('the','comments'),('hit','follow')}
KEEP_RUNS |= {('warming','were','both','factors'),('they','helped','drive','the','spike'),('unless','emissions','fall','quickly'),('other','people','were','wounded'),('german','officials','called'),('the','strike','unacceptable'),('tell','me','in','the','comments','and'),('pre-industrial','levels'),('climate','service'),('two','point','zero','five'),('eighteen','fifty'),('nineteen','hundred'),('three','point','seven'),('twenty','twenty','three'),('seven','or','eight','years'),('el','nino'),('one','point','seven','eight'),('two','point','three'),('paris','climate','goal'),('hit','follow','for','more','news')}

KEEP_PAIRS |= {('wounded','in'),('in','the'),('the','attack'),('called','that'),('that','strike'),('strike','unacceptable'),('tell','me'),('me','in'),('comments','and'),('shopping','mall'),('four','people'),('third','straight'),('straight','day'),('daytime','attacks'),('vitali','klitschko'),('obolon','district'),('volodymyr','zelensky'),('one','after'),('after','another'),('five','years'),('german','embassy'),('united','states'),('peace','deal'),('the','comments'),('hit','follow'),('kyiv','on'),('mayor','vitali')}
KEEP_RUNS |= {('other','people','were','wounded'),('german','officials','called'),('the','strike','unacceptable'),('tell','me','in','the','comments','and'),('shopping','mall'),('four','people'),('third','straight','day'),('daytime','attacks'),('vitali','klitschko'),('obolon','district'),('volodymyr','zelensky'),('one','after','another'),('five','years'),('german','embassy'),('united','states'),('peace','deal'),('hit','follow','for','more','news')}

KEEP_PAIRS |= {('five','hundred'),('hundred','troops'),('sixty','days'),('news','conference'),('jasper','jeffers'),('major','general'),('stabilization','force'),('basic','security'),('southern','city'),('peace','plan'),('twenty','point'),('point','peace'),('initial','deployment'),('hit','follow'),('the','comments'),('peace','deal')}
KEEP_RUNS |= {('five','hundred','troops'),('sixty','days'),('news','conference'),('jasper','jeffers'),('major','general'),('international','stabilization','force'),('basic','security'),('twenty','point','peace','plan'),('initial','deployment'),('hit','follow','for','more','news'),('tell','me','in','the','comments','and')}


KEEP_PAIRS |= {('jensen','huang'),('senate','banking'),('banking','committee'),('public','congressional'),('congressional','hearing'),('closed-door','interview'),('house','lawmakers'),('earlier','this'),('this','week'),('advanced','chips'),('his','belief'),('restricted','chips'),('sensitive','information'),('chinese','intelligence'),('elizabeth','warren'),('national','security'),('president','trump'),('reinstate','huang'),('compliance','jobs'),('chip','smuggling'),('the','comments'),('hit','follow'),('chief','executive'),('united','states'),('tighter','rules'),('chip','exports')}
KEEP_RUNS |= {('jensen','huang'),('senate','banking','committee'),('public','congressional','hearing'),('closed-door','interview'),('house','lawmakers'),('earlier','this','week'),('advanced','chips'),('restricted','chips'),('sensitive','information'),('chinese','intelligence'),('elizabeth','warren'),('national','security'),('president','trump'),('compliance','jobs'),('chip','smuggling'),('united','states'),('tighter','rules'),('chip','exports'),('hit','follow','for','more','news'),('tell','me','in','the','comments','and')}


KEEP_PAIRS |= {('gadi','eisenkot'),('naftali','bennett'),('benjamin','netanyahu'),('prime','minister'),('arab-led','parties'),('coalition','talks'),('coalition','deal'),('wednesday','night'),('party','leader'),('forty','eight'),('one','hundred'),('hundred','twenty'),('two','week'),('week','extension'),('sunday','deadline'),('the','comments'),('hit','follow'),('minority','government'),('joint','list'),('isaac','herzog')}
KEEP_RUNS |= {('gadi','eisenkot'),('naftali','bennett'),('prime','minister','benjamin','netanyahu'),('arab-led','parties'),('wednesday','night'),('party','leader'),('forty','eight'),('one','hundred','twenty'),('two','week','extension'),('misses','the','sunday','deadline'),('before','the','sunday','deadline'),('minority','government'),('hit','follow','for','more','news'),('tell','me','in','the','comments','and')}


KEEP_PAIRS |= {('nobel','peace'),('peace','prize'),('labour','party'),('jorgen','watne'),('watne','frydnes'),('six','year'),('year','term'),('second','term'),('sturla','stalsett'),('five','member'),('member','committee'),('prime','minister'),('independently','confirmed'),('eight','days'),('navi','pillay'),('the','comments'),('hit','follow'),('politically','controlled'),('public','reason'),('governing','labour')}
KEEP_RUNS |= {('nobel','peace','prize'),('labour','party'),('jorgen','watne','frydnes'),('six','year','term'),('second','term'),('sturla','stalsett'),('five','member','committee'),('award','is','politically','controlled'),('prime','minister'),('independently','confirmed'),('eight','days'),('former','judge','navi','pillay'),('hit','follow','for','more','news'),('tell','me','in','the','comments','and')}


KEEP_PAIRS |= {('nuclear','weapons'),('weapons','research'),('research','center'),('federal','nuclear'),('nuclear','center'),('closed','city'),('city','of'),('of','sarov'),('four','hundred'),('hundred','kilometers'),('southeast','of'),('of','moscow'),('powder','charge'),('charge','detonated'),('conventional','ammunition'),('routine','procedure'),('nuclear','materials'),('experimental','assembly'),('assembly','section'),('emergency','situations'),('situations','ministry'),('normal','limits'),('government','commission'),('under','control'),('radioactive','release'),('the','comments'),('hit','follow')}
KEEP_RUNS |= {('nuclear','weapons','research','center'),('federal','nuclear','center'),('closed','city','of','sarov'),('four','hundred','kilometers'),('southeast','of','moscow'),('powder','charge','detonated'),('conventional','ammunition'),('routine','procedure'),('nuclear','materials','were','not','stored'),('experimental','assembly','section'),('emergency','situations','ministry'),('within','normal','limits'),('no','threat','to','the','public'),('government','commission','is','investigating'),('the','kremlin','said','the','situation'),('is','under','control'),('support','the','victims','families'),('radioactive','release'),('hit','follow','for','more','news'),('tell','me','in','the','comments','and')}


KEEP_PAIRS |= {('six','thousand'),('thousand','positions'),('ninety','thousand'),('thousand','jobs'),('labor','department'),('four','percent'),('last','year'),('labor','force'),('leisure','and'),('and','hospitality'),('thirty','one'),('one','thousand'),('straight','month'),('transportation','and'),('and','warehousing'),('thirteen','thousand'),('seventy','eight'),('eight','thousand'),('federal','reserve'),('interest','rates'),('rates','next'),('next','week'),('labor','market'),('the','comments'),('hit','follow')}
KEEP_RUNS |= {('six','thousand','positions'),('ninety','thousand','jobs'),('labor','department'),('four','percent'),('january','of','last','year'),('that','drop','came','largely','because'),('one','hundred','seventy','eight','thousand'),('people','left','the','labor','force'),('leisure','and','hospitality'),('thirty','one','thousand','jobs'),('second','straight','month'),('transportation','and','warehousing'),('thirteen','thousand'),('september','and','october','combined'),('federal','reserve'),('interest','rates','next','week'),('labor','market','loses','momentum'),('hit','follow','for','more','news'),('tell','me','in','the','comments','and')}


KEEP_PAIRS |= {('john','bolton'),('national','security'),('security','adviser'),('six','months'),('federal','prison'),('classified','information'),('five','years'),('theodore','chuang'),('defense','information'),('eighteen','charges'),('profoundly','sorry'),('erred','seriously'),('one','thousand'),('thousand','pages'),('diary','entries'),('two','point'),('point','two'),('two','five'),('five','million'),('million','dollar'),('dollar','fine'),('second','term'),('the','comments'),('hit','follow')}
KEEP_RUNS |= {('national','security','adviser'),('john','bolton'),('six','months','in','federal','prison'),('classified','information'),('five','years'),('judge','theodore','chuang'),('eighteen','charges'),('profoundly','sorry'),('erred','seriously'),('one','thousand','pages'),('diary','entries'),('two','point','two','five','million'),('national','security'),('president','trump','second','term'),('hit','follow','for','more','news'),('tell','me','in','the','comments','and')}


KEEP_PAIRS |= {('united','states'),('masoud','pezeshkian'),('peaceful','resolution'),('self','defense'),('three','times'),('past','talks'),('new','proposals'),('israeli','strikes'),('in','february'),('recent','weeks'),('the','gulf'),('in','islamabad'),('naval','blockade'),('heavier','sanctions'),('the','comments'),('hit','follow')}
KEEP_RUNS |= {('united','states'),('masoud','pezeshkian'),('peaceful','resolution'),('self','defense'),('three','times'),('past','talks'),('new','proposals'),('israeli','strikes'),('in','february'),('recent','weeks'),('in','the','gulf'),('in','islamabad'),('naval','blockade'),('heavier','sanctions'),('hit','follow','for','more','news'),('tell','me','in','the','comments','and')}


KEEP_PAIRS |= {('southwest','pakistan'),('five','people'),('reko','diq'),('diq','project'),('chagai','district'),('four','civilians'),('security','official'),('were','killed'),('nine','hundred'),('hundred','fifty'),('foreign','nationals'),('two','dozen'),('dozen','hostages'),('its','citizens'),('separatist','group'),('claimed','responsibility'),('foreign','nationals'),('rescue','operation'),('still','underway'),('barrick','mining'),('local','authorities'),('baloch','separatist'),('separatist','militants'),('the','comments'),('hit','follow')}
KEEP_RUNS |= {('southwest','pakistan'),('five','people'),('reko','diq','project'),('chagai','district'),('four','civilians'),('security','official'),('nine','hundred','fifty'),('foreign','nationals'),('two','dozen','hostages'),('claimed','responsibility'),('rescue','operation'),('barrick','mining'),('local','authorities'),('baloch','separatist','militants'),('hit','follow','for','more','news'),('tell','me','in','the','comments','and')}

def _run_span(sw, i):
    # If sw[i] starts a kept run, return exclusive end index; else i+1
    for run in KEEP_RUNS:
        if i + len(run) <= len(sw) and tuple(_norm(sw[i+k][2]) for k in range(len(run))) == run:
            return i + len(run)
    return i + 1
def _inside_run(sw, j):
    # True if a cut at j would split a kept run
    for run in KEEP_RUNS:
        L=len(run)
        for s in range(max(0, j-L+1), j):
            e=s+L
            if e<=len(sw) and s<j<e and tuple(_norm(sw[s+k][2]) for k in range(L))==run:
                return True
    return False
def _fix_pairs(sw, i, target, n):
    # Never split a kept pair across a chunk boundary
    if target < n and target > i and _is_pair(sw[target - 1], sw[target]):
        if (target + 1 - i) <= MAX_WORDS:
            target = target + 1
        elif (target - 1 - i) >= 3:
            target = target - 1
        else:
            target = min(i + MAX_WORDS, n)
    # If the chunk starts on the second half of a pair, pull the first word in when possible
    # (handled by previous chunk). If ending leaves a lone pair-tail of <3 words, include it.
    if target < n and (n - target) < 3 and (target - i + (n - target)) <= MAX_WORDS:
        # don't swallow a pair start incorrectly; still avoid tiny leftovers later
        pass
    # Never cut inside a kept multi-word run (e.g. "zero point four")
    if _inside_run(sw, target):
        # push to end of the run if it still fits, else start the run in this chunk
        end = target
        for run in KEEP_RUNS:
            L=len(run)
            for s in range(max(0, target-L+1), target):
                e=s+L
                if e<=n and s<target<e and tuple(_norm(sw[s+k][2]) for k in range(L))==run:
                    if e - i <= MAX_WORDS:
                        end = e
                    elif s - i >= 3:
                        end = s
                    break
        target = end
    return min(target, i + MAX_WORDS, n)
MIN_CHUNK = 1.00
MAX_WORDS = 5
groups = []
by_seg = {}
for w in words:
    by_seg.setdefault(w[3], []).append(w)
for seg_i in sorted(by_seg):
    sw = by_seg[seg_i]
    i = 0
    n = len(sw)
    while i < n:
        target = None
        for j in range(min(i + MAX_WORDS, n), i + 2, -1):
            if j - i < 3 and j < n:
                continue
            if _inside_run(sw, j):
                continue
            if j - i >= 3 and (j == n or _is_break(sw[j - 1], sw[j] if j < n else None)):
                target = j
                break
        if target is None:
            target = min(i + 4, n)
            if target - i < 3 and target < n:
                target = min(i + 3, n)
        # Grow only up to MAX_WORDS for min spoken span; pad time later if still short
        while target < n and (target - i) < MAX_WORDS and (sw[target - 1][1] - sw[i][0]) < MIN_CHUNK:
            target += 1
        target = min(target, i + MAX_WORDS, n)
        target = _fix_pairs(sw, i, target, n)
        groups.append(list(sw[i:target]))
        i = target
# Merge short-duration groups only when combined length stays <= MAX_WORDS
changed = True
while changed:
    changed = False
    out = []
    for g in groups:
        if (out and out[-1][0][3] == g[0][3]
                and (out[-1][-1][1] - out[-1][0][0]) < MIN_CHUNK
                and len(out[-1]) + len(g) <= MAX_WORDS):
            out[-1] = out[-1] + g
            changed = True
        else:
            out.append(g)
    groups = out
# Hard split any leftover > MAX_WORDS
_split = []
for g in groups:
    k = 0
    while k < len(g):
        rem = len(g) - k
        if rem <= MAX_WORDS:
            take = rem
        elif rem == 6:
            take = 3
        elif rem in (7, 8):
            take = 4
        else:
            take = MAX_WORDS
        _split.append(g[k:k + take]); k += take
groups = _split
assert all(1 <= len(g) <= MAX_WORDS for g in groups), [len(g) for g in groups]
# Rebalance leftover 1-2 word chunks with the previous same-segment chunk
_m=[]
for g in groups:
    if _m and len(g) < 3 and _m[-1][0][3]==g[0][3]:
        comb=_m[-1]+g
        if len(comb) <= MAX_WORDS:
            _m[-1]=comb
        else:
            take=3 if len(comb)==6 else 4
            if len(comb)-take < 3:
                take=len(comb)-3
            _m[-1]=comb[:take]
            _m.append(comb[take:])
    else:
        _m.append(g)
groups=_m
assert all(3 <= len(g) <= MAX_WORDS for g in groups), [([w[2] for w in g], len(g)) for g in groups if not 3<=len(g)<=MAX_WORDS]
# Heal any pair still split across adjacent same-segment chunks
_h=[]
for g in groups:
    if _h and _h[-1][0][3]==g[0][3] and _is_pair(_h[-1][-1], g[0]):
        if len(_h[-1]) + 1 <= MAX_WORDS:
            _h[-1]=_h[-1]+[g[0]]; g=g[1:]
            if not g:
                continue
            if len(g) < 3 and _h and _h[-1][0][3]==g[0][3]:
                comb=_h[-1]+g
                if len(comb) <= MAX_WORDS:
                    _h[-1]=comb; continue
                take=3 if len(comb)==6 else 4
                if len(comb)-take < 3: take=len(comb)-3
                _h[-1]=comb[:take]; g=comb[take:]
        elif len(g)+1 <= MAX_WORDS:
            g=[_h[-1][-1]]+g; _h[-1]=_h[-1][:-1]
            if len(_h[-1]) < 3:
                # put the short leftover with this chunk if possible, else rebalance
                if len(_h[-1])+len(g) <= MAX_WORDS:
                    g=_h[-1]+g; _h.pop()
                else:
                    comb=_h[-1]+g
                    take=3 if len(comb)==6 else 4
                    if len(comb)-take < 3: take=len(comb)-3
                    _h[-1]=comb[:take]; g=comb[take:]
    if g:
        _h.append(g)
groups=_h
assert all(3 <= len(g) <= MAX_WORDS for g in groups), [([w[2] for w in g], len(g)) for g in groups if not 3<=len(g)<=MAX_WORDS]
# Repack so every chunk is on screen for at least MIN_CHUNK (1.0s).
# May exceed 5 words only when the caption still fits at CAP_FONT_FLOOR.
CAP_FONT_FLOOR = 46
CAP_MAX_WORDS = 10
def _font_ok(ws):
    if not ws or len(ws) > CAP_MAX_WORDS:
        return False
    # inter() is defined later in this module; load the caption face directly
    f = ImageFont.truetype('/usr/share/fonts/truetype/sand-box/google/Inter/Inter-VariableFont_opsz,wght.ttf', CAP_FONT_FLOOR)
    f.set_variation_by_axes([32, 900])
    # 1000px leaves room for stroke + 16px side margins at 1080
    return f.getlength(' '.join(w[2] for w in ws)) <= 1000 + 1e-6
def _spoken(ws):
    return ws[-1][1] - ws[0][0]
def _bad_cut(sw, j):
    if j<=0 or j>=len(sw):
        return False
    if _inside_run(sw, j):
        return True
    return _is_pair(sw[j-1], sw[j])
def _ok_span(ws):
    return (3 <= len(ws) <= CAP_MAX_WORDS and _spoken(ws) >= MIN_CHUNK-1e-3 and _font_ok(ws))
def _resplit(chunks):
    W=[w for c in chunks for w in c]
    n=len(W)
    def ok(a,b):
        if a>0 and _bad_cut(W, a):
            return False
        if b<n and _bad_cut(W, b):
            return False
        return _ok_span(W[a:b])
    for i in range(3, n-2):
        if ok(0,i) and ok(i,n):
            return [W[0:i], W[i:n]]
    for i in range(3, n-5):
        for j in range(i+3, n-2):
            if ok(0,i) and ok(i,j) and ok(j,n):
                return [W[0:i], W[i:j], W[j:n]]
    return None
def _pack_segment(sw):
    n=len(sw); i=0; out=[]
    while i<n:
        j = min(i+3, n)
        while j<n and _bad_cut(sw, j):
            j += 1
        while j<n and _spoken(sw[i:j]) < MIN_CHUNK - 1e-3:
            cand=j+1
            while cand<=n and _bad_cut(sw, cand):
                cand += 1
            if cand-i > CAP_MAX_WORDS or not _font_ok(sw[i:cand]):
                break
            j=cand
        if j<=i:
            j=min(i+3,n)
        out.append(list(sw[i:j])); i=j
    # Merge or steal words until every leftover short chunk reaches 1.0s
    changed=True
    while changed:
        changed=False
        i=0
        while i<len(out):
            if _spoken(out[i]) >= MIN_CHUNK-1e-3:
                i+=1; continue
            if i+1<len(out) and _font_ok(out[i]+out[i+1]):
                out[i]=out[i]+out.pop(i+1); changed=True; continue
            if i>0 and _font_ok(out[i-1]+out[i]):
                out[i-1]=out[i-1]+out[i]; out.pop(i); changed=True; i=max(i-1,0); continue
            # steal trailing words from previous if it stays >=1.0s
            if i>0:
                moved=False
                while len(out[i-1])>3:
                    trial_prev=out[i-1][:-1]
                    trial=out[i-1][-1:]+out[i]
                    if _bad_cut(out[i-1]+out[i], len(trial_prev)):
                        break
                    if (_spoken(trial_prev) >= MIN_CHUNK-1e-3 and _font_ok(trial_prev) and _font_ok(trial)):
                        out[i-1], out[i] = trial_prev, trial
                        moved=True; changed=True
                        if _spoken(out[i]) >= MIN_CHUNK-1e-3:
                            break
                    else:
                        break
                if moved:
                    continue
            i+=1
    # Recut a short chunk with its neighbors when merge/steal cannot fit
    changed=True
    while changed:
        changed=False
        for i,g in enumerate(out):
            if _spoken(g) >= MIN_CHUNK-1e-3:
                continue
            lo=max(0, i-2); hi=min(len(out), i+3)
            nxt=_resplit(out[lo:hi])
            if nxt and all(_spoken(c) >= MIN_CHUNK-1e-3 for c in nxt):
                out[lo:hi]=nxt
                changed=True
                break
    return out

KEEP_PAIRS |= {('twenty-six','people'),('were','killed'),('caught','fire'),('highway','tunnel'),('southern','china'),('late','friday'),('most','of'),('of','the'),('the','dead'),('were','passengers'),('trapped','behind'),('jikeng','tunnel'),('shenyang','to'),('to','haikou'),('haikou','expressway'),('fujian','province'),('city','of'),('of','fuding'),('state','media'),("truck's",'tires'),('six','hundred'),('hundred','meters'),('the','exit'),('woven','bags'),('plastic','goods'),('thick','smoke'),('trapped','vehicles'),('the','tunnel'),('truck','driver'),('the','cab'),('drove','away'),('burning','trailer'),('blocking','the'),('the','bus'),('behind','it'),('been','detained'),('twenty-two','people'),('found','dead'),('dead','at'),('at','the'),('the','scene'),('later','died'),('in','hospital'),('five','people'),('bus','drivers'),("china's",'state'),('state','council'),('the','investigation'),('tunnel','safety'),('safety','rules'),('the','comments'),('hit','follow')}
KEEP_RUNS |= {('twenty-six','people'),('caught','fire'),('highway','tunnel'),('southern','china'),('late','friday'),('most','of','the','dead'),('jikeng','tunnel'),('shenyang','to','haikou','expressway'),('fujian','province'),('city','of','fuding'),('state','media'),('six','hundred','meters'),('woven','bags'),('plastic','goods'),('thick','smoke'),('truck','driver'),('burning','trailer'),('blocking','the','bus'),('been','detained'),('twenty-two','people'),('found','dead','at','the','scene'),("china's",'state','council'),('the','investigation'),('tunnel','safety','rules'),('hit','follow','for','more','news'),('tell','me','in','the','comments','and')}

_packed=[]
for seg_i in sorted({g[0][3] for g in groups}):
    sw=[w for g in groups for w in g if w[3]==seg_i]
    _packed.extend(_pack_segment(sw))
groups=_packed
assert all(3 <= len(g) <= CAP_MAX_WORDS for g in groups), [([w[2] for w in g], len(g)) for g in groups if not 3<=len(g)<=CAP_MAX_WORDS]
assert all(_font_ok(g) for g in groups), [('font', ' '.join(w[2] for w in g)) for g in groups if not _font_ok(g)]
assert all(_spoken(g) >= MIN_CHUNK-1e-3 for g in groups), [(_spoken(g), ' '.join(w[2] for w in g)) for g in groups if _spoken(g) < MIN_CHUNK-1e-3]

# Timing
cap = []
for g in groups:
    cap.append([g[0][0] - 0.05, g[-1][1] + 0.10, g])
for k in range(len(cap) - 1):
    prev_end = cap[k][2][-1][1]
    next_start = cap[k + 1][2][0][0]
    gap = next_start - prev_end
    boundary = (prev_end + 0.02) if gap > 0.12 else (0.5 * (prev_end + next_start))
    cap[k][1] = boundary
    cap[k + 1][0] = boundary
if cap:
    cap[0][0] = max(0.0, cap[0][2][0][0] - 0.75)
    cap[-1][1] = max(cap[-1][1], cap[-1][2][-1][1] + 0.45, cap[-1][0] + MIN_CHUNK)
for k in range(len(cap)):
    if cap[k][1] - cap[k][0] >= MIN_CHUNK - 1e-6:
        continue
    need = cap[k][0] + MIN_CHUNK
    if k + 1 < len(cap):
        limit = cap[k + 1][2][0][0]
        cap[k][1] = min(max(cap[k][1], need), limit) if need > cap[k][1] else cap[k][1]
        if cap[k][1] - cap[k][0] < MIN_CHUNK - 1e-6:
            new_st = cap[k][1] - MIN_CHUNK
            limit_st = 0.0 if k == 0 else cap[k - 1][2][-1][1] + 0.02
            cap[k][0] = max(new_st, limit_st)
            if k > 0 and cap[k - 1][1] > cap[k][0]:
                cap[k - 1][1] = cap[k][0]
        else:
            if cap[k + 1][0] < cap[k][1]:
                cap[k + 1][0] = cap[k][1]
    else:
        cap[k][1] = need
cap = [(float(c[0]), float(c[1]), c[2]) for c in cap]
chunk_seq = [w[2] for c in cap for w in c[2]]
full_seq = [w[2] for w in words]
assert chunk_seq == full_seq, ('chunk concat != script words', [(a, b) for a, b in zip(chunk_seq, full_seq) if a != b][:10], len(chunk_seq), len(full_seq))
assert all(len(c[2]) <= CAP_MAX_WORDS for c in cap), ('chunk too many words', [len(c[2]) for c in cap if len(c[2]) > CAP_MAX_WORDS])
for w in words:
    mid = 0.5 * (w[0] + w[1])
    hits = [c for c in cap if w in c[2] and c[0] - 1e-6 <= mid < c[1] + 1e-6]
    assert hits, ('word not visible at spoken midpoint', w[2], w[0], w[1], mid)
    assert hits[0][1] - hits[0][0] >= MIN_CHUNK - 1e-3, ('chunk shorter than 1.0s', w[2], hits[0][1] - hits[0][0])
FD = os.environ.get('FONT_DIR', '/usr/share/fonts/truetype/sand-box/google/')
if not FD.endswith('/'): FD += '/'
_fc = {}
def inter(size, wt=700):
    k = ('i', size, wt)
    if k not in _fc:
        f = ImageFont.truetype(FD + 'Inter/Inter-VariableFont_opsz,wght.ttf', size); f.set_variation_by_axes([32, wt]); _fc[k] = f
    return _fc[k]
def anton(size):
    k = ('a', size)
    if k not in _fc: _fc[k] = ImageFont.truetype(FD + 'Anton/Anton-Regular.ttf', size)
    return _fc[k]
def fit(fn, size, s, maxw, *a, floor=40):
    while size > floor and fn(size, *a).getlength(s) > maxw: size -= 4
    return fn(size, *a)
def cl(x): return max(0.0, min(1.0, x))
def eo(x): x = cl(x); return 1 - (1 - x) ** 3
def eback(x):
    x = cl(x); c1 = 1.70158; c3 = c1 + 1; return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2
def prog(t, t0, d): return cl((t - t0) / d)
def make_bg():
    g = np.linspace(0, 1, H)[:, None]; top = np.array([9, 12, 20]); bot = np.array([16, 22, 36])
    arr = (top * (1 - g) + bot * g)[:, None, :].repeat(W, 1).astype(np.uint8).reshape(H, W, 3)
    bg = Image.fromarray(arr); d = ImageDraw.Draw(bg, 'RGBA')
    for x in range(90, W, 90): d.line([(x, 0), (x, H)], fill=(255, 255, 255, 9))
    for y in range(90, H, 90): d.line([(0, y), (W, y)], fill=(255, 255, 255, 9))
    return bg
BG = make_bg()
GLOW = Image.new('RGBA', (1400, 1400), (0, 0, 0, 0))
ImageDraw.Draw(GLOW).ellipse([450, 450, 950, 950], fill=C['glow'] + (60,)); GLOW = GLOW.filter(ImageFilter.GaussianBlur(170))
def pop_text(layer, s, f, fill, cx, cy, scale=1.0, alpha=1.0):
    if alpha <= 0 or scale <= 0.01: return
    l, t_, r, b = f.getbbox(s, anchor='mm'); w, h = r - l + 20, b - t_ + 20
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0)); ImageDraw.Draw(im).text((w / 2, h / 2), s, font=f, fill=fill, anchor='mm')
    if abs(scale - 1) > 0.01: im = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.BICUBIC)
    if alpha < 1: im.putalpha(im.getchannel('A').point(lambda v: int(v * alpha)))
    layer.alpha_composite(im, (int(cx - im.width / 2), int(cy - im.height / 2)))
def chip(d, x, y, s, f, bgc, fg, pad=(22, 12)):
    l, t_, r, b = d.textbbox((0, 0), s, font=f, anchor='lt'); w, h = r - l + 2 * pad[0], b - t_ + 2 * pad[1]
    d.rounded_rectangle([x, y, x + w, y + h], radius=h // 2, fill=bgc); d.text((x + pad[0], y + pad[1]), s, font=f, fill=fg, anchor='lt'); return w, h
def ac(c, a): return c[:3] + (int(255 * a),)
def section_header(d, s, lt, y=400):
    a = eo(prog(lt, 0.05, 0.35))
    d.text((XL, y), s, font=fit(inter, 58, s, XR - XL, 900), fill=ac(ACC, a), anchor='lm')
    d.rectangle([XL, y + 44, XL + int(160 * eo(prog(lt, 0.15, 0.5))), y + 52], fill=ac(ACC, a))
def widx(seg, idx):
    if isinstance(idx, int): return idx
    toks = [w[2].lower() for w in segs[seg]['words']]
    for k, tk in enumerate(toks):
        if tk.startswith(idx.lower()): return k
    raise SystemExit(f'trigger {idx!r} not in seg {seg}: {toks}')
def lt_of(seg, idx, sc):  # local time of word idx in seg, relative to scene sc start
    idx = widx(seg, idx)
    return starts[seg] + segs[seg]['words'][idx][0] - scene_bounds[sc][0]
def col(c): return WHITE if c is None else ACC
def scene0(L, d, lt, t):
    a = eo(prog(lt, 0.0, 0.3))
    chip(d, XL, 420 - 30 * (1 - a), C['alert'], inter(42, 800), ac(ACC, a), ac(WHITE if sum(ACC) < 500 else (8, 20, 14), a))
    for k, (s, c, sz) in enumerate(C['title']):
        y = 640 + k * 225; p = prog(lt, 0.15 + 0.22 * k, 0.45)
        pop_text(L, s, fit(anton, sz, s, 860), col(c) + (255,), CX, y + 60 * (1 - eo(p)), scale=0.85 + 0.15 * eback(p), alpha=eo(p))
    # Don't draw a zero-width rectangle — PIL still paints a 1px stub at XL (stray mid-left dot).
    _uw = int((XR - XL) * eo(prog(lt, 0.9, 0.6)))
    if _uw > 2:
        d.rectangle([XL, 1225, XL + _uw, 1233], fill=ACC)
def scene1(L, d, lt, t):
    st = C['stat']; a = eo(prog(lt, 0.0, 0.3))
    d.text((CX, 400), st['h'], font=fit(inter, 50, st['h'], 860, 800), fill=ac(WHITE, a), anchor='mm')
    d.text((CX, 455), st['sub'], font=inter(40, 500), fill=ac(GRAY, a), anchor='mm')
    p = eo(prog(lt, 0.25, 1.4)); s = st['word'] if 'word' in st else st['pre'] + st['fmt'].format(st['v'] * p) + st['suf']
    pop_text(L, s, fit(anton, 300, st['word'] if 'word' in st else st['pre'] + st['fmt'].format(st['v']) + st['suf'], 840), ACC + (255,), CX, 645, scale=0.9 + 0.1 * eback(prog(lt, 0.2, 0.5)), alpha=eo(prog(lt, 0.2, 0.3)))
    ca = eo(prog(lt, lt_of(1, st['chipw'], 1) - 0.1, 0.3))
    if ca > 0:
        f = fit(inter, 42, st['chip'], 800, 800); wdt = d.textlength(st['chip'], font=f) + 50; x0 = CX - wdt / 2; y0 = 870 + 20 * (1 - ca)
        d.rounded_rectangle([x0, y0, x0 + wdt, y0 + 70], radius=35, outline=ac(ACC, ca), width=4, fill=ACC_BG + (int(200 * ca),))
        d.text((CX, y0 + 35), st['chip'], font=f, fill=ac(WHITE, ca), anchor='mm')
    cd = st['card']; ka = eo(prog(lt, 1.7, 0.35))
    if ka > 0:
        y0 = 980 + 40 * (1 - ka)
        d.rounded_rectangle([XL, y0, XR, y0 + 270], radius=28, fill=ac(CARD, ka), outline=ac(LINE, ka), width=2)
        d.text((XL + 36, y0 + 45), cd['lab'], font=inter(40, 700), fill=ac(GRAY, ka), anchor='lm')
        q = eo(prog(lt, 1.85, 1.4))
        d.rounded_rectangle([XL + 36, y0 + 100, XR - 36, y0 + 160], radius=14, fill=ac(LINE, ka))
        fw = int((XR - XL - 72) * cd['num'] / cd['tot'] * q)
        if fw > 10: d.rounded_rectangle([XL + 36, y0 + 100, XL + 36 + fw, y0 + 160], radius=14, fill=ac(ACC, ka))
        d.text((XL + 36, y0 + 220), cd['txt'], font=inter(40, 700), fill=ac(WHITE, ka), anchor='lm')
def icon(d, kind, x, y, a):
    c = ac(ACC, a)
    if kind == 'check': d.line([(x - 35, y), (x - 10, y + 28), (x + 38, y - 30)], fill=c, width=14, joint='curve')
    elif kind == 'clock':
        d.ellipse([x - 42, y - 42, x + 42, y + 42], outline=c, width=9); d.line([(x, y), (x, y - 26)], fill=c, width=8); d.line([(x, y), (x + 20, y + 8)], fill=c, width=8)
    elif kind == 'lock':
        d.arc([x - 26, y - 52, x + 26, y + 4], 180, 360, fill=c, width=9); d.line([(x - 26, y - 24), (x - 26, y - 6)], fill=c, width=9); d.line([(x + 26, y - 24), (x + 26, y - 6)], fill=c, width=9)
        d.rounded_rectangle([x - 40, y - 8, x + 40, y + 46], radius=8, fill=c)
    elif kind == 'down':
        d.polygon([(x - 34, y - 4), (x, y + 38), (x + 34, y - 4)], fill=c); d.rectangle([x - 13, y - 38, x + 13, y], fill=c)
    elif kind == 'warn':
        # Smaller triangle so it stays inside the icon circle and does not meet the card subtext
        d.polygon([(x, y - 28), (x + 28, y + 24), (x - 28, y + 24)], fill=c); d.rectangle([x - 3, y - 8, x + 3, y + 10], fill=(10, 12, 20, 255)); d.ellipse([x - 4, y + 13, x + 4, y + 21], fill=(10, 12, 20, 255))
    elif kind == 'bolt':
        d.polygon([(x + 8, y - 44), (x - 26, y + 6), (x - 2, y + 6), (x - 10, y + 44), (x + 26, y - 8), (x + 2, y - 8)], fill=c)
    elif kind == 'server':
        for k in range(3):
            yy = y - 40 + k * 28; d.rounded_rectangle([x - 36, yy, x + 36, yy + 22], radius=5, outline=c, width=5); d.ellipse([x + 18, yy + 8, x + 25, yy + 15], fill=c)
    elif kind == 'stamp':
        d.rounded_rectangle([x - 14, y - 42, x + 14, y - 4], radius=8, fill=c); d.rounded_rectangle([x - 34, y - 6, x + 34, y + 14], radius=5, fill=c); d.rectangle([x - 38, y + 26, x + 38, y + 34], fill=c)
    elif kind == 'tower':
        d.line([(x - 26, y + 42), (x, y - 42), (x + 26, y + 42)], fill=c, width=7); d.line([(x - 36, y - 20), (x + 36, y - 20)], fill=c, width=6); d.line([(x - 28, y), (x + 28, y)], fill=c, width=6)
        d.line([(x - 18, y + 14), (x + 12, y + 36)], fill=c, width=4); d.line([(x + 18, y + 14), (x - 12, y + 36)], fill=c, width=4)
    else:
        d.polygon([(x - 34, y + 4), (x, y - 38), (x + 34, y + 4)], fill=c); d.rectangle([x - 13, y, x + 13, y + 38], fill=c)
def scene2(L, d, lt, t):
    cs = C['cards']; section_header(d, cs['h'], lt)
    for k, (wi, h1, h2, ic) in enumerate(cs['items']):
        p = eo(prog(lt, lt_of(2, wi, 2) - 0.15, 0.4))
        if p <= 0: continue
        # Tighter cards so the third box stays above the caption band (~1385)
        y0 = 520 + k * 220; x0 = XL + 120 * (1 - p)
        d.rounded_rectangle([x0, y0, x0 + (XR - XL), y0 + 200], radius=28, fill=ac(CARD, p), outline=ac(LINE, p), width=2)
        d.rounded_rectangle([x0, y0, x0 + 12, y0 + 200], radius=6, fill=ac(ACC, p))
        d.ellipse([x0 + 40, y0 + 45, x0 + 150, y0 + 155], fill=ACC_BG + (int(255 * p),)); icon(d, ic, x0 + 95, y0 + 100, p)
        # Subtext starts well to the right of the icon circle (circle ends at x0+150)
        d.text((x0 + 186, y0 + 75), h1, font=fit(inter, 50, h1, 620, 800), fill=ac(WHITE, p), anchor='lm')
        d.text((x0 + 186, y0 + 138), h2, font=fit(inter, 40, h2, 620, 700), fill=ac(ACC, p), anchor='lm')
def scene3(L, d, lt, t):
    bs = C['bars']; section_header(d, bs['h'], lt); a = eo(prog(lt, 0.1, 0.3))
    d.text((XL, 495), bs['sub'], font=inter(40, 500), fill=ac(GRAY, a), anchor='lm')
    d.line([(XL, 560), (XL, 1230)], fill=ac(GRAY, a * 0.6), width=3)
    maxw = 560
    if 'list' in bs:
        for k, it in enumerate(bs['list']):
            sg_wi, txt = it[0], it[1]; ic = it[2] if len(it) > 2 else 'check'
            p = eo(prog(lt, lt_of(sg_wi[0], sg_wi[1], 3) - 0.15, 0.4))
            if p <= 0: continue
            y0 = 580 + k * 220; x0 = XL + 120 * (1 - p)
            d.rounded_rectangle([x0, y0, x0 + (XR - XL), y0 + 180], radius=28, fill=ac(CARD, p), outline=ac(LINE, p), width=2)
            d.ellipse([x0 + 40, y0 + 35, x0 + 150, y0 + 145], fill=ACC_BG + (int(255 * p),)); icon(d, ic, x0 + 95, y0 + 90, p)
            d.text((x0 + 190, y0 + 90), txt, font=fit(inter, 52, txt, 640, 800), fill=ac(WHITE, p), anchor='lm')
        return
    for k, it in enumerate(bs['items']):
        nm, v, lab, (sg, wi) = it[:4]; gray = it[4] if len(it) > 4 else (nm.startswith('Previous') or nm.startswith('Majority') or nm.startswith('All'))
        t0 = lt_of(sg, wi, 3) - 0.2; p = eo(prog(lt, t0, 0.3)); q = eo(prog(lt, t0 + 0.1, 0.9))
        if p <= 0: continue
        y0 = 600 + k * 215
        d.text((XL + 24, y0), nm, font=fit(inter, 46, nm, 840, 800), fill=ac(WHITE, p), anchor='lm')
        bw = max(6, int(maxw * v / bs['mx'] * q))
        d.rounded_rectangle([XL, y0 + 45, XL + bw, y0 + 125], radius=10, fill=ac(GRAY if gray else ACC, p))
        sh = lab if q >= 1 else (bs['fmt'].format(v * q) if bs.get('fmt') else lab)
        d.text((XL + bw + 24, y0 + 87), sh, font=anton(72), fill=ac(WHITE if gray else ACC, p), anchor='lm')
def scene4(L, d, lt, t):
    wy = C['why']; section_header(d, wy.get('h', 'WHY IT MATTERS'), lt)
    a = eo(prog(lt, lt_of(4, wy['trig1'], 4) - 0.1, 0.35))
    d.text((XL, 510), wy['l1'], font=fit(inter, 48, wy['l1'], 860, 700), fill=ac(WHITE, a), anchor='lm')
    p1 = eo(prog(lt, lt_of(4, wy['trig2'], 4) - 0.2, 0.35))
    if p1 > 0:
        y0 = 590 + 30 * (1 - p1)
        d.rounded_rectangle([CX - 330, y0, CX + 330, y0 + 190], radius=30, fill=ac(ACC_D, p1))
        d.text((CX, y0 + 72), wy['b1'][0], font=fit(anton, 96, wy['b1'][0], 600), fill=ac(WHITE, p1), anchor='mm')
        d.text((CX, y0 + 150), wy['b1'][1], font=inter(40, 600), fill=ac((235, 235, 235), p1), anchor='mm')
    t3 = lt_of(4, wy['trig3'], 4) - 0.2
    pa = eo(prog(lt, (lt_of(4, wy['trig2'], 4) + t3) / 2, 0.5))
    if pa > 0:
        y2 = 800 + int(150 * pa); d.line([(CX, 800), (CX, y2)], fill=WHITE, width=12)
        if pa > 0.6: d.polygon([(CX - 34, y2 - 10), (CX + 34, y2 - 10), (CX, y2 + 34)], fill=WHITE)
    p2 = eo(prog(lt, t3, 0.35))
    if p2 > 0:
        y0 = 1010; pulse = 1 + 0.04 * math.sin(lt * 8); w2 = 360 * (0.9 + 0.1 * eback(prog(lt, t3, 0.4)))
        d.rounded_rectangle([CX - w2, y0, CX + w2, y0 + 200], radius=30, outline=ac(YEL, p2), width=6, fill=ac(CARD, p2))
        pop_text(L, wy['b2'], fit(anton, 110, wy['b2'], 640), YEL + (255,), CX, y0 + 100, scale=pulse, alpha=p2)
def bell(d, x, y, c):
    d.pieslice([x - 26, y - 30, x + 26, y + 22], 180, 360, fill=c); d.rectangle([x - 26, y - 4, x + 26, y + 16], fill=c)
    d.rectangle([x - 34, y + 14, x + 34, y + 22], fill=c); d.ellipse([x - 9, y + 22, x + 9, y + 38], fill=c)
def scene5(L, d, lt, t):
    e = C['end']; a = eo(prog(lt, 0.0, 0.3))
    chip(d, XL, 420 - 30 * (1 - a), e['chip'], inter(42, 800), ac(YEL, a), (10, 12, 20, int(255 * a)))
    for k, (s, c, sz) in enumerate(e['l']):
        y = 600 + k * 190; p = prog(lt, 0.1 + 0.2 * k, 0.45)
        pop_text(L, s, fit(anton, sz, s, 860), col(c) + (255,), CX, y + 50 * (1 - eo(p)), scale=0.85 + 0.15 * eback(p), alpha=eo(p))
    pa = eo(prog(lt, 0.6, 0.4)); d.text((CX, 950), e['sub'], font=inter(40, 500), fill=ac(GRAY, pa), anchor='mm')
    tf = lt_of(5, e['follow'], 5) - 0.15; pf = prog(lt, tf, 0.45)
    if pf > 0:
        s = 0.8 + 0.2 * eback(pf)
        if lt > tf + 0.8: s *= 1 + 0.03 * math.sin((lt - tf) * 6)
        bw, bh = 520 * s, 140 * s; y0 = 1060
        d.rounded_rectangle([CX - bw / 2, y0 - bh / 2 + 60, CX + bw / 2, y0 + bh / 2 + 60], radius=int(bh / 2), fill=ac((255, 59, 59), eo(pf)))
        bell(d, CX - bw / 2 + 85 * s, y0 + 55, ac(WHITE, eo(pf)))
        pop_text(L, 'FOLLOW', anton(84), WHITE + (255,), CX + 40 * s, y0 + 60, scale=s, alpha=eo(pf))
        pb = eo(prog(lt, tf + 0.35, 0.35))
        d.text((CX, 1215), C.get('brand', 'YourDailyBrief'), font=inter(48, 900), fill=ac(WHITE, pb), anchor='mm')
        d.text((CX, 1272), e['fsub'], font=inter(40, 600), fill=ac(GRAY, pb), anchor='mm')
SCENES = [scene0, scene1, scene2, scene3, scene4, scene5]
scene_bounds = []
for i in range(6):
    scene_bounds.append((0 if i == 0 else starts[i] - 0.3, starts[i + 1] - 0.3 if i < 5 else TOTAL + 1))
def draw_header(d):
    w, h = chip(d, XL, 150, C['cat'], inter(42, 800), ACC + (255,), (WHITE if sum(ACC) < 500 else (8, 20, 14)) + (255,), pad=(18, 10))
    d.text((XL + w + 22, 150 + h / 2), C.get('date', ''), font=inter(40, 700), fill=GRAY + (255,), anchor='lm')
def draw_source(d): d.text((XL, 1505), C['src'], font=fit(inter, 40, C['src'], 860, 500), fill=(140, 150, 168, 255), anchor='lm')
def draw_caption(L, t):
    for st, en, c in cap:
        if st <= t < en:
            ws = [x[2] for x in c]; txt = ' '.join(ws); f = fit(inter, 70, txt, 1000, 900, floor=46)
            sp = f.getlength(' '); lens = [f.getlength(x) for x in ws]; tw = sum(lens) + sp * (len(ws) - 1)
            pe = eback(prog(t, st, 0.18)); sc = 0.9 + 0.1 * pe
            im = Image.new('RGBA', (int(tw + 60), 140), (0, 0, 0, 0)); dd = ImageDraw.Draw(im); xx = 30
            for hi, (w_, l_, wd) in enumerate(zip(ws, lens, c)):
                nxt = c[hi + 1][0] if hi + 1 < len(c) else (wd[1] + 0.25)
                active = (wd[0] - 0.05) <= t < nxt
                dd.text((xx, 70), w_, font=f, fill=YEL if active else WHITE, anchor='lm', stroke_width=7, stroke_fill=(0, 0, 0)); xx += l_ + sp
            if sc < 0.995: im = im.resize((int(im.width * sc), int(im.height * sc)), Image.BICUBIC)
            cx = W // 2
            x = int(cx - im.width / 2)
            # Keep captions fully on-canvas so strokes never clip into a stray edge dot
            x = max(16, min(W - im.width - 16, x))
            L.alpha_composite(im, (x, int(1385 - im.height / 2))); return
def render(t, captions=True, force_scene=None, force_lt=None):
    fr = BG.copy().convert('RGBA')
    gx = int(-450 + 80 * math.sin(t * 0.6)); gy = int(-500 + 90 * math.cos(t * 0.45))
    fr.alpha_composite(GLOW, (max(0, gx), max(0, gy)), (max(0, -gx), max(0, -gy)))
    d0 = ImageDraw.Draw(fr); draw_header(d0); draw_source(d0)
    for i, (s0, s1) in enumerate(scene_bounds):
        if force_scene is not None and i != force_scene: continue
        if force_scene is None and not (s0 <= t < s1): continue
        lt = force_lt if force_lt is not None else t - s0
        L = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(L); SCENES[i](L, d, lt, t)
        if force_scene is None:
            al = min(cl((s1 - t) / 0.22) if i < 5 else 1.0, 1.0 if i == 0 else cl((t - s0) / 0.15))
            if al < 1: L.putalpha(L.getchannel('A').point(lambda v: int(v * al)))
        fr.alpha_composite(L)
    if captions: draw_caption(fr, t)
    # Keep intentional CTA visible through the very last frame (no black fade).
    return fr.convert('RGB')
if __name__ == '__main__':
    mode = sys.argv[2] if len(sys.argv) > 2 else 'video'
    if mode == 'frames':
        for tt in map(float, sys.argv[3:]): render(tt).save(f'chk_{tt:05.2f}.png')
        print('TOTAL', TOTAL, 'starts', [round(s, 2) for s in starts])
    elif mode == 'poster': render(0, captions=False, force_scene=0, force_lt=3.0).save(OUT + '_poster.png')
    elif mode == 'audio': print(TOTAL)
    else:
        n = int(round(TOTAL * FPS))
        p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
            '-i', 'mix_pre.wav', '-af', 'alimiter=limit=0.83:level=disabled', '-c:v', 'libx264', '-preset', 'medium', '-crf', '18',
            '-pix_fmt', 'yuv420p', '-profile:v', 'high', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2', '-movflags', '+faststart',
            '-shortest', OUT + '.mp4'], stdin=subprocess.PIPE)
        for k in range(n): p.stdin.write(render(k / FPS).tobytes())
        p.stdin.close(); p.wait(); print('done', p.returncode, TOTAL)

