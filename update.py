#!/usr/bin/env python3
"""Met à jour data.json : forces d'équipes (5 saisons, football-data.co.uk) + matchs à venir.
Bibliothèque standard uniquement. Lancé chaque jour par GitHub Actions."""
import csv, io, json, os, re, sys, difflib, unicodedata, datetime as dt, urllib.request, collections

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
    def xg(st, s, buts):
        if st is None or s is None: return buts
        return XG_CADRE*st + XG_AUTRE*max(s-st, 0)
    acc = collections.defaultdict(lambda: collections.defaultdict(float))
    last = {}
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
    equipes = []
    for (lg, eq), g in acc.items():
        if (today-last[(lg, eq)]).days > 200: continue
        equipes.append(dict(lg=lg, nom=eq, w=g["w"], xgf=g["xgf"]/g["w"], xga=g["xga"]/g["w"],
            ex={k2: round(g[k1]/g[k1+"_w"], 2) for k1, k2 in (("tirs","shF"),("cad","sotF"),("cor","corF"),("fau","foul"),("jau","yel")) if g.get(k1+"_w")}))
    for lg in TOUS:
        ts = [t for t in equipes if t["lg"] == lg]
        if not ts: continue
        mf = sum(t["xgf"] for t in ts)/len(ts); ma = sum(t["xga"] for t in ts)/len(ts)
        for t in ts:
            t["xgf"] = (t["xgf"]*t["w"] + mf*RETRAIT)/(t["w"]+RETRAIT)
            t["xga"] = (t["xga"]*t["w"] + ma*RETRAIT)/(t["w"]+RETRAIT)
    equipes.sort(key=lambda t: (t["lg"], t["nom"]))
    ids = {}; teams = []
    for i, t in enumerate(equipes):
        tid = "db%s%03d" % (t["lg"], i); ids[(t["lg"], t["nom"])] = tid
        teams.append(dict(id=tid, name=t["nom"], league=t["lg"], xgf=round(t["xgf"],3), xga=round(t["xga"],3), ex=t["ex"]))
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
    out = dict(v=2, generated=today.strftime("%d/%m/%Y"), teams=teams, fixtures=fixtures)
    with open("data.json", "w", encoding="utf-8") as f: json.dump(out, f, ensure_ascii=False, separators=(",",":"))
    print(len(matchs), "matchs,", len(teams), "équipes,", len(fixtures), "matchs à venir")

if __name__ == "__main__":
    main()
