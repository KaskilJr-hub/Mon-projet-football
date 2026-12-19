#!/usr/bin/env python3
"""Met à jour data.json : forces d'équipes (5 saisons, football-data.co.uk) + matchs à venir.
Bibliothèque standard uniquement. Lancé chaque jour par GitHub Actions."""
import pronos, analyse, csv, io, json, os, re, sys, difflib, unicodedata, datetime as dt, urllib.request, collections

LIGUES = {"E0":"ENG","SP1":"ESP","I1":"ITA","D1":"GER","F1":"FRA","P1":"POR","N1":"NED","B1":"BEL","T1":"TUR","SC0":"SCO",
          # deuxièmes divisions et Grèce (même format que les championnats principaux)
          "E1":"ENG2","SP2":"ESP2","I2":"ITA2","D2":"GER2","F2":"FRA2","G1":"GRE","SC1":"SCO2"}
# autres championnats (format « new/ » de football-data : pas de tirs, xG = buts)
EXTRA = {"AUT":"AUT","SWZ":"SUI","DNK":"DEN","SWE":"SWE","NOR":"NOR","POL":"POL","BRA":"BRA","ARG":"ARG","USA":"USA","MEX":"MEX","JPN":"JPN"}
TOUS = list(LIGUES.values()) + list(EXTRA.values())
NOMS = {"ENG2":"Championship","ESP2":"Segunda División","ITA2":"Serie B","GER2":"2. Bundesliga","FRA2":"Ligue 2","GRE":"Super League grecque","SCO2":"Scottish Championship",
 "AUT":"Bundesliga autrichienne","SUI":"Super League suisse","DEN":"Superliga danoise","SWE":"Allsvenskan","NOR":"Eliteserien","POL":"Ekstraklasa","BRA":"Brasileirão","ARG":"Liga argentine","USA":"MLS","MEX":"Liga MX","JPN":"J1 League",
 "ENG":"Premier League","ESP":"La Liga","ITA":"Serie A","GER":"Bundesliga","FRA":"Ligue 1","POR":"Liga Portugal","NED":"Eredivisie","BEL":"Pro League","TUR":"Süper Lig","SCO":"Scottish Premiership"}
DEMI_VIE=300; XG_CADRE=0.26; XG_AUTRE=0.035; RETRAIT=10; JOURS_AVANT=10
SRC=os.environ.get("SRC_DIR")  # pour les tests hors ligne


MOTS = {"fc","afc","cf","sc","ac","as","ssc","us","ud","rc","fk","sk","bk","if","club","de","calcio","1907","1909","1899","1900","cd","sv","vfb","vfl","tsg","fsv","kv","krc","rsc","real"}
ALIAS_BRUT = {"Manchester City":"Man City","Manchester United":"Man United","Paris Saint-Germain":"Paris SG","Atlético Madrid":"Ath Madrid",
 "Athletic Club":"Ath Bilbao","Athletic Bilbao":"Ath Bilbao","Real Sociedad":"Sociedad","Sporting CP":"Sp Lisbon","Sporting Clube de Portugal":"Sp Lisbon",
 "Nottingham Forest":"Nott'm Forest","Bayer Leverkusen":"Leverkusen","Borussia Dortmund":"Dortmund","Eintracht Frankfurt":"Ein Frankfurt",
 "Borussia Mönchengladbach":"M'gladbach","Internazionale":"Inter","FC Internazionale Milano":"Inter","AC Milan":"Milan","Celta Vigo":"Celta","RC Celta":"Celta",
 "Tottenham Hotspur":"Tottenham","Newcastle United":"Newcastle","Wolverhampton Wanderers":"Wolves","Brighton & Hove Albion":"Brighton","West Ham United":"West Ham",
 "FC Bayern München":"Bayern Munich","Bayern München":"Bayern Munich","SL Benfica":"Benfica","FC Porto":"Porto","PSV":"PSV Eindhoven","Club Brugge KV":"Club Brugge",
 "Olympique de Marseille":"Marseille","Olympique Lyonnais":"Lyon","AS Monaco":"Monaco","Sport Lisboa e Benfica":"Benfica","SC Braga":"Sp Braga","Sporting Braga":"Sp Braga",
 "Royale Union Saint-Gilloise":"St. Gilloise","Union Saint-Gilloise":"St. Gilloise","Fenerbahçe":"Fenerbahce","Beşiktaş":"Besiktas","Real Betis":"Betis"}
