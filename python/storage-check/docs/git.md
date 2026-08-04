# 📜 Règles de commit Git

> Conventions de commit du projet `storage-check`.

---

## 🔤 Format conventionnel

Chaque commit suit le format des **Conventional Commits** :

```
<type>(<portée>): <description>
```

| Élément | Rôle | Exemple |
|---------|------|---------|
| `type` | Catégorie du changement | `feat`, `fix`, `docs` |
| `portée` | *(optionnel)* Partie du projet concernée | `cli`, `scanner`, `session` |
| `description` | Résumé court et impératif, en français | `ajout du tri par taille` |

### Exemples

```
feat(cli): ajout du filtre --min-size
fix(scanner): correction du calcul de taille erroné
docs: mise à jour du guide vibecoding
```

---

## 🏷️ Les types

| Type | Quand l'utiliser | Exemple |
|------|------------------|---------|
| `feat` | Nouvelle fonctionnalité | `feat: ajout du tri par taille` |
| `fix` | Correction de bug | `fix: calcul de taille erroné` |
| `docs` | Documentation (README, guide, archives) | `docs: mise à jour du guide vibecoding` |
| `refactor` | Refactorisation sans changement de comportement | `refactor: simplification du scanner` |
| `perf` | Optimisation de performance | `perf: scan 2x plus rapide` |
| `test` | Ajout/modification de tests | `test: couverture du parse_size` |
| `chore` | Tâches techniques (deps, config, build) | `chore: mise à jour des dépendances` |

> ⚠️ Un commit doit rester **ciblé** : un seul type, une seule idée. Pas de mélange
> `feat` + `fix` + `docs` dans le même commit si possible.

---

## 🇫🇷 Langue

- Les messages de commit sont rédigés en **français** (comme le reste du projet).
- La **description** est à l'infinitif (ex. `ajout`, `correction`, `mise à jour`).
- Pas de majuscule en début de description, pas de point final.

```
✅ feat: ajout du tri par taille
❌ feat: Ajout du tri par taille.
❌ feat: j'ai ajouté le tri par taille
```

---

## 🏁 Commit d'archivage de session

À la fin de chaque session, le commit **résume tout le travail de la session**
(et non pas seulement l'archivage) :

```bash
git add -A && git commit -m "<type>: <résumé des modifs>" && git push
```

Le type est choisi selon la nature principale du travail :

| Travail de la session | Type |
|-----------------------|------|
| Nouvelle(s) fonctionnalité(s) | `feat` |
| Correction(s) de bug(s) | `fix` |
| Documentation / workflow | `docs` |

### Exemples réels

```
feat: ajout du projet storage-check et amélioration du workflow d'archivage des sessions
docs: ajout d'un README dédié au projet et règle de mise à jour du README
```

---

## 🔍 Vérifier avant de commiter

- [ ] `git status` → les bons fichiers sont modifiés ?
- [ ] Les tests passent : `python -m pytest`
- [ ] Pas de secrets, pas de fichiers inutiles (`__pycache__`, `.venv`, `*.egg-info`)
- [ ] Message court et explicite (< 50 caractères pour la description)
- [ ] Commit + `git push` pour synchroniser le dépôt distant

---

*Document généré le 01/08/2026 — mis à jour au fil des conventions.*
