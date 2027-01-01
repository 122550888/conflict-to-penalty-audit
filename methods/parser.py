"""Semantic parser for block descriptions.

Reads a block description and returns candidate intended capacity constraints
(a*x + b*y <= rhs) in canonical base units.  It uses number words, unit
conversion tables and semantic cue words; it never uses the number of digits
as an attribution signal.
"""
import re
from functools import lru_cache

# ---------------------------------------------------------------- number words
ONES = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight',
        'nine', 'ten', 'eleven', 'twelve', 'thirteen', 'fourteen', 'fifteen',
        'sixteen', 'seventeen', 'eighteen', 'nineteen']
TENS = ['', '', 'twenty', 'thirty', 'forty', 'fifty', 'sixty', 'seventy', 'eighty', 'ninety']
NUM_WORDS = set(ONES) | {t for t in TENS if t} | {'hundred', 'thousand', 'and', 'half', 'quarter', 'point', 'dozen'}

NUMTOK = set(ONES) | {t for t in TENS if t} | {'hundred', 'thousand', 'dozen', 'half', 'quarter', 'point'}
_TOKEN_RE = re.compile(r'\d+(?:\.\d+)?|[A-Za-z]+(?:-[A-Za-z]+)*')


def _words_to_number(seq):
    """Convert a list of number-word tokens (lower-case, hyphen split) to a value.

    Returns None if the sequence is not a well-formed number phrase.
    Supports: twenty-three, two hundred and fifty, two and a half, half,
    a dozen, two dozen, two point five.
    """
    i = 0
    total = 0
    cur = 0
    frac = 0.0
    saw = False
    while i < len(seq):
        w = seq[i]
        if w in ONES:
            cur += ONES.index(w) if w != 'zero' else 0
            saw = True
        elif w in TENS:
            cur += TENS.index(w) * 10
            saw = True
        elif w == 'hundred':
            if not saw:
                cur = 1
            cur *= 100
            saw = True
        elif w == 'thousand':
            if not saw:
                cur = 1
            total += cur * 1000
            cur = 0
            saw = True
        elif w == 'dozen':
            cur = (cur if saw else 1) * 12
            saw = True
        elif w == 'and':
            pass
        elif w == 'half':
            frac += 0.5
            saw = True
        elif w == 'quarter':
            frac += 0.25
            saw = True
        elif w == 'point':
            j = i + 1
            digits = ''
            while j < len(seq) and seq[j] in ONES[:10]:
                digits += str(ONES.index(seq[j]))
                j += 1
            if not digits:
                return None
            return total + cur + float('0.' + digits)
        else:
            return None
        i += 1
    if not saw:
        return None
    return total + cur + frac


def _fmt_num(val):
    if abs(val - round(val)) < 1e-9:
        return str(int(round(val)))
    return ('%.6f' % val).rstrip('0').rstrip('.')


def normalize_numbers(text):
    """Replace English number phrases by Arabic numerals (leaving other text)."""
    t = text
    # common idioms: "a dozen", "half a tonne", "and a half"
    t = re.sub(r'\ba\s+(?=dozen\b)', '', t, flags=re.I)
    t = re.sub(r'\bhalf\s+an?\b', 'half', t, flags=re.I)
    t = re.sub(r'\b(a|an)\s+(?=half\b|quarter\b)', '', t, flags=re.I)
    t = re.sub(r'\band\s+a\s+(?=(?:half|quarter)\b)', 'and ', t, flags=re.I)
    matches = list(_TOKEN_RE.finditer(t))
    out = []
    pos = 0
    i = 0
    n = len(matches)
    while i < n:
        m = matches[i]
        tok = m.group(0)
        low = tok.lower()
        if re.fullmatch(r'\d+(?:\.\d+)?', low):
            i += 1
            continue
        parts = low.split('-')
        is_num = all(p in NUMTOK for p in parts)
        if not is_num:
            i += 1
            continue
        # collect a maximal phrase of number words; 'and' only between numbers
        j = i
        phrase = [matches[i].group(0).lower()]
        k = i + 1
        while k < n:
            # contiguous tokens only (allow spaces/hyphens between)
            if matches[k].start() < matches[k - 1].end() or \
               not re.fullmatch(r'[\s-]*', t[matches[k - 1].end():matches[k].start()]):
                break
            w = matches[k].group(0).lower()
            if w == 'and':
                # include 'and' only if followed by a number word
                if k + 1 < n and all(p in NUMTOK for p in matches[k + 1].group(0).lower().split('-')):
                    phrase.append('and')
                    k += 1
                    continue
                break
            if all(p in NUMTOK for p in w.split('-')):
                phrase.append(w)
                k += 1
                continue
            break
        # try phrase conversion; if fails, shrink to first token only
        flat = []
        for w in phrase:
            flat.extend(w.split('-'))
        val = _words_to_number(flat)
        if val is None:
            i += 1
            continue
        start = matches[i].start()
        end = matches[k - 1].end()
        out.append(t[pos:start])
        out.append(_fmt_num(val))
        pos = end
        i = k
    out.append(t[pos:])
    return ''.join(out)


