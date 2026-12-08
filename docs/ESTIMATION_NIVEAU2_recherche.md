# Estimation d'une carte en enchère 10 min — recherche (07/12/2026)

Verdict global : l'ancre doit être la **médiane pondérée des ventes réelles (sold)**, pas la popularité Wikipédia — les pros n'utilisent jamais un signal de demande comme référence de prix, seulement les ventes complétées. Popularité/qualité/rareté = features de **modulation** (±10–15 %), l'ancre reste les comps. Le quantile P35 borné [0.80, 0.95] est cohérent avec la décote de vitesse observée (~10 % vs enchères longues).

## 1. Critères & pondérations des pros
PriceCharting combine *most recent sale, median, average, age-weighted average* + filtrage d'outliers + indicateur de confiance indexé sur le volume de ventes ; TCGplayer Market Price = ventes réelles **par état** ; Cardmarket = régression sur 28 j + avg1/7/30. Règle pros : condition matchée sinon décote 10–30 % (écart normal list/sold) ; pour gradées, eBay sold + pop report par grade.
→ Reco : `est = médiane_pondérée(ventes_sold, poids=similarité×récence)`, modulation `× (1 + 0.05·z_popularité + 0.03·z_qualité)`, borné ±15 %.
Sources : PriceCharting methodology (https://www.pricecharting.com/page/methodology) · TCGplayer Market Price (https://help.tcgplayer.com/hc/en-us/articles/213588017-TCGplayer-Market-Price) · Cardmarket trend 28 j (https://manakodex.com/en/guides/cardmarket-low-price-explained) · ZeroPop (https://zeropop.app/blog/how-to-price-a-trading-card) · SellerComps (https://sellercomps.com/blog/how-to-price-pokemon-and-graded-cards)

## 2. Récentes vs anciennes
Fenêtre standard du secteur : 28–30 j (Cardmarket), moyenne pondérée par l'âge (PriceCharting) ; les ajustements temporels ignorés causent 2,5–9 % d'erreur (FHFA).
→ Reco : poids `w_j = exp(-âge_j / τ)` avec **τ = 14–21 j** (marché rapide), fenêtre max 60 j, et réindexation par tendance : `prix_ind = prix × (trend_aujourdhui / trend_à_la_date_vente)` approx `× (avg7/avg30)`.
Sources : PriceCharting (https://www.pricecharting.com/page/methodology) · FHFA time adjustments (https://www.fhfa.gov/blog/insights/underutilization-of-appraisal-time-adjustments) · Fannie Mae B4-1.3-09 (https://selling-guide.fanniemae.com/sel/b4-1.3-09/adjustments-comparable-sales)

## 3. Cartes rares / sans comps récentes
Les guides affichent un score de confiance lié au nb de ventes ; règle métier : 3–6 comps serrées suffisent, en dessous → shrinkage vers le groupe.
→ Reco : si `n<3` ventes <60 j : `est = (n·est_item + k·est_groupe)/(n+k)` avec groupe = set×rareté×état (k≈5), flag « peu fiable », start price abaissé d'un cran supplémentaire.
Sources : Card Hedge AI (https://ai.cardhedger.com/indexes) · Empirical Bayes shrinkage (https://metricgate.com/blogs/empirical-bayes-shrinkage-estimation/) · Notes Duke (https://www2.stat.duke.edu/~pdh10/Teaching/732/Notes/shrinkage.pdf) · règle 3–6 comps (https://www.realestateinvestortoolkit.com/blog/number-of-comps-to-use)

## 4. Prix de départ d'une enchère courte
Lucking-Reiley : start bas ($0.99) attire des enchérisseurs **sans** réduire le prix final ; réserve/start hauts augmentent le prix mais **réduisent le nb d'entrants**. Roth & Ockenfels : close ferme ⇒ sniping de fin systématique — sur 10 min, quasi aucune guerre d'enchères, pas de premium. Durée courte = décote structurelle (~11 % vs longue).
→ Reco : `start = P30(marché) × 0.90` (décote vitesse), jamais sous `0.70×est` ni sous coût ; si invendue : `-5 %` par relance, plancher `P15×est` ou coût d'acquisition.
Sources : Pennies from eBay (http://www.davidreiley.com/papers/PenniesFromEBay.pdf) · Roth & Ockenfels sniping (https://web.stanford.edu/~alroth/papers/eBay.veryshortaer.pdf) · Durée +11 % INFORMS (https://pubsonline.informs.org/doi/10.1287/deca.1090.0149)

## 5. Fiabilité de l'estimation + seuil « peu fiable »
WAPE = Σ|err|/Σ prix réels, robuste là où MAPE explose ; les pros indexent la confiance sur (n, dispersion, récence).
→ Reco : backtest rolling hebdo, **WAPE cible < 15 %** ; flag `peu_fiable = (n_ventes_60j < 5) or (WAPE > 20 %) or (IQR/mediane > 0.35)` ⇒ élargir l'intervalle, start price -10 pts, ne jamais dépasser les bornes [0.80, 0.95].
Sources : MAPE vs WAPE (https://www.baeldung.com/cs/mape-vs-wape-vs-wmape) · WAPE chiffré (https://insightful-data-lab.com/2025/08/17/wape-weighted-absolute-percentage-error/) · score de confiance 1–5 (https://proplab.app/blog/comparable-sales-analysis) · confiance PriceCharting/volume (https://www.mytokencap.com/news/579694/)

## 6. Reliste + décote progressive
Retail : -10–15 % / 30 j ; eBay : relister **avec** baisse de prix (les invendus se vendent vite après un markdown, y compris 20–30 % si ça traîne), markdown déclenché par le sell-through, pas au calendrier ; heure de fin en pic de trafic.
→ Reco pour cycles de 10 min : reliste en pic d'audience toutes les 2–4 h ; `décote = -5 %/relance` jusqu'à -20 % cumulés, puis -10 %/relance ; reset de la décote si nouvelle vente comparable observée.
Sources : markdown 10–15 %/30 j (https://www.afcommerce.com/online-reselling/pricing-resale.php) · markdown 20–30 % si invendu (https://underpricedai.com/blog/ebay-promotions-advertising-strategies-boost-sales-without-breaking-budget) · markdowns par sell-through (https://priceva.com/blog/markdown-pricing) · relist + timing (https://sparedollar.io/blog/relist-strategy-ebay)

## Noyau d'estimation (pseudo-code)
```python
sales = df[(df.age_j <= 60) & (df.etat == etat)]                      # sold only, état matché
sales = sales[abs(np.log(s.prix) - np.log(s.prix).median()) < 3*mad]  # outliers log+MAD
w = np.exp(-sales.age_j / 17) * sim(sales, carte)                     # τ=17j × similarité k-NN
est = (sales.prix * w).sum() / w.sum() * (avg7 / avg30)               # drift réindexé
est = (len(sales)*est + 5*est_groupe) / (len(sales)+5) if len(sales) < 3 else est
peu_fiable = len(sales) < 5 or wape > .20 or iqr/est > .35
start = max(0.70*est, cout) * (0.90 - 0.05*nb_relances if nb_relances <= 4 else 0.70 - 0.02*(nb_relances-4))
```
