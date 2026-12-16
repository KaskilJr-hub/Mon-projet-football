"""Moteur de pronostics : marchés, pari conseillé, scores probables, évaluation des résultats.
Bibliothèque standard uniquement."""
import math

SEUIL = 0.80        # probabilité minimale du modèle pour proposer un pari
PLAFOND = 0.93      # au-dessus, le pari est trop banal (cote ridicule) : on l'ignore
H = 0.20            # avantage du domicile (comme dans l'application)

def pois(l, n=12):
    p = [math.exp(-l)]
    for k in range(1, n + 1): p.append(p[-1] * l / k)
    return p

def binneg(m, vf, n=40):
    """loi binomiale négative de moyenne m et variance m*vf (vf>1)."""
    if m <= 0: return [1.0]
    if vf <= 1.02: return pois(m, n)
    r = m / (vf - 1); p = r / (r + m)
    out = [p ** r]
    for k in range(1, n + 1): out.append(out[-1] * (k - 1 + r) / k * (1 - p))
    s = sum(out); return [x / s for x in out]

def over(p, ligne):
    return sum(p[k] for k in range(int(ligne) + 1, len(p)))

def conv(a, b):
    o = [0.0] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        for j, y in enumerate(b): o[i + j] += x * y
    return o

def virgule(x): return ("%g" % x).replace(".", ",")

def marches(l1, l2, corners=None, jaunes=None):
    """liste de (id, libellé, probabilité)."""
    p1, p2 = pois(l1), pois(l2)
    W = D = L = 0.0; sc = []
    for i, a in enumerate(p1):
        for j, b in enumerate(p2):
            p = a * b
            if i > j: W += p
            elif i == j: D += p
            else: L += p
            sc.append((i, j, p))
    tot = conv(p1, p2)
    M = [("R_1", "Victoire domicile", W), ("R_X", "Match nul", D), ("R_2", "Victoire extérieur", L),
         ("DC_1X", "Double chance 1N", W + D), ("DC_X2", "Double chance N2", D + L), ("DC_12", "Double chance 12 (pas de nul)", W + L)]
    for g in (0.5, 1.5, 2.5, 3.5, 4.5):
        o = over(tot, g)
        M.append(("G_O_%g" % g, "Plus de %s buts" % virgule(g), o)); M.append(("G_U_%g" % g, "Moins de %s buts" % virgule(g), 1 - o))
    bt = (1 - p1[0]) * (1 - p2[0])
    M += [("BTTS_Y", "Les deux équipes marquent", bt), ("BTTS_N", "Une équipe ne marque pas", 1 - bt),
          ("T1_O_0.5", "Domicile marque au moins 1 but", 1 - p1[0]), ("T2_O_0.5", "Extérieur marque au moins 1 but", 1 - p2[0]),
          ("T1_O_1.5", "Domicile marque 2 buts ou plus", over(p1, 1.5)), ("T2_O_1.5", "Extérieur marque 2 buts ou plus", over(p2, 1.5))]
    if corners:
        d = binneg(corners, 1.8)
        for g in (7.5, 8.5, 9.5, 10.5, 11.5):
            o = over(d, g); M.append(("C_O_%g" % g, "Plus de %s corners" % virgule(g), o)); M.append(("C_U_%g" % g, "Moins de %s corners" % virgule(g), 1 - o))
    if jaunes:
        d = binneg(jaunes, 1.5)
        for g in (2.5, 3.5, 4.5, 5.5):
            o = over(d, g); M.append(("Y_O_%g" % g, "Plus de %s cartons jaunes" % virgule(g), o)); M.append(("Y_U_%g" % g, "Moins de %s cartons jaunes" % virgule(g), 1 - o))
    return M, sc, (W, D, L)

def scores_probables(sc, wdl):
    """meilleurs scores DANS le résultat le plus probable (évite le 1-1 partout)."""
    W, D, L = wdl
    k = "W" if W >= D and W >= L else ("L" if L >= D else "D")
    cond = {"W": lambda i, j: i > j, "D": lambda i, j: i == j, "L": lambda i, j: i < j}[k]
    s = sorted([x for x in sc if cond(x[0], x[1])], key=lambda x: -x[2])[:3]
    return k, [[i, j, round(p, 3)] for i, j, p in s]

def choisir(M, seuil=SEUIL):
    ok = [m for m in M if seuil <= m[2] <= PLAFOND]
    pari = min(ok, key=lambda m: m[2]) if ok else None
    best = max((m for m in M if m[2] <= PLAFOND), key=lambda m: m[2])
    return pari, best

def predire(l1, l2, corners=None, jaunes=None, seuil=SEUIL):
    M, sc, wdl = marches(l1, l2, corners, jaunes)
    k, top = scores_probables(sc, wdl)
    pari, best = choisir(M, seuil)
    return dict(l1=round(l1, 3), l2=round(l2, 3), W=round(wdl[0], 3), D=round(wdl[1], 3), L=round(wdl[2], 3),
                issue=k, scores=top,
                pari=({"id": pari[0], "label": pari[1], "p": round(pari[2], 3)} if pari else None),
                meilleur={"id": best[0], "label": best[1], "p": round(best[2], 3)},
                marches=[[m[0], m[1], round(m[2], 3)] for m in sorted(M, key=lambda m: -m[2]) if m[2] <= PLAFOND][:8])

def evaluer(mid, gh, ga, ch=None, ca=None, yh=None, ya=None):
    """True/False si le marché est gagné, None si on ne peut pas savoir."""
    t = mid.split("_")
    if t[0] == "R": return {"1": gh > ga, "X": gh == ga, "2": gh < ga}[t[1]]
    if t[0] == "DC": return {"1X": gh >= ga, "X2": gh <= ga, "12": gh != ga}[t[1]]
    if t[0] == "BTTS": return (gh > 0 and ga > 0) == (t[1] == "Y")
    if t[0] == "G": return ((gh + ga) > float(t[2])) == (t[1] == "O")
    if t[0] == "T1": return gh > float(t[2])
    if t[0] == "T2": return ga > float(t[2])
    if t[0] == "C":
        if ch is None or ca is None: return None
        return ((ch + ca) > float(t[2])) == (t[1] == "O")
    if t[0] == "Y":
        if yh is None or ya is None: return None
        return ((yh + ya) > float(t[2])) == (t[1] == "O")
    return None

def profil(team, ligue):
    """domaine de prédilection : l'indicateur où l'équipe dépasse le plus la moyenne de sa ligue."""
    cles = (("sotF", "tirs cadrés"), ("corF", "corners"), ("yel", "cartons jaunes"), ("foul", "fautes"))
    best = None
    for k, nom in cles:
        v = (team.get("ex") or {}).get(k)
        ms = [(t.get("ex") or {}).get(k) for t in ligue if (t.get("ex") or {}).get(k)]
        if v and len(ms) >= 6:
            rel = v / (sum(ms) / len(ms)) - 1
            if best is None or rel > best[0]: best = (rel, nom)
    ms = [t["xgf"] for t in ligue]; moy = sum(ms) / len(ms)
    if team["xgf"] / moy - 1 > (best[0] if best else 0): best = (team["xgf"] / moy - 1, "attaque (buts)")
    ma = [t["xga"] for t in ligue]; moa = sum(ma) / len(ma)
    if 1 - team["xga"] / moa > (best[0] if best else 0): best = (1 - team["xga"] / moa, "défense solide")
    return "%s (%+d %%)" % (best[1], round(best[0] * 100)) if best and best[0] > 0.05 else ""
