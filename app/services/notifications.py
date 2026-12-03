import base64
import json
import smtplib
import urllib.request
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

from ..config import settings


def _maintenant() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


class FournisseurCourriel:
    def envoyer(self, destinataire: str, sujet: str, corps: str) -> None:
        raise NotImplementedError


class FournisseurSms:
    def envoyer(self, destinataire: str, message: str) -> None:
        raise NotImplementedError


class CourrielJournal(FournisseurCourriel):
    """Mode par défaut : écrit les courriels dans le fichier de journal (utile en développement/test)."""

    def envoyer(self, destinataire: str, sujet: str, corps: str) -> None:
        ligne = f"[{_maintenant()}] EMAIL -> {destinataire} | {sujet}\n{corps}\n{'-' * 60}\n"
        Path(settings.log_notifications_path).parent.mkdir(parents=True, exist_ok=True)
        with open(settings.log_notifications_path, "a", encoding="utf-8") as f:
            f.write(ligne)


class CourrielSmtp(FournisseurCourriel):
    def envoyer(self, destinataire: str, sujet: str, corps: str) -> None:
        msg = EmailMessage()
        msg["From"] = settings.email_expediteur
        msg["To"] = destinataire
        msg["Subject"] = sujet
        msg.set_content(corps)
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
            if settings.smtp_tls:
                smtp.starttls()
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(msg)


class SmsJournal(FournisseurSms):
    def envoyer(self, destinataire: str, message: str) -> None:
        ligne = f"[{_maintenant()}] SMS -> {destinataire} | {message}\n{'-' * 60}\n"
        Path(settings.log_notifications_path).parent.mkdir(parents=True, exist_ok=True)
        with open(settings.log_notifications_path, "a", encoding="utf-8") as f:
            f.write(ligne)


class SmsTwilio(FournisseurSms):
    def envoyer(self, destinataire: str, message: str) -> None:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Messages.json"
        donnees = f"From={settings.twilio_from}&To={destinataire}&Body={message}".encode("utf-8")
        req = urllib.request.Request(url, data=donnees, method="POST")
        jeton = base64.b64encode(f"{settings.twilio_account_sid}:{settings.twilio_auth_token}".encode()).decode()
        req.add_header("Authorization", f"Basic {jeton}")
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
        with urllib.request.urlopen(req, timeout=20) as reponse:
            if reponse.status >= 300:
                raise RuntimeError(f"Twilio a répondu {reponse.status}")


class SmsWebhook(FournisseurSms):
    def envoyer(self, destinataire: str, message: str) -> None:
        charge = json.dumps({"to": destinataire, "message": message}).encode("utf-8")
        req = urllib.request.Request(settings.sms_webhook_url, data=charge, method="POST")
        req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=20) as reponse:
            if reponse.status >= 300:
                raise RuntimeError(f"Webhook SMS a répondu {reponse.status}")


def fabriquer_fournisseur_courriel() -> FournisseurCourriel:
    if settings.smtp_host:
        return CourrielSmtp()
    return CourrielJournal()


def fabriquer_fournisseur_sms() -> FournisseurSms:
    if settings.sms_provider == "twilio" and settings.twilio_account_sid and settings.twilio_auth_token:
        return SmsTwilio()
    if settings.sms_provider == "webhook" and settings.sms_webhook_url:
        return SmsWebhook()
    return SmsJournal()


class ServiceNotifications:
    """Crée une alerte par canal choisi par le parent, tente l'envoi, et trace le résultat."""

    def __init__(self) -> None:
        self.courriel = fabriquer_fournisseur_courriel()
        self.sms = fabriquer_fournisseur_sms()

    def notifier_parent(self, conn, parent: dict, eleve: dict | None, trajet: dict | None, type_alerte: str, message: str) -> list[dict]:
        alertes = []
        canaux = []
        if parent.get("notif_email"):
            canaux.append("email")
        if parent.get("notif_sms"):
            canaux.append("sms")
        for canal in canaux:
            cur = conn.execute(
                """INSERT INTO alertes (parent_id, eleve_id, trajet_id, canal, type, message, statut)
                   VALUES (?, ?, ?, ?, ?, ?, 'en_attente')""",
                (parent["id"], eleve["id"] if eleve else None, trajet["id"] if trajet else None, canal, type_alerte, message),
            )
            alerte_id = cur.lastrowid
            statut, erreur, envoyee_le = "envoyee", None, _maintenant()
            try:
                if canal == "email":
                    self.courriel.envoyer(parent["email"], f"[Transport scolaire] {type_alerte}", message)
                else:
                    self.sms.envoyer(parent["telephone"], message)
            except Exception as exc:  # échec d'envoi tracé, jamais bloquant
                statut, erreur, envoyee_le = "echec", str(exc)[:500], None
            conn.execute(
                "UPDATE alertes SET statut = ?, erreur = ?, envoyee_le = ? WHERE id = ?",
                (statut, erreur, envoyee_le, alerte_id),
            )
            alerte = {
                "id": alerte_id,
                "parent_id": parent["id"],
                "eleve_id": eleve["id"] if eleve else None,
                "trajet_id": trajet["id"] if trajet else None,
                "canal": canal,
                "type": type_alerte,
                "message": message,
                "statut": statut,
                "erreur": erreur,
                "envoyee_le": envoyee_le,
            }
            alertes.append(alerte)
        conn.commit()
        return alertes

    def envoyer_test(self, conn, parent: dict, canal: str, message: str) -> dict:
        return self.notifier_parent(conn, parent, None, None, "test", message)[0]


_service: ServiceNotifications | None = None


def get_service_notifications() -> ServiceNotifications:
    global _service
    if _service is None:
        _service = ServiceNotifications()
    return _service
