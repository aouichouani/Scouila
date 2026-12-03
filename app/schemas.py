from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field

TypeLigne = Literal["maison_ecole", "ecole_maison"]
TypeEvenement = Literal["embarque", "depose", "absent"]
MethodePaiement = Literal["especes", "carte", "virement", "cheque", "en_ligne"]
CanalAlerte = Literal["email", "sms"]


class Connexion(BaseModel):
    email: EmailStr
    mot_de_passe: str


class TokenReponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    nom: str
    email: Optional[str] = None


class ParentCree(BaseModel):
    nom: str = Field(min_length=1, max_length=100)
    prenom: str = Field(min_length=1, max_length=100)
    email: EmailStr
    telephone: str = Field(min_length=6, max_length=30)
    adresse: Optional[str] = None
    mot_de_passe: str = Field(min_length=6, max_length=100)
    notif_email: bool = True
    notif_sms: bool = False


class ParentModifie(BaseModel):
    nom: Optional[str] = Field(default=None, min_length=1, max_length=100)
    prenom: Optional[str] = Field(default=None, min_length=1, max_length=100)
    email: Optional[EmailStr] = None
    telephone: Optional[str] = Field(default=None, min_length=6, max_length=30)
    adresse: Optional[str] = None
    mot_de_passe: Optional[str] = Field(default=None, min_length=6, max_length=100)
    notif_email: Optional[bool] = None
    notif_sms: Optional[bool] = None
    actif: Optional[bool] = None


class PreferencesNotifications(BaseModel):
    notif_email: bool
    notif_sms: bool


class EleveCree(BaseModel):
    parent_id: int
    nom: str = Field(min_length=1, max_length=100)
    prenom: str = Field(min_length=1, max_length=100)
    date_naissance: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    classe: Optional[str] = Field(default=None, max_length=50)
    adresse_ramassage: Optional[str] = None
    arret_id: Optional[int] = None


class EleveModifie(BaseModel):
    parent_id: Optional[int] = None
    nom: Optional[str] = Field(default=None, min_length=1, max_length=100)
    prenom: Optional[str] = Field(default=None, min_length=1, max_length=100)
    date_naissance: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    classe: Optional[str] = Field(default=None, max_length=50)
    adresse_ramassage: Optional[str] = None
    arret_id: Optional[int] = None
    actif: Optional[bool] = None


class ChauffeurCree(BaseModel):
    nom: str = Field(min_length=1, max_length=100)
    prenom: str = Field(min_length=1, max_length=100)
    telephone: str = Field(min_length=6, max_length=30)
    email: Optional[EmailStr] = None
    numero_permis: str = Field(min_length=3, max_length=50)


class ChauffeurModifie(BaseModel):
    nom: Optional[str] = Field(default=None, min_length=1, max_length=100)
    prenom: Optional[str] = Field(default=None, min_length=1, max_length=100)
    telephone: Optional[str] = Field(default=None, min_length=6, max_length=30)
    email: Optional[EmailStr] = None
    numero_permis: Optional[str] = Field(default=None, min_length=3, max_length=50)
    actif: Optional[bool] = None


class AffectationBus(BaseModel):
    bus_id: int


class BusCree(BaseModel):
    immatriculation: str = Field(min_length=2, max_length=30)
    marque: Optional[str] = None
    modele: Optional[str] = None
    capacite: int = Field(default=50, ge=1, le=200)
    chauffeur_id: Optional[int] = None


class BusModifie(BaseModel):
    immatriculation: Optional[str] = Field(default=None, min_length=2, max_length=30)
    marque: Optional[str] = None
    modele: Optional[str] = None
    capacite: Optional[int] = Field(default=None, ge=1, le=200)
    chauffeur_id: Optional[int] = None
    actif: Optional[bool] = None


class AffectationChauffeur(BaseModel):
    chauffeur_id: int


class ArretCree(BaseModel):
    nom: str = Field(min_length=1, max_length=150)
    adresse: Optional[str] = None
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    ordre: int = Field(default=1, ge=1)


class ArretModifie(BaseModel):
    nom: Optional[str] = Field(default=None, min_length=1, max_length=150)
    adresse: Optional[str] = None
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    ordre: Optional[int] = Field(default=None, ge=1)


class LigneCree(BaseModel):
    nom: str = Field(min_length=1, max_length=150)
    type: TypeLigne
    description: Optional[str] = None
    arrets: list[ArretCree] = []


class LigneModifie(BaseModel):
    nom: Optional[str] = Field(default=None, min_length=1, max_length=150)
    type: Optional[TypeLigne] = None
    description: Optional[str] = None
    actif: Optional[bool] = None


class InscriptionCree(BaseModel):
    eleve_id: int
    ligne_id: Optional[int] = None
    arret_id: Optional[int] = None
    annee_scolaire: str = Field(pattern=r"^\d{4}-\d{4}$")
    tarif: float = Field(default=0, ge=0)


class InscriptionModifie(BaseModel):
    ligne_id: Optional[int] = None
    arret_id: Optional[int] = None
    annee_scolaire: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{4}$")
    tarif: Optional[float] = Field(default=None, ge=0)


class PaiementCree(BaseModel):
    montant: float = Field(gt=0)
    methode: MethodePaiement
    reference: Optional[str] = Field(default=None, max_length=100)
    note: Optional[str] = None


class TrajetCree(BaseModel):
    ligne_id: int
    bus_id: int
    chauffeur_id: int
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    heure_prevue: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    type: TypeLigne


class Position(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    vitesse: Optional[float] = Field(default=None, ge=0)


class EvenementCree(BaseModel):
    eleve_id: int
    type: TypeEvenement
    arret_id: Optional[int] = None
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)


class AlerteTest(BaseModel):
    parent_id: int
    canal: CanalAlerte
    message: str = Field(min_length=1, max_length=1000)
