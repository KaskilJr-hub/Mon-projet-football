#!/usr/bin/env python3
"""Met à jour data.json : forces d'équipes (5 saisons, football-data.co.uk) + matchs à venir.
Bibliothèque standard uniquement. Lancé chaque jour par GitHub Actions."""
import csv, io, json, os, sys, datetime as dt, urllib.request, collections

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
    fixtures.sort(key=lambda f: (f["date"], f["time"]))
    out = dict(v=2, generated=today.strftime("%d/%m/%Y"), teams=teams, fixtures=fixtures)
    with open("data.json", "w", encoding="utf-8") as f: json.dump(out, f, ensure_ascii=False, separators=(",",":"))
    print(len(matchs), "matchs,", len(teams), "équipes,", len(fixtures), "matchs à venir")

if __name__ == "__main__":
    main()