# ---------------------------------------------------------------- units
TIME = {'minute': 1.0, 'min': 1.0, 'hour': 60.0, 'hr': 60.0}
MASS = {'g': 0.001, 'gram': 0.001, 'kg': 1.0, 'kilogram': 1.0, 'tonne': 1000.0,
        'ton': 1000.0, 't': 1000.0}
VOL = {'ml': 0.001, 'millilitre': 0.001, 'liter': 1.0, 'litre': 1.0,
       'l': 1.0, 'barrel': 200.0}
COUNT = {'slot': 1.0, 'unit': 1.0, 'pass': 1.0, 'place': 1.0, 'ticket': 1.0,
         'seat': 1.0, 'crate': 1.0, 'container': 1.0, 'box': 1.0, 'item': 1.0,
         'pallet': 1.0, 'trip': 1.0, 'truck': 1.0, 'lane': 1.0,
         'rack': 1.0, 'bay': 1.0, 'vessel': 1.0, 'canister': 1.0,
         'carton': 1.0, 'bottle': 1.0, 'passenger': 1.0, 'room': 1.0,
         'bed': 1.0, 'machine': 1.0, 'job': 1.0, 'task': 1.0}
UNITS = {}
for _d, _tab in [('time', TIME), ('mass', MASS), ('volume', VOL), ('count', COUNT)]:
    for _u, _f in _tab.items():
        UNITS[_u] = (_d, _f)

UNIT_ALT = '|'.join(sorted(UNITS, key=len, reverse=True))
NUM = r'\d+(?:\.\d+)?'
PAIR_RE = re.compile(r'(?<![\w.])(\d+(?:\.\d+)?)\s*(?:[a-z-]+\s+){0,2}?(' + UNIT_ALT + r')(?:e?s)?\b', re.I)


def canon_unit(u):
    u = u.lower()
    if u.endswith('es') and u[:-2] in UNITS:
        return u[:-2]
    if u.endswith('s') and u[:-1] in UNITS:
        return u[:-1]
    return u


def convert(value, unit):
    u = canon_unit(unit)
    dim, factor = UNITS[u]
    return value * factor, dim


# ---------------------------------------------------------------- clause tools
SENT_RE = re.compile(r'(?<=[.!?])\s+|\s*;\s*')


def split_sentences(t):
    return [s.strip() for s in SENT_RE.split(t) if s.strip()]


NOISE_RE = re.compile(
    r'\b(?:tomorrow|yesterday|next\s+day|next\s+week|last\s+week|last\s+month|'
    r'previous|other\s+(?:site|depot|yard|shift|week|month|day)|different\s+(?:site|depot|yard|shift)|'
    r'another\s+(?:site|depot|yard)|neighbouring|neighboring|nearby|elsewhere|'
    r'not\s+(?:used|usable|available)\s+(?:here|for\s+this|on\s+this)|'
    r'does\s+not\s+apply|do\s+not\s+apply|unrelated|irrelevant|no\s+effect|'
    r'not\s+part\s+of|not\s+counted|do\s+not\s+count|ignored|'
    r'dated|calendar|batch\s+(?:code|number|id)|site\s+code|contract|'
    r'form\s+has|report\s+covers|inspectors?|visitors?|archived|'
    r'spare\s+pallet|stored\s+elsewhere|employees?|staff|'
    r'does\s+not\s+change|does\s+not\s+affect|do\s+not\s+affect|has\s+no\s+effect|'
    r'no\s+bearing|none\s+of\s+these|on\s+file|for\s+clarity|restated)\b', re.I)

