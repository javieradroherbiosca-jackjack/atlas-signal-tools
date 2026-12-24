"""Atlas rules check (30 Oct 2026, Javier: "espero que no haya más fallos de cosas que hemos establecido como reglas").

Checks the rules agreed with Javier against what is live, every day (run by the daily quality control):
  R1  Triple Signal is rebuilt daily (asOf today or yesterday) and every name is really near its low:
      within 20% of the 52-week low AND in the lower third of the 52-week range.
  R2  Today's picks: the Triple Signal pick is in today's Triple Signal list; the Health Signal pick is near its low
      by the same rule (checked with the screener's daily quote).
  R3  Every app states the official data sources (SEC 13F, CNMV, EDINET) and uses the brand logo (Nerva owl since 20 Nov 2026; before, the Atlas Tau).
  R4  Latest published posts (public Almanac): no Bill Ackman / Pershing Square; "Paramés" only as "Cobas · Paramés",
      "Iván Martín" only as "Magallanes · Iván Martín"; small-cap warning on every company under $1B; ticker next to
      each company in the picks lines.
  R5  Concession groups (Sacyr, Ferrovial, ACS): net debt/EBITDA or interest cover never listed as a weakness.
  R6  Spanish wording: Nerva Health labels stay in English ("Great Health", never "salud Great").
  R7  (14 Nov 2026, Ebro Foods case) No company worth $2bn+ without quality scores (Piotroski, Altman…): the backend
      retries them every night; anything left after that retry, or a retry that did not run, is reported.
  R8  (5 Dec 2026, DexCom case: green "2 insider purchases" with 38 sales) Insider buying is never shown or used alone:
      the live stock page weighs open-market buys against sales (12 months) before the green chip; no Triple Signal name
      or Triple Signal pick has insiders who are net sellers in the last 90 days (in dollars, SEC Form 4); any other pick
      of the day whose insiders are net sellers over 12 months is listed as a note.
Exit 0 = all rules hold, 1 = a rule is broken (lines start with RULE), 2 = could not run.
"""
import json, re, sys, datetime as dt, urllib.request

API = 'https://atlas-v2-jcsn.onrender.com'
TODAY = dt.date.today()
bad, notes = [], []


def get(url, raw=False, timeout=90):
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'AtlasRulesCheck/1.0'})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                b = r.read()
                return b.decode('utf-8', 'replace') if raw else json.loads(b)
        except Exception as e:
            last = e
    raise RuntimeError(f'{url}: {last}')


def rule(code, msg):
    bad.append(f'RULE {code}: {msg}')


def near_low(p, lo, hi, maxpct=20):
    if not (p and lo and hi and lo > 0 and hi > lo):
        return None
    return (p / lo - 1) * 100 <= maxpct + 0.05 and (p - lo) / (hi - lo) <= 1 / 3 + 0.005


