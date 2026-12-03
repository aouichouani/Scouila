import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..database import get_db, lister, obtenir
from ..schemas import InscriptionCree, InscriptionModifie, PaiementCree
from ..security import exiger_admin

router = APIRouter(prefix="/api/inscriptions", tags=["Inscriptions"])


def recalculer_statut_paiement(conn: sqlite3.Connection, inscription_id: int) -> None:
    ins = obtenir(conn, "SELECT * FROM inscriptions WHERE id = ?", (inscription_id,), "Inscription introuvable")
    total = conn.execute(
        "SELECT COALESCE(SUM(montant), 0) FROM paiements WHERE inscription_id = ? AND statut = 'valide'",
        (inscription_id,),
    ).fetchone()[0]
    if ins["tarif"] <= 0 or total >= ins["tarif"]:
        statut = "paye"
    elif total > 0:
        statut = "partiel"
    else:
        statut = "en_attente"
    conn.execute("UPDATE inscriptions SET statut_paiement = ? WHERE id = ?", (statut, inscription_id))


@router.get("")
def lister_inscriptions(
    annee_scolaire: str | None = None,
    statut_paiement: str | None = None,
    eleve_id: int | None = None,
    parent_id: int | None = None,
    ligne_id: int | None = None,
    limite: int = Query(default=100, ge=1, le=500),
    decalage: int = Query(default=0, ge=0),
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    sql = """SELECT i.*, e.nom AS eleve_nom, e.prenom AS eleve_prenom, e.classe AS eleve_classe,
                    p.nom AS parent_nom, p.prenom AS parent_prenom, p.telephone AS parent_telephone,
                    l.nom AS ligne_nom
             FROM inscriptions i
             JOIN eleves e ON e.id = i.eleve_id
             JOIN parents p ON p.id = i.parent_id
             LEFT JOIN lignes l ON l.id = i.ligne_id
             WHERE 1=1"""
    params: list = []
    if annee_scolaire:
        sql += " AND i.annee_scolaire = ?"
        params.append(annee_scolaire)
    if statut_paiement:
        sql += " AND i.statut_paiement = ?"
        params.append(statut_paiement)
    if eleve_id is not None:
        sql += " AND i.eleve_id = ?"
        params.append(eleve_id)
    if parent_id is not None:
        sql += " AND i.parent_id = ?"
        params.append(parent_id)
    if ligne_id is not None:
        sql += " AND i.ligne_id = ?"
        params.append(ligne_id)
    sql += " ORDER BY i.id DESC LIMIT ? OFFSET ?"
    params += [limite, decalage]
    return lister(db, sql, tuple(params))


@router.post("", status_code=201)
def creer_inscription(
    donnees: InscriptionCree,
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    eleve = obtenir(db, "SELECT * FROM eleves WHERE id = ? AND actif = 1", (donnees.eleve_id,), "Élève introuvable ou désactivé")
    if donnees.ligne_id is not None:
        obtenir(db, "SELECT id FROM lignes WHERE id = ? AND actif = 1", (donnees.ligne_id,), "Ligne introuvable ou désactivée")
    if donnees.arret_id is not None:
        arret = obtenir(db, "SELECT * FROM arrets WHERE id = ?", (donnees.arret_id,), "Arrêt introuvable")
        if donnees.ligne_id is not None and arret["ligne_id"] != donnees.ligne_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="L'arrêt n'appartient pas à cette ligne")
    existe = db.execute(
        "SELECT id FROM inscriptions WHERE eleve_id = ? AND annee_scolaire = ?",
        (donnees.eleve_id, donnees.annee_scolaire),
    ).fetchone()
    if existe:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Cet élève est déjà inscrit pour {donnees.annee_scolaire}")
    cur = db.execute(
        """INSERT INTO inscriptions (eleve_id, parent_id, ligne_id, arret_id, annee_scolaire, tarif, statut_paiement)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (eleve["id"], eleve["parent_id"], donnees.ligne_id, donnees.arret_id,
         donnees.annee_scolaire, donnees.tarif, "paye" if donnees.tarif <= 0 else "en_attente"),
    )
    db.commit()
    return obtenir(db, "SELECT * FROM inscriptions WHERE id = ?", (cur.lastrowid,))


@router.get("/{inscription_id}")
def obtenir_inscription(inscription_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    return obtenir(db, """SELECT i.*, e.nom AS eleve_nom, e.prenom AS eleve_prenom, e.classe AS eleve_classe,
                          p.nom AS parent_nom, p.prenom AS parent_prenom, l.nom AS ligne_nom
                          FROM inscriptions i
                          JOIN eleves e ON e.id = i.eleve_id
                          JOIN parents p ON p.id = i.parent_id
                          LEFT JOIN lignes l ON l.id = i.ligne_id
                          WHERE i.id = ?""", (inscription_id,), "Inscription introuvable")


@router.patch("/{inscription_id}")
def modifier_inscription(
    inscription_id: int,
    donnees: InscriptionModifie,
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    obtenir(db, "SELECT id FROM inscriptions WHERE id = ?", (inscription_id,), "Inscription introuvable")
    champs = donnees.model_dump(exclude_unset=True)
    if "ligne_id" in champs and champs["ligne_id"] is not None:
        obtenir(db, "SELECT id FROM lignes WHERE id = ? AND actif = 1", (champs["ligne_id"],), "Ligne introuvable ou désactivée")
    if "arret_id" in champs and champs["arret_id"] is not None:
        obtenir(db, "SELECT id FROM arrets WHERE id = ?", (champs["arret_id"],), "Arrêt introuvable")
    if champs:
        sql = "UPDATE inscriptions SET " + ", ".join(f"{c} = ?" for c in champs) + " WHERE id = ?"
        db.execute(sql, (*champs.values(), inscription_id))
        recalculer_statut_paiement(db, inscription_id)
        db.commit()
    return obtenir(db, "SELECT * FROM inscriptions WHERE id = ?", (inscription_id,))


@router.post("/{inscription_id}/paiements", status_code=201)
def enregistrer_paiement(
    inscription_id: int,
    donnees: PaiementCree,
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    obtenir(db, "SELECT id FROM inscriptions WHERE id = ?", (inscription_id,), "Inscription introuvable")
    cur = db.execute(
        "INSERT INTO paiements (inscription_id, montant, methode, reference, note) VALUES (?, ?, ?, ?, ?)",
        (inscription_id, donnees.montant, donnees.methode, donnees.reference, donnees.note),
    )
    recalculer_statut_paiement(db, inscription_id)
    db.commit()
    paiement = obtenir(db, "SELECT * FROM paiements WHERE id = ?", (cur.lastrowid,))
    inscription = obtenir(db, "SELECT * FROM inscriptions WHERE id = ?", (inscription_id,))
    return {"paiement": paiement, "inscription": inscription}


@router.get("/{inscription_id}/paiements")
def lister_paiements(inscription_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    obtenir(db, "SELECT id FROM inscriptions WHERE id = ?", (inscription_id,), "Inscription introuvable")
    return lister(db, "SELECT * FROM paiements WHERE inscription_id = ? ORDER BY id DESC", (inscription_id,))


@router.get("/{inscription_id}/solde")
def solde_inscription(inscription_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    ins = obtenir(db, "SELECT * FROM inscriptions WHERE id = ?", (inscription_id,), "Inscription introuvable")
    paye = db.execute(
        "SELECT COALESCE(SUM(montant), 0) FROM paiements WHERE inscription_id = ? AND statut = 'valide'",
        (inscription_id,),
    ).fetchone()[0]
    return {
        "inscription_id": inscription_id,
        "tarif": ins["tarif"],
        "paye": paye,
        "reste_a_payer": max(0, round(ins["tarif"] - paye, 2)),
        "statut_paiement": ins["statut_paiement"],
    }
