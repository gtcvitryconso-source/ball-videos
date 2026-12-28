D = "/home/claude/edu/mars/"
SEGS = [
    (0.0, 3.9, D + "edlanim.mp4", 10.0, 1.0, 0.50, 1.30, 1.40),
    (3.9, 6.6, D + "arrives.mp4", 7.3, 1.0, 0.35, 1.00, 1.06),
    (6.6, 9.2, D + "edlanim.mp4", 47.0, 1.0, 0.60, 1.00, 1.06),
    (9.2, 13.5, D + "landwrap.mp4", 5.6, 0.65, 0.50, 1.00, 1.06),
    (13.5, 17.5, D + "landwrap.mp4", 11.6, 0.4, 0.45, 1.00, 1.06),
    (17.5, 20.4, D + "landwrap.mp4", 28.6, 0.6, 0.42, 1.00, 1.06),
    (20.4, 25.6, D + "launch.mp4", 39.5, 0.9, 0.50, 1.00, 1.06),
    (25.6, 30.0, D + "edlanim.mp4", 50.0, 0.6, 0.50, 1.00, 1.08),
    (30.0, 34.0, D + "arrives.mp4", 10.0, 0.3, 0.50, 1.00, 1.08),
    (34.0, 37.7, D + "edlanim.mp4", 39.5, 0.5, 0.35, 1.00, 1.06),
    (37.7, 42.7, D + "edlanim.mp4", 41.4, 0.4, 0.35, 1.06, 1.00),
    (42.7, 47.3, D + "edlanim.mp4", 66.5, 1.0, 0.55, 1.00, 1.06),
    (47.3, 52.9, D + "descent.mp4", 18.5, 1.0, 0.25, 1.45, 1.50, 0.47),
    (52.9, 57.5, D + "edlanim.mp4", 71.0, 1.0, 0.45, 1.00, 1.06),
    (57.5, 62.4, D + "descent.mp4", 24.0, 0.7, 0.73, 1.45, 1.50, 0.47),
    (62.4, 65.3, D + "edlanim.mp4", 60.5, 1.0, 0.52, 1.00, 1.06),
    (65.3, 69.0, D + "edlanim.mp4", 90.0, 1.0, 0.50, 1.00, 1.06),
    (69.0, 74.6, D + "descent.mp4", 47.0, 1.0, 0.52, 1.30, 1.36, 0.25),
    (74.6, 78.8, D + "trn.mp4", 77.5, 0.8, 0.32, 1.00, 1.06),
    (78.8, 81.6, D + "descent.mp4", 79.0, 1.0, 0.52, 1.30, 1.36, 0.25),
    (81.6, 85.0, D + "edlanim.mp4", 96.5, 1.0, 0.55, 1.00, 1.06),
    (85.0, 89.5, D + "edlanim.mp4", 100.0, 1.0, 0.55, 1.00, 1.06),
    (89.5, 93.5, D + "arrives.mp4", 29.5, 0.6, 0.40, 1.00, 1.06),
    (93.5, 97.5, D + "descent.mp4", 170.5, 1.0, 0.26, 1.00, 1.04),
    (97.5, 101.5, D + "descent.mp4", 176.0, 1.0, 0.26, 1.00, 1.04),
    (101.5, 105.8, D + "edlanim.mp4", 126.5, 1.0, 0.55, 1.00, 1.06),
    (105.8, 110.3, D + "landwrap.mp4", 41.0, 1.0, 0.50, 1.00, 1.06),
]
HOOK = ["7 minutes", "de terreur"]
TITLES = [["11 minutes", "de retard"], ["Freiner à", "20 000 km/h"], ["Un air", "trop fin"],
          ["Un cratère", "piégé"], ["Poser", "une tonne"]]
END_P = lambda words, find: find("Prochain")
def PILLS(find, P):
    return [(find("vingt", 2.0), find("Elle"), [("Vitesse d'arrivée", False), ("≈ 20 000 km/h", True)]),
            (find("sept"), P[0], [("Pour s'arrêter", False), ("7 min", True)]),
            (find("onze"), find("Personne"), [("Délai radio", False), ("≈ 11 min", True)]),
            (find("automatique"), P[1], [("Atterrissage", False), ("100 % automatique", True)]),
            (find("trois", P[1]), find("Pendant", P[1]), [("Bouclier thermique", False), ("≈ 1 300 °C", True)]),
            (find("moteurs", P[1]), P[2], [("Petits moteurs", False), ("guidage", True)]),
            (find("cent", P[2]), find("onze", P[2]), [("Densité de l'air", False), ("≈ 1 % de la Terre", True)]),
            (find("onze", P[2]), find("mille", P[2]), [("Altitude", False), ("11 km", True)]),
            (find("mille", P[2]), find("parachute"), [("Vitesse", False), ("≈ 1 600 km/h", True)]),
            (find("parachute"), find("Nouveauté"), [("Parachute", False), ("21,5 m", True)]),
            (find("Nouveauté"), find("Vingt"), [("Ouverture", False), ("selon la position", True)]),
            (find("Vingt"), P[3], [("Bouclier largué", False), ("+ 20 s", True)]),
            (find("caméra"), find("En", P[3]), [("Photos du sol", False), ("vs cartes en mémoire", True)]),
            (find("seule", P[3]), P[4], [("Site d'atterrissage", False), ("choisi seul", True)]),
            (find("huit"), find("À", P[4]), [("Jetpack", False), ("8 moteurs", True)]),
            (find("vingt", P[4]), find("six", P[4]), [("Treuillage à", False), ("20 m du sol", True)]),
            (find("six", P[4]), find("moins", P[4]), [("Câbles", False), ("6,4 m", True)]),
            (find("moins", P[4]), find("Dès"), [("Contact", False), ("< 3 km/h", True)]),
            (find("coupés"), find("Prochain"), [("Câbles", False), ("coupés", True)]),
            (find("Abonne-toi"), 999, [("Abonne-toi", True)])]
CTA = lambda find: (find("Prochain"), "Prochain épisode")
FIRE = (25.6, 37.7)
IMPACTS = []