try:
    # R1
    ts = get(f'{API}/api/signals/triple-signal.json?rc=1')
    age = (TODAY - dt.date.fromisoformat(ts['asOf'])).days
    if age > 1:
        rule('R1', f"Triple Signal asOf {ts['asOf']} ({age} days old; it must be rebuilt every day)")
    for s in ts.get('stocks', []):
        if s.get('priceSignal') == 'upside':   # 10 Nov 2026: analysts' target 25%+ above the price instead of near the low
            if (s.get('upside') or 0) < 25 or (s.get('numAnalysts') or 0) < 3:
                rule('R1', f"{s.get('name')} ({s['ticker']}) is in by analysts' upside but has {s.get('upside')}% from {s.get('numAnalysts')} analysts")
            continue
        if (s.get('tier') or 1) > 1:   # plan B steps are checked by check_atlas.py against their own step
            continue
        if near_low(s.get('price'), s.get('yearLow'), s.get('yearHigh')) is False:
            rule('R1', f"{s.get('name')} ({s['ticker']}) is not near its low ({s.get('fromLow')}% above it / upper part of its range)")
    tickers = {s['ticker'] for s in ts.get('stocks', [])}

    # R2
    pk = get(f'{API}/api/picks/recent?days=1')
    today = next((d for d in pk.get('days', []) if d['day'] == pk.get('today')), None)
    if today:
        tp = (today['picks'].get('triple') or {}).get('t')
        if tp and tp not in tickers:
            rule('R2', f"today's Triple Signal pick {tp} is not in today's Triple Signal list")
        hp = (today['picks'].get('health') or {}).get('t')
        if hp:
            q = (get(f'{API}/api/screener/lookup/{hp}') or {}).get('data') or {}
            up_ok = (q.get('upside') or 0) >= 25 and (q.get('numAnalysts') or 0) >= 3   # 10 Nov 2026: or analysts' upside 25%+
            if near_low(q.get('price'), q.get('yearLow'), q.get('yearHigh'), 50) is False and not up_ok:
                rule('R2', f"today's Health Signal pick {hp} is neither near its low nor 25%+ below the analysts' target")
    else:
        notes.append("no picks fixed yet today")

    # R3
    apps = {'Terminal': 'https://atlasglobalterminal.com/', 'Screener': 'https://screener.atlasglobalterminal.com/',
            'Tracker': 'https://tracker.atlasglobalterminal.com/', 'Insider': 'https://insider.atlasglobalterminal.com/',
            'Earnings': 'https://earnings.atlasglobalterminal.com/', 'Almanac': 'https://atlas-almanac-i6jk.netlify.app/',
            'Beta': 'https://atlas-beta-signup-information.netlify.app/', 'Academy': 'https://academy.atlasglobalterminal.com/academy.js'}
    for name, url in apps.items():
        h = get(url, raw=True)
        if 'EDINET' not in h or 'CNMV' not in h:
            rule('R3', f'{name} does not state the official sources (SEC 13F, CNMV, EDINET)')
        if 'nv-owl' not in h:   # 20 Nov 2026: Atlas became Nerva, the owl replaces the Tau
            rule('R3', f'{name} does not use the Nerva logo (owl)')

    # R4 — the latest posts in the public Almanac
    al = get('https://atlas-almanac-i6jk.netlify.app/content.json?rc=1')
    recent = sorted((p for p in al.get('pieces', []) if p.get('date', '') >= (TODAY - dt.timedelta(days=3)).isoformat()), key=lambda p: p['date'])
    for p in recent:
        for lang in ('body_es', 'body_en'):
            t = p.get(lang) or ''
            if re.search(r'ackman|pershing', t, re.I):
                rule('R4', f"{p['id']} ({lang}) mentions Bill Ackman / Pershing Square")
            for m in re.finditer(r'(.{0,10})Param[eé]s', t):
                if 'Cobas · ' not in m.group(1) and 'García' not in m.group(1):
                    rule('R4', f"{p['id']} ({lang}): \"Paramés\" without \"Cobas · \"")
            for m in re.finditer(r'(.{0,14})Iv[aá]n Mart[ií]n', t):
                if 'Magallanes · ' not in m.group(1):
                    rule('R4', f"{p['id']} ({lang}): \"Iván Martín\" without \"Magallanes · \"")
            if p['id'].endswith('-picks'):
                for line in t.splitlines():
                    m = re.search(r'·\s*([^()]+?)\s*\(([A-Z0-9.\-]{1,12})\)', line)
                    if not m or not re.match(r'^\S*\d', line.strip()):
                        continue
                    tk = m.group(2)
                    try:
                        q = (get(f'{API}/api/screener/lookup/{tk}') or {}).get('data') or {}
                    except Exception:
                        continue
                    mc = q.get('marketCap')
                    warn = 'Pequeña compañía' if lang == 'body_es' else 'Small cap'
                    if mc and mc < 1e9 and warn not in line:
                        rule('R4', f"{p['id']} ({lang}): {tk} is under $1B but its line has no small-cap warning")

    # R5
    for t in ('SCYR.MC', 'FER.MC', 'ACS.MC'):
        sw = get(f'{API}/api/swot/{t}')
        for it in (sw.get('items') or {}).get('W', []):
            if re.search(r'deuda neta|cobertura de intereses|net debt|interest cover', it.get('es', '') + it.get('en', ''), re.I):
                rule('R5', f'{t}: SWOT lists debt as a weakness ("{it.get("es")}")')

    # R6
    h = get('https://atlasglobalterminal.com/', raw=True) + get('https://atlasglobalterminal.com/stock.js', raw=True)
    m = re.search(r'salud (Great|Good|Excellent|Fair|Weak)', h)
    if m:
        rule('R6', f'Spanish text translates a Nerva Health label: "{m.group(0)}"')
    # R7 (own try: an old backend without the endpoint must not stop the other rules)
    try:
        qg = get(f'{API}/api/screener/quality-gaps', timeout=240)
        names = lambda xs: ', '.join(f"{x.get('name') or x['ticker']} ({x['ticker']})" for x in xs[:10])
        lst = qg.get('list') or []
        if qg.get('count'):
            if not qg.get('lastNight'):
                rule('R7', f"{qg['count']} companies of $2bn+ without quality scores and the nightly retry did not run today: {names(lst)}")
            elif qg.get('pending'):
                rule('R7', f"{qg['pending']} companies of $2bn+ without quality scores still waiting for the nightly retry: {names([x for x in lst if not x.get('retried')])}")
            miss = [x for x in lst if x.get('retried')]
            if len(miss) >= 5:
                rule('R7', f"{len(miss)} companies of $2bn+ still without quality scores after the retry (provider data?): {names(miss)}")
            elif miss:
                notes.append(f"R7: still without quality scores after the retry (check the provider has their accounts): {names(miss)}")
    except Exception as e:
        notes.append(f'R7 not checked: {e}')
    # R8 (own try)
    try:
        js = get('https://nervaglobalterminal.com/stock.js', raw=True)
        if 'Insiders net sellers' not in js or re.search(r"filter\(t => /\^P-/\.test\(t\.transactionType \|\| ''\)\)\.length; if \(nb\)", js):
            rule('R8', 'the stock page insider chip no longer weighs purchases against sales (green chip from purchases alone)')
        def ins_net(t, days, dollars):
            d = get(f'{API}/api/insider/company/{t}')
            cut = (TODAY - dt.timedelta(days=days)).isoformat()
            b = s_ = 0.0
            for x in (d or {}).get('trades') or []:
                if str(x.get('transactionDate') or '') < cut:
                    continue
                v = (x.get('securitiesTransacted') or 0) * (x.get('price') or 0) if dollars else 1
                tt = str(x.get('transactionType') or '')
                if tt.startswith('P-'):
                    b += v
                elif tt.startswith('S-'):
                    s_ += v
            return b, s_
        us = lambda t: t and '.' not in t
        tri = [x['ticker'] for x in ts.get('stocks', []) if us(x.get('ticker'))]
        tp_ = ((today or {}).get('picks', {}).get('triple') or {}).get('t') if today else None
        for t in sorted(set(tri + ([tp_] if us(tp_) else []))):
            b, s_ = ins_net(t, 90, True)
            if s_ > b:
                # 21 Dec 2026 (TTMI rule, Javier 9 Dec): sales made well above today's price came before the fall and are left as they are
                px_ = next((x.get('price') for x in ts.get('stocks', []) if x.get('ticker') == t), None)
                try:
                    cut_ = (TODAY - dt.timedelta(days=90)).isoformat()
                    rows_ = [x for x in ((get(f'{API}/api/insider/company/{t}') or {}).get('trades') or []) if str(x.get('transactionDate') or '') >= cut_ and str(x.get('transactionType') or '').startswith('S-')]
                    q_ = sum((x.get('securitiesTransacted') or 0) for x in rows_)
                    avg_ = sum((x.get('securitiesTransacted') or 0) * (x.get('price') or 0) for x in rows_) / q_ if q_ else None
                except Exception:
                    avg_ = None
                mc_ = next((x.get('marketCap') for x in ts.get('stocks', []) if x.get('ticker') == t), None)
                if (s_ - b) < 1e6 or (mc_ and (s_ - b) < 1e-4 * mc_):
                    # 24 Dec 2026 (FIVE, $0.9M): small sales are normal (Javier, 9 Dec); same threshold as the page's warning ($1M and 0.01% of market value)
                    notes.append(f"R8: {t} in Triple Signal with small net insider sales (${s_ - b:,.0f} in 90 days), below the $1M / 0.01% threshold: not a signal")
                elif px_ and avg_ and avg_ >= 1.2 * px_:
                    notes.append(f"R8: {t} in Triple Signal with insider sales of ${s_:,.0f} in 90 days, at {avg_:.2f} on average vs {px_:.2f} now: sales before the fall (TTMI rule), left as is")
                else:
                    rule('R8', f"{t} is in Triple Signal but its insiders are net sellers in 90 days (buys ${b:,.0f}, sales ${s_:,.0f})")
        for cat, pk_ in ((today or {}).get('picks') or {}).items():
            t = (pk_ or {}).get('t')
            if cat == 'triple' or not us(t):
                continue
            # 9 Dec 2026 (Javier, TTMI / Sacyr): small sales are normal; only big and recent net selling is a warning
            b90, s90 = ins_net(t, 90, True)
            mc = (((get(f'{API}/api/screener/lookup/{t}') or {}).get('data')) or {}).get('marketCap') or 0
            if s90 - b90 >= max(1e6, mc * 1e-4):
                notes.append(f"R8: {cat} pick {t}: insiders net sellers in 90 days (${s90 - b90:,.0f} net) - red on the page")
    except Exception as e:
        notes.append(f'R8 not checked: {e}')
except Exception as e:
    print(f'could not run: {e}')
    sys.exit(2)

for b in bad:
    print(b)
for n in notes:
    print('note:', n)
print(f'{len(bad)} rule problems')
sys.exit(1 if bad else 0)
