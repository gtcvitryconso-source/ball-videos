# (début, fin, fichier, t source, vitesse, x centre [0..1], zoom début, zoom fin)
SEGS = [
    (0.0, 3.6, "goodnight.mp4", 14.0, 1.0, 0.50, 1.00, 1.08),
    (3.6, 8.0, "reentry_cam.mp4", 440.0, 2.0, 0.62, 1.08, 1.00),
    (8.0, 11.7, "sep.mp4", 0.0, 1.0, 0.45, 1.00, 1.08),
    (11.7, 13.4, "sep2_fix.mp4", 0.0, 1.4, 0.70, 1.00, 1.04),
    (13.4, 17.4, "sep2_fix.mp4", 3.05, 1.2, 0.70, 1.04, 1.10),
    (17.4, 21.4, "reentry_cam.mp4", 638.0, 2.0, 0.50, 1.10, 1.00),
    (21.4, 26.9, "reentry_cam.mp4", 676.0, 3.0, 0.42, 1.00, 1.08),
    (26.9, 32.8, "recover.mp4", 16.4, 1.0, 0.50, 1.00, 1.08),
    (32.8, 38.2, "reentry_cam.mp4", 540.0, 2.0, 0.62, 1.00, 1.08),
    (38.2, 41.0, "chutes_cam.mp4", 482.0, 1.6, 0.42, 1.08, 1.00),
    (41.0, 45.2, "chutes_cam.mp4", 495.0, 1.0, 0.42, 1.00, 1.06),
    (45.2, 48.2, "chutes_cam.mp4", 572.0, 4.0, 0.40, 1.00, 1.06),
    (48.2, 50.5, "splash_track.mp4", 118.0, 1.0, 0.50, 1.00, 1.06),
    (50.5, 52.2, "chutes_ext_hd.mp4", 7.80, 1.0, 0.45, 1.06, 1.00),
    (52.2, 53.6, "splash_track.mp4", 131.9, 1.0, 0.50, 1.00, 1.06),
    (53.6, 55.9, "recover.mp4", 198.5, 1.0, 0.50, 1.00, 1.08),
    (55.9, 58.5, "recover.mp4", 216.8, 1.0, 0.45, 1.00, 1.06),
    (58.5, 62.0, "recover.mp4", 226.0, 1.0, 0.50, 1.00, 1.08),
]
HOOK = ["Comment revient-on", "de la Lune ?"]
TITLES = [["Seule la capsule", "est protégée"], ["L'air devient", "du feu"], ["Un bouclier", "déjà abîmé"],
          ["Il faut", "freiner"], ["L'arrivée"]]
END_P = lambda words, find: find("Mission")
def PILLS(find, P):
    return [(find("quarante"), P[0], [("Vitesse", False), ("≈ 40 000 km/h", True)]),
            (find("sépare"), P[1], [("Module de service", False), ("détruit", True)]),
            (find("deux", P[1] + 1), find("Et", P[1]), [("Bouclier thermique", False), ("≈ 2 800 °C", True)]),
            (find("six"), P[2], [("Coupure radio", False), ("6 min", True)]),
            (find("Artemis"), find("Alors", P[2]), [("Artemis I", True), ("· 2022", False)]),
            (find("trajectoire"), P[3], [("Nouvelle", False), ("trajectoire", True)]),
            (find("sept"), find("Puis", P[3]), [("Altitude", False), ("≈ 7 km", True)]),
            (find("trente-cinq"), P[4], [("3 parachutes de", False), ("35 m", True)]),
            (find("trentaine"), find("et", P[4] + 4), [("Impact", False), ("≈ 30 km/h", True)])]
CTA = lambda find: (find("Mission"), "Mission accomplie")
FIRE = (17.4, 26.9)
