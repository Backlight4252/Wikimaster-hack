CREATE TABLE auctions_seen(
    auction_id TEXT PRIMARY KEY,
    card_id TEXT, rarity TEXT, is_shiny INTEGER,
    base_amount REAL, last_bid REAL,
    first_seen TEXT, last_seen TEXT, end_at TEXT,
    status TEXT, final_price REAL, settled_at TEXT, seller_id TEXT, duration_min REAL, pageviews, q_score);
CREATE TABLE collection_analytics(
        card_id TEXT PRIMARY KEY, title TEXT, rarity TEXT, is_shiny INTEGER,
        atk INTEGER, def INTEGER, q_score REAL, pageviews INTEGER, category TEXT,
        copies INTEGER, first_seen TEXT, last_seen TEXT,
        est_first REAL, est_now REAL, conf REAL, source TEXT,
        potential REAL, recommendation TEXT, reason TEXT, updated_at TEXT);
CREATE TABLE collection_value_history(
        snapshot_date TEXT PRIMARY KEY, total REAL, n_cards INTEGER);
CREATE TABLE estimates(
    card_id TEXT, computed_at TEXT, estimate REAL, source TEXT,
    PRIMARY KEY (card_id, computed_at));
CREATE TABLE hedonic_model(
    key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE listings(
        auction_id TEXT PRIMARY KEY,
        card_id TEXT, listed_at TEXT, base_price REAL, est_price REAL,
        duration_min REAL, strategy TEXT, status TEXT,
        final_price REAL, repriced INTEGER DEFAULT 0);
CREATE TABLE market_state(
        rarity TEXT, is_shiny INTEGER, updated_at TEXT,
        median REAL, p25 REAL, p75 REAL, min_recent REAL, max_recent REAL,
        n INTEGER, confidence REAL,
        PRIMARY KEY (rarity, is_shiny));
CREATE TABLE market_state_history(
        snapshot_date TEXT, rarity TEXT, is_shiny INTEGER, median REAL, n INTEGER,
        PRIMARY KEY(snapshot_date, rarity, is_shiny));
CREATE TABLE pageviews_history(
        jour TEXT, card_id TEXT, pageviews INTEGER,
        PRIMARY KEY(jour, card_id));
CREATE TABLE price_history(
        card_id TEXT, rarity TEXT, bucket TEXT, start TEXT,
        avg REAL, min REAL, max REAL, count INTEGER, computed_at TEXT,
        PRIMARY KEY(card_id, rarity, bucket, start));
CREATE TABLE price_probe(
        card_id TEXT PRIMARY KEY, probed_at TEXT, has_data INTEGER);
CREATE TABLE proposals(
        id INTEGER PRIMARY KEY AUTOINCREMENT, card_id TEXT, title TEXT, rarity TEXT,
        est REAL, conf REAL, base_price REAL, duration_min INTEGER, score REAL,
        proposed_at TEXT, status TEXT,
        final_price REAL, sold_at TEXT, is_shiny INTEGER DEFAULT 0, prio INTEGER DEFAULT 0,
        attempts INTEGER DEFAULT 0, relist INTEGER DEFAULT 0);
CREATE TABLE auction_live(
        auction_id TEXT PRIMARY KEY,
        card_id TEXT, title TEXT, current_bid REAL, bid_count INTEGER,
        end_at TEXT, base_price REAL, updated_at TEXT, bids_json TEXT);
CREATE TABLE estimation_quality(
        sold_at TEXT, card_id TEXT, rarity TEXT,
        est REAL, base_price REAL, final_price REAL, ecart REAL);
CREATE TABLE sales_cache(
    sale_id TEXT PRIMARY KEY,
    card_id TEXT, final_price REAL, settled_at TEXT, rarity TEXT,
    fetched_at TEXT, is_shiny INTEGER NOT NULL DEFAULT 0, source TEXT);
-- Ajout 6 déc (tables présentes en base mais absentes du schéma) :
CREATE TABLE app_kv(
        k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE flux_wb(nid TEXT PRIMARY KEY, type_n TEXT, titre TEXT, montant REAL, ts TEXT);
CREATE TABLE rarity_fails(
        rarity TEXT PRIMARY KEY, fails INTEGER DEFAULT 0);
CREATE TABLE sniper_plan(
        auction_id TEXT PRIMARY KEY, card_id TEXT, titre TEXT,
        mise INTEGER, end_at TEXT, bid_at REAL, ts TEXT);
CREATE TABLE sniper_seen(
        auction_id TEXT PRIMARY KEY, card_id TEXT, titre TEXT,
        est REAL, courant REAL, mise INTEGER, solde REAL, ts TEXT);
CREATE TABLE ventes_site(nid TEXT PRIMARY KEY, titre TEXT, prix REAL, ts TEXT);
CREATE TABLE sqlite_sequence(name,seq);

--- lignes par table ---
auctions_seen : 34493
collection_analytics : 446
collection_value_history : 2
estimates : 3
hedonic_model : 1
listings : 1
market_state : 6
market_state_history : 12
pageviews_history : 747
price_history : 1563
price_probe : 417
proposals : 0
sales_cache : 1072
app_kv : 0
flux_wb : 43
rarity_fails : 5
sniper_plan : 0
sniper_seen : 2
ventes_site : 40
sqlite_sequence : 0
auction_live : 0
estimation_quality : 0

