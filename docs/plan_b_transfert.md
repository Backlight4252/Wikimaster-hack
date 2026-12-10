# Plan B — transfert d'actifs vers le 2e compte

**Date : 10/12/2026 · Statut : ARMÉ — gestes manuels uniquement · login rétabli 14h45 · étape 2 (test frais) exécutée : frais d'achat = 0**

*(En-tête du plan — §1. Les sections 2 à 10 suivent ; le tableau de suivi est en annexe, en fin de document.)*

| Décision utilisateur (10/12) | Valeur |
|---|---|
| Ambition | **COMPLET** — tout le patrimoine, micros inclus |
| Risque de liaison des 2 comptes | **ACCEPTÉ** (atténué par le rythme, cf. §7 — pas supprimé) |
| Test autorisé | **1 achat manuel ~5 WB** (étape 2) — **exécuté 10/12 14h50** : frais d'achat = 0 (voir note ci-dessous et annexe) |
| Valorisation (10/12 15h) | règle utilisateur appliquée : **C/PC > 50 WB = ancre fausse** (1-3 ventes hors marché) → **REF médiane C 8,0 / PC 10,0** ; **patrimoine corrigé 23 480,4** |

**Contexte** : pause anti-bot TOTALE depuis le 09/12 18h59 (voir `pause_antibot.json`
à la racine du projet — reprise REPORTÉE jusqu'à consigne du pilote). Le compte
principal (Wikimaster727272, pseudonyme public) est flagué :
`403 human_verification_required` constaté sur les POST `packs/open`.

**Note 10/12 14h30** : le challenge Cloudflare s'affiche AUSSI sur le 2e compte →
flag IP/navigateur GLOBAL, pas compte-lié (§7 monte d'un cran de vigilance). Et le
login du 2e compte échoue (Supabase 400 « missing email or phone » — suspect
autofill : retaper l'email au clavier). L'étape 1 a été reportée tant que
l'accès au site restait incertain (challenge Cloudflare IP-global + login en
échec) ; elle a été exécutée à 14h50 après rétablissement du login (voir statut
et annexe). **Update 14h45-14h50** : login rétabli (email
retapé à la main) ; étape 2 exécutée — l'achat débite EXACTEMENT le prix affiché,
zéro frais de transaction (confirmation utilisateur). Péage de transfert = 0
dans les deux sens (vente : 44 ventes, écart 0.00).

**Sources des chiffres** : bot.db au 10/12 en lecture seule, issus des deux
rapports validés par le pilote — **chercheur-2** (mécanismes) et
**analyste-marche-2** (inventaire / séquence). Leurs SQL et greps ont été
ré-exécutés et reproduisent les chiffres ci-dessous.

---

## 2. Règles d'or (non négociables)

> ⛔ **ENCADRÉ — ces règles ne se négocient pas, à aucun moment du plan.**
>
> **(a) 100 % de gestes manuels dans l'UI du site.** Jamais les robots, jamais
> `transferts.py` ni `tresorie.py` tant que le flag 403 tient. Un POST robot
> n'est pas prouvé contre `human_verification_required` — même statut que
> `packs/open`.
>
> **(b) Ne JAMAIS cliquer les boutons POST du panneau** : « Ouvrir un paquet »
> (POST `/packs/open`), « Valider / Express vente » (POST), « Annuler enchère »
> (DELETE).
>
> **(c) JAMAIS relancer `ventes_auto` ou `demarre_tout.bat`** avant les deux
> conditions réunies : déblocage confirmé (`verifie_site.py` code 0) **ET**
> décision prise sur les 19 pending. Rappel (`pause_antibot.json`) : au
> redémarrage, les 19 proposals pending ré-arment la file → re-POST immédiat
> ~1/90 s si relancée trop tôt.
>
> **(d) STOP immédiat** : si un geste déclenche un captcha / human_check dans
> l'UI → **gel total du plan**, escalade au pilote, **1 seule tentative par
> plage de plusieurs heures**.
>
> **(e) Plancher de prix absolu : 0.7 × ancre marché.** Jamais brader : perte
> sèche **et** pattern anti-fraud (une vente très sous le marché est le signal
> le plus visible d'un compte compromis).

---

## 3. État des lieux (chiffres bot.db au 10/12, lecture seule)

| Poste | Valeur (bot.db 10/12, lecture ro) |
|---|---|
| Argent | **100 WB** |
| Cartes | **33 525 est** (2 207 différentes) |
| Estimation réaliste | **20-25 k** — ventes réelles 0.76-0.84 × est, mais **n=3 seulement** |
| Top 10 | **10 219** est (30,5 % du patrimoine) |
| Top 42 cartes ≥ 50 WB | **13 297** est (39,7 %) |
| Masse 10-49 | 1 537 ex / **17 763 est** |
| Micros < 10 | 628 ex / **2 465 est** |
| Enchères / listings / sniper en cours | **0** (la pause a tout figé) |
| Proposals pending | **19** — file fantôme expirée côté site (≤ 152 WB) → **ne rien faire** |
| Frais de VENTE | **0 prouvé** (44 ventes, écart total 0.00) → transfert quasi réversible |
| Frais d'ACHAT | **inconnus** → mesurés à l'étape 1 |

Deux conséquences directes :

- **Le transfert est quasi réversible** (frais de vente nuls, cf. §8) — c'est le
  coût du transfert voie B qui est quasi nul, pas celui des décotes subies.
- **Le seul chiffre manquant est le frais d'achat** : il ne change pas le plan,
  mais il change le prix final. D'où l'étape 2, avant tout le reste.

**Correction de valorisation (10/12 15h)** — chiffres validés par le pilote
(SQL ré-exécutés, résultats reproduits). Les chiffres du tableau ci-dessus
(33 525 est, top 10, masse 17 763, micros 2 465…) restent les valeurs
**affichées AVANT correction** — conservés pour la traçabilité avant/après.

> **Règle utilisateur appliquée : C/PC > 50 WB = ancre fausse (1-3 ventes
> hors marché).**

- **Méthode** : pour chaque C/PC avec est_now > 50, nouvelle référence =
  médiane des ventes réelles de sa rareté (sales_cache), après exclusion des
  ventes > 3× la médiane brute (queue hors marché), plafonnée à 50 —
  **REF calculée : C = 8,0 WB, PC = 10,0 WB** ; plancher de transfert
  inchangé 6-7.
- **Preuve** : 29 cartes C/PC > 50 (19 C = 9 059,0 ; 10 PC = 1 238,0 ; total
  **10 297,0 = 30,7 % du patrimoine affiché**) ; **18/29 ont est_now
  EXACTEMENT égal à leur vente la plus chère** (Mina Amann : 1 vente à 3 424 →
  est 3 424 ; HNLMS Java : ventes 1,0 et 1 108 → est 1 108) ; les 8 premières
  totalisaient 8 214,0 (24,5 %) → **66,0 après**.
- **Patrimoine** : AVANT 33 525,4 → **APRÈS 23 480,4** (perte 10 045,0, ratio
  0,700) ; **sortie réaliste 17 845-19 724** (calibration 0,76-0,84 × est,
  n=5 ventes propres seulement — fragile, à re-mesurer à chaque vente, cf.
  §9) ; **hors blacklistées : 22 363,4 transférable**.
- **Décomposition du corrigé** : 4 014,0 (poche liquidités, §6 étape 3) +
  1 117,0 (blacklistées, §6 étape 4) + 18 349,4 (masse, §6 étape 6) =
  **23 480,4**.
- **30,7 % de la valeur affichée était adossée à 1-3 ventes hors marché.**

---

## 4. Mécanismes (deux voies, gestes manuels)

### 4.1 Voie A — échange/don direct entre amis (PRÉFÉRÉE si l'UI le propose)

L'API `POST /api/trades` existe (constat chercheur-2) :

- le destinataire doit **obligatoirement être ami** ;
- les wb sont **déduits à la création** de l'échange ;
- **aucun frais n'est codé**.

La version bot (`transferts.py`) est **INTERDITE pendant le flag** (règle d'or
a). Mais si l'UI du site propose l'échange direct, l'utiliser **à la main**,
depuis le navigateur.

### 4.2 Voie B — le marché (PROUVÉE par 44 ventes)

Lister la carte au compte principal → l'acheter avec le compte 2.

- Frais vendeur : **0** (prouvé : 44 ventes, écart total 0.00).
- Prix : **ancre marché −0-15 %**, ou **notre plancher exposé −10 %**.

### 4.3 Prérequis UI à faire / observer (carnet de bord des premières sessions)

1. **Ajouter le compte 2 en ami** (prérequis de la voie A).
2. **Observer l'acceptation / l'expiration d'un trade** (durée de vie réelle).
3. **Niveau requis du compte 2** (2 semaines) — vérifier avant de compter sur lui.
4. **Nombre d'enchères simultanées** autorisées par compte (plafonne l'étape 3).
5. **Existence d'un achat immédiat** (achat sans enchère) — conditionne le
   rythme des étapes 3 et 6.

Chaque observation est notée dans le tableau de suivi (annexe).

---

## 5. Tableau des ancres (vivantes n ≥ 3, prix de transfert proposés — réécrit 10/12 15h)

> Réécrit après la correction de valorisation (§3) : seules les ancres
> **VIVANTES (n ≥ 3 ventes) non blacklistées** restent listées. L'ancien
> top 10 et ses prix premium sont remplacés — des ancres à 1-2 ventes hors
> marché (preuve 18/29 en §3).

| # | Carte | Rareté / statut | Est (est_now) | Prix de transfert proposé | Notes (ancre marché) |
|---|---|---|---|---|---|
| 1 | Stéphane Bern | L — vivante | 1 304 | **991-1 095** | ancre vivante : 28 ventes marché, méd **1 299,5**, dernière 07/12 ; réaliste = calibration 0,76-0,84 × est ; blacklistée côté bot → geste manuel (étape 4) |
| 2 | Citroën C15 | SR — vivante | 276 | **210-232** | ancre vivante : 26 ventes, méd **272,5**, dernière 07/12 |
| — | Shrek | UR — **blacklistée (07/12)** | 624 | — | blacklistée (07/12) → **étape blacklistées** (§6 étape 4) ; méd 624 (n=21) → prix 700-900 là-bas (ancre marché directe) |
| — | **Ex-grosses C/PC** (Mina Amann, Plus haut, Pascalon, HNLMS Java, Stones Grow Her Name, 1992 en sport, Mozinor, Mussard…) | C/PC re-qualifiées | → 8-10 (REF) | **8,0 (C) / 10,0 (PC)** | re-qualifiées **8-10 WB (REF)** → passent dans **la masse (§6 étape 6)** ; leurs anciennes ancres (3 424 / 1 240 / 1 110 / 1 108 / 550 / 333 / 250 / 199) sont des **mirages d'ancres à 1-2 ventes** — **NE JAMAIS lister à ces niveaux** (aucun preneur prouvé : nos 16 listings échoués) |

> **Règle de pricing : TOUJOURS l'ancre marché réelle, JAMAIS est_now** — la
> correction (§3) l'a prouvé : est_now des C/PC > 50 = MAX(ventes) (18/29).
> Le plancher de la règle d'or (e) reste 0.7 × ancre marché — aucun prix du
> tableau ne descend sous 0.7 × son ancre.

---

## 6. Séquence (ambition COMPLET, gestes manuels numérotés — révisée 10/12 15h)

> **Ancienne étape « amorçage de caisse » SUPPRIMÉE** : plus de prix premium →
> plus besoin de caisse dédiée ; **solde unique 100 WB**. Renumérotation : le
> verrou devient étape 1, le test frais étape 2.

### Étape 1 — Verrou (permanent)

Aucune relance robot, aucun clic POST panneau. Tant que la pause n'est pas
officiellement levée par le pilote : règles d'or (b) et (c) inchangées.

### Étape 2 — Mesure des frais d'achat — **FAIT (10/12 14h50) : 0 WB**

UN achat manuel d'une carte tier à ~5 WB depuis le principal → WB réellement
débité vs prix affiché noté : **l'achat débite EXACTEMENT le prix affiché,
frais d'achat = 0** (le seul chiffre manquant de l'état des lieux est comblé).
Ligne d'annexe inchangée.

### Étape 3 — liquidités : R/SR/UR/L à ancres vivantes (poche **4 014,0** en 169 cartes hors blacklistées)

Les cartes R/SR/UR/L dont l'ancre est **vivante (n ≥ 3 ventes)** : Citroën C15
**210-232** ; les autres à chercher par n ≥ 3
ventes (médiane des ventes réelles, méthode §3). Prix marché. Deux issues OK :

- **un tiers achète** → l'argent tombe au principal → cyclage (étape 5) ;
- **le compte 2 achète** à prix marché → la valeur est sécurisée directement.

### Étape 4 — les 13 blacklistées détenues : **1 117,0 WB gelés**

(Bern L **991-1 095** — ancre vivante : n=28 ventes, médiane 1 299,5 ;
Shrek 624, Louvre SR 145, Phonk R 70… ; vente_stop = 0.)

- gestes **100 % manuels** — elles ne sortiraient jamais via `ventes_auto` ;
- prix = **ancre marché directe** pour celles à n ≥ 3 (Shrek **700-900**
  d'après méd 624, n=21) ;
- **noter pourquoi elles sont blacklistées** avant de les bouger (l'interdit
  blacklist est un refus de vente par le bot, pas une interdiction du site).

NB : blacklist.txt ne lie QUE les robots (`ventes_auto` la consulte avant de
lister). Un geste 100 % manuel n'est JAMAIS bloqué par elle. Sortir une carte
de la liste est une décision de politique bot, jamais un prérequis du plan.

### Étape 5 — en continu, j1→fin : cyclage de l'argent

Tout WB qui tombe sur le principal repart vers le compte 2 via conduits : le
principal achète des cartes listées par le compte 2 à **×1,5-2 l'est**.
**PLAFOND : 100 WB/jour.**

### Étape 6 — fond, j2→semaines : la masse — **18 349,4 tout compris** (18 097,4 ordinaires + 252,0 ex-premium)

- les **29 ex-suspectes** (ex-grosses C/PC) partent à **REF (8/10)** avec
  **palier baissier périodique SANS vente** (découverte de prix) ;
- **ordinaires** : **100-150 listes/jour** à **0.75-0.80 × est** ;
- **plancher absolu 6-7 WB** (les deux poches) ;
- prioriser par valeur (**top 300 = 5 393**, **top 600 = 8 393**) ;
- le compte 2 achète par lots.

### Étape 7 — tout dernier : les 490 micros C/PC est < 7 (**1 546,0** WB sous plancher)

Par **lots de 5-10 cartes à 2-3 WB l'unité** — en tout dernier, **jamais 1 WB**
(pattern −90 %, règle d'or e). Sous le plancher 6-7 : non transférables seules.

---

## 7. Rythme anti-liaison (risque accepté, atténué)

- **≤ 10 paires de gestes de transfert/jour** sur le cœur (étapes 3-5), la
  masse (étape 6) en fond ;
- **délai variable 10-60 min** entre « lister » et « acheter » — **jamais la
  même minute** ;
- **heures variées** d'un jour à l'autre ;
- **jamais 2 cartes > 500 WB le même jour** ;
- **ne pas relister une carte reçue par le compte 2 avant quelques jours**.

> **Rappel honnête** : même IP / navigateur / poste — le site peut lier les
> comptes et flaguer les deux. C'est **ACCEPTÉ** par l'utilisateur (décision du
> 10/12) ; le rythme ci-dessus atténue le pattern, il ne supprime pas le risque.

---

## 8. Réversibilité

- **Réversible** : frais 0 → **allers-retours gratuits si déban** (la voie B ne
  coûte rien par construction, cf. §3).
- **IRRÉVERSIBLE** :
  - les **décotes subies** sur ventes à des tiers ;
  - **tout snipe** (carte partie sous l'ancre) ;
  - les **micros éventuellement abandonnés** (coût de traitement > valeur).
- **Le délai avant transfert coûte tout si le compte est banni** : le
  patrimoine resté au principal est perdu en cas de ban → ne pas étaler les
  jalons au-delà des fenêtres prévues (§6).

---

## 9. Suivi

- **Après CHAQUE geste**, noter : **(date, carte/somme, prix, sens, WB
  débité)** dans le tableau de suivi (annexe, en fin de document).
- **Métrique unique** : **% du patrimoine sécurisé sur le compte 2**
  (objectif complet ≈ 100 % hors pertes subies).
- **Source de vérité** : **GET du panneau (autorisé pendant la pause — fond
  GET uniquement, cf. `pause_antibot.json`)** et **l'UI du site**. Jamais une
  estimation du bot comme preuve d'un geste.
- **Calibration 0,76-0,84 = n=5 ventes propres** : re-mesurer après CHAQUE
  vente (rapport est/réalisé) avant de figer une fourchette.

---

## 10. Interdits absolus (rappel final)

| Interdit | Détail |
|---|---|
| **Robots** | aucune automatisation, tant que le flag 403 tient (règle d'or a) |
| **`transferts.py`** | INTERDIT pendant le flag — même si l'UI propose la voie A, à la main uniquement |
| **`tresorie.py`** | INTERDIT pendant le flag |
| **Clics POST du panneau** | « Ouvrir un paquet », « Valider/Express vente », « Annuler enchère » (règle d'or b) |
| **Bradage** | jamais sous 0.7 × ancre marché (règle d'or e) |
| **> 20 gestes/jour** | plafond global, cœur + masse confondus |
| **2 grosses cartes/jour** | jamais 2 cartes > 500 WB le même jour (cf. §7) |

Rappel de contexte permanent : pause anti-bot TOTALE depuis le 09/12 18h59 —
les règles d'or (a)-(c) tiennent tant que le pilote n'a pas confirmé le
déblocage (`verifie_site.py` code 0) **ET** statué sur les 19 pending.

---

## Annexe — tableau de suivi des gestes

À remplir après chaque geste (section 9). Sens : achat à un tiers / vente à un
tiers / transfert principal ↔ compte 2.

| Date | Carte / somme | Prix (affiché) | Sens | WB réellement débité |
|---|---|---|---|---|
| 10/12 ~14h50 | achat test — carte d'un tiers ~5 WB | ~5 | achat à un tiers | idem prix affiché — 0 frais |
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |
| | | | | |
