import sqlite3

from fastapi import APIRouter, Depends, Query

from ..database import get_db, lister, obtenir
from ..routers.inscriptions import recalculer_statut_paiement
from ..security import exiger_admin

router = APIRouter(prefix="/api/paiements", tags=["Paiements"])


@router.get("")
def lister_paiements(
    inscription_id: int | None = None,
    methode: str | None = None,
    statut: str | None = None,
    limite: int = Query(default=100, ge=1, le=500),
    decalage: int = Query(default=0, ge=0),
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    sql = """SELECT p.*, i.annee_scolaire, e.nom AS eleve_nom, e.prenom AS eleve_prenom
             FROM paiements p
             JOIN inscriptions i ON i.id = p.inscription_id
             JOIN eleves e ON e.id = i.eleve_id
             WHERE 1=1"""
    params: list = []
    if inscription_id is not None:
        sql += " AND p.inscription_id = ?"
        params.append(inscription_id)
    if methode:
        sql += " AND p.methode = ?"
        params.append(methode)
    if statut:
        sql += " AND p.statut = ?"
        params.append(statut)
    sql += " ORDER BY p.id DESC LIMIT ? OFFSET ?"
    params += [limite, decalage]
    return lister(db, sql, tuple(params))


@router.get("/{paiement_id}")
def obtenir_paiement(paiement_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    return obtenir(db, "SELECT * FROM paiements WHERE id = ?", (paiement_id,), "Paiement introuvable")


@router.post("/{paiement_id}/annuler")
def annuler_paiement(paiement_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    paiement = obtenir(db, "SELECT * FROM paiements WHERE id = ?", (paiement_id,), "Paiement introuvable")
    if paiement["statut"] != "valide":
        from fastapi import HTTPException, status
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Seul un paiement valide peut être annulé")
    db.execute("UPDATE paiements SET statut = 'annule' WHERE id = ?", (paiement_id,))
    recalculer_statut_paiement(db, paiement["inscription_id"])
    db.commit()
    return obtenir(db, "SELECT * FROM paiements WHERE id = ?", (paiement_id,))


@router.get("/recapitulatif/journalier")
def recapitulatif_journalier(db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    lignes = lister(
        db,
        """SELECT methode, COUNT(*) AS nombre, ROUND(SUM(montant), 2) AS total
           FROM paiements
           WHERE statut = 'valide' AND date(cree_le) = date('now')
           GROUP BY methode""",
    )
    total = db.execute(
        "SELECT COALESCE(SUM(montant), 0) FROM paiements WHERE statut = 'valide' AND date(cree_le) = date('now')"
    ).fetchone()[0]
    return {"date": "aujourd'hui", "total_encaisse": total, "par_methode": lignes}
