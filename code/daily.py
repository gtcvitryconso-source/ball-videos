"""Produit la prochaine vidéo de la rotation et l'ajoute au dépôt.

Usage : python3 code/daily.py            -> rend 1 vidéo, met à jour state.json, affiche un JSON
        python3 code/daily.py --game quoridor -> rend une vidéo de ce jeu sans avancer la rotation (stock)
        python3 code/daily.py --game voxel xmas -> rend la scène voxel « xmas » (code/voxel/scenes.py ;
            scènes : xmas volcano car heli windmill balloon castle plane robot), hors rotation
Le JSON affiché contient : file (chemin dans le dépôt), url (lien raw), caption, game, result.
La programmation dans Buffer est faite ensuite par Claude (connecteur Buffer).
"""
import json, os, random, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "code"))
STATE = os.path.join(ROOT, "state.json")
RAW = "https://raw.githubusercontent.com/gtcvitryconso-source/ball-videos/main/"

# rotation : quoridor en tête (meilleures vues au 26 déc. 2026 : 357 vues moy., record 706), grow ensuite
# (le plus régulier, ~270), cups et strings de temps en temps ; jamais deux fois de suite le même jeu.
# maze retiré le 20 déc. 2026 (vidéos trop longues, peu regardées) ; toujours possible avec --game maze
# 31 déc. 2026 : voxel retiré (médiane ~150 vues, 10 % de rétention) ; grow 4 / quoridor 4 / cups 1 / strings 1
ROTATION = [("quoridor", None), ("grow", "trapped"), ("quoridor", None), ("grow", "escaped"),
            ("quoridor", None), ("cups", None), ("grow", "trapped"), ("quoridor", None),
            ("grow", "escaped"), ("strings", None)]

TAGS = {"grow": "#satisfying #physics #simulation #oddlysatisfying #bouncingball #fyp",
        "cups": "#cupgame #findtheball #satisfying #brainteaser #eyetest #fyp",
        "strings": "#satisfying #physics #simulation #marblerace #oddlysatisfying #fyp",
        "maze": "#satisfying #oddlysatisfying #water #maze #physics #simulation #relaxing #fyp",
        "quoridor": "#quoridor #boardgame #strategy #simulation #satisfying #fyp",
        "voxel": "#satisfying #oddlysatisfying #voxel #3d #guess #asmr #fyp"}
CAPTIONS = {
    "grow": ["It grows with every bounce… will it make it out in time? 🫧",
             "Every bounce makes it bigger. Escape or stuck forever? 👀",
             "Guess before it ends: escaped or too big? 🤔",
             "Bigger every bounce. Can it squeeze through? 🎯",
             "So close… will it escape before it's too big? 😬",
             "Place your bet now: in or out? 🫣"],
    "cups": ["Which cup is the gold ball under? Comment before the reveal 👇",
             "Only sharp eyes get this one 👀 Drop your guess 👇",
             "It speeds up every swap. Still with it? Comment the cup 👇",
             "Should be easy, right? 😏 Which one?",
             "Lock in your answer before the countdown ends ⏳"],
    "strings": ["Who ends with more strings? Pick a color 👇",
                "Every bounce adds a string. Touch a rival's string to steal it 🧵",
                "Steal or be stolen. Who wins this one? 👀"],
    "maze": ["Breathe out and watch the water find its way out 🌊",
             "Pressure always finds a way 💧",
             "Watch it fill every corner until it escapes 🫧",
             "So satisfying when it finally gets out 💧",
             "Slow down for a minute and watch the water 🌊"],
    "quoridor": ["Who escapes first? Pick a color before the end 👇",
                 "One wall changes everything… who makes it out? 😬",
                 "Down to the last step. Which color are you on? 👀",
                 "Block or run? Pick your winner 👇",
                 "It all comes down to one move 😮‍💨 Who's your pick?"],
    "voxel": ["Guess what it becomes before the end 👀",
              "Thousands of cubes, one shape. Did you guess it? 🧊",
              "Cube by cube… guess what it turns into 👇",
              "What are all these cubes building? Comment your guess 👇"],
}


def main():
    st = json.load(open(STATE)) if os.path.exists(STATE) else {"i": 0, "seed": 100, "last_cups_answer": None}
    forced = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == "--game" else None
    game, want = (forced, None) if forced else ROTATION[st["i"] % len(ROTATION)]
    os.makedirs(os.path.join(ROOT, "v"), exist_ok=True)
    for attempt in range(6):
        seed = st["seed"]; st["seed"] += 1
        name = f"v/{game}_{seed:04d}.mp4"
        out = os.path.join(ROOT, name)
        if game == "voxel":   # scène voxel « What will it become? » (OpenGL EGL, ~3-5 min)
            scene = sys.argv[3] if len(sys.argv) > 3 else "xmas"
            name = f"v/voxel_{scene}_{seed:04d}.mp4"; out = os.path.join(ROOT, name)
            sys.path.insert(0, os.path.join(ROOT, "code", "voxel"))
            import scenes as VX
            VX.run(VX.SCENES[scene](), out)
            info = {"result": scene, "duration": 30.0}
        elif game == "maze":   # simulation de fluide, sans OpenGL (~7 min de rendu)
            import maze as Mz
            info = Mz.generate(seed, out)
        elif game == "quoridor":   # sans OpenGL (~4 min de rendu)
            import quoridor as Q
            info = Q.generate(seed, out)
        else:
            import studio3d as S
            info = S.generate(game, seed, out, want) if game == "grow" else S.generate(game, seed, out)
        # cups : éviter deux fois de suite la même réponse
        if game == "cups" and info.get("answer") == st.get("last_cups_answer") and attempt < 5:
            os.remove(out); os.remove(os.path.splitext(out)[0] + ".json")
            continue
        break
    if game == "cups":
        st["last_cups_answer"] = info.get("answer")
    if not forced:
        st["i"] += 1
    rng = random.Random(seed)
    cap = rng.choice(CAPTIONS[game]) + "\n\n" + TAGS[game]
    item = dict(file=name, url=RAW + name, caption=cap, game=game,
                result=info.get("result") or info.get("answer"), duration=info.get("duration"))
    st.setdefault("pending", []).append(item)   # à programmer dans Buffer, puis à retirer
    json.dump(st, open(STATE, "w"), indent=2)
    print(json.dumps(item))


if __name__ == "__main__":
    main()
