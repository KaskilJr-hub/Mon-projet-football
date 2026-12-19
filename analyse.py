"""Fenêtre « Enjeux, atouts, faiblesses » : classement, forme, domicile/extérieur, rang des forces. Bibliothèque standard uniquement."""
import datetime as dt

EUROPE = {"ENG", "ESP", "ITA", "GER", "FRA", "POR", "NED", "BEL", "TUR", "SCO", "GRE", "AUT", "SUI", "DEN", "ENG2", "ESP2", "ITA2", "GER2", "FRA2", "SCO2"}
ANNEE_CIVILE = {"BRA", "ARG", "USA", "MEX", "JPN", "SWE", "NOR"}

def debut_saison(lg, today):
    if lg in ANNEE_CIVILE: return dt.date(today.year, 1, 1)
    return dt.date(today.year if today.month >= 7 else today.year - 1, 7, 1)

def tableau(matchs, lg, today):
    """équipe -> stats de la saison en cours (avant `today`)."""
    deb = debut_saison(lg, today); T = {}
    for l, d, h, a, gh, ga, r in sorted((m for m in matchs if m[0] == lg and debut_saison(lg, today) <= m[1] < today), key=lambda m: m[1]):
        for eq, gf, gc, dom in ((h, gh, ga, True), (a, ga, gh, False)):
            t = T.setdefault(eq, dict(j=0, pts=0, bp=0, bc=0, forme=[], dom=[0, 0], ext=[0, 0], cs=0, bm=0))
            pts = 3 if gf > gc else (1 if gf == gc else 0)
            t["j"] += 1; t["pts"] += pts; t["bp"] += gf; t["bc"] += gc
            t["forme"].append("V" if pts == 3 else ("N" if pts == 1 else "D"))
            k = "dom" if dom else "ext"; t[k][0] += 1; t[k][1] += pts
            if gc == 0: t["cs"] += 1
            if gf == 0: t["bm"] += 1
    ordre = sorted(T, key=lambda e: (-T[e]["pts"], -(T[e]["bp"] - T[e]["bc"]), -T[e]["bp"]))
    for i, e in enumerate(ordre): T[e]["rang"] = i + 1
    return T

def _rang(valeur, valeurs, haut_est_bon=True):
    s = sorted(valeurs, reverse=haut_est_bon)
    return s.index(valeur) + 1 if valeur in s else None

def enjeux(lg, T, n1, n2, today):
    """liste de phrases + indicateur d'enjeu fort."""
    if lg not in EUROPE or n1 not in T or n2 not in T: return [], False
    N = len(T); jmax = 2 * (N - 1); out = []; fort = False
    pts_haut = sorted((t["pts"] for t in T.values()), reverse=True)
    j = max(T[n1]["j"], T[n2]["j"])
    if j < 8: return ["Début de saison : le classement dit encore peu de choses."], False
    reste = max(jmax - j, 0)
    zone_haut = pts_haut[min(3, N - 1)]            # points du 4e
    maintien = sorted(t["pts"] for t in T.values())[min(2, N - 1)]   # points du 3e dernier (zone rouge)
    sauf = sorted((t["pts"] for t in T.values()))[min(3, N - 1)]     # premier club sauvé (4e en partant du bas)
    for n in (n1, n2):
        t = T[n]; r = t["rang"]
        if r == 1 and t["pts"] - pts_haut[1] <= 3: out.append("%s (1er) défend sa place de leader, poursuivant à %d pt(s)." % (n, t["pts"] - pts_haut[1])); fort = True
        elif r <= 3 and pts_haut[0] - t["pts"] <= 5: out.append("%s (%de) est à %d pt(s) du leader : course au titre." % (n, r, pts_haut[0] - t["pts"])); fort = True
        elif abs(t["pts"] - zone_haut) <= 3 and r <= 8: out.append("%s (%de) joue le haut de tableau (%d pt(s) d'écart avec la 4e place)." % (n, r, abs(t["pts"] - zone_haut)))
        if r > N - 3: out.append("%s (%de) est dans la zone de relégation, à %d pt(s) du premier club sauvé." % (n, r, max(sauf - t["pts"], 0))); fort = True
        elif r > N - 6 and t["pts"] - maintien <= 4: out.append("%s (%de) n'est qu'à %d pt(s) de la zone rouge : lutte pour le maintien." % (n, r, t["pts"] - maintien)); fort = True
    a, b = T[n1]["rang"], T[n2]["rang"]
    if a <= 3 and b <= 3: out.insert(0, "Choc au sommet entre deux équipes du podium.")
    if a > N - 4 and b > N - 4: out.insert(0, "Duel direct pour le maintien : match à six points.")
    if 0 < reste <= 6: out.append("Fin de saison : il ne reste que %d journée(s)." % reste)
    if not out: out.append("Match de milieu de tableau, enjeu sportif limité.")
    return out, fort

