V = "/home/claude/edu/voyage/"
SEGS = [
    (0.0, 3.5, V + "fd6.mp4", 925.0, 1.0, 0.52, 1.00, 1.08),
    (3.5, 8.0, V + "fd1.mp4", 1993.0, 1.0, 0.60, 1.00, 1.08),
    (8.0, 11.3, V + "stagesep.mp4", 2.0, 1.0, 0.50, 1.00, 1.06),
    (11.3, 14.1, V + "fd2.mp4", 172.0, 1.0, 0.62, 1.00, 1.08),
    (14.1, 16.6, V + "fd2.mp4", 1034.0, 1.0, 0.50, 1.00, 1.06),
    (16.6, 19.4, V + "fd1.mp4", 1960.0, 1.0, 0.50, 1.00, 1.06),
    (19.4, 24.2, V + "fd1.mp4", 1932.0, 1.0, 0.50, 1.00, 1.08),
    (24.2, 29.6, V + "viz.mp4", 2.0, 1.0, 0.50, 1.00, 1.06),
    (29.6, 35.1, V + "fd6.mp4", 920.0, 1.0, 0.62, 1.00, 1.08),
    (35.1, 37.4, V + "fd2.mp4", 652.0, 1.0, 0.45, 1.00, 1.06),
    (37.4, 44.4, V + "fd2.mp4", 210.0, 1.0, 0.55, 1.00, 1.08),
    (44.4, 47.8, V + "fd2.mp4", 700.0, 1.0, 0.45, 1.00, 1.06),
    (47.8, 50.1, V + "fd2.mp4", 1066.0, 1.0, 0.50, 1.00, 1.06),
    (50.1, 54.0, V + "viz.mp4", 24.0, 1.0, 0.55, 1.00, 1.06),
    (54.0, 59.6, V + "viz.mp4", 28.0, 0.8, 0.58, 1.00, 1.08),
    (59.6, 63.0, V + "viz.mp4", 39.0, 1.0, 0.62, 1.00, 1.06),
    (63.0, 67.5, V + "fd6.mp4", 1387.0, 1.0, 0.50, 1.00, 1.06),
    (67.5, 70.8, V + "fd6.mp4", 1912.0, 1.0, 0.50, 1.00, 1.06),
    (70.8, 74.0, V + "fd6.mp4", 940.0, 1.0, 0.55, 1.00, 1.08),
    (74.0, 79.1, V + "viz.mp4", 12.0, 1.0, 0.50, 1.00, 1.10),
    (79.1, 83.9, V + "fd6.mp4", 1439.0, 1.0, 0.45, 1.00, 1.08),
    (83.9, 88.1, V + "fd6.mp4", 740.0, 1.0, 0.50, 1.00, 1.06),
    (88.1, 92.0, V + "eclipse1.mp4", 20.0, 1.0, 0.55, 1.20, 1.30),
    (92.0, 96.3, V + "fd6.mp4", 960.0, 1.0, 0.52, 1.00, 1.10),
    (96.3, 102.0, V + "fd1.mp4", 1996.0, 1.0, 0.60, 1.00, 1.08),
]
HOOK = ["Comment va-t-on", "jusqu'à la Lune ?"]
TITLES = [["Tester avant", "de partir"], ["La Lune", "bouge"], ["Et si le moteur", "lâchait ?"],
          ["Plus de radio"], ["Photographier", "à 5 000 km/h"]]
END_P = lambda words, find: find("Prochain")
def PILLS(find, P):
    return [(find("soixante-dix"), find("L'équipage"), [("Orbite haute", False), ("≈ 70 000 km", True)]),
            (find("journée"), find("pilote"), [("Tests", False), ("24 h", True)]),
            (find("pilote"), P[1], [("Pilotage", False), ("manuel", True)]),
            (find("un", P[1]), find("et", P[1]), [("Vitesse de la Lune", False), ("≈ 1 km/s", True)]),
            (find("quatre", P[1]), find("Viser"), [("Voyage", False), ("4 jours", True)]),
            (find("six", P[1]), find("ajoute"), [("Moteur allumé", False), ("≈ 6 min", True)]),
            (find("mille", P[1]), P[2], [("Vitesse", False), ("+ 1 400 km/h", True)]),
            (find("retour"), find("C'est", P[2]), [("Trajectoire de", False), ("retour libre", True)]),
            (find("radio"), find("Tout"), [("Coupure", False), ("radio", True)]),
            (find("cinq", P[4]), find("Les", P[4]), [("Vitesse", False), ("≈ 5 000 km/h", True)]),
            (find("vingt"), find("Pendant", P[4]), [("+ de 20", True), ("cibles", False)]),
            (find("sept"), find("En", P[4]), [("Observation", False), ("7 h", True)]),
            (find("éclipse"), find("Quatre", P[4]), [("Éclipse", False), ("totale", True)]),
            (find("Quatre", P[4]), find("Prochain"), [("Record", False), ("406 771 km", True)]),
            (find("Abonne-toi"), 999, [("Abonne-toi", True)])]
CTA = lambda find: (find("Prochain"), "Prochain épisode")
FIRE = (38.2, 41.5)
IMPACTS = []
