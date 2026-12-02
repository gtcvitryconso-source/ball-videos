V = "/home/claude/edu/voyage/"
SEGS = [
    (0.0, 3.0, V + "fd6.mp4", 925.0, 1.0, 0.52, 1.00, 1.08),
    (3.0, 6.3, V + "viz.mp4", 20.0, 1.0, 0.55, 1.00, 1.06),
    (6.3, 9.8, V + "viz.mp4", 12.0, 1.0, 0.50, 1.00, 1.06),
    (9.8, 12.1, V + "fd6.mp4", 2492.0, 1.0, 0.50, 1.00, 1.06),
    (12.1, 16.0, V + "viz.mp4", 24.0, 1.0, 0.55, 1.00, 1.06),
    (16.0, 21.6, V + "viz.mp4", 28.0, 0.8, 0.58, 1.00, 1.08),
    (21.6, 24.9, V + "viz.mp4", 39.0, 1.0, 0.62, 1.00, 1.06),
    (24.9, 30.0, V + "fd6.mp4", 1387.0, 1.0, 0.50, 1.00, 1.06),
    (30.0, 33.3, V + "fd6.mp4", 1912.0, 1.0, 0.50, 1.00, 1.06),
    (33.3, 36.0, V + "fd6.mp4", 940.0, 1.0, 0.55, 1.00, 1.08),
    (36.0, 39.3, V + "fd6.mp4", 960.0, 1.0, 0.52, 1.00, 1.08),
    (39.3, 44.5, V + "viz.mp4", 14.0, 1.0, 0.50, 1.00, 1.10),
    (44.5, 49.3, V + "fd6.mp4", 1439.0, 1.0, 0.45, 1.00, 1.08),
    (49.3, 53.5, V + "fd6.mp4", 740.0, 1.0, 0.50, 1.00, 1.06),
    (53.5, 56.6, V + "fd6.mp4", 800.0, 1.0, 0.50, 1.00, 1.06),
    (56.6, 60.4, V + "eclipse2.mp4", 450.0, 1.0, 0.70, 1.00, 1.08),
    (60.4, 64.3, V + "viz.mp4", 42.0, 1.0, 0.60, 1.00, 1.06),
    (64.3, 67.3, V + "eclipse2.mp4", 650.0, 1.0, 0.75, 1.00, 1.08),
    (67.3, 72.4, V + "eclipse1.mp4", 20.0, 1.0, 0.55, 1.20, 1.35),
    (72.4, 78.1, V + "fd1.mp4", 1994.0, 1.0, 0.60, 1.00, 1.08),
    (78.1, 83.9, V + "fd2.mp4", 172.0, 1.0, 0.62, 1.00, 1.10),
]
HOOK = ["Faire le tour", "de la Lune"]
TITLES = [["Et si le moteur", "lâchait ?"], ["Plus de radio"], ["Photographier", "à 5 000 km/h"], ["Voir une éclipse", "totale"]]
END_P = lambda words, find: find("record") - 0.25
def PILLS(find, P):
    return [(find("quatre"), find("Problème"), [("Distance", False), ("≈ 400 000 km", True)]),
            (find("retour"), find("C'est", P[0]), [("Trajectoire de", False), ("retour libre", True)]),
            (find("quarante"), find("Tout"), [("Coupure radio", False), ("≈ 40 min", True)]),
            (find("cinq", P[2]), find("Les", P[2]), [("Vitesse", False), ("≈ 5 000 km/h", True)]),
            (find("vingt"), find("Pendant", P[2]), [("+ de 20", True), ("cibles", False)]),
            (find("sept"), find("Certaines"), [("Observation", False), ("7 h", True)]),
            (find("date"), find("Résultat"), [("Date de lancement", False), ("choisie", True)]),
            (find("disparaît"), find("record") - 0.25, [("Éclipse", False), ("totale", True)]),
            (find("Quatre", P[3]), find("Prochain"), [("Record", False), ("406 771 km", True)]),
            (find("Abonne-toi"), 999, [("Abonne-toi", True)])]
CTA = lambda find: (find("Prochain"), "Prochain épisode")
FIRE = (0, 0)
IMPACTS = []