RESTATE_RE = re.compile(
    r'\b(?:the\s+same|that\s+same|those\s+same|same\s+ones?|already\s+mentioned|'
    r'restated|for\s+clarity|only\s+once|not\s+counted\s+twice|'
    r'do\s+not\s+(?:add|count|deduct|subtract)|just\s+mentioned)\b', re.I)

SUB_CUES = re.compile(
    r'\b(?:reserved|reservation|unavailable|already\s+included|deduct|subtract|less|minus|'
    r'setup\s+takes|setup\s+uses|booked\s+for\s+maintenance|instead\s+of\s+loads|'
    r'claim\s+on|non[-\s]?load|cannot\s+serve|set\s+aside|held\s+back|withdraw|remove|'
    r'excluded\s+from\s+(?:loads|use)|not\s+available|kept\s+spare|out\s+of\s+service|'
    r'unusable|blocked|occupied|takes\s+\d+\s+of\s+those)\b', re.I)
ADD_CUES = re.compile(
    r'\b(?:add|adds|extra|additional|supplement|extension|separate\s+release|\brelease\b|'
    r'grant|more|plus|approved\s+overtime|backup|outside\s+that\s+schedule|'
    r'also\s+in\s+force|absent\s+from\s+that\s+figure|authorized|increase|extend|'
    r'bonus|top[-\s]?up|on\s+top|approved\s+for\s+use|confirms?\s+an\s+extension)\b', re.I)

_RB = r'\b'
_UE = r'(?:' + UNIT_ALT + r')(?:e?s)?\b'
RATE_X = re.compile(
    _RB + r'(?:each\s+|every\s+|per\s+|one\s+)?x(?:\s+loads?)?\s+(?:consumes?|uses?|needs?|requires?|takes?)\s+(?:up\s+to\s+|exactly\s+)?(' + NUM + r')(?:\s*,?\s*(' + _UE + r'))?', re.I)
RATE_Y = re.compile(
    _RB + r'(?:each\s+|every\s+|per\s+|one\s+)?y(?:\s+loads?)?\s+(?:consumes?|uses?|needs?|requires?|takes?)\s+(?:up\s+to\s+|exactly\s+)?(' + NUM + r')(?:\s*,?\s*(' + _UE + r'))?', re.I)
RATE_Y2 = re.compile(
    _RB + r'(?:all\s+)?y\s+loads?\s+bypass[^.]*?(?:and\s+)?(?:use|uses|need|needs|consume|consumes|take|takes)\s+(' + NUM + r')(?:\s*,?\s*(' + _UE + r'))?', re.I)
RATE_X2 = re.compile(
    _RB + r'(?:all\s+)?x\s+loads?\s+bypass[^.]*?(?:and\s+)?(?:use|uses|need|needs|consume|consumes|take|takes)\s+(' + NUM + r')(?:\s*,?\s*(' + _UE + r'))?', re.I)
SAME_Y = re.compile(_RB + r'y(?:\s+loads?)?\s+(?:uses?|needs?|consumes?|requires?|takes?)\s+(?:the\s+)?same\b', re.I)
SAME_X = re.compile(_RB + r'x(?:\s+loads?)?\s+(?:uses?|needs?|consumes?|requires?|takes?)\s+(?:the\s+)?same\b', re.I)
BYPASS_Y = re.compile(_RB + r'(?:all\s+)?y\s+loads?\s+bypass\b', re.I)
BYPASS_X = re.compile(_RB + r'(?:all\s+)?x\s+loads?\s+bypass\b', re.I)


