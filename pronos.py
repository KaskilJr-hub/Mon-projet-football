"""Moteur de pronostics : marchés, 3 pronostics (60 %, 70 %, sûr) + 1 pari risqué, scores probables, évaluation.
Bibliothèque standard uniquement."""
import math

PLAFOND = 0.92
# niveaux : (clé, libellé, borne basse, borne haute, cible)
NIVEAUX = (("sur", "Sûr", 0.78, 0.92, 0.84), ("70", "70 %", 0.66, 0.77, 0.71), ("60", "60 %", 0.55, 0.65, 0.60))
RISQUE = (0.25, 0.45)

def pois(l, n=12):
    p = [math.exp(-l)]
    for k in range(1, n + 1): p.append(p[-1] * l / k)
    return p

def binneg(m, vf, n=60):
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

def marches(l1, l2, corners=None, jaunes=None, cadres=None, fautes=None):
    p1, p2 = pois(l1), pois(l2)
    W = D = L = 0.0; sc = []; c1o = c2o = 0.0
    tot = conv(p1, p2)
    for i, a in enumerate(p1):
        for j, b in enumerate(p2):
            p = a * b
            if i > j: W += p
            elif i == j: D += p
            else: L += p
            if i + j >= 3:
                if i > j: c1o += p
                if j > i: c2o += p
            sc.append((i, j, p))
    M = [("R_1", "Victoire domicile", W), ("R_X", "Match nul", D), ("R_2", "Victoire extérieur", L),
         ("DC_1X", "Double chance 1N", W + D), ("DC_X2", "Double chance N2", D + L), ("DC_12", "Pas de match nul (12)", W + L)]
    for g in (0.5, 1.5, 2.5, 3.5, 4.5):
        o = over(tot, g)
        M.append(("G_O_%g" % g, "Plus de %s buts" % virgule(g), o)); M.append(("G_U_%g" % g, "Moins de %s buts" % virgule(g), 1 - o))
    bt = (1 - p1[0]) * (1 - p2[0])
    M += [("BTTS_Y", "Les deux équipes marquent", bt), ("BTTS_N", "Une équipe ne marque pas", 1 - bt),
          ("T1_O_0.5", "Domicile marque au moins 1 but", 1 - p1[0]), ("T2_O_0.5", "Extérieur marque au moins 1 but", 1 - p2[0]),
          ("T1_O_1.5", "Domicile marque 2 buts ou plus", over(p1, 1.5)), ("T2_O_1.5", "Extérieur marque 2 buts ou plus", over(p2, 1.5)),
          ("K_1", "Domicile gagne et plus de 2,5 buts", c1o), ("K_2", "Extérieur gagne et plus de 2,5 buts", c2o)]
    def lignes(pref, nom, moyenne, vf, ls):
        d = binneg(moyenne, vf)
        for g in ls:
            o = over(d, g)
            M.append(("%s_O_%g" % (pref, g), "Plus de %s %s" % (virgule(g), nom), o)); M.append(("%s_U_%g" % (pref, g), "Moins de %s %s" % (virgule(g), nom), 1 - o))
    if corners: lignes("C", "corners", corners, 1.8, (7.5, 8.5, 9.5, 10.5, 11.5, 12.5))
    if jaunes: lignes("Y", "cartons jaunes", jaunes, 1.5, (2.5, 3.5, 4.5, 5.5))
    if cadres: lignes("S", "tirs cadrés", cadres, 1.5, (6.5, 7.5, 8.5, 9.5, 10.5))
    if fautes: lignes("F", "fautes", fautes, 1.4, (19.5, 21.5, 23.5, 25.5, 27.5))
    return M, sc, (W, D, L)

def scores_probables(sc, wdl):
    W, D, L = wdl
    k = "W" if W >= D and W >= L else ("L" if L >= D else "D")
    cond = {"W": lambda i, j: i > j, "D": lambda i, j: i == j, "L": lambda i, j: i < j}[k]
    s = sorted([x for x in sc if cond(x[0], x[1])], key=lambda x: -x[2])[:3]
    return k, [[i, j, round(p, 3)] for i, j, p in s]

# famille de marchés favorisée par chaque point fort (pour le bonus) ; famille large (pour varier)
FAMILLES = {"corners": ("C_O",), "cartons jaunes": ("Y_O",), "fautes": ("F_O", "Y_O"), "tirs cadrés": ("S_O", "G_O", "BTTS_Y", "T1_O", "T2_O"),
            "attaque (buts)": ("G_O", "BTTS_Y", "T1_O", "T2_O", "K_"), "défense solide": ("G_U", "BTTS_N")}

def _fam(mid):
    return mid.split("_")[0] if not mid.startswith("BTTS") else "B"

def _prefixe(mid):
    for k in ("C_O", "Y_O", "S_O", "F_O", "G_O", "G_U", "BTTS_Y", "BTTS_N", "T1_O", "T2_O", "K_"):
        if mid.startswith(k): return k
    return ""

