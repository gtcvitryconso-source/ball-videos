D = "/home/claude/edu/mars/"
SEGS = [
    (0.0, 3.4, D + "launch.mp4", 13.0, 1.0, 0.38, 1.00, 1.08),
    (3.4, 6.2, D + "rollout.mp4", 109.0, 1.0, 0.45, 1.00, 1.06),
    (6.2, 8.9, D + "rollout.mp4", 82.0, 1.0, 0.66, 1.00, 1.06),
    (8.9, 13.9, D + "overview.mp4", 9.5, 1.0, 0.55, 1.00, 1.08),
    (13.9, 18.7, D + "edlanim.mp4", 26.0, 1.0, 0.55, 1.00, 1.08),
    (18.7, 22.8, D + "overview.mp4", 25.6, 0.8, 0.50, 1.00, 1.06),
    (22.8, 27.5, D + "reel.mp4", 3226.0, 1.0, 0.60, 1.00, 1.08),
    (27.5, 32.0, D + "launch.mp4", 2.0, 1.0, 0.50, 1.00, 1.08),
    (32.0, 36.8, D + "launch.mp4", 17.5, 1.0, 0.50, 1.00, 1.06),
    (36.8, 41.0, D + "launch.mp4", 23.0, 1.0, 0.50, 1.00, 1.06),
    (41.0, 44.7, D + "launch.mp4", 27.8, 1.0, 0.47, 1.00, 1.06),
    (44.7, 49.1, D + "overview.mp4", 10.0, 1.0, 0.58, 1.00, 1.08),
    (49.1, 52.0, D + "edlanim.mp4", 29.0, 1.0, 0.56, 1.00, 1.06),
    (52.0, 55.5, D + "rollout.mp4", 116.0, 1.0, 0.33, 1.00, 1.06),
    (55.5, 59.6, D + "rollout.mp4", 48.0, 1.0, 0.45, 1.00, 1.06),
    (59.6, 62.9, D + "launch.mp4", 13.4, 1.0, 0.36, 1.00, 1.08),
    (62.9, 65.1, D + "launch.mp4", 16.0, 1.0, 0.50, 1.00, 1.06),
    (65.1, 69.0, D + "reel.mp4", 1057.0, 1.0, 0.50, 1.00, 1.06),
    (69.0, 73.4, D + "reel.mp4", 949.0, 1.0, 0.50, 1.00, 1.06),
    (73.4, 76.9, D + "reel.mp4", 1003.0, 1.0, 0.50, 1.00, 1.06),
    (76.9, 80.9, D + "reel.mp4", 1220.0, 1.0, 0.50, 1.00, 1.06),
    (80.9, 84.9, D + "helianim.mp4", 15.0, 1.0, 0.62, 1.00, 1.08),
    (84.9, 88.0, D + "launch.mp4", 38.5, 1.0, 0.50, 1.00, 1.06),
    (88.0, 91.6, D + "launch.mp4", 32.0, 1.0, 0.64, 1.30, 1.36),
    (91.6, 95.6, D + "launch.mp4", 34.5, 1.0, 0.64, 1.30, 1.36),
    (95.6, 99.8, D + "scan.mp4", 64.8, 0.5, 0.75, 1.00, 1.06),
    (99.8, 103.8, D + "launch.mp4", 42.5, 1.0, 0.50, 1.00, 1.06),
    (103.8, 106.7, D + "launch.mp4", 46.5, 1.0, 0.50, 1.00, 1.06),
    (106.7, 111.2, D + "edlanim.mp4", 27.0, 1.0, 0.56, 1.00, 1.10),
]
HOOK = ["Direction", "Mars"]
TITLES = [["Une fenêtre", "tous les 26 mois"], ["Pas en", "ligne droite"], ["Une fusée", "costaude"],
          ["Survivre", "7 mois"], ["Le silence", "radio"]]
END_P = lambda words, find: find("Prochain")
def PILLS(find, P):
    return [(find("quatre"), find("Comment"), [("Distance", False), ("471 millions de km", True)]),
            (find("vingt-six"), find("Pour", P[0]), [("Fenêtre de tir", False), ("tous les 26 mois", True)]),
            (find("vingt", P[0]), find("rater"), [("Départ", False), ("20 juil. → 11 août 2020", True)]),
            (find("rater"), P[1], [("Sinon", False), ("+ 2 ans d'attente", True)]),
            (find("cent", P[1]), find("fusée", P[1]), [("Vitesse de la Terre", False), ("> 100 000 km/h", True)]),
            (find("Résultat"), P[2], [("471 millions de km", True), ("en 203 jours", False)]),
            (find("Atlas"), find("Ils"), [("Atlas V", True), ("+ 4 boosters à poudre", False)]),
            (find("détachent"), P[3], [("Boosters vides", False), ("largués", True)]),
            (find("capsule", P[3]), find("La", P[3]), [("Capsule", False), ("+ bouclier thermique", True)]),
            (find("d'anneau"), find("Et", P[3]), [("Étage de croisière", False), ("panneaux + moteurs", True)]),
            (find("Ingenuity"), P[4], [("Passager :", False), ("Ingenuity", True)]),
            (find("orbite", P[4]), find("Mais", P[4]), [("Orbite", False), ("d'attente", True)]),
            (find("heure", P[4]), find("Dans", P[4]), [("Silence radio", False), ("> 1 h", True)]),
            (find("rechargent"), find("Dès"), [("Dans l'ombre :", False), ("radio éteinte", True)]),
            (find("signal", P[4]), find("Prochain"), [("Signal", False), ("reçu", True)]),
            (find("Abonne-toi"), 999, [("Abonne-toi", True)])]
CTA = lambda find: (find("Prochain"), "Prochain épisode")
FIRE = (59.6, 65.0)
IMPACTS = []