def _find_rate(t):
    """Return (a, b, unit dims/values, spans) or None.

    Uses the rate clause only, so capacity numbers are not confused with rates.
    """
    # sentences that are part of the rate clause
    sents = split_sentences(t)
    rate_sents = []
    for s in sents:
        if re.search(r'\b[xy]\b', s, re.I) and \
           re.search(r'\b(?:consumes?|uses?|needs?|requires?|takes?|bypass)\b', s, re.I):
            rate_sents.append(s)
    if not rate_sents:
        return None
    rt = ' '.join(rate_sents)
    alltext = t
    mx = RATE_X.search(rt) or RATE_X2.search(rt)
    my = RATE_Y.search(rt) or RATE_Y2.search(rt)
    a = b = None
    au = bu = None
    if mx is not None:
        a = float(mx.group(1))
        au = canon_unit(mx.group(2)) if (mx.lastindex and mx.lastindex >= 2 and mx.group(2)) else None
    if my is not None:
        b = float(my.group(1))
        bu = canon_unit(my.group(2)) if (my.lastindex and my.lastindex >= 2 and my.group(2)) else None
    if a is None:
        if my is not None and SAME_X.search(rt):
            a = b
            au = bu
        elif BYPASS_X.search(rt):
            a = 0.0
            au = bu
    if b is None:
        if mx is not None and SAME_Y.search(rt):
            b = a
            bu = au
        elif BYPASS_Y.search(rt):
            b = 0.0
            bu = au
    if a is None or b is None:
        return None
    unit = au or bu
    if unit is None:
        return None
    return dict(a=a, b=b, unit=unit, rate_sents=rate_sents, a_unit=au, b_unit=bu)


def _is_noise(s):
    return bool(NOISE_RE.search(s))


PALLET_RE = re.compile(
    r'(\d+(?:\.\d+)?)\s*pallets?\s*(?:,|;)?\s*(?:each\s+(?:holding|holds?|containing|contains?|with|of)|of)\s*(\d+(?:\.\d+)?)\s*([a-z]+)', re.I)
PALLET_RE2 = re.compile(
    r'(\d+(?:\.\d+)?)\s*([a-z]+)\s+(?:per|a)\s+pallet', re.I)


