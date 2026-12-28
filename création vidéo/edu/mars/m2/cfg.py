D = "/home/claude/edu/mars/"
SEGS = [
    (0.0, 3.4, D + "overview.mp4", 10.0, 1.0, 0.60, 1.00, 1.08),
    (3.4, 6.6, D + "edlanim.mp4", 30.0, 1.0, 0.56, 1.00, 1.06),
    (6.6, 11.0, D + "launch.mp4", 28.3, 0.7, 0.47, 1.00, 1.06),
    (11.0, 16.7, D + "reel.mp4", 80.0, 1.0, 0.50, 1.00, 1.06),
    (16.7, 20.8, D + "reel.mp4", 134.0, 1.0, 0.50, 1.00, 1.06),
    (20.8, 26.2, D + "edlanim.mp4", 28.8, 0.8, 0.58, 1.00, 1.08),
    (26.2, 29.0, D + "overview.mp4", 11.5, 1.0, 0.62, 1.00, 1.06),
    (29.0, 33.0, D + "scan.mp4", 64.8, 0.5, 0.75, 1.00, 1.06),
    (33.0, 37.5, D + "scan.mp4", 55.0, 0.42, 0.45, 1.00, 1.08),
    (37.5, 41.5, D + "landwrap.mp4", 5.8, 0.6, 0.50, 1.00, 1.06),
    (41.5, 45.5, D + "scan.mp4", 59.7, 0.28, 0.40, 1.00, 1.06),
    (45.5, 48.5, D + "landwrap.mp4", 16.8, 0.7, 0.60, 1.00, 1.06),
    (48.5, 53.0, D + "overview.mp4", 10.8, 0.6, 0.64, 1.15, 1.25),
    (53.0, 58.7, D + "reel.mp4", 1222.0, 1.0, 0.50, 1.00, 1.08),
    (58.7, 62.4, D + "moxie.mp4", 130.0, 1.0, 0.40, 1.00, 1.06),
    (62.4, 66.8, D + "edlanim.mp4", 34.0, 1.0, 0.40, 1.00, 1.06),
    (66.8, 72.7, D + "landwrap.mp4", 23.3, 0.4, 0.68, 1.00, 1.06),
    (72.7, 78.3, D + "launch.mp4", 44.0, 1.0, 0.50, 1.00, 1.06),
    (78.3, 83.0, D + "drive.mp4", 16.0, 1.0, 0.50, 1.00, 1.06),
    (83.0, 88.0, D + "moxie.mp4", 17.0, 1.0, 0.50, 1.00, 1.08),
    (88.0, 92.2, D + "moxie.mp4", 58.0, 1.0, 0.45, 1.00, 1.06),
    (92.2, 96.8, D + "helianim.mp4", 9.0, 1.0, 0.50, 1.00, 1.06),
    (96.8, 102.1, D + "edlanim.mp4", 27.5, 1.0, 0.56, 1.00, 1.15),
    (102.1, 106.9, D + "arrives.mp4", 9.3, 1.0, 0.45, 1.00, 1.10),
]
HOOK = ["7 mois", "dans le vide"]
TITLES = [["Viser", "à côté"], ["Pas de GPS", "dans l'espace"], ["Stable et", "alimentée"],
          ["11 minutes", "de délai"], ["Tout tester", "en route"]]
END_P = lambda words, find: find("Prochain")
def PILLS(find, P):
    return [(find("Deux"), find("Comment"), [("Voyage", False), ("203 jours", True)]),
            (find("nettoyé"), find("microbes"), [("Étage de fusée", False), ("non stérilisé", True)]),
            (find("microbes"), find("Alors", P[0]), [("Risque", False), ("contaminer Mars", True)]),
            (find("Trois"), P[1], [("3 corrections", True), ("de trajectoire", False)]),
            (find("Californie"), find("mesurant"), [("Antennes :", False), ("USA · Espagne · Australie", True)]),
            (find("mesurant"), P[2], [("On mesure", False), ("temps + fréquence", True)]),
            (find("deux", P[2]), find("Les", P[2]), [("Rotation", False), ("2 tours / min", True)]),
            (find("panneaux", P[2]), find("Et", P[2]), [("Énergie", False), ("solaire + nucléaire", True)]),
            (find("rotations"), P[3], [("Antenne", False), ("vers la Terre", True)]),
            (find("deux", P[3]), find("onze", P[3]), [("Délai à mi-chemin", False), ("2 min 22 s", True)]),
            (find("onze", P[3]), find("Impossible"), [("À l'arrivée", False), ("> 11 min", True)]),
            (find("listes"), P[4], [("Ordres", False), ("envoyés à l'avance", True)]),
            (find("MOXIE"), find("Elle", P[4]), [("Test en vol :", False), ("MOXIE", True)]),
            (find("recharge"), find("Quarante-cinq"), [("Batteries", False), ("rechargées", True)]),
            (find("Quarante-cinq"), find("Prochain"), [("Approche finale", False), ("J − 45", True)]),
            (find("Abonne-toi"), 999, [("Abonne-toi", True)])]
CTA = lambda find: (find("Prochain"), "Prochain épisode")
FIRE = (102.1, 106.8)
IMPACTS = []
