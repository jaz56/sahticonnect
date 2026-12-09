"""Client SOAP 1.1 du dossier CNAM (POST /api/cnam/ws via la gateway), contract-first sur dossier-cnam.xsd.

Enveloppes écrites à la main (namespace http://sahticonnect.tn/cnam, couple xxxRequest/xxxResponse), valeurs
échappées ; réponses lues avec ElementTree (pas de DTD ni d'entité externe résolue). Une SOAP Fault (du service,
ou de la gateway : 401, 403, 503) devient une ErreurService avec le code métier de ``<detail>``.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

from .gateway import ErreurService, Gateway, Mesures

NS_CNAM = "http://sahticonnect.tn/cnam"
NS_SOAP = "http://schemas.xmlsoap.org/soap/envelope/"
#: Éléments répétables du XSD (maxOccurs="unbounded") : toujours lus comme des listes
LISTES = {"entrees", "actes", "lignes"}


def element(nom: str, valeur: object) -> str:
    """``<cnam:nom>valeur</cnam:nom>``, valeur échappée ; rien si la valeur est absente."""
    if valeur is None:
        return ""
    return f"<cnam:{nom}>{escape(str(valeur))}</cnam:{nom}>"


def bloc(nom: str, contenu_xml: str) -> str:
    """``<cnam:nom>…</cnam:nom>`` autour d'un contenu XML déjà construit (et donc déjà échappé)."""
    return f"<cnam:{nom}>{contenu_xml}</cnam:{nom}>"


def acte(lettre_cle: str, coefficient: float, libelle: str | None = None) -> str:
    return element("lettreCle", lettre_cle) + element("coefficient", _nombre(coefficient)) + element("libelle", libelle)


def _nombre(valeur: float) -> str:
    return str(int(valeur)) if float(valeur).is_integer() else str(valeur)


def enveloppe(operation: str, contenu: str) -> str:
    return (f'<soapenv:Envelope xmlns:soapenv="{NS_SOAP}" xmlns:cnam="{NS_CNAM}">'
            f"<soapenv:Header/><soapenv:Body><cnam:{operation}Request>{contenu}</cnam:{operation}Request>"
            "</soapenv:Body></soapenv:Envelope>")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def en_dict(e: ET.Element) -> object:
    """Élément XML → dict (enfants), liste (éléments répétables) ou texte (feuille)."""
    enfants = list(e)
    if not enfants:
        return (e.text or "").strip()
    resultat: dict[str, object] = {}
    for enfant in enfants:
        nom = _local(enfant.tag)
        valeur = en_dict(enfant)
        if nom in LISTES:
            resultat.setdefault(nom, []).append(valeur)
        else:
            resultat[nom] = valeur
    return resultat


class ClientSoap:
    service = "dossier-cnam"

    def __init__(self, gateway: Gateway, jeton: str, mesures: Mesures) -> None:
        self._gateway = gateway
        self._jeton = jeton
        self._mesures = mesures

    async def appeler(self, operation: str, contenu: str) -> dict:
        reponse = await self._gateway.envoyer("POST", "/api/cnam/ws", self._jeton, self._mesures,
                                              contenu=enveloppe(operation, contenu),
                                              entetes={"Content-Type": "text/xml; charset=utf-8"})
        try:
            racine = ET.fromstring(reponse.content)
        except ET.ParseError:
            code = "SERVICE_INDISPONIBLE" if reponse.status_code >= 500 else f"HTTP_{reponse.status_code}"
            self._mesures.codes.append(code)
            raise ErreurService(reponse.status_code, code, f"Réponse HTTP {reponse.status_code} sans enveloppe SOAP") from None
        fault = racine.find(f".//{{{NS_SOAP}}}Fault")
        if fault is not None:
            erreur = self._fault(fault, reponse.status_code)
            self._mesures.codes.append(erreur.code)
            raise erreur
        corps = racine.find(f".//{{{NS_CNAM}}}{operation}Response")
        if corps is None:
            raise ErreurService(reponse.status_code, "REPONSE_SOAP_INVALIDE", f"Réponse {operation}Response absente")
        resultat = en_dict(corps)
        return resultat if isinstance(resultat, dict) else {}

    @staticmethod
    def _fault(fault: ET.Element, statut: int) -> ErreurService:
        faultstring = (fault.findtext("faultstring") or "").strip()
        detail = fault.find("detail")
        code = None
        if detail is not None and len(detail):
            premier = detail[0]
            code = next(((e.text or "").strip() for e in premier if _local(e.tag) == "code"), None)
        if not code:
            faultcode = (fault.findtext("faultcode") or "").split(":")[-1]
            code = "SOAP_FAULT_" + (faultcode.upper() or "INCONNU")
        return ErreurService(statut, code, faultstring or "SOAP Fault")
