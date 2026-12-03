import sqlite3

from fastapi import APIRouter, Depends

from ..database import get_db, lister
from ..security import exiger_admin

router = APIRouter(prefix="/api/admin", tags=["Administration"])


@router.get("/tableau-de-bord")
def tableau_de_bord(db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    def compte(table: str, filtre: str = "") -> int:
        return db.execute(f"SELECT COUNT(*) FROM {table} {filtre}").fetchone()[0]

    trajets_en_cours = lister(
        db,
        """SELECT t.id, t.date, t.type, t.statut, l.nom AS ligne_nom, b.immatriculation AS bus,
                  c.nom AS chauffeur_nom, c.prenom AS chauffeur_prenom,
                  (SELECT latitude FROM positions_bus p WHERE p.trajet_id = t.id ORDER BY p.id DESC LIMIT 1) AS latitude,
                  (SELECT longitude FROM positions_bus p WHERE p.trajet_id = t.id ORDER BY p.id DESC LIMIT 1) AS longitude
           FROM trajets t
           JOIN lignes l ON l.id = t.ligne_id
           JOIN bus b ON b.id = t.bus_id
           JOIN chauffeurs c ON c.id = t.chauffeur_id
           WHERE t.statut = 'en_cours'""",
    )
    return {
        "parents_actifs": compte("parents", "WHERE actif = 1"),
        "eleves_actifs": compte("eleves", "WHERE actif = 1"),
        "chauffeurs_actifs": compte("chauffeurs", "WHERE actif = 1"),
        "bus_actifs": compte("bus", "WHERE actif = 1"),
        "lignes_actives": compte("lignes", "WHERE actif = 1"),
        "inscriptions_en_attente": compte("inscriptions", "WHERE statut_paiement = 'en_attente'"),
        "inscriptions_partielles": compte("inscriptions", "WHERE statut_paiement = 'partiel'"),
        "trajets_planifies": compte("trajets", "WHERE statut = 'planifie'"),
        "trajets_en_cours": trajets_en_cours,
        "paiements_du_jour": db.execute(
            "SELECT COALESCE(SUM(montant), 0) FROM paiements WHERE statut = 'valide' AND date(cree_le) = date('now')"
        ).fetchone()[0],
        "alertes_en_echec": compte("alertes", "WHERE statut = 'echec'"),
        "alertes_envoyees": compte("alertes", "WHERE statut = 'envoyee'"),
    }