def parse_description(text, debug=False):
    """Return {'status','candidates',...} for one block description."""
    raw = text
    t = normalize_numbers(text)
    rate = _find_rate(t)
    if rate is None:
        return dict(status='unparseable', reason='rate', raw=raw, normalized=t)
    sents = split_sentences(t)
    rate_set = set(rate['rate_sents'])
    cap_sents = [s for s in sents if s not in rate_set and not _is_noise(s) and not RESTATE_RE.search(s)]
    cap_text = ' '.join(cap_sents)
    # drop stray bypass-only sentences
    cap_text = re.sub(r'\b(?:only\s+)?[xy]\s+loads?\s+(?:pass(?:es)?\s+through|use\s+this\s+resource|bypass)[^.]*\.?', ' ', cap_text, flags=re.I)
    pairs = [(m.start(), m.end(), float(m.group(1)), canon_unit(m.group(2)))
             for m in PAIR_RE.finditer(cap_text)]
    if not pairs:
        return dict(status='unparseable', reason='capacity', raw=raw, normalized=t, rate=rate)
    # A pallet conversion phrase may itself contain a number+unit pair; drop it
    pal = PALLET_RE.search(cap_text)
    pal_mult = None
    if pal:
        pal_mult = (float(pal.group(1)), float(pal.group(2)), canon_unit(pal.group(3)))
        # remove pairs inside the pallet phrase from consideration
        pairs = [p for p in pairs if not (p[0] >= pal.start() and p[1] <= pal.end())]
        if not pairs:
            return dict(status='unparseable', reason='capacity-pallet', raw=raw, normalized=t, rate=rate)
    # numbers whose unit noun is elided (e.g. "including 2 reserved for maintenance")
    covered = [(p[0], p[1]) for p in pairs] + ([(pal.start(), pal.end())] if pal else [])
    bare = []
    for m in re.finditer(r'(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])', cap_text):
        if any(a <= m.start() and m.end() <= b for a, b in covered):
            continue
        val = float(m.group(1))
        after = cap_text[m.end():m.end() + 30]
        before = cap_text[max(0, m.start() - 30):m.start()]
        # multiplier/remainder fractions such as "0.5 of the 80" or "remaining 0.5"
        if val in (0.25, 0.5, 0.75) and (re.match(r'\s*of\b', after) or
                                          re.search(r'(?:remaining|other)\s*$', before)):
            continue
        bare.append((m.start(), m.end(), val, None))
    # first pair is the base; subsequent pairs are adjustments
    def cue_sign(before, after):
        # cues may precede the number ("deduct 3") or follow it
        # ("3 reserved slots ... unavailable").  Check both windows and use the
        # nearest cue if both families are present.
        win = before[-110:] + ' \u0000 ' + after[:110]
        sub = list(SUB_CUES.finditer(win))
        add = list(ADD_CUES.finditer(win))
        if sub and not add:
            return -1
        if add and not sub:
            return +1
        if sub and add:
            bs = sub[-1].start()
            ba = add[-1].start()
            return -1 if bs > ba else +1
        return 0

    base_val, base_unit = pairs[0][2], pairs[0][3]
    # multiplier words near the base (use real sentence separators, not decimal points)
    starts = [0] + [m.end() for m in re.finditer(r'(?:[.!?]\s+|;\s*)', cap_text)
                    if m.end() <= pairs[0][0]]
    sent_start = max(starts)
    nxt = re.search(r'[.!?](?:\s|$)|;', cap_text[pairs[0][0]:])
    sent_end = pairs[0][0] + nxt.start() if nxt else len(cap_text)
    base_sent = cap_text[sent_start:sent_end]
    mult = 1.0
    if re.search(r'\b(?:twice|double|two\s+times)\b', base_sent[:220], re.I):
        mult = 2.0
    if re.search(r'\b(?:half|0\.5)\s+of\b|\b(?:half|0\.5)\s+the\b', base_sent[:220], re.I):
        mult = 0.5
    # "K shifts each make M units" / "K batches of M units"
    rep = re.search(r'(\d+(?:\.\d+)?)\s+(?:shifts?|batches?|trips?|crews?|days?|weeks?|teams?)\b[^.]*?\b(?:each\s+)?(?:make|makes|bring|brings|provide|provides|hold|holds|contain|contains|has|have|of)?\s*(\d+(?:\.\d+)?)\s*(?:' + UNIT_ALT + r')s?', base_sent, re.I)
    rep_mult = None
    if rep and float(rep.group(1)) != base_val:
        rep_mult = (float(rep.group(1)), base_val)
    rhs = base_val
    if rep_mult is not None:
        rhs = rep_mult[0] * rep_mult[1]
    if mult != 1.0:
        rhs = rhs * mult
    terms = list(pairs[1:]) + bare
    terms.sort(key=lambda x: x[0])
    for (st, en, val, unit) in terms:
        before = cap_text[max(0, st - 100):st]
        sign = cue_sign(before, cap_text[en:en + 100])
        if sign == 0:
            continue
        rhs = rhs + sign * val
    if pal_mult is not None:
        # capacity expressed in pallets, each holding M crates
        pn, per, cunit = pal_mult
        if base_unit == 'pallet' and rate['unit'] == cunit:
            # rebuild: rhs currently in pallets (with adjustments in pallet units)
            rhs = rhs * per
            base_unit = cunit
        else:
            return dict(status='unparseable', reason='pallet-unit', raw=raw, normalized=t, rate=rate)
    # assemble scale factors
    try:
        a_scale, a_dim = convert(rate['a'], rate['a_unit'] or rate['unit'])
        b_scale, b_dim = convert(rate['b'], rate['b_unit'] or rate['unit'])
        r_scale, r_dim = convert(rhs, base_unit)
    except Exception:
        return dict(status='unparseable', reason='unit', raw=raw, normalized=t, rate=rate)
    dims = {a_dim, b_dim, r_dim}
    if len(dims) != 1:
        return dict(status='unparseable', reason='dim-mismatch:%s' % sorted(dims), raw=raw, normalized=t, rate=rate)
    a, b, r = a_scale, b_scale, r_scale
    # clear decimals consistently
    for scale in (1, 2, 4, 5, 10, 20, 25, 50, 100, 1000):
        A, B, R = a * scale, b * scale, r * scale
        if all(abs(v - round(v)) < 1e-7 for v in (A, B, R)):
            break
    A, B, R = int(round(A)), int(round(B)), int(round(R))
    if R < 0:
        return dict(status='unparseable', reason='negative-rhs', raw=raw, normalized=t, rate=rate,
                    leaf=dict(a=A, b=B, rhs=R, capacity=rhs, base_unit=base_unit))
    result = dict(status='certain', candidates=[(A, B, R)], raw=raw, normalized=t,
                  rate=dict(a=rate['a'], b=rate['b'], unit=rate['unit']),
                  capacity=rhs, base_unit=base_unit)
    if debug:
        result['cap_text'] = cap_text
        result['pairs'] = pairs
    return result
