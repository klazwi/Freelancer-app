import logging
import re
import xml.etree.ElementTree as ET
import requests
from django.conf import settings

logger = logging.getLogger(__name__)

# Kod błędu GUS BIR 1.1: "Nie znaleziono podmiotu dla podanych kryteriów wyszukiwania"
GUS_ERROR_NOT_FOUND = "4"


class GusBirService:
    TEST_URL = "https://wyszukiwarkaregontest.stat.gov.pl/wsBIR/UslugaBIRzewnPubl.svc"
    PROD_URL = "https://wyszukiwarkaregon.stat.gov.pl/wsBIR/UslugaBIRzewnPubl.svc"

    def __init__(self):
        self.url = self.TEST_URL if settings.GUS_SANDBOX else self.PROD_URL
        self.api_key = settings.GUS_API_KEY

    @staticmethod
    def validate_nip(nip: str) -> str:
        clean_nip = re.sub(r"[^0-9]", "", str(nip))
        if len(clean_nip) != 10:
            raise ValueError("Numer NIP musi składać się z dokładnie 10 cyfr.")
        weights = [6, 5, 7, 2, 3, 4, 5, 6, 7]
        checksum = sum(int(clean_nip[i]) * weights[i] for i in range(9)) % 11
        if checksum != int(clean_nip[9]):
            raise ValueError("Nieprawidłowa suma kontrolna numeru NIP.")
        return clean_nip

    def _send_soap(self, action: str, body_xml: str, sid: str = None) -> str:
        envelope = f"""<soap:Envelope xmlns:soap="http://www.w3.org/2003/05/soap-envelope"
            xmlns:ns="http://CIS/BIR/PUBL/2014/07"
            xmlns:dat="http://CIS/BIR/PUBL/2014/07/DataContract">
            <soap:Header xmlns:wsa="http://www.w3.org/2005/08/addressing">
                <wsa:Action>{action}</wsa:Action>
                <wsa:To>{self.url}</wsa:To>
            </soap:Header>
            <soap:Body>{body_xml}</soap:Body>
        </soap:Envelope>"""

        headers = {"Content-Type": "application/soap+xml; charset=utf-8"}
        if sid:
            headers["sid"] = sid

        response = requests.post(self.url, data=envelope.encode("utf-8"), headers=headers, timeout=10)
        response.raise_for_status()
        return response.text

    def fetch_by_nip(self, nip: str) -> dict:
        clean_nip = self.validate_nip(nip)

        # 1. Logowanie do GUS (pobranie identyfikatora sesji SID)
        login_xml = f"<ns:Zaloguj><ns:pKluczUzytkownika>{self.api_key}</ns:pKluczUzytkownika></ns:Zaloguj>"
        login_resp = self._send_soap("http://CIS/BIR/PUBL/2014/07/IUslugaBIRzewnPubl/Zaloguj", login_xml)
        sid_match = re.search(r"<ZalogujResult>(.*?)</ZalogujResult>", login_resp)
        if not sid_match or not sid_match.group(1):
            raise RuntimeError("Błąd logowania do GUS BIR 1.1 – pusty identyfikator sesji (SID).")
        sid = sid_match.group(1)

        try:
            # 2. Wyszukanie podmiotu po NIP
            search_xml = f"""<ns:DaneSzukajPodmioty>
                <ns:pParametryWyszukiwania>
                    <dat:Nip>{clean_nip}</dat:Nip>
                </ns:pParametryWyszukiwania>
            </ns:DaneSzukajPodmioty>"""
            search_resp = self._send_soap(
                "http://CIS/BIR/PUBL/2014/07/IUslugaBIRzewnPubl/DaneSzukajPodmioty",
                search_xml,
                sid=sid,
            )

            result_match = re.search(
                r"<DaneSzukajPodmiotyResult>(.*?)</DaneSzukajPodmiotyResult>",
                search_resp,
                re.DOTALL,
            )
            if not result_match or not result_match.group(1).strip():
                raise LookupError(f"Nie znaleziono podmiotu o NIP {clean_nip} w bazie GUS.")

            # Oddekodowanie encji XML zwróconych wewnątrz wyniku SOAP
            raw_inner_xml = (
                result_match.group(1)
                .replace("&lt;", "<")
                .replace("&gt;", ">")
                .replace("&amp;", "&")
                .replace("&#xD;", "")
            )
            root = ET.fromstring(raw_inner_xml)
            dane = root.find("dane")
            if dane is None:
                raise LookupError(f"Brak danych dla NIP {clean_nip}.")

            def get_text(tag):
                el = dane.find(tag)
                return el.text.strip() if el is not None and el.text else ""

            # Gdy GUS nie zwraca podmiotu, odpowiada blokiem <dane> z kodem błędu
            # (np. ErrorCode 4 – nie znaleziono podmiotu dla podanego NIP) zamiast pustego wyniku.
            error_code = get_text("ErrorCode")
            if error_code == GUS_ERROR_NOT_FOUND:
                raise LookupError(f"Nie znaleziono podmiotu o NIP {clean_nip} w bazie GUS.")
            if error_code:
                logger.warning(
                    "GUS BIR 1.1 zwrócił błąd %s dla NIP %s: %s",
                    error_code, clean_nip, get_text("ErrorMessagePl"),
                )
                raise RuntimeError(f"GUS BIR 1.1 zwrócił błąd {error_code}.")
            # Zabezpieczenie: odpowiedź bez nazwy firmy nie nadaje się do uzupełnienia formularza
            if not get_text("Nazwa"):
                raise LookupError(f"Nie znaleziono podmiotu o NIP {clean_nip} w bazie GUS.")

            return {
                "nip": get_text("Nip") or clean_nip,
                "regon": get_text("Regon"),
                "name": get_text("Nazwa"),
                "province": get_text("Wojewodztwo"),
                "city": get_text("Miejscowosc"),
                "postal_code": get_text("KodPocztowy"),
                "street": get_text("Ulica"),
                "building_number": get_text("NrNieruchomosci"),
                "apartment_number": get_text("NrLokalu"),
            }
        finally:
            # 3. Wylogowanie sesji z GUS
            logout_xml = f"<ns:Wyloguj><ns:pIdentyfikatorSesji>{sid}</ns:pIdentyfikatorSesji></ns:Wyloguj>"
            try:
                self._send_soap("http://CIS/BIR/PUBL/2014/07/IUslugaBIRzewnPubl/Wyloguj", logout_xml, sid=sid)
            except Exception:
                logger.exception("Błąd wylogowania z GUS BIR 1.1 (SID: %s).", sid)