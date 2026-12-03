PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS admins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nom TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    mot_de_passe_hash TEXT NOT NULL,
    cree_le TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS parents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nom TEXT NOT NULL,
    prenom TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    telephone TEXT NOT NULL,
    adresse TEXT,
    mot_de_passe_hash TEXT NOT NULL,
    notif_email INTEGER NOT NULL DEFAULT 1,
    notif_sms INTEGER NOT NULL DEFAULT 0,
    actif INTEGER NOT NULL DEFAULT 1,
    cree_le TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS lignes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nom TEXT NOT NULL,
    type TEXT NOT NULL CHECK (type IN ('maison_ecole', 'ecole_maison')),
    description TEXT,
    actif INTEGER NOT NULL DEFAULT 1,
    cree_le TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS arrets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ligne_id INTEGER NOT NULL REFERENCES lignes(id) ON DELETE CASCADE,
    nom TEXT NOT NULL,
    adresse TEXT,
    latitude REAL,
    longitude REAL,
    ordre INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_arrets_ligne ON arrets(ligne_id);

CREATE TABLE IF NOT EXISTS eleves (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_id INTEGER NOT NULL REFERENCES parents(id),
    nom TEXT NOT NULL,
    prenom TEXT NOT NULL,
    date_naissance TEXT,
    classe TEXT,
    adresse_ramassage TEXT,
    arret_id INTEGER REFERENCES arrets(id),
    actif INTEGER NOT NULL DEFAULT 1,
    cree_le TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_eleves_parent ON eleves(parent_id);
CREATE INDEX IF NOT EXISTS idx_eleves_arret ON eleves(arret_id);

CREATE TABLE IF NOT EXISTS chauffeurs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nom TEXT NOT NULL,
    prenom TEXT NOT NULL,
    telephone TEXT NOT NULL,
    email TEXT,
    numero_permis TEXT NOT NULL UNIQUE,
    actif INTEGER NOT NULL DEFAULT 1,
    cree_le TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS bus (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    immatriculation TEXT NOT NULL UNIQUE,
    marque TEXT,
    modele TEXT,
    capacite INTEGER NOT NULL DEFAULT 50,
    chauffeur_id INTEGER REFERENCES chauffeurs(id) ON DELETE SET NULL,
    actif INTEGER NOT NULL DEFAULT 1,
    cree_le TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_bus_chauffeur ON bus(chauffeur_id);

CREATE TABLE IF NOT EXISTS inscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    eleve_id INTEGER NOT NULL REFERENCES eleves(id),
    parent_id INTEGER NOT NULL REFERENCES parents(id),
    ligne_id INTEGER REFERENCES lignes(id),
    arret_id INTEGER REFERENCES arrets(id),
    annee_scolaire TEXT NOT NULL,
    tarif REAL NOT NULL DEFAULT 0,
    statut_paiement TEXT NOT NULL DEFAULT 'en_attente'
        CHECK (statut_paiement IN ('en_attente', 'partiel', 'paye', 'rembourse')),
    cree_le TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_inscriptions_eleve ON inscriptions(eleve_id);
CREATE INDEX IF NOT EXISTS idx_inscriptions_parent ON inscriptions(parent_id);
CREATE INDEX IF NOT EXISTS idx_inscriptions_annee ON inscriptions(annee_scolaire);

CREATE TABLE IF NOT EXISTS paiements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inscription_id INTEGER NOT NULL REFERENCES inscriptions(id),
    montant REAL NOT NULL CHECK (montant > 0),
    methode TEXT NOT NULL CHECK (methode IN ('especes', 'carte', 'virement', 'cheque', 'en_ligne')),
    reference TEXT,
    statut TEXT NOT NULL DEFAULT 'valide' CHECK (statut IN ('valide', 'annule', 'rembourse')),
    note TEXT,
    cree_le TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_paiements_inscription ON paiements(inscription_id);

CREATE TABLE IF NOT EXISTS trajets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ligne_id INTEGER NOT NULL REFERENCES lignes(id),
    bus_id INTEGER NOT NULL REFERENCES bus(id),
    chauffeur_id INTEGER NOT NULL REFERENCES chauffeurs(id),
    date TEXT NOT NULL,
    heure_prevue TEXT,
    type TEXT NOT NULL CHECK (type IN ('maison_ecole', 'ecole_maison')),
    statut TEXT NOT NULL DEFAULT 'planifie'
        CHECK (statut IN ('planifie', 'en_cours', 'termine', 'annule')),
    heure_debut TEXT,
    heure_fin TEXT,
    cree_le TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_trajets_date ON trajets(date);
CREATE INDEX IF NOT EXISTS idx_trajets_statut ON trajets(statut);
CREATE INDEX IF NOT EXISTS idx_trajets_ligne ON trajets(ligne_id);
CREATE INDEX IF NOT EXISTS idx_trajets_chauffeur ON trajets(chauffeur_id);

CREATE TABLE IF NOT EXISTS positions_bus (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trajet_id INTEGER NOT NULL REFERENCES trajets(id) ON DELETE CASCADE,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    vitesse REAL,
    horodatage TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_positions_trajet ON positions_bus(trajet_id);

CREATE TABLE IF NOT EXISTS evenements_transport (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trajet_id INTEGER NOT NULL REFERENCES trajets(id) ON DELETE CASCADE,
    eleve_id INTEGER NOT NULL REFERENCES eleves(id),
    type TEXT NOT NULL CHECK (type IN ('embarque', 'depose', 'absent')),
    arret_id INTEGER REFERENCES arrets(id),
    latitude REAL,
    longitude REAL,
    horodatage TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_evenements_trajet ON evenements_transport(trajet_id);
CREATE INDEX IF NOT EXISTS idx_evenements_eleve ON evenements_transport(eleve_id);

CREATE TABLE IF NOT EXISTS alertes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_id INTEGER NOT NULL REFERENCES parents(id),
    eleve_id INTEGER REFERENCES eleves(id),
    trajet_id INTEGER REFERENCES trajets(id),
    canal TEXT NOT NULL CHECK (canal IN ('email', 'sms')),
    type TEXT NOT NULL,
    message TEXT NOT NULL,
    statut TEXT NOT NULL DEFAULT 'en_attente' CHECK (statut IN ('en_attente', 'envoyee', 'echec')),
    erreur TEXT,
    envoyee_le TEXT,
    cree_le TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_alertes_parent ON alertes(parent_id);
CREATE INDEX IF NOT EXISTS idx_alertes_statut ON alertes(statut);
