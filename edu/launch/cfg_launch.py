L = "/home/claude/edu/launch/"; N = "/home/claude/edu/nasa/"
SEGS = [
    (0.0, 4.1, L + "pad.mp4", 84.0, 1.0, 0.42, 1.00, 1.08),
    (4.1, 8.5, L + "osb.mp4", 10.0, 1.0, 0.50, 1.25, 1.00),
    (8.5, 11.4, L + "slowmo.mp4", 22.0, 1.0, 0.55, 1.10, 1.00),
    (11.4, 14.8, L + "slowmo.mp4", 33.0, 2.0, 0.55, 1.00, 1.08),
    (14.8, 18.4, L + "orion_liftoff.mp4", 20.0, 1.0, 0.55, 1.00, 1.08),
    (18.4, 23.0, L + "slowmo.mp4", 4.0, 1.0, 0.55, 1.00, 1.30),
    (23.0, 27.2, L + "osb.mp4", 4.0, 1.0, 0.50, 1.50, 1.25),
    (27.2, 30.6, L + "osb.mp4", 47.0, 1.0, 0.50, 1.00, 1.08),
    (30.6, 33.0, L + "osb.mp4", 361.2, 1.0, 0.45, 1.00, 1.15),
    (33.0, 35.3, L + "osb.mp4", 366.7, 1.0, 0.25, 1.25, 1.30, 0.95),
    (35.3, 38.1, L + "slowmo.mp4", 80.0, 1.0, 0.55, 1.00, 1.06),
    (38.1, 42.3, L + "low.mp4", 62.0, 1.0, 0.50, 1.10, 1.00),
    (42.3, 45.0, L + "las.mp4", 7.5, 1.0, 0.62, 1.00, 1.08),
    (45.0, 49.0, L + "high.mp4", 24.0, 1.0, 0.50, 1.15, 1.00),
    (49.0, 54.0, L + "coresep.mp4", 30.0, 1.0, 0.62, 1.00, 1.10),
    (54.0, 59.8, N + "goodnight.mp4", 26.0, 1.0, 0.50, 1.00, 1.10),
]
HOOK = ["Comment décolle", "une fusée lunaire ?"]
TITLES = [["2 600 tonnes", "à soulever"], ["Un carburant", "glacé"], ["Des boosters", "devenus inutiles"],
          ["Et si ça", "tournait mal ?"], ["Un étage", "trop lourd"]]
END_P = lambda words, find: find("Prochain")
def PILLS(find, P):
    return [(find("quatre-vingt-dix-huit"), P[0], [("Hauteur", False), ("98 m", True)]),
            (find("deux", P[0]), find("Alors", P[0]), [("Masse", False), ("2 600 t", True)]),
            (find("quatre", P[0]), find("Au", P[0]), [("4 moteurs", True), ("+ 2 boosters", False)]),
            (find("quarante"), P[1], [("Poussée", False), ("≈ 39 millions de N", True)]),
            (find("moins"), find("dans", P[1]), [("Hydrogène liquide", False), ("−253 °C", True)]),
            (find("deux", find("dans", P[1])), P[2], [("Réservoir", False), ("2 millions de litres", True)]),
            (find("Après", P[2]), P[3], [("Séparation", False), ("≈ 2 min", True)]),
            (find("tour"), find("Une", P[3]), [("Tour de", False), ("sauvetage", True)]),
            (find("Après", P[4]), find("Prochain"), [("Fin de l'étage principal", False), ("≈ 8 min", True)]),
            (find("Abonne-toi"), 99, [("Abonne-toi", True)])]
CTA = lambda find: (find("Prochain"), "Prochain épisode")
FIRE = (11.4, 18.4)
IMPACTS = [11.6, 13.2]
