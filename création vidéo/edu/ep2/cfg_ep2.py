V = "/home/claude/edu/voyage/"
SEGS = [
    (0.0, 3.9, V + "fd2.mp4", 1034.0, 1.0, 0.50, 1.00, 1.06),
    (3.9, 7.8, V + "fd6.mp4", 2400.0, 1.0, 0.50, 1.00, 1.06),
    (7.8, 12.3, V + "fd1.mp4", 1993.0, 1.0, 0.60, 1.00, 1.08),
    (12.3, 15.6, V + "stagesep.mp4", 2.0, 1.0, 0.50, 1.00, 1.06),
    (15.6, 18.4, V + "fd2.mp4", 172.0, 1.0, 0.62, 1.00, 1.08),
    (18.4, 20.9, V + "fd6.mp4", 2492.0, 1.0, 0.50, 1.00, 1.06),
    (20.9, 23.6, V + "fd1.mp4", 1960.0, 1.0, 0.50, 1.00, 1.06),
    (23.6, 28.5, V + "fd1.mp4", 1932.0, 1.0, 0.50, 1.00, 1.08),
    (28.5, 33.9, V + "viz.mp4", 2.0, 1.0, 0.50, 1.00, 1.06),
    (33.9, 39.3, V + "fd6.mp4", 920.0, 1.0, 0.52, 1.00, 1.08),
    (39.3, 41.7, V + "fd2.mp4", 652.0, 1.0, 0.45, 1.00, 1.06),
    (41.7, 48.6, V + "fd2.mp4", 210.0, 1.0, 0.55, 1.00, 1.08),
    (48.6, 52.0, V + "fd2.mp4", 1050.0, 1.0, 0.50, 1.00, 1.06),
    (52.0, 56.1, V + "fd6.mp4", 2381.0, 1.0, 0.50, 1.00, 1.06),
    (56.1, 60.5, V + "fd1.mp4", 1712.0, 1.0, 0.50, 1.00, 1.06),
    (60.5, 63.6, V + "fd2.mp4", 1100.0, 1.0, 0.50, 1.00, 1.06),
    (63.6, 67.2, V + "fd6.mp4", 2440.0, 1.0, 0.50, 1.00, 1.06),
    (67.2, 70.1, V + "fd1.mp4", 1738.0, 1.0, 0.50, 1.00, 1.06),
    (70.1, 75.5, V + "fd6.mp4", 760.0, 1.0, 0.50, 1.00, 1.06),
    (75.5, 79.4, V + "fd2.mp4", 1125.0, 1.0, 0.50, 1.00, 1.06),
    (79.4, 84.2, V + "fd6.mp4", 654.0, 1.0, 0.50, 1.00, 1.06),
    (84.2, 88.4, V + "eclipse2.mp4", 450.0, 1.0, 0.70, 1.00, 1.08),
    (88.4, 90.7, V + "fd2.mp4", 700.0, 1.0, 0.45, 1.00, 1.06),
    (90.7, 94.5, V + "eclipse2.mp4", 600.0, 1.0, 0.75, 1.00, 1.08),
    (94.5, 97.5, V + "fd6.mp4", 2420.0, 1.0, 0.50, 1.00, 1.06),
    (97.5, 104.4, V + "fd6.mp4", 2470.0, 1.0, 0.50, 1.00, 1.06),
    (104.4, 110.9, V + "viz.mp4", 12.0, 1.0, 0.50, 1.00, 1.10),
]
HOOK = ["4 jours dans", "une capsule"]
TITLES = [["Tester avant", "de partir"], ["La Lune", "bouge"], ["Vivre à 4", "dans 9 m³"],
          ["Les toilettes", "en panne"], ["Les", "radiations"]]
END_P = lambda words, find: find("Prochain")
def PILLS(find, P):
    return [(find("deux"), find("Comment"), [("Volume habitable", False), ("≈ 9 m³", True)]),
            (find("soixante-dix"), find("L'équipage"), [("Orbite haute", False), ("≈ 70 000 km", True)]),
            (find("journée"), find("pilote"), [("Tests", False), ("24 h", True)]),
            (find("pilote"), P[1], [("Pilotage", False), ("manuel", True)]),
            (find("un", P[1]), find("et", P[1]), [("Vitesse de la Lune", False), ("≈ 1 km/s", True)]),
            (find("quatre", P[1]), find("Viser"), [("Voyage", False), ("4 jours", True)]),
            (find("six", P[1]), find("ajoute"), [("Moteur allumé", False), ("≈ 6 min", True)]),
            (find("mille", P[1]), P[2], [("Vitesse", False), ("+ 1 400 km/h", True)]),
            (find("huit", P[2]), find("Et", P[2]), [("Sommeil", False), ("8 h", True)]),
            (find("trente"), P[3], [("Sport", False), ("30 min / jour", True)]),
            (find("ventilateur"), find("Pendant", P[3]), [("Panne", False), ("ventilateur", True)]),
            (find("six", P[3]), find("Guidée"), [("6 h", True), ("de poches de secours", False)]),
            (find("Houston"), P[4], [("Réparée", False), ("avec Houston", True)]),
            (find("éruption"), find("Des", P[4]), [("Éruption", False), ("solaire", True)]),
            (find("capteurs"), find("Et", P[4]), [("Capteurs", False), ("24 h / 24", True)]),
            (find("sacs"), find("Prochain"), [("Abri :", False), ("sacs de rangement", True)]),
            (find("Abonne-toi"), 999, [("Abonne-toi", True)])]
CTA = lambda find: (find("Prochain"), "Prochain épisode")
FIRE = (42.5, 45.5)
IMPACTS = []
