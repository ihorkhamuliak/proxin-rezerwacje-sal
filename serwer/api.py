"""Serwer HTTP: API w JSON pod /api/... i pliki strony z katalogu static/.

Logowania nie ma (patrz docs/ZALOZENIA.md). Najemcę wskazuje nagłówek X-Najemca-Id,
który strona wysyła na podstawie wyboru z listy.
"""

import json
import sqlite3
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from serwer import rezerwacje

KATALOG_STRONY = Path(__file__).resolve().parent.parent / "static"


class Obsluga(SimpleHTTPRequestHandler):
    polaczenie: sqlite3.Connection  # ustawiane w utworz_serwer()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(KATALOG_STRONY), **kwargs)

    # --- pomocnicze ---

    def _json(self, status: int, dane) -> None:
        tresc = json.dumps(dane, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(tresc)))
        self.end_headers()
        self.wfile.write(tresc)

    def _blad(self, status: int, komunikat: str) -> None:
        self._json(status, {"blad": komunikat})

    def _cialo(self) -> dict:
        dlugosc = int(self.headers.get("Content-Length", 0))
        if dlugosc == 0:
            return {}
        return json.loads(self.rfile.read(dlugosc))

    def _najemca(self) -> int | None:
        wartosc = self.headers.get("X-Najemca-Id")
        return int(wartosc) if wartosc and wartosc.isdigit() else None

    # --- trasy ---

    def do_GET(self):
        adres = urlparse(self.path)
        parametry = parse_qs(adres.query)

        if adres.path == "/api/sale":
            return self._json(200, rezerwacje.lista_sal(self.polaczenie))
        if adres.path == "/api/najemcy":
            return self._json(200, rezerwacje.lista_najemcow(self.polaczenie))
        if adres.path == "/api/rezerwacje":
            dzien = parametry.get("dzien", [""])[0]
            if not dzien:
                return self._blad(400, "Brak parametru dzien")
            return self._json(200, rezerwacje.rezerwacje_dnia(self.polaczenie, dzien))
        if adres.path.startswith("/api/"):
            return self._blad(404, "Nie ma takiego adresu")

        return super().do_GET()  # pliki strony

    def do_POST(self):
        if urlparse(self.path).path != "/api/rezerwacje":
            return self._blad(404, "Nie ma takiego adresu")
        najemca_id = self._najemca()
        if najemca_id is None:
            return self._blad(401, "Brak nagłówka X-Najemca-Id")
        try:
            dane = self._cialo()
            nowe_id = rezerwacje.zarezerwuj(
                self.polaczenie, najemca_id, int(dane["sala_id"]), dane["poczatek"], dane["koniec"]
            )
        except rezerwacje.BledneDane as e:
            return self._blad(400, str(e))
        except (KeyError, ValueError, TypeError):
            # TypeError: np. "sala_id": null albo ciało, które nie jest obiektem JSON
            return self._blad(400, "Wymagane pola: sala_id, poczatek, koniec")
        except rezerwacje.BladRezerwacji as e:
            return self._blad(409, str(e))
        return self._json(201, {"id": nowe_id})

    def do_DELETE(self):
        sciezka = urlparse(self.path).path
        if not sciezka.startswith("/api/rezerwacje/"):
            return self._blad(404, "Nie ma takiego adresu")
        najemca_id = self._najemca()
        if najemca_id is None:
            return self._blad(401, "Brak nagłówka X-Najemca-Id")
        try:
            rezerwacja_id = int(sciezka.rsplit("/", 1)[1])
            rezerwacje.odwolaj(self.polaczenie, najemca_id, rezerwacja_id)
        except ValueError:
            return self._blad(400, "Zły numer rezerwacji")
        except rezerwacje.BrakUprawnien as e:
            return self._blad(403, str(e))
        except rezerwacje.BladRezerwacji as e:
            return self._blad(404, str(e))
        return self._json(200, {"ok": True})

    def log_message(self, format, *args):
        pass  # bez zaśmiecania terminala


def utworz_serwer(polaczenie: sqlite3.Connection, port: int = 8000) -> ThreadingHTTPServer:
    Obsluga.polaczenie = polaczenie
    return ThreadingHTTPServer(("127.0.0.1", port), Obsluga)
