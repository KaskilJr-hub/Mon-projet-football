#!/usr/bin/env python3
"""Rejoue le modèle sur le passé : pour chaque match des 2 dernières saisons, on ne
connaît que les matchs antérieurs. On mesure la justesse des probabilités et on cherche
les meilleurs réglages (avantage du domicile h, correction des petits scores rho).
Sortie : backtest.json (affiché dans l'application). Bibliothèque standard uniquement."""
import json, math, os, sys, datetime as dt, collections
import update as U

PERIODE_TEST_JOURS = 730
PAS = 7                      # on réestime les forces chaque semaine
H_GRILLE = [0.0, 0.1, 0.2, 0.3, 0.4]
RHO_GRILLE = [0.0, -0.05, -0.10, -0.15]
EPS = 1e-9

def charger(today):
    out = []
    for code, lg in U.LIGUES.items():
        for s in U.saisons(today):
            for r in U.lire("%s_%s.csv" % (s, code), "https://www.football-data.co.uk/mmz4281/%s/%s.csv" % (s, code)):
                d = U.jour(r.get("Date", "") or ""); h, a = r.get("HomeTeam"), r.get("AwayTeam")
                gh, ga = U.fl(r.get("FTHG")), U.fl(r.get("FTAG"))
                if not (d and h and a) or gh is None or ga is None: continue
                def xg(st, sh, b): return b if st is None or sh is None else U.XG_CADRE*st + U.XG_AUTRE*max(sh-st, 0)
                xh = xg(U.fl(r.get("HST")), U.fl(r.get("HS")), gh); xa = xg(U.fl(r.get("AST")), U.fl(r.get("AS")), ga)
                out.append((lg, d, h, a, gh, ga, xh, xa))
    out.sort(key=lambda m: m[1]); return out

def forces(passes, ref):
    """forces pondérées des équipes d'une ligue à la date ref."""
    acc = collections.defaultdict(lambda: [0.0, 0.0, 0.0])
    for d, h, a, xh, xa in passes:
        w = 0.5 ** ((ref-d).days / U.DEMI_VIE)
        for eq, f, c in ((h, xh, xa), (a, xa, xh)):
            g = acc[eq]; g[0] += w; g[1] += w*f; g[2] += w*c
    if not acc: return {}, 1.3
    mf = sum(g[1] for g in acc.values())/max(sum(g[0] for g in acc.values()), 1e-9)
    res = {eq: ((g[1] + mf*U.RETRAIT)/(g[0] + U.RETRAIT), (g[2] + mf*U.RETRAIT)/(g[0] + U.RETRAIT), g[0]) for eq, g in acc.items()}
    return res, mf

def pois(l, n=10):
    p = [math.exp(-l)]
    for k in range(1, n+1): p.append(p[-1]*l/k)
    return p

def probas(l1, l2, rho):
    p1, p2 = pois(l1), pois(l2)
    W = D = L = o25 = bt = 0.0; tot = 0.0
    for i, a in enumerate(p1):
        for j, b in enumerate(p2):
            p = a*b
            if i < 2 and j < 2:  # correction de Dixon-Coles sur les petits scores
                tau = 1 - l1*l2*rho if (i, j) == (0, 0) else 1 + l1*rho if (i, j) == (0, 1) else 1 + l2*rho if (i, j) == (1, 0) else 1 - rho
                p *= max(tau, 0.0)
            tot += p
            if i > j: W += p
            elif i == j: D += p
            else: L += p
            if i + j > 2: o25 += p
            if i > 0 and j > 0: bt += p
    return W/tot, D/tot, L/tot, o25/tot, bt/tot

def main():
    today = dt.date.today()
    M = charger(today)
    if not M: sys.exit("Aucune donnée.")
    debut = today - dt.timedelta(days=PERIODE_TEST_JOURS)
    par_lg = collections.defaultdict(list)
    for lg, d, h, a, gh, ga, xh, xa in M: par_lg[lg].append((d, h, a, gh, ga, xh, xa))
    cas = []   # (lg, lambda1_sans_domicile, lambda2, ref, résultat, buts)
    for lg, ms in par_lg.items():
        d = debut
        while d < today:
            f = d + dt.timedelta(days=PAS)
            passe = [(x[0], x[1], x[2], x[5], x[6]) for x in ms if x[0] < d and (d-x[0]).days < 1500]
            test = [x for x in ms if d <= x[0] < f]
            if passe and test:
                F, mf = forces(passe, d)
                for x in test:
                    if x[1] not in F or x[2] not in F or F[x[1]][2] < 3 or F[x[2]][2] < 3: continue
                    l1 = mf*(F[x[1]][0]/mf)*(F[x[2]][1]/mf); l2 = mf*(F[x[2]][0]/mf)*(F[x[1]][1]/mf)
                    cas.append((lg, l1, l2, x[3], x[4]))
            d = f
    n = len(cas)
    if n < 200: sys.exit("Trop peu de matchs testés : %d" % n)
    def res(gh, ga): return 0 if gh > ga else 1 if gh == ga else 2
    # référence : fréquences 1/N/2 globales
    freq = [sum(1 for c in cas if res(c[3], c[4]) == k)/n for k in range(3)]
    ll_base = -sum(math.log(freq[res(c[3], c[4])]) for c in cas)/n
    essais = {}
    for h in H_GRILLE:
        for rho in RHO_GRILLE:
            ll = br = 0.0
            for lg, l1, l2, gh, ga in cas:
                W, D, L, o, b = probas(l1*(1+h/2), l2*(1-h/2), rho)
                p = (W, D, L); k = res(gh, ga)
                ll -= math.log(max(p[k], EPS)); br += sum((p[i] - (1 if i == k else 0))**2 for i in range(3))
            essais[(h, rho)] = (ll/n, br/n)
    (bh, brho), (bll, bbr) = min(essais.items(), key=lambda kv: kv[1][0])
    # étalonnage et marchés avec les meilleurs réglages
    cal = [[0, 0.0, 0] for _ in range(10)]; o_ll = b_ll = 0.0; o_ok = 0; tot_buts = 0.0; tot_l = 0.0; top_ok = 0
    for lg, l1, l2, gh, ga in cas:
        W, D, L, o, b = probas(l1*(1+bh/2), l2*(1-bh/2), brho)
        i = min(int(W*10), 9); cal[i][0] += 1; cal[i][1] += W; cal[i][2] += 1 if gh > ga else 0
        ro = 1 if gh+ga > 2 else 0; rb = 1 if gh > 0 and ga > 0 else 0
        o_ll -= math.log(max(o if ro else 1-o, EPS)); b_ll -= math.log(max(b if rb else 1-b, EPS))
        tot_buts += gh+ga; tot_l += l1*(1+bh/2)+l2*(1-bh/2)
        top_ok += 1 if max(range(3), key=lambda k: (W, D, L)[k]) == res(gh, ga) else 0
    out = dict(genere=today.strftime("%d/%m/%Y"), matchs_testes=n, periode_jours=PERIODE_TEST_JOURS,
        meilleur_h=bh, meilleur_rho=brho, logloss_modele=round(bll, 4), logloss_reference=round(ll_base, 4),
        brier=round(bbr, 4), part_bon_pronostic=round(top_ok/n, 3),
        logloss_plus25=round(o_ll/n, 4), logloss_btts=round(b_ll/n, 4),
        buts_reels_par_match=round(tot_buts/n, 3), buts_prevus_par_match=round(tot_l/n, 3), echelle_suggeree=round(tot_buts/tot_l, 3),
        etalonnage=[dict(tranche="%d-%d %%" % (i*10, i*10+10), matchs=c[0], prevu=round(c[1]/c[0], 3), reel=round(c[2]/c[0], 3)) for i, c in enumerate(cal) if c[0] >= 20])
    json.dump(out, open("backtest.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
