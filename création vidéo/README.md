# Création vidéo

Dossier des nouvelles créations (les jeux de simulation restent dans `code/`)

- `edu/` : vidéos éducatives (fusée Falcon 9, Artemis II) — planning dans `edu/PLANNING.md`.

## Règle son
Jamais de « tic tic tic » à fréquence constante dans les vidéos (voir `CLAUDE.md` à la racine).

## Compte rendu au 2 décembre 2026

### Mise en place (30 nov.)
- Premières vidéos : strings_001, série « grow », série « cups ».
- `code/daily.py` rend la vidéo suivante de la rotation et l'ajoute à la file d'attente de `state.json`, puis elle est programmée dans Buffer.
- Programmation TikTok (reecordkama) : 1 post/jour à 19:30 (Paris), jamais avant le 7 déc., trous du calendrier comblés en priorité, pas le même jeu deux jours de suite si possible, marqué « généré par IA », max 10 posts programmés (offre gratuite), max 2 vidéos par exécution, jamais de suppression ni de publication immédiate.

### Strings (1er déc.)
- Les billes s'arrêtent quand le chrono atteint 0.

### Maze — eau dans un labyrinthe (1er-2 déc.)
Pression → vraie simulation de fluide (SPH), sortie unique, chrono → chambres/cloisons, couleur selon la pression, bonde, son d'eau + musique → couloirs arrondis → labyrinthe circulaire, 30 i/s, ~60 s, aperçu `--fast` → débit corrigé, ajout à la rotation → accéléré automatique si l'eau tarde.

### Quoridor — 2 bots (2 déc.)
Création → bots économes en murs, nouvelles couleurs, sons marimba/cloche → suspense (pointillés, compteur, ralenti + cœur à 2 cases, rebondissements, rythme plus rapide) → bande-son de suspense → tic-tac retiré, volume normalisé, ajout à la rotation, stock de 5 vidéos.

### Éducatif « Fusée » (`edu/`, 2 déc.)
Retour du 1er étage du Falcon 9 en 5 « problèmes », voix off française, v2 avec effets.

### Éducatif « espace » — Artemis II (`edu/`, 2 déc. après-midi)
- Montage à partir d'images NASA (`edu/nasa/`), vidéo validée : 02_retour_artemis2 (« Comment revient-on de la Lune ? »).
- Vidéo décollage (`edu/launch/`) : 01_decollage_artemis2 (« Comment décolle une fusée lunaire ? »).
- `edu/PLANNING.md` : décollage en 1er, retour en 2e. Compte TikTok « espace » pas encore créé ni relié à Buffer.

### État
- Buffer : 10/10 posts programmés (7 → 30 déc.).
- En attente : 9 vidéos (1 grow, 3 maze, 5 quoridor).