def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return "".join(w for w in re.sub(r"[^a-z0-9 ]", " ", s).split() if w not in MOTS)
def trouver(nom, ids):
    n = ALIAS.get(norm(nom), norm(nom))
    if not n: return None
    cands = [(norm(k[1]), v) for k, v in ids.items()]
    ex = [v for c, v in cands if c == n]
    if ex: return ex[0]
    inc = [v for c, v in cands if len(c) >= 5 and len(n) >= 5 and (c in n or n in c)]
    if len(inc) == 1: return inc[0]
    m = difflib.get_close_matches(n, [c for c, _ in cands], 1, 0.8)
    return next((v for c, v in cands if c == m[0]), None) if m else None
ALIAS = {}
def _init_alias():
    for k, v in ALIAS_BRUT.items(): ALIAS[norm(k)] = norm(v)
_init_alias()
def lire_json(nom, url, entetes=None):
    try:
        if SRC:
            with open(os.path.join(SRC, nom), "rb") as f: return json.loads(f.read().decode("utf-8"))
        req = urllib.request.Request(url, headers=dict({"User-Agent": "Mozilla/5.0"}, **(entetes or {})))
        with urllib.request.urlopen(req, timeout=40) as r: return json.loads(r.read().decode("utf-8"))
    except Exception as e:
        print("  absent:", nom, type(e).__name__); return None

