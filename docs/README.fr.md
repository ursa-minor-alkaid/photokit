<h1 align="center">photokit : prétraitement et analyse du signal calcique en photométrie de fibre</h1>

<p align="center">Version actuelle : 0.2.2</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white" alt="python">
  <img src="https://img.shields.io/badge/GUI-PySide6-41CD52?logo=qt&logoColor=white" alt="PySide6">
  <img src="https://img.shields.io/badge/analysis-numpy%20%7C%20scipy-013243?logo=numpy&logoColor=white" alt="numpy">
  <img src="https://img.shields.io/badge/output-PNG%20%7C%20MAT%20%7C%20XLSX-brightgreen" alt="output">
  <a href="https://github.com/the-shop/mitnc/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MITNC--1.0-red.svg" alt="License: MITNC-1.0"></a>
</p>

<p align="center">
  <a href="../README.md">简体中文</a> ·
  <a href="README.en.md">English</a> ·
  <b>Français</b>
</p>

photokit analyse par lots les enregistrements de photométrie de fibre (fiber photometry). Le traitement se fait en deux étapes : les enregistrements PPD bruts sont d'abord convertis en dF/F et rassemblés dans un fichier MAT, puis l'AUC, la moyenne, le pic et le nombre de pics sont calculés par fenêtre temporelle.

- Le prétraitement (stage1) et l'analyse des indicateurs par segment (stage2) disposent d'entrées séparées, avec des valeurs par défaut maintenues au même endroit.
- Tous les paramètres qui influencent les résultats peuvent être fixés explicitement, dans l'interface graphique ou en ligne de commande.
- Les couleurs des courbes et des indicateurs d'AUC se règlent dans le panneau « Couleurs » à droite de l'interface : palettes prédéfinies, roue chromatique et saisie manuelle ; la modification s'applique immédiatement à l'aperçu. L'épaisseur des traits, la taille des polices et la position des annotations restent définies dans la couche de tracé et ne sont pas réglables dans l'interface.
- Les paramètres de chaque exécution sont écrits dans les fichiers de sortie, ce qui permet de reproduire l'analyse.

---

## Flux en deux étapes

```text
Fichiers PPD ──┐
               ├─ stage1 ─→ Figures_Preprocessing/*.png  +  BatchAnalysis_15min_Data.mat
               │                                                        │
               └────────────────────────────────────────────────────────┴─ stage2 ─→ Figures_AUC_Analysis/*.png
                                                                                      AUC_Results.xlsx
```

### Étape 1 : PPD → dF/F + MAT

Chaque fichier `.ppd` d'entrée subit successivement : sous-échantillonnage, découpe à la durée demandée (10 s supplémentaires conservées pour le filtrage), filtrage médian, filtrage passe-bas à 10 Hz, ajustement linéaire entre les signaux GCaMP et isosbestique, calcul du dF/F et moyenne glissante. L'entrée peut être plusieurs fichiers sélectionnés, un dossier, ou un mélange des deux ; un dossier ne fournit que les `.ppd` de premier niveau, sans récursion. Chaque fichier produit une figure à deux panneaux montrant le signal brut et le dF/F ; tous les signaux sont rassemblés dans un seul fichier MAT.

### Étape 2 : MAT → indicateurs par segment + Excel

Le fichier MAT est lu et les indicateurs de chaque animal sont calculés par fenêtre temporelle (fermée à gauche, ouverte à droite) :

- **AUC** : intégrale définie du dF/F sur le temps, en `%·min`.
- **Moyenne** : moyenne arithmétique du dF/F dans la fenêtre, en `%`.
- **Pic** : valeur maximale du dF/F dans la fenêtre (les NaN sont ignorés ; vide si toutes les valeurs sont NaN), en `%`.
- **Nombre de pics** : nombre de pics dont la valeur n'est pas inférieure au seuil dans la fenêtre, compté uniquement lorsqu'un seuil est fourni. Un pic est un maximum local strictement supérieur à ses deux voisins ; les premier et dernier échantillons sont exclus et un plateau compte pour un seul pic.

