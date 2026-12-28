D = "/home/claude/edu/mars/"
SEGS = [
    (0.0, 3.0, D + "landwrap.mp4", 57.0, 1.0, 0.42, 1.20, 1.26),
    (3.0, 7.5, D + "edlanim.mp4", 140.0, 1.0, 0.50, 1.00, 1.08),
    (7.5, 11.0, D + "helianim.mp4", 110.5, 1.0, 0.50, 1.00, 1.06),
    (11.0, 15.6, D + "helianim.mp4", 131.0, 0.6, 0.50, 1.00, 1.06),
    (15.6, 19.6, D + "helianim.mp4", 151.5, 0.5, 0.50, 1.00, 1.06),
    (19.6, 24.0, D + "helianim.mp4", 146.0, 1.0, 0.55, 1.00, 1.06),
    (24.0, 28.5, D + "heli1.mp4", 18.0, 1.0, 0.49, 2.00, 2.10, 1.0),
    (28.5, 32.7, D + "helianim.mp4", 117.5, 1.0, 0.55, 1.00, 1.06),
    (32.7, 37.0, D + "moxie.mp4", 122.0, 1.0, 0.50, 1.00, 1.06),
    (37.0, 41.0, D + "moxie.mp4", 17.0, 1.0, 0.50, 1.00, 1.06),
    (41.0, 45.0, D + "moxie.mp4", 30.0, 1.0, 0.50, 1.00, 1.06),
    (45.0, 49.5, D + "moxie.mp4", 86.0, 1.0, 0.50, 1.00, 1.06),
    (49.5, 53.5, D + "moxie.mp4", 108.0, 1.0, 0.50, 1.00, 1.06),
    (53.5, 58.1, D + "msr.mp4", 53.5, 0.7, 0.50, 1.00, 1.06),
    (58.1, 62.4, D + "overview.mp4", 17.0, 0.6, 0.50, 1.00, 1.08),
    (62.4, 66.8, D + "overview.mp4", 47.5, 0.6, 0.50, 1.00, 1.06),
    (66.8, 70.9, D + "sample.mp4", 748.0, 1.0, 0.50, 1.00, 1.06),
    (70.9, 74.0, D + "sample.mp4", 822.0, 1.0, 0.25, 1.00, 1.06),
    (74.0, 75.5, D + "msr.mp4", 28.5, 1.0, 0.50, 1.00, 1.06),
    (75.5, 80.6, D + "drive.mp4", 42.0, 1.0, 0.50, 1.00, 1.06),
    (80.6, 86.5, D + "drive.mp4", 83.0, 1.0, 0.50, 1.00, 1.06),
    (86.5, 90.5, D + "drive.mp4", 63.0, 0.8, 0.50, 1.00, 1.06),
    (90.5, 92.0, D + "drive.mp4", 143.0, 1.0, 0.50, 1.00, 1.04),
    (92.0, 97.3, D + "overview.mp4", 159.5, 1.0, 0.60, 1.00, 1.10),
]
HOOK = ["Sur", "Mars"]
TITLES = [["Voler", "sans air"], ["Fabriquer", "de l'oxygène"], ["Chercher", "la vie"], ["Rouler", "sans pilote"]]
END_P = lambda words, find: find("Et", 90.0)
def PILLS(find, P):
    return [(find("cent", P[0]), find("Avec"), [("Densité de l'air", False), ("≈ 1 % de la Terre", True)]),
            (find("kilo"), find("Et", P[0]), [("Masse", False), ("1,8 kg", True)]),
            (find("mètre"), find("deux", find("tournent")), [("Rotors", False), ("2 × 1,2 m", True)]),
            (find("deux", find("tournent")), find("cinq", find("minute")), [("Rotation", False), ("2 500 tr/min", True)]),
            (find("cinq", find("minute")), find("dix-neuf"), [("5 ×", True), ("plus vite que sur Terre", False)]),
            (find("dix-neuf"), find("Prévu"), [("Premier vol", False), ("19 avril 2021", True)]),
            (find("Prévu"), P[1], [("Prévu : 5 vols", False), ("Réalisé : 72", True)]),
            (find("dioxyde"), find("MOXIE"), [("Atmosphère", False), ("≈ 95 % de CO2", True)]),
            (find("MOXIE"), find("huit", P[1]), [("MOXIE", True), ("taille d'un micro-ondes", False)]),
            (find("huit", P[1]), find("Bilan"), [("Chauffé à", False), ("≈ 800 °C", True)]),
            (find("Bilan"), find("C'est", P[1]), [("Total", False), ("122 g d'oxygène", True)]),
            (find("C'est", P[1]), P[2], [("Demain :", False), ("air + carburant", True)]),
            (find("lac"), find("trois", find("lac")), [("Jezero", False), ("ancien lac", True)]),
            (find("trois", find("lac")), find("Perseverance", P[2]), [("Il y a", False), ("> 3 milliards d'années", True)]),
            (find("tubes"), find("Elles"), [("Carottes", False), ("tubes scellés", True)]),
            (find("future"), P[3], [("Retour sur Terre", False), ("future mission", True)]),
            (find("dix", P[3]), find("Les", P[3]), [("Délai radio", False), ("> 10 min", True)]),
            (find("destination"), find("Perseverance", P[3]), [("Les pilotes donnent", False), ("la destination", True)]),
            (find("carte"), find("choisit", P[3]), [("Carte", False), ("en 3D", True)]),
            (find("choisit", P[3]), find("Et", 90.0), [("Trajet", False), ("choisi seul", True)]),
            (find("Abonne-toi"), 999, [("Abonne-toi", True)])]
CTA = lambda find: (find("Et", 90.0), "Fin de la série")
FIRE = (0.0, 0.0)
IMPACTS = []