def lire(nom, url):
    try:
        if SRC:
            with open(os.path.join(SRC, nom), "rb") as f: raw=f.read()
        else:
            req=urllib.request.Request(url, headers={"User-Agent":"Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=40) as r: raw=r.read()
        return list(csv.DictReader(io.StringIO(raw.decode("latin-1"))))
    except Exception as e:
        print("  absent:", nom, type(e).__name__); return []

def saisons(today):
    y = today.year if today.month >= 7 else today.year-1
    return ["%02d%02d" % ((y-k)%100, (y-k+1)%100) for k in range(5,-1,-1)]

def fl(x):
    try: return float(x)
    except: return None

def jour(s):
    for f in ("%d/%m/%Y","%d/%m/%y"):
        try: return dt.datetime.strptime(s.strip(), f).date()
        except: pass

def forme(lst, ref=None):
    """moyennes sur les 5 derniers matchs (forme du moment) + date du dernier match et nombre de matchs sur 14 jours."""
    tous = sorted(lst, key=lambda x: x[0])
    l = tous[-5:]
    if len(l) < 3: return {}
    def m(i):
        v = [x[i] for x in l if x[i] is not None]
        return round(sum(v)/len(v), 2) if len(v) >= 3 else None
    cal = {"dern": tous[-1][0].isoformat(), "n14": sum(1 for x in tous if ref and (ref - x[0]).days <= 14)}
    r = {k: v for k, v in (("xgf", m(1)), ("xga", m(2)), ("corF", m(3)), ("sotF", m(4)), ("foul", m(5)), ("yel", m(6))) if v is not None}
    r.update(cal); return r

def forces(matchs, ref):
    today = ref
    matchs = [m for m in matchs if m[1] < ref]
    def xg(st, s, buts):
        if st is None or s is None: return buts
        return XG_CADRE*st + XG_AUTRE*max(s-st, 0)
    acc = collections.defaultdict(lambda: collections.defaultdict(float))
    last = {}; rec = collections.defaultdict(list)
    for lg, d, h, a, gh, ga, r in matchs:
        w = 0.5 ** (max((today-d).days, 0)/DEMI_VIE)
        for eq, buts, enc, pre in ((h, gh, ga, "H"), (a, ga, gh, "A")):
            opp = "A" if pre == "H" else "H"
            sh, st = fl(r.get(pre+"S")), fl(r.get(pre+"ST"))
            osh, ost = fl(r.get(opp+"S")), fl(r.get(opp+"ST"))
            k = (lg, eq); g = acc[k]
            g["w"] += w; g["n"] += 1
            g["xgf"] += w*xg(st, sh, buts); g["xga"] += w*xg(ost, osh, enc)
            for nom, v in (("tirs", sh), ("cad", st), ("cor", fl(r.get(pre+"C"))), ("fau", fl(r.get(pre+"F"))), ("jau", fl(r.get(pre+"Y")))):
                if v is not None: g[nom] += w*v; g[nom+"_w"] += w
            last[k] = max(last.get(k, d), d)
            rec[k].append((d, xg(st, sh, buts), xg(ost, osh, enc), fl(r.get(pre+"C")), st, fl(r.get(pre+"F")), fl(r.get(pre+"Y"))))
    equipes = []
    for (lg, eq), g in acc.items():
        if (today-last[(lg, eq)]).days > 200: continue
        equipes.append(dict(lg=lg, nom=eq, w=g["w"], xgf=g["xgf"]/g["w"], xga=g["xga"]/g["w"],
            ex={k2: round(g[k1]/g[k1+"_w"], 2) for k1, k2 in (("tirs","shF"),("cad","sotF"),("cor","corF"),("fau","foul"),("jau","yel")) if g.get(k1+"_w")},
            rec=forme(rec[(lg, eq)], today)))
    for lg in TOUS:
        ts = [t for t in equipes if t["lg"] == lg]
        if not ts: continue
        mf = sum(t["xgf"] for t in ts)/len(ts); ma = sum(t["xga"] for t in ts)/len(ts)
        for t in ts:
            t["xgf"] = (t["xgf"]*t["w"] + mf*RETRAIT)/(t["w"]+RETRAIT)
            t["xga"] = (t["xga"]*t["w"] + ma*RETRAIT)/(t["w"]+RETRAIT)
    return equipes

FENETRE = 21   # jours de matchs passés évalués dans l'onglet Résultats

def fatigue(t, date):
    """(jours de repos, coefficient d'attaque, coefficient de défense). Seuls les matchs de championnat sont connus."""
    r = t.get("rec") or {}
    if not r.get("dern") or not date: return None, 1.0, 1.0
    jours = (date - dt.date.fromisoformat(r["dern"])).days
    att = 1.0; de = 1.0
    if jours <= 3: att, de = 0.95, 1.04
    elif jours == 4: att, de = 0.98, 1.02
    if (r.get("n14") or 0) >= 4: att *= 0.97; de *= 1.02
    return jours, att, de

HIST = {}   # (ligue, {équipe A, équipe B}) -> liste de matchs directs (rempli dans main)

def indexer_h2h(matchs):
    HIST.clear()
    for m in matchs: HIST.setdefault((m[0], frozenset((m[2], m[3]))), []).append(m)

def h2h(t1, t2, date):
    """Confrontations directes passées (même championnat, avant `date`, 6 maximum)."""
    lg = t1.get("lg") or t1.get("league"); n1 = t1.get("nom") or t1.get("name"); n2 = t2.get("nom") or t2.get("name")
    if not lg or not n1 or not n2 or (t2.get("lg") or t2.get("league")) != lg: return None
    l = sorted([m for m in HIST.get((lg, frozenset((n1, n2))), []) if date is None or m[1] < date], key=lambda m: m[1])[-6:]
    if not l: return None
    g1 = g2 = v1 = v2 = nul = 0; cor = []; jau = []; det = []
    for _, d, h, a, gh, ga, r in l:
        x, y = (gh, ga) if h == n1 else (ga, gh)
        g1 += x; g2 += y
        if x > y: v1 += 1
        elif x < y: v2 += 1
        else: nul += 1
        c = [fl(r.get("HC")), fl(r.get("AC"))]; y_ = [fl(r.get("HY")), fl(r.get("AY"))]
        if None not in c: cor.append(sum(c))
        if None not in y_: jau.append(sum(y_))
        det.append("%s %d-%d %s" % (h, gh, ga, a))
    n = len(l)
    return dict(n=n, v1=v1, nul=nul, v2=v2, g1=g1/n, g2=g2/n, cor=(sum(cor)/len(cor) if len(cor) >= 2 else None),
                jau=(sum(jau)/len(jau) if len(jau) >= 2 else None), det=det[-3:][::-1])

def pronostiquer(t1, t2, ligue, moy, date=None):
    """Mélange 75 % saison pondérée + 25 % forme des 5 derniers matchs."""
    def eff(t, k, ex=False):
        v = (t.get("ex") or {}).get(k) if ex else t.get(k)
        r = (t.get("rec") or {}).get(k)
        return v if r is None or v is None else 0.75*v + 0.25*r
    ma = sum(t["xga"] for t in ligue)/len(ligue)
    j1, a1, d1 = fatigue(t1, date); j2, a2, d2 = fatigue(t2, date)
    l1 = eff(t1, "xgf")*eff(t2, "xga")/ma*1.10*a1*d2; l2 = eff(t2, "xgf")*eff(t1, "xga")/ma*0.90*a2*d1
    H = h2h(t1, t2, date); w = 0.0
    if H:   # les confrontations directes pèsent peu (maximum ~25 %), plus elles sont nombreuses
        w = 0.5 * H["n"] / (H["n"] + 6)
        l1 *= min(1.12, max(0.88, 1 + w * (H["g1"] / max(l1, 0.3) - 1)))
        l2 *= min(1.12, max(0.88, 1 + w * (H["g2"] / max(l2, 0.3) - 1)))
    def tot(k):
        a, b = eff(t1, k, True), eff(t2, k, True)
        v = (a + b) if a and b else None
        if v and H and w:
            ref = {"corF": H["cor"], "yel": H["jau"]}.get(k)
            if ref: v = (1 - w) * v + w * ref
        return v
    forts = pronos.profil_brut(t1, ligue)[:2] + pronos.profil_brut(t2, ligue)[:2]
    p = pronos.predire(l1, l2, tot("corF"), tot("yel"), tot("sotF"), tot("foul"), forts=forts)
    p["prof"] = [pronos.profil(t1, ligue), pronos.profil(t2, ligue)]
    if H: p["h2h"] = dict(n=H["n"], v1=H["v1"], nul=H["nul"], v2=H["v2"], buts=[round(H["g1"], 1), round(H["g2"], 1)], det=H["det"])
    if j1 is not None and j2 is not None: p["repos"] = [j1, j2]; p["fatigue"] = [a1 < 1 or d1 > 1, a2 < 1 or d2 > 1]
    return p

def suivi_calcul(matchs, today, predictions):
    """Évalue les matchs finis des FENETRE derniers jours : pronostic figé si dispo, sinon recalculé sans fuite (forces avant la fenêtre)."""
    ref = today - dt.timedelta(days=FENETRE)
    eq0 = forces(matchs, ref)
    par = {(t["lg"], t["nom"]): t for t in eq0}
    lignes = []
    for lg, d, h, a, gh, ga, r in matchs:
        if not (ref <= d < today): continue
        cle = "%s|%s|%s" % (d.isoformat(), h, a)
        p = predictions.get(cle)
        if p is None:
            t1, t2 = par.get((lg, h)), par.get((lg, a))
            if not (t1 and t2): continue
            ligue = [t for t in eq0 if t["lg"] == lg]
            p = pronostiquer(t1, t2, ligue, 0, d); p["retro"] = True
        ch, ca = fl(r.get("HC")), fl(r.get("AC")); yh, ya = fl(r.get("HY")), fl(r.get("AY"))
        sh, sa = fl(r.get("HST")), fl(r.get("AST"))
        pari = p.get("pari") or p.get("meilleur")
        fh_, fa_ = fl(r.get("HF")), fl(r.get("AF"))
        ev = lambda mid: pronos.evaluer(mid, gh, ga, ch, ca, yh, ya, sh, sa, fh_, fa_)
        ok = ev(pari["id"])
        tiers = [dict(niveau=t["niveau"], nom=t["nom"], label=t["label"], p=t["p"], ok=ev(t["id"])) for t in p.get("tiers", [])]
        rq = p.get("risque"); risque = dict(label=rq["label"], p=rq["p"], cote=rq["cote"], ok=ev(rq["id"])) if rq else None
        issue = "W" if gh > ga else ("L" if gh < ga else "D")
        sc = [[x[0], x[1]] for x in p.get("scores", [])]
        lignes.append(dict(date=d.isoformat(), comp=NOMS.get(lg, lg), home=h, away=a, gh=int(gh), ga=int(ga),
            stats=dict(tirs=[fl(r.get("HS")), fl(r.get("AS"))], cadres=[sh, sa], corners=[ch, ca], jaunes=[yh, ya], fautes=[fl(r.get("HF")), fl(r.get("AF"))]),
            pari=pari["label"], p=pari["p"], conseille=bool(p.get("pari")), ok=ok, retro=bool(p.get("retro")),
            issue_ok=(p["issue"] == issue), score_ok=([int(gh), int(ga)] in sc[:1]), score_top3=([int(gh), int(ga)] in sc),
            prevu=sc[0] if sc else None, xg=[p["l1"], p["l2"]], tiers=tiers, risque=risque))
    lignes.sort(key=lambda x: (x["date"], x["home"]), reverse=True)
    def taux(L, k):
        L = [x for x in L if x[k] is not None]
        return dict(n=len(L), ok=sum(1 for x in L if x[k]), pct=round(100*sum(1 for x in L if x[k])/len(L), 1) if L else None)
    cons = [x for x in lignes if x["conseille"]]
    def par_niveau(cle):
        return taux([dict(ok=t["ok"]) for x in lignes for t in x["tiers"] if t["niveau"] == cle], "ok")
    agr = dict(jours=FENETRE, matchs=len(lignes), niveau_sur=par_niveau("sur"), niveau_70=par_niveau("70"), niveau_60=par_niveau("60"),
               risque=taux([dict(ok=x["risque"]["ok"]) for x in lignes if x["risque"]], "ok"), pari_conseille=taux(cons, "ok"), meilleur_choix=taux(lignes, "ok"),
               issue_1x2=taux(lignes, "issue_ok"), score_exact=taux(lignes, "score_ok"), score_dans_top3=taux(lignes, "score_top3"))
    return dict(generated=today.strftime("%d/%m/%Y"), agregat=agr, matchs=lignes)

def main():
    today = dt.date.today()
    matchs = []
    for code, lg in LIGUES.items():
        for s in saisons(today):
            rows = lire("%s_%s.csv" % (s, code), "https://www.football-data.co.uk/mmz4281/%s/%s.csv" % (s, code))
            for r in rows:
                d = jour(r.get("Date","") or "")
                h, a = r.get("HomeTeam"), r.get("AwayTeam")
                gh, ga = fl(r.get("FTHG")), fl(r.get("FTAG"))
                if not (d and h and a) or gh is None or ga is None: continue
                matchs.append((lg, d, h, a, gh, ga, r))
    limite = today - dt.timedelta(days=1900)
    for code, lg in EXTRA.items():
        for r in lire("new_%s.csv" % code, "https://www.football-data.co.uk/new/%s.csv" % code):
            d = jour(r.get("Date","") or ""); h, a = r.get("Home"), r.get("Away")
            gh, ga = fl(r.get("HG")), fl(r.get("AG"))
            if not (d and h and a) or gh is None or ga is None or d < limite or d > today: continue
            matchs.append((lg, d, h, a, gh, ga, {}))
    if not matchs: sys.exit("Aucune donnée téléchargée.")
    indexer_h2h(matchs)
    equipes = forces(matchs, today)
    equipes.sort(key=lambda t: (t["lg"], t["nom"]))
    ids = {}; teams = []
    for i, t in enumerate(equipes):
        tid = "db%s%03d" % (t["lg"], i); ids[(t["lg"], t["nom"])] = tid
        teams.append(dict(id=tid, name=t["nom"], league=t["lg"], xgf=round(t["xgf"],3), xga=round(t["xga"],3), ex=t["ex"], rec=t.get("rec", {})))
    # matchs à venir (fixtures.csv de football-data.co.uk)
    fixtures = []
    for r in lire("fixtures.csv", "https://www.football-data.co.uk/fixtures.csv"):
        lg = LIGUES.get((r.get("Div") or "").strip()); d = jour(r.get("Date","") or "")
        if not lg or not d: continue
        if not (today <= d <= today + dt.timedelta(days=JOURS_AVANT)): continue
        h, a = ids.get((lg, r.get("HomeTeam"))), ids.get((lg, r.get("AwayTeam")))
        if not (h and a): continue
        fixtures.append(dict(date=d.isoformat(), time=(r.get("Time") or "").strip(), comp="L-"+lg, compName=NOMS.get(lg, lg),
                             fmt="lg", home=h, away=a, pressure=0.15, why=""))
    # --- Ligue des champions via football-data.org (jeton gratuit, facultatif) ---
    jeton = os.environ.get("FD_TOKEN", "")
    if jeton or SRC:
        a, b = today.isoformat(), (today + dt.timedelta(days=JOURS_AVANT)).isoformat()
        o = lire_json("fdorg_CL.json", "https://api.football-data.org/v4/competitions/CL/matches?dateFrom=%s&dateTo=%s" % (a, b), {"X-Auth-Token": jeton})
        for m in (o or {}).get("matches", []):
            h, a2 = trouver(m["homeTeam"].get("name") or "", ids), trouver(m["awayTeam"].get("name") or "", ids)
            if not (h and a2):
                print("  ignoré (équipe hors base):", m["homeTeam"].get("name"), "-", m["awayTeam"].get("name")); continue
            dd = m["utcDate"]
            fixtures.append(dict(date=dd[:10], time=dd[11:16], comp="E0", compName="Ligue des champions", fmt="lg", home=h, away=a2, pressure=0.3, why=str(m.get("stage", "")).replace("_", " ").lower()))
    # --- Matchs saisis à la main : fichier coupes.csv (coupes, autres compétitions) ---
    if os.path.exists("coupes.csv") or SRC:
        chemin = os.path.join(SRC, "coupes.csv") if SRC else "coupes.csv"
        if os.path.exists(chemin):
            lignes = [l for l in open(chemin, encoding="utf-8") if l.strip() and not l.lstrip().startswith("#")]
            for r in csv.DictReader(lignes):
                d = jour(r.get("date", "")) or (dt.date.fromisoformat(r["date"]) if re.match(r"\d{4}-\d\d-\d\d", r.get("date", "")) else None)
                if not d or d < today: continue
                eq = []
                for cle in ("domicile", "exterieur"):
                    nom = (r.get(cle) or "").strip()
                    if "|" in nom:   # équipe hors base : Nom|xG_pour|xG_contre
                        n, xf, xa = nom.split("|")[:3]
                        tid = "dbX%03d" % len(teams)
                        teams.append(dict(id=tid, name=n.strip(), league="OTH", xgf=float(xf), xga=float(xa), ex={})); eq.append(tid)
                    else: eq.append(trouver(nom, ids))
                if not all(eq):
                    print("  ignoré (équipe introuvable):", r.get("domicile"), "-", r.get("exterieur")); continue
                try: pr = float(r.get("pression") or 0.3)
                except ValueError: pr = 0.3
                fixtures.append(dict(date=d.isoformat(), time=(r.get("heure") or "").strip(), comp="", compName=(r.get("competition") or "").strip(),
                                     fmt="lg", home=eq[0], away=eq[1], pressure=pr, why=""))
    fixtures.sort(key=lambda f: (f["date"], f["time"]))
    # --- pronostics (pari conseillé, scores probables) + suivi des matchs finis ---
    par_id = {tm["id"]: tm for tm in teams}
    nom_de = {tm["id"]: tm["name"] for tm in teams}
    lig_de = {}
    for tm in teams: lig_de.setdefault(tm["league"], []).append(tm)
    try: predictions = json.load(open("predictions.json", encoding="utf-8"))
    except Exception: predictions = {}
    tables = {}
    for f in fixtures:
        t1, t2 = par_id.get(f["home"]), par_id.get(f["away"])
        if not (t1 and t2): continue
        lg = t1["league"]
        if lg == "OTH" or t2["league"] != lg:   # CL, coupes : les 2 équipes viennent de ligues différentes -> on prend la ligue de l'équipe à domicile
            ligue = lig_de.get(t1["league"]) or lig_de.get(t2["league"])
            if not ligue or t1["league"] == "OTH" or t2["league"] == "OTH": continue
        else: ligue = lig_de[lg]
        f["pick"] = pronostiquer(t1, t2, ligue, 0, dt.date.fromisoformat(f["date"]))
        if t1["league"] == t2["league"]:
            lgx = t1["league"]
            if lgx not in tables: tables[lgx] = analyse.tableau(matchs, lgx, today)
            try:
                an, fort = analyse.analyser(lgx, tables[lgx], lig_de[lgx], t1, t2, today)
            except Exception as e:
                print("  analyse impossible:", e); an, fort = None, False
            if an:
                f["analyse"] = an
                if fort: f["pressure"] = max(f.get("pressure", 0.15), 0.35); f["why"] = f.get("why") or "enjeu fort"
        cle = "%s|%s|%s" % (f["date"], nom_de[f["home"]], nom_de[f["away"]])
        if cle not in predictions: predictions[cle] = dict(f["pick"], fige=today.isoformat())
    predictions = {k: v for k, v in predictions.items() if k[:10] >= (today - dt.timedelta(days=60)).isoformat()}
    suivi = suivi_calcul(matchs, today, predictions)
    with open("predictions.json", "w", encoding="utf-8") as fp: json.dump(predictions, fp, ensure_ascii=False, separators=(",", ":"))
    with open("suivi.json", "w", encoding="utf-8") as fp: json.dump(suivi, fp, ensure_ascii=False, separators=(",", ":"))
    out = dict(v=2, generated=today.strftime("%d/%m/%Y"), teams=teams, fixtures=fixtures)
    with open("data.json", "w", encoding="utf-8") as f: json.dump(out, f, ensure_ascii=False, separators=(",",":"))
    print(len(matchs), "matchs,", len(teams), "équipes,", len(fixtures), "matchs à venir")

if __name__ == "__main__":
    main()