La sortie comprend une figure d'AUC par fichier et un classeur Excel, avec une feuille par indicateur.

---

## Installation

Python 3.10 ou une version plus récente est requis :

```bash
python -m pip install -r requirements.txt
```

`requirements.txt` inclut déjà `PySide6-Essentials>=6.6,<6.12` pour l'interface graphique (seuls QtCore, QtGui et QtWidgets sont utilisés), aucune installation supplémentaire n'est nécessaire. Pour installer la dépendance d'interface séparément :

```bash
python -m pip install "PySide6-Essentials>=6.6,<6.12" -i https://pypi.tuna.tsinghua.edu.cn/simple
```

> Remplacez `python` par tout interpréteur disposant de toutes les dépendances (par exemple le `python.exe` d'un environnement Python, ou `py -3.11`).

L'installation du projet comme paquet local fournit aussi la commande `photokit` :

```bash
python -m pip install -e .
```

---

## Démarrage rapide

### Lancement par double-clic

Une fois les dépendances installées, un double-clic sur `启动光度分析.bat` à la racine du projet ouvre l'interface graphique, sans aucune commande à saisir.

Pour créer un raccourci sur le bureau, exécutez la commande ci-dessous. Le script crée un raccourci « 光纤光度分析 » avec icône et le met à jour lors d'une nouvelle exécution ; `--where both` ajoute également un raccourci dans le menu Démarrer :

```bash
python scripts/make_shortcut.py
```

Le fichier batch et le script de raccourci partagent le même contrôle des dépendances (import de `PySide6.QtGui`, `numpy`, `scipy`, `matplotlib`, `openpyxl`) et sondent les installations enregistrées auprès du lanceur `py` : `启动光度分析.bat` examine dans l'ordre la variable d'environnement `PHOTOKIT_PYTHON`, les chemins d'installation habituels d'Anaconda / Miniconda, le lanceur `py` puis le `PATH`, retient un `pythonw.exe` disposant de toutes les dépendances et revient sinon au `photokit-gui.exe` présent à côté ; `scripts/make_shortcut.py` accepte en plus `--python` pour désigner un interpréteur et signale une erreur si aucun ne convient. Plusieurs environnements Python ne demandent donc aucune configuration manuelle ; sans dépendances, le fichier batch revient à l'exécutable empaqueté.

Si l'interface ne démarre pas, consultez `logs/launcher.log` : les dépendances manquantes et les erreurs de démarrage y sont consignées et affichées dans une boîte de dialogue explicative, le programme ne se ferme jamais sans message.

### Interface graphique (recommandée)

![Aperçu de l'interface](gui-preview.png)

```bash
python scripts/gui.py    # conserve une console, utile pour les messages d'erreur
python -m photokit gui   # commande équivalente
photokit-gui             # disponible après installation du paquet local
```

L'interface comporte deux onglets, « Prétraitement » et « AUC par segment », organisés selon « entrée → paramètres → sortie », avec des panneaux distincts pour l'entrée et la sortie.

- **Prétraitement** : ajoutez plusieurs fichiers `.ppd` avec « Ajouter des fichiers… », un dossier entier avec « Ajouter un dossier… », ou glissez-déposez fichiers et dossiers. La liste sous le champ de chemin indique le nom, le dossier et la taille de chaque entrée, et permet de retirer un élément ou de tout vider. Réglez la durée d'analyse et les paramètres de filtrage, puis cliquez sur « Lancer le prétraitement ». À la fin, « Suivant : AUC par segment → » fait passer à la deuxième étape et le fichier MAT généré est renseigné automatiquement.
- **AUC par segment** : choisissez un fichier MAT ; les noms et durées des enregistrements qu'il contient sont listés sous le panneau d'entrée. Modifiez les segments (seconde de début, seconde de fin et nom) dans le tableau, en ajoutant ou supprimant des lignes. Le panneau « Paramètres d'analyse » sous le tableau regroupe « afficher la moyenne », « afficher le pic » et « nombre de pics (≥ seuil) » ; le panneau « Sortie » définit le chemin Excel, le dossier des figures, le format des images et l'annotation des indicateurs. Après « Lancer l'analyse », le tableau « Résultats » à droite liste par fichier l'AUC, la moyenne, le pic et le nombre de pics de chaque segment, avec copie ou export CSV ; le classeur Excel enregistre les mêmes valeurs.
- **Affichage moyenne / pic** : les deux cases sont cochées par défaut, comme auparavant. Toute modification d'une case redessine immédiatement l'aperçu avec les réglages courants, sans relancer l'analyse ; les figures exportées lors de l'exécution suivante suivent le même réglage. Désactiver les pics masque aussi l'annotation du nombre de pics ; les valeurs dans Excel et dans le tableau de résultats ne changent pas.
- **Fichiers homonymes** : lorsque des `.ppd` de même nom proviennent de dossiers différents, les résultats et les noms de figures reçoivent le dossier parent en préfixe (par exemple `mouse-A_same.ppd`), afin d'éviter l'écrasement des figures et de garder le tableau de résultats lisible ; les noms uniques restent inchangés.
- **Emplacements de sortie** : les dossiers du MAT, de l'Excel et des figures se définissent séparément et peuvent rester vides. Le dossier de base de sortie est déterminé par priorité : un dossier de sortie saisi explicitement (dossier du MAT à la première étape, dossier de l'Excel à la deuxième étape) > le dossier des données (dossier du premier fichier d'entrée à la première étape, dossier du MAT à la deuxième étape) > le dossier de sortie de l'exécution précédente. Les sorties vides et les chemins relatifs sont résolus par rapport à cette base, et les dossiers manquants sont créés.
- **Confirmation d'écrasement** : si des sorties de même nom existent déjà dans le fichier de données ou le dossier des figures, leur liste est affichée et une confirmation est demandée avant l'exécution.
- **Annotations sur les figures** : par défaut, chaque segment porte `AUC`, `mean` et `peak`, plus `n` lorsque le comptage des pics est actif, sous la forme `n=48 (≥2%)` ; un segment plus étroit que 15 % de la zone de dessin n'affiche que l'AUC et le pic. Désactiver « annoter les indicateurs » revient à n'annoter que l'AUC ; « afficher la moyenne » et « afficher le pic » contrôlent chacun leur annotation ; toute modification de « annoter les indicateurs » ou des deux cases d'affichage redessine immédiatement l'aperçu avec les réglages courants. Les figures exportées correspondent à l'aperçu.
- **Zoom de l'aperçu** : lors de l'aperçu d'une figure d'AUC par fichier, une barre de zoom apparaît en dessous. Le curseur « zoom » règle l'étendue temporelle affichée sur l'axe des abscisses, de l'axe complet à l'extrême gauche jusqu'à 1/50 de la longueur à l'extrême droite ; le curseur « position » déplace la fenêtre ; « réinitialiser » rétablit l'axe complet. Un affichage à droite donne en temps réel le début, la fin et la largeur de la fenêtre courante. Le zoom ne concerne que l'aperçu, les figures enregistrées montrent toujours l'axe complet. Les figures de dF/F par fichier de la première étape disposent de la même barre, et les deux panneaux empilés (signal brut et dF/F) se déplacent ensemble.
- Les paramètres sont enregistrés automatiquement et repris au démarrage suivant. L'annulation est coopérative : les points de contrôle se situent après la lecture d'un fichier, après le prétraitement et avant l'écriture ; une annulation n'écrit aucune donnée partielle et ne laisse aucune figure orpheline, les résultats des fichiers déjà terminés sont conservés (elle n'est ni limitée à l'intervalle entre fichiers, ni une interruption immédiate à tout instant).
- Raccourcis : `F5` / `Ctrl+Enter` lance l'étape courante, `Ctrl+O` ajoute les entrées de l'étape courante, `Ctrl+1` / `Ctrl+2` changent d'onglet, `Ctrl+L` vide le journal, `Insert` ajoute une ligne au tableau des segments, `Delete` retire le fichier sélectionné de la liste d'entrée.

### Ligne de commande

Première étape :

```bash
# choisir un dossier dans une boîte de dialogue
python -m photokit stage1

# dossier d'entrée explicite, sortie au format EPS
python -m photokit stage1 --input-dir "D:\data\mouse01" --figure-format eps

# mélange de fichiers et de dossiers (--input-file est répétable)
python -m photokit stage1 --input-file "D:\data\a.ppd" --input-file "D:\data\mouse02"

# chemin du MAT, dossier des figures et fenêtre de lissage personnalisés
python -m photokit stage1 --input-dir data --smooth-span 30 \
    --output-mat result/BatchAnalysis.mat --figure-dir result/figures
```

Deuxième étape :

```bash
# les trois segments par défaut
python -m photokit stage2 --mat-file "D:\data\BatchAnalysis_15min_Data.mat"

# deux segments personnalisés, les noms servent d'en-têtes de colonnes Excel
python -m photokit stage2 --mat-file data.mat --segment 0,120 --segment 120,300 \
    --name baseline --name stim

# compter les pics supérieurs ou égaux à 2 % dans chaque segment
python -m photokit stage2 --mat-file data.mat --peak-threshold 2

# dossier de figures personnalisé
python -m photokit stage2 --mat-file data.mat --figure-dir results/figures

# n'annoter que l'AUC, sans moyenne, pic ni nombre de pics
python -m photokit stage2 --mat-file data.mat --no-annotate
```

`scripts/gui.py` et `python -m photokit <sous-commande>` sont tous deux des points d'entrée valides ; `--help` sur chaque sous-commande décrit ses paramètres et donne des exemples.

### Données d'exemple

```bash
mkdir examples\work
copy examples\data\*.ppd examples\work\
python -m photokit stage1 --input-dir examples/work
python -m photokit stage2 --mat-file examples/work/BatchAnalysis_15min_Data.mat
```

La liste des fichiers et la provenance des données figurent dans [`examples/README.md`](../examples/README.md).

---

## Paramètres

### Première étape (stage1)

| Paramètre | Valeur par défaut | Interface | Ligne de commande |
|---|---|---|---|
| Entrée | obligatoire | sélection multiple fichiers/dossiers + glisser-déposer + liste | `--input-dir` / `--input-file` (répétable) |
| Durée d'analyse | 15 min | champ numérique | `--total-minutes` |
| Facteur de sous-échantillonnage | 5 | champ numérique | `--combine-every-n` |
| Fenêtre de lissage | 10 | champ numérique | `--smooth-span` |
| Ajustement de référence | `ols` | liste déroulante | `--fit-method {ols,irls}` |
| Format des figures | `png` | liste déroulante | `--figure-format {png,eps,both}` |
| Enregistrer les paramètres | activé | case à cocher | `--save-params` / `--no-save-params` |
| Dossier du MAT | nom automatique | champ de dossier | `--output-mat` (chemin complet) |
| Dossier des figures | automatique | champ de chemin | `--figure-dir` |

Remarques :

- **Entrée** : plusieurs fichiers, un dossier ou un mélange des deux peuvent être choisis en une fois. Un dossier ne fournit que les `.ppd` de premier niveau, sans parcours des sous-dossiers ; les chemins en double sont éliminés. Les fichiers homonymes de dossiers différents reçoivent le dossier parent en préfixe (par exemple `mouse-A_same.ppd`), et les noms de figures, le fichier MAT ainsi que les noms de fichiers dans Excel utilisent ce nom affiché.
- **Fenêtre de lissage** : une valeur paire est ramenée à la valeur impaire inférieure, ainsi 10 signifie 9 échantillons réellement utilisés, ce qui garde la fenêtre centrée sur l'échantillon courant ; `0` désactive le lissage.
- **Facteur de sous-échantillonnage** : il fixe la fréquence d'échantillonnage avant filtrage. `fréquence d'origine / N` doit dépasser 20 Hz, sinon le filtre passe-bas à 10 Hz dépasserait la fréquence de Nyquist et provoquerait une erreur.
- **Ajustement de référence** : `ols` est la méthode des moindres carrés ordinaire ; `irls` utilise la régression robuste de Tukey (bisquare), qui réduit l'influence des points aberrants liés aux événements neuronaux sur la pente ajustée.
- **Paramètres de filtrage fixes** : filtre médian d'ordre 20 (fenêtre paire, tronquée aux bords), filtre passe-bas du deuxième ordre à 10 Hz, et 10 s de marge conservées lors de la découpe. Ces valeurs sont définies dans `photokit/config/constants.py` et ne sont proposées ni dans l'interface ni en ligne de commande.
- **Dossier du MAT** : l'interface ne choisit qu'un dossier, le nom du fichier étant dérivé de la durée, par exemple `BatchAnalysis_15min_Data.mat`. Laissé vide, le dossier de base de sortie est utilisé ; un dossier relatif est résolu de la même manière par rapport à cette base. Priorité du dossier de base : dossier du MAT saisi explicitement > dossier du premier fichier d'entrée > dossier de sortie de l'exécution précédente (un dossier du MAT saisi explicitement devient la base des figures). L'option `--output-mat` accepte toujours un chemin de fichier complet.
- **Dossier des figures** : laissé vide, `Figures_Preprocessing` sous le dossier de base est utilisé ; un chemin relatif est également résolu par rapport à cette base. Les dossiers manquants sont créés.

### Deuxième étape (stage2)

| Paramètre | Valeur par défaut | Interface | Ligne de commande |
|---|---|---|---|
| Fichier MAT | obligatoire | champ de chemin / glisser-déposer | `--mat-file` |
| Segments | `0-300 / 300-600 / 600-900` | éditeur de segments | `--segment START,END` (répétable) |
| Noms de segments | `0-5min / 5-10min / 10-15min` | éditeur de segments | `--name` (répétable) |
| Dossier Excel | à côté du MAT | champ de dossier | `--excel-path` (chemin complet) |
| Dossier des figures | automatique | champ de chemin | `--figure-dir` |
| Format des figures | `png` | liste déroulante | `--figure-format` |
| Annoter les indicateurs | activé | case à cocher | `--no-annotate` |
| Afficher la moyenne | activé | case à cocher | `--show-mean` / `--no-show-mean` |
| Afficher le pic | activé | case à cocher | `--show-peak` / `--no-show-peak` |
| Seuil du nombre de pics | non compté | case à cocher + champ numérique | `--peak-threshold Y` |

Remarques :

- Les intervalles sont fermés à gauche et ouverts à droite : `0,300` couvre `[0, 300)` secondes.
- **Chemins de sortie** : dans l'interface, l'Excel se choisit par dossier, avec le nom fixe `AUC_Results.xlsx`, écrit dans le dossier de base de sortie lorsque le champ est vide. Un dossier de figures vide signifie `Figures_AUC_Analysis` sous le dossier de base de sortie. Priorité du dossier de base : dossier de l'Excel saisi explicitement > dossier du MAT > dossier de sortie de l'exécution précédente (un dossier de l'Excel saisi explicitement devient la base des figures). Les dossiers relatifs sont résolus par rapport à cette base et créés si nécessaire. L'option `--excel-path` accepte toujours un chemin de fichier complet.
- Les noms de segments servent directement d'en-têtes de colonnes Excel ; il n'existe pas de paramètre séparé pour le titre.
- Sans `--name`, les noms sont générés d'après les fenêtres, par exemple `0-5min`, `0-90s`.
- L'étendue de l'axe des abscisses des figures par segment s'adapte aux données, avec 10 s ajoutées après la fin du dernier segment.
- Le seuil du nombre de pics est exprimé en dF/F (%), avec une comparaison « supérieur ou égal » : un pic exactement au seuil est compté. Un pic est un maximum local strictement supérieur à ses deux voisins ; les premier et dernier échantillons sont exclus et un plateau compte pour un seul pic. Omettre `--peak-threshold` ou décocher la case désactive cet indicateur.
- Lorsqu'une fenêtre ne contient aucun échantillon, l'AUC, la moyenne, le pic et le nombre de pics de ce segment sont des cellules vides et non 0.
- Les figures par segment annotent par défaut l'AUC, la moyenne et le pic, plus le nombre de pics lorsqu'un seuil est fourni ; un segment plus étroit que 15 % de la zone de dessin omet la moyenne et le nombre de pics et conserve l'AUC et le pic. `--no-annotate` supprime toutes les annotations ajoutées ; `--no-show-mean` / `--no-show-peak` désactivent un seul indicateur, et désactiver le pic masque aussi l'annotation du nombre de pics.

---

## Sorties et traçabilité

La première étape écrit par défaut dans le dossier de base de sortie (priorité : saisie explicite > dossier du premier fichier d'entrée > dossier de la sortie précédente ; sans saisie explicite, c'est le dossier du premier fichier d'entrée) :

```text
Figures_Preprocessing\<nom du fichier>_Preprocess.png
BatchAnalysis_15min_Data.mat
```

La deuxième étape écrit par défaut à côté du fichier MAT (dossier de base : saisie explicite > dossier du MAT > dossier de la sortie précédente) :

```text
Figures_AUC_Analysis\<nom du fichier>_AUC.png
AUC_Results.xlsx
```

- Le dossier des figures de chaque étape se définit séparément ; toutes les figures vont alors dans ce dossier, tandis que les fichiers de données (MAT / Excel) suivent toujours leurs propres chemins.
- Le champ `params` du fichier MAT enregistre la durée d'analyse (`total_minutes`), le sous-échantillonnage (`combine_every_n`), le lissage (`smooth_span`), la méthode d'ajustement (`fit_method`), le format des figures (`figure_formats`), la liste des fichiers d'entrée (`input_files`), le dossier d'entrée (`input_dir`), le MAT de sortie (`output_mat`), le dossier des figures (`figure_dir`), le commutateur d'enregistrement (`save_params`) et les couleurs des courbes (`curve_colors`) ; `--no-save-params` le désactive.
- Le classeur Excel comporte une feuille par indicateur : `Sheet1` contient l'AUC (même structure de colonnes que les versions précédentes), puis `Mean`, `Peak`, `PeakCount` lorsqu'un seuil est fourni, et enfin `Params`. Les feuilles de données partagent la même disposition : nom de fichier en première colonne, noms de segments dans les autres.
- La feuille `Params` enregistre le chemin du MAT (`mat_file`), les segments (`segments`), les noms de segments (`segment_names`), le chemin de l'Excel (`excel_path`), le format des figures (`figure_formats`), le dossier des figures (`figure_dir`), le seuil du nombre de pics (`peak_threshold`, noté « non compté » lorsqu'il est désactivé), l'activation de l'annotation (`annotate_metrics`), les cases d'affichage moyenne / pic (`show_mean` / `show_peak`) et les couleurs des courbes, des annotations et des remplissages (`curve_colors` / `metric_colors` / `fill_colors`).
- Les figures d'AUC par fichier et l'aperçu utilisent le même constructeur et les mêmes annotations ; le tableau de résultats de l'interface et le classeur Excel s'appuient sur les mêmes matrices en mémoire, les valeurs sont donc identiques.
- Ces champs ne servent qu'à la traçabilité ; la lecture d'un fichier n'en dépend pas, et les fichiers MAT produits par des versions antérieures restent utilisables directement dans la deuxième étape.

---

## Autotest

```bash
python selftest.py            # exécute les deux étapes dans un dossier temporaire, nettoyé ensuite
python selftest.py --keep     # conserve les fichiers de sortie pour les inspecter
```

L'autotest génère deux fichiers PPD synthétiques et couvre les cas limites des fonctions de filtrage et de lissage, la lecture et l'écriture PPD, les paramètres par défaut et personnalisés, les règles de chemin de sortie, l'entrée mixte fichiers et dossiers, la désambiguïsation des homonymes, un dossier de figures personnalisé, les `params` du MAT, les en-têtes et valeurs Excel, la cohérence de l'AUC / moyenne / pic / nombre de pics avec des calculs indépendants, ainsi que la feuille de paramètres.

---

## Utilisation en bibliothèque

```python
from photokit import run_stage1, run_stage2

result = run_stage1(input_dir=r"D:\data\mouse01", total_minutes=15)
# ou mélange de fichiers et de dossiers, avec un dossier de figures
result = run_stage1(
    input_files=[r"D:\data\a.ppd", r"D:\data\mouse02"],
    figure_dir=r"D:\results\figures",
)
result = run_stage2(
    mat_file=result["mat_file"],
    segments=[(0, 300), (300, 600)],
    figure_dir=r"D:\results\auc_figures",
    peak_threshold=2.0,   # omis ou None pour ne pas compter les pics
)
result["auc"], result["mean"], result["peak"], result["peak_count"]
```

- Tous les paramètres sont passés par arguments nommés explicites ; les valeurs par défaut se trouvent dans `photokit/config/defaults.py`.
- `input_dir` et `input_files` de `run_stage1` se combinent : le premier ajoute une source de type dossier, le second ajoute de façon répétable des fichiers ou des dossiers ; les deux sont développés, dédoublonnés et triés par nom de fichier de premier niveau.
- Un `figure_dir` vide retombe sur `Figures_Preprocessing` / `Figures_AUC_Analysis` sous le dossier de base ; les chemins relatifs sont résolus par rapport à celui-ci et les dossiers sont créés automatiquement.
- Les matrices `auc`, `mean` et `peak` renvoyées par `run_stage2` sont de forme `(fichiers, segments)` ; `peak_count` est toujours présent et vaut `None` lorsque `peak_threshold` est omis (ou `None`).
- Passer `reporter` (implémentant le protocole `ProgressReporter`) permet d'intégrer la progression à une interface personnalisée ; passer `cancel_event` (un `threading.Event`) déclenche une annulation coopérative : les points de contrôle se situent après la lecture d'un fichier, après le prétraitement et avant l'écriture, aucune donnée partielle ni figure orpheline n'est écrite et les résultats des fichiers déjà terminés sont conservés.
- La couche de tracé expose `build_preprocessing_figure(filename, trace, total_minutes, curve_colors=None)` (seul `curve_colors` est facultatif ; renvoie une `Figure` non enregistrée) et `build_auc_figure(filename, time_seconds, dff, segments, ..., curve_colors=None, metric_colors=None, fill_colors=None)` (renvoie `(tableau des AUC par segment, Figure)`) ; `plot_preprocessing_figure` / `plot_auc_figure` les enregistrent et renvoient les chemins des figures (la variante AUC renvoie aussi le tableau des AUC), avec la palette de `photokit/config/defaults.py` par défaut.
- L'épaisseur des traits, la taille des polices et la position des annotations sont des constantes de module dans `photokit/plotting/` ; les couleurs sont des paramètres visibles par l'utilisateur, dont les valeurs par défaut sont regroupées dans `photokit/config/defaults.py`.
- Structure de l'interface : `gui/theme.py` (palette, constantes de dimensions et QSS), `gui/widgets.py` (panneaux, champs de chemin, liste d'entrée, liste des enregistrements, tableau des segments et journal), `gui/colors.py` (panneau de couleurs et champs de couleur sur une ligne), `gui/preview.py` (aperçu des figures et barre de zoom), `gui/reporting.py` (progression d'arrière-plan en signaux Qt), `gui/panels.py` (formulaires entrée / paramètres / couleurs / sortie des deux étapes et barre d'outils inférieure), `gui/workers.py` (threads d'arrière-plan), `gui/main_window.py` (fenêtre principale, onglets et menus Fichier / Paramètres / Aide).

---

## Fichiers

| Fichier / dossier | Rôle |
|---|---|
| `scripts/gui.py` | Point d'entrée de l'interface graphique |
| `scripts/_bootstrap.py` | Amorçage du `sys.path` pour les scripts d'entrée |
| `photokit/config/` | Constantes et valeurs par défaut des paramètres |
| `photokit/models.py` | Définition des structures de données |
| `photokit/numerics/` | Filtre médian, moyenne glissante, passe-bas, filtrage à phase nulle, intégration trapézoïdale, comptage des maxima locaux et régression robuste IRLS |
| `photokit/io/` | Lecture PPD, écriture et lecture MAT, export Excel |
| `photokit/processing/` | Prétraitement dF/F et algorithmes des indicateurs par segment |
| `photokit/plotting/` | Mises en page fixes, construction et enregistrement des figures |
| `photokit/pipelines/` | Orchestration des deux étapes |
| `photokit/gui/` | Interface PySide6 |
| `photokit/cli/` | Analyse des arguments de ligne de commande |
| `tests/e2e.py` | Autotest de bout en bout sur données synthétiques |
| `examples/data/` | Deux enregistrements pyPhotometry réels |
| `docs/README.en.md` / `docs/README.fr.md` | Documentation en anglais / en français |

---

## Structure du projet

```text
photokit/
├── photokit/                 paquet principal
│   ├── config/                 constantes et valeurs par défaut des paramètres
│   ├── models.py               structures de données
│   ├── numerics/               filtrage, lissage, intégration, régression robuste
│   ├── io/                     lecture et écriture PPD / MAT / Excel
│   ├── processing/             calculs de signal purs (prétraitement, AUC par segment)
│   ├── plotting/               mises en page fixes, construction et enregistrement des figures
│   ├── pipelines/              orchestration des deux étapes (run_stage1 / run_stage2)
│   ├── ui/                     protocole de progression et dialogues de fichiers
│   ├── gui/                    interface PySide6 (thème, widgets, panneaux, aperçu, signaux de progression, fenêtre principale et menus, ressources)
│   ├── cli/                    analyse des arguments de ligne de commande
│   └── utils/                  formatage, découverte de fichiers, normalisation des couleurs
├── scripts/
│   ├── _bootstrap.py           amorçage du sys.path pour les scripts d'entrée
│   ├── gui.py                  point d'entrée de l'interface (console conservée)
│   ├── launch.py               boîte de dialogue et journal en cas d'échec au démarrage
│   └── make_shortcut.py        création du raccourci bureau
├── docs/
│   ├── README.en.md            documentation en anglais
│   ├── README.fr.md            documentation française
│   └── gui-preview.png         aperçu de l'interface
├── examples/
│   ├── README.md               description des données d'exemple
│   └── data/                   deux enregistrements pyPhotometry réels et sorties de démonstration
├── build/                      script de packaging local et configuration PyInstaller
├── tests/e2e.py                autotest de bout en bout
├── selftest.py                 point d'entrée de l'autotest
├── 启动光度分析.bat              lancement par double-clic, sélection de l'interpréteur
├── requirements.txt            dépendances
├── pyproject.toml              packaging et points d'entrée
└── README.md                   ce document (简体中文)
```

Les couches ne dépendent les unes des autres que dans un seul sens : la ligne de commande et l'interface graphique appellent les pipelines, qui combinent le calcul du signal, les entrées/sorties de fichiers et le tracé ; la couche de calcul ne dépend d'aucun fichier, tracé ou code d'interface.

`logs/launcher.log` est créé lors de la première erreur de démarrage. `build/.venv/`, `build/dist*/`, `logs/`, `examples/work/` ainsi que les figures et fichiers de données générés sont exclus par `.gitignore`.