def _bonus(forts):
    b = {}
    for nom, rel in forts:
        for fam in FAMILLES.get(nom, ()): b[fam] = b.get(fam, 0) + min(0.10, rel * 0.5)
    return b

def _raison(mid, forts):
    pr = _prefixe(mid)
    t = [n for n, r in forts if pr in FAMILLES.get(n, ())]
    return "colle aux points forts : " + ", ".join(t) if t else ""

def composer(M, forts=()):
    """3 pronostics (sûr, 70 %, 60 %) sur des familles différentes + 1 pari risqué."""
    bonus = _bonus(forts); utilises = set(); tiers = []; pris = set()
    for cle, nom, lo, hi, cible in NIVEAUX:
        cand = [m for m in M if lo <= m[2] <= hi and m[0] not in pris]
        if not cand: continue
        neuf = [m for m in cand if _fam(m[0]) not in utilises] or cand
        m = max(neuf, key=lambda m: bonus.get(_prefixe(m[0]), 0) - abs(m[2] - cible) * 0.6)
        utilises.add(_fam(m[0])); pris.add(m[0])
        tiers.append({"niveau": cle, "nom": nom, "id": m[0], "label": m[1], "p": round(m[2], 3), "raison": _raison(m[0], forts)})
    cand = [m for m in M if RISQUE[0] <= m[2] <= RISQUE[1] and m[0] not in pris and not m[0].startswith("R_X")]
    risque = None
    if cand:
        neuf = [m for m in cand if _fam(m[0]) not in utilises] or cand
        m = max(neuf, key=lambda m: bonus.get(_prefixe(m[0]), 0) + m[2] * 0.3)
        risque = {"id": m[0], "label": m[1], "p": round(m[2], 3), "cote": round(1 / m[2], 2), "raison": _raison(m[0], forts)}
    return tiers, risque

def predire(l1, l2, corners=None, jaunes=None, cadres=None, fautes=None, forts=()):
    M, sc, wdl = marches(l1, l2, corners, jaunes, cadres, fautes)
    k, top = scores_probables(sc, wdl)
    tiers, risque = composer(M, forts)
    best = max((m for m in M if m[2] <= PLAFOND), key=lambda m: m[2])
    pari = tiers[0] if tiers else None
    return dict(l1=round(l1, 3), l2=round(l2, 3), W=round(wdl[0], 3), D=round(wdl[1], 3), L=round(wdl[2], 3),
                issue=k, scores=top, tiers=tiers, risque=risque, pari=pari,
                meilleur={"id": best[0], "label": best[1], "p": round(best[2], 3)})

def evaluer(mid, gh, ga, ch=None, ca=None, yh=None, ya=None, sh=None, sa=None, fh=None, fa=None):
    """True/False si le marché est gagné, None si on ne peut pas savoir."""
    t = mid.split("_")
    if t[0] == "R": return {"1": gh > ga, "X": gh == ga, "2": gh < ga}[t[1]]
    if t[0] == "DC": return {"1X": gh >= ga, "X2": gh <= ga, "12": gh != ga}[t[1]]
    if t[0] == "BTTS": return (gh > 0 and ga > 0) == (t[1] == "Y")
    if t[0] == "G": return ((gh + ga) > float(t[2])) == (t[1] == "O")
    if t[0] == "T1": return gh > float(t[2])
    if t[0] == "T2": return ga > float(t[2])
    if t[0] == "K": return (gh > ga if t[1] == "1" else ga > gh) and gh + ga >= 3
    for pre, a, b in (("C", ch, ca), ("Y", yh, ya), ("S", sh, sa), ("F", fh, fa)):
        if t[0] == pre:
            if a is None or b is None: return None
            return ((a + b) > float(t[2])) == (t[1] == "O")
    return None

def profil_brut(team, ligue):
    out = []
    for k, nom in (("sotF", "tirs cadrés"), ("corF", "corners"), ("yel", "cartons jaunes"), ("foul", "fautes")):
        v = (team.get("ex") or {}).get(k)
        ms = [(t.get("ex") or {}).get(k) for t in ligue if (t.get("ex") or {}).get(k)]
        if v and len(ms) >= 6: out.append((nom, v / (sum(ms) / len(ms)) - 1))
    moy = sum(t["xgf"] for t in ligue) / len(ligue); out.append(("attaque (buts)", team["xgf"] / moy - 1))
    moa = sum(t["xga"] for t in ligue) / len(ligue); out.append(("défense solide", 1 - team["xga"] / moa))
    return sorted([x for x in out if x[1] > 0.05], key=lambda x: -x[1])

def profil(team, ligue):
    b = profil_brut(team, ligue)
    return "%s (%+d %%)" % (b[0][0], round(b[0][1] * 100)) if b else ""