def _equipe(nom, dom, T, ligue, ex_by):
    """atouts et faiblesses d'une équipe d'après les rangs dans sa ligue + sa saison."""
    t = T.get(nom); me = ex_by[nom]; N = len(ligue); forts = []; faibles = []
    def rang(cle, haut=True, getter=None):
        vals = [getter(x) for x in ligue if getter(x) is not None]
        v = getter(me)
        return (_rang(v, vals, haut), v) if v is not None and vals else (None, None)
    r, v = rang("xgf", True, lambda x: x["xgf"])
    if r and r <= max(3, N // 5): forts.append((N - r + 5, "Attaque dangereuse : %s xG/match (n°%d de la ligue)" % (("%.2f" % v).replace(".", ","), r)))
    if r and r > N - max(3, N // 5): faibles.append((r, "Attaque peu productive : %s xG/match (n°%d sur %d)" % (("%.2f" % v).replace(".", ","), r, N)))
    r, v = rang("xga", False, lambda x: x["xga"])
    if r and r <= max(3, N // 5): forts.append((N - r + 5, "Défense solide : %s xG concédés/match (n°%d)" % (("%.2f" % v).replace(".", ","), r)))
    if r and r > N - max(3, N // 5): faibles.append((r, "Défense friable : %s xG concédés/match (n°%d sur %d)" % (("%.2f" % v).replace(".", ","), r, N)))
    for cle, bon, mauvais, hautbon in (("sotF", "Beaucoup de tirs cadrés", None, True), ("corF", "Dangereuse sur coups de pied arrêtés (corners)", None, True),
                                        ("yel", None, "Indiscipliné : beaucoup de cartons jaunes", True), ("foul", None, "Commet beaucoup de fautes", True)):
        r, v = rang(cle, True, lambda x, c=cle: (x.get("ex") or {}).get(c))
        if r is None: continue
        if bon and r <= max(3, N // 5): forts.append((N - r + 3, "%s (%s/match, n°%d)" % (bon, ("%.1f" % v).replace(".", ","), r)))
        if mauvais and r <= max(3, N // 5): faibles.append((N - r + 3, "%s (%s/match, n°%d)" % (mauvais, ("%.1f" % v).replace(".", ","), r)))
    if t and t["j"] >= 8:
        k = "dom" if dom else "ext"; n, p = t[k]
        if n >= 4:
            ppm = p / n
            if ppm >= 2.1: forts.append((9, "Très fort %s : %s pts/match (%d matchs)" % ("à domicile" if dom else "à l'extérieur", ("%.1f" % ppm).replace(".", ","), n)))
            if ppm <= 0.9: faibles.append((9, "Fragile %s : %s pts/match (%d matchs)" % ("à domicile" if dom else "à l'extérieur", ("%.1f" % ppm).replace(".", ","), n)))
        if t["cs"] / t["j"] >= 0.40: forts.append((6, "Garde souvent sa cage inviolée (%d%% des matchs)" % round(100 * t["cs"] / t["j"])))
        if t["bm"] / t["j"] >= 0.30: faibles.append((6, "Reste muette dans %d%% des matchs" % round(100 * t["bm"] / t["j"])))
        f5 = t["forme"][-5:]
        pts5 = sum(3 if x == "V" else 1 if x == "N" else 0 for x in f5)
        if len(f5) >= 5 and pts5 >= 12: forts.append((8, "En grande forme : %s" % "".join(f5)))
        if len(f5) >= 5 and pts5 <= 3: faibles.append((8, "En méforme : %s" % "".join(f5)))
    forts.sort(reverse=True); faibles.sort(reverse=True)
    return dict(nom=nom, rang=(t or {}).get("rang"), pts=(t or {}).get("pts"), j=(t or {}).get("j"),
                forme="".join((t or {}).get("forme", [])[-5:]), forts=[x[1] for x in forts[:3]], faibles=[x[1] for x in faibles[:3]])

def analyser(lg, T, ligue, t1, t2, today):
    ex_by = {t["name"]: t for t in ligue}
    n1, n2 = t1["name"], t2["name"]
    if n1 not in ex_by or n2 not in ex_by: return None, False
    enj, fort = enjeux(lg, T, n1, n2, today)
    return dict(enj=enj, a=_equipe(n1, True, T, ligue, ex_by), b=_equipe(n2, False, T, ligue, ex_by)), fort
