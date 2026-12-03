N = "/home/claude/edu/nasa/"
SEGS = [
    (0.0, 3.6, N + "goodnight.mp4", 14.0, 1.0, 0.50, 1.00, 1.08),
    (3.6, 8.0, N + "reentry_cam.mp4", 440.0, 2.0, 0.62, 1.08, 1.00),
    (8.0, 11.7, N + "sep.mp4", 0.0, 1.0, 0.45, 1.00, 1.08),
    (11.7, 16.8, N + "reentry_cam.mp4", 470.0, 1.5, 0.62, 1.00, 1.08),
    (16.8, 18.5, N + "sep2_fix.mp4", 0.0, 1.4, 0.70, 1.00, 1.04),
    (18.5, 22.1, N + "sep2_fix.mp4", 3.05, 1.2, 0.70, 1.04, 1.10),
    (22.1, 26.4, N + "reentry_cam.mp4", 560.0, 2.0, 0.62, 1.00, 1.08),
    (26.4, 30.1, N + "reentry_cam.mp4", 638.0, 2.0, 0.50, 1.10, 1.00),
    (30.1, 35.4, N + "reentry_cam.mp4", 650.0, 2.0, 0.45, 1.00, 1.08),
    (35.4, 42.0, N + "reentry_cam.mp4", 676.0, 2.5, 0.42, 1.00, 1.08),
    (42.0, 46.7, N + "reentry_cam.mp4", 692.0, 1.5, 0.50, 1.08, 1.00),
    (46.7, 51.9, N + "sep2_fix.mp4", 3.2, 0.8, 0.70, 1.00, 1.10),
    (51.9, 56.0, N + "reentry_cam.mp4", 540.0, 2.0, 0.62, 1.00, 1.08),
    (56.0, 60.7, N + "reentry_cam.mp4", 700.0, 1.0, 0.45, 1.00, 1.08),
    (60.7, 66.2, N + "reentry_cam.mp4", 600.0, 2.0, 0.62, 1.00, 1.08),
    (66.2, 70.1, N + "sep2_fix.mp4", 5.5, 0.6, 0.70, 1.10, 1.20),
    (70.1, 72.8, N + "reentry_cam.mp4", 703.0, 1.0, 0.50, 1.00, 1.06),
    (72.8, 78.3, N + "chutes_cam.mp4", 476.0, 1.2, 0.42, 1.08, 1.00),
    (78.3, 82.2, N + "chutes_cam.mp4", 490.0, 1.0, 0.42, 1.00, 1.06),
    (82.2, 86.6, N + "chutes_cam.mp4", 572.0, 3.0, 0.40, 1.00, 1.06),
    (86.6, 89.0, N + "splash_track.mp4", 116.0, 1.0, 0.50, 1.00, 1.06),
    (89.0, 92.2, N + "splash_track.mp4", 119.0, 1.0, 0.50, 1.06, 1.12),
    (92.2, 94.0, N + "chutes_ext_hd.mp4", 7.80, 1.0, 0.45, 1.06, 1.00),
    (94.0, 97.2, N + "splash_track.mp4", 131.9, 1.0, 0.50, 1.00, 1.08),
    (97.2, 100.0, N + "recover.mp4", 24.6, 1.0, 0.50, 1.00, 1.06),
    (100.0, 102.2, N + "recover.mp4", 198.5, 1.0, 0.50, 1.00, 1.08),
    (102.2, 105.1, N + "recover.mp4", 216.8, 1.0, 0.45, 1.00, 1.06),
    (105.1, 110.6, N + "recover.mp4", 226.0, 1.0, 0.50, 1.00, 1.08),
]
HOOK = ["Comment revient-on", "de la Lune ?"]
TITLES = [["Seule la capsule", "est protégée"], ["L'air devient", "du feu"], ["Un bouclier", "déjà abîmé"],
          ["Il faut", "freiner"], ["Se poser", "et sortir"]]
END_P = lambda words, find: find("Mission")
def PILLS(find, P):
    return [(find("quarante"), P[0], [("Vitesse", False), ("≈ 40 000 km/h", True)]),
            (find("bouclier"), find("Alors", P[0]), [("Module de service :", False), ("pas de bouclier", True)]),
            (find("brûlera"), find("Puis", P[0]), [("Module de service", False), ("détruit", True)]),
            (find("Puis", P[0]), P[1], [("Bouclier", False), ("droit devant", True)]),
            (find("deux", P[1]), find("Le", P[1]), [("Plasma", False), ("≈ 2 800 °C", True)]),
            (find("brûle"), find("Et", P[1]), [("Bouclier", False), ("ablatif", True)]),
            (find("six"), P[2], [("Coupure radio", False), ("6 min", True)]),
            (find("Artemis"), find("La", P[2]), [("Artemis I", True), ("· 2022", False)]),
            (find("rebondi"), find("Entre"), [("Rentrée", False), ("avec rebond", True)]),
            (find("gaz"), find("Alors", P[2]), [("Gaz piégés", False), ("→ fissures", True)]),
            (find("supprimé"), find("Résultat"), [("Nouvelle trajectoire", False), ("sans rebond", True)]),
            (find("Résultat"), P[3], [("Zones abîmées", False), ("9 au lieu de 103", True)]),
            (find("sept"), find("Puis", P[3]), [("≈ 7 km :", False), ("2 parachutes", True)]),
            (find("vers"), find("Au", P[3]), [("≈ 2 km :", False), ("3 parachutes de 35 m", True)]),
            (find("onze"), P[4], [("11", True), ("parachutes au total", False)]),
            (find("vingt-sept"), find("moins"), [("Impact", False), ("27 km/h", True)]),
            (find("moins"), find("Des", P[4]), [("Précision", False), ("< 1 km", True)]),
            (find("ballons"), find("Des", find("droite")), [("Ballons de", False), ("redressement", True)]),
            (find("hélitreuillés"), find("Mission"), [("Hélitreuillage", False), ("vers le navire", True)]),
            (find("Abonne-toi"), 999, [("Abonne-toi", True)])]
CTA = lambda find: (find("Mission"), "Mission accomplie")
FIRE = (26.4, 46.7)
IMPACTS = [92.85]
