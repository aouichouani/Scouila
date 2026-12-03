import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..database import get_db, lister, obtenir
from ..schemas import AlerteTest
from ..security import exiger_admin, exiger_parent
from ..services.notifications import get_service_notifications
from ..services.tracking import hub

router = APIRouter(prefix="/api/alertes", tags=["Alertes (email / SMS)"])


@router.get("")
def lister_alertes(
    parent_id: int | None = None,
    eleve_id: int | None = None,
    trajet_id: int | None = None,
    canal: str | None = None,
    statut: str | None = None,
    limite: int = Query(default=100, ge=1, le=500),
    decalage: int = Query(default=0, ge=0),
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    sql = """SELECT a.*, p.nom AS parent_nom, p.prenom AS parent_prenom,
                    e.nom AS eleve_nom, e.prenom AS eleve_prenom
             FROM alertes a
             JOIN parents p ON p.id = a.parent_id
             LEFT JOIN eleves e ON e.id = a.eleve_id
             WHERE 1=1"""
    params: list = []
    if parent_id is not None:
        sql += " AND a.parent_id = ?"
        params.append(parent_id)
    if eleve_id is not None:
        sql += " AND a.eleve_id = ?"
        params.append(eleve_id)
    if trajet_id is not None:
        sql += " AND a.trajet_id = ?"
        params.append(trajet_id)
    if canal:
        sql += " AND a.canal = ?"
        params.append(canal)
    if statut:
        sql += " AND a.statut = ?"
        params.append(statut)
    sql += " ORDER BY a.id DESC LIMIT ? OFFSET ?"
    params += [limite, decalage]
    return lister(db, sql, tuple(params))


@router.get("/mes-alertes")
def mes_alertes(
    canal: str | None = None,
    statut: str | None = None,
    limite: int = Query(default=100, ge=1, le=500),
    db: sqlite3.Connection = Depends(get_db),
    parent: dict = Depends(exiger_parent),
):
    sql = """SELECT a.*, e.nom AS eleve_nom, e.prenom AS eleve_prenom
             FROM alertes a LEFT JOIN eleves e ON e.id = a.eleve_id
             WHERE a.parent_id = ?"""
    params: list = [parent["id"]]
    if canal:
        sql += " AND a.canal = ?"
        params.append(canal)
    if statut:
        sql += " AND a.statut = ?"
        params.append(statut)
    sql += " ORDER BY a.id DESC LIMIT ?"
    params.append(limite)
    return lister(db, sql, tuple(params))


@router.get("/{alerte_id}")
def obtenir_alerte(alerte_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    return obtenir(db, "SELECT * FROM alertes WHERE id = ?", (alerte_id,), "Alerte introuvable")


@router.post("/test", status_code=201)
async def envoyer_alerte_test(
    donnees: AlerteTest,
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    parent = obtenir(db, "SELECT * FROM parents WHERE id = ? AND actif = 1", (donnees.parent_id,), "Parent introuvable ou désactivé")
    if donnees.canal == "email" and not parent["notif_email"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ce parent n'a pas activé les alertes par courriel")
    if donnees.canal == "sms" and not parent["notif_sms"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ce parent n'a pas activé les alertes par SMS")
    alerte = get_service_notifications().envoyer_test(db, parent, donnees.canal, donnees.message)
    await hub.publier("alerte", alerte)
    return alerte


@router.post("/{alerte_id}/renvoyer")
async def renvoyer_alerte(alerte_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    alerte = obtenir(db, "SELECT * FROM alertes WHERE id = ?", (alerte_id,), "Alerte introuvable")
    if alerte["statut"] != "echec":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Seule une alerte en échec peut être renvoyée")
    parent = obtenir(db, "SELECT * FROM parents WHERE id = ?", (alerte["parent_id"],), "Parent introuvable")
    service = get_service_notifications()
    if alerte["canal"] == "email":
        service.courriel.envoyer(parent["email"], f"[Transport scolaire] {alerte['type']}", alerte["message"])
        envoyeur = "envoyee"
        erreur = None
    else:
        service.sms.envoyer(parent["telephone"], alerte["message"])
        envoyeur = "envoyee"
        erreur = None
    from datetime import datetime, timezone
    envoyee_le = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    db.execute("UPDATE alertes SET statut = ?, erreur = ?, envoyee_le = ? WHERE id = ?", (envoyeur, erreur, envoyee_le, alerte_id))
    db.commit()
    alerte = obtenir(db, "SELECT * FROM alertes WHERE id = ?", (alerte_id,))
    await hub.publier("alerte", alerte)
    return alerte
