import json
import threading
import unittest
import urllib.error
import urllib.request

from serwer import api, baza


class TestApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = baza.polacz(":memory:")
        cls.serwer = api.utworz_serwer(cls.db, port=0)  # 0 = dowolny wolny port
        cls.adres = f"http://127.0.0.1:{cls.serwer.server_address[1]}"
        threading.Thread(target=cls.serwer.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.serwer.shutdown()
        cls.db.close()

    def zapytaj(self, metoda, sciezka, cialo=None, najemca=None):
        naglowki = {"Content-Type": "application/json"}
        if najemca is not None:
            naglowki["X-Najemca-Id"] = str(najemca)
        dane = json.dumps(cialo).encode() if cialo is not None else None
        zad = urllib.request.Request(self.adres + sciezka, data=dane, method=metoda, headers=naglowki)
        try:
            with urllib.request.urlopen(zad) as odp:
                return odp.status, json.loads(odp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_lista_sal(self):
        status, dane = self.zapytaj("GET", "/api/sale")
        self.assertEqual(status, 200)
        self.assertEqual(len(dane), 5)

    def test_rezerwacje_wymagaja_dnia(self):
        status, _ = self.zapytaj("GET", "/api/rezerwacje")
        self.assertEqual(status, 400)

    def test_nowa_rezerwacja(self):
        status, dane = self.zapytaj(
            "POST", "/api/rezerwacje",
            {"sala_id": 4, "poczatek": "2026-12-09 08:00", "koniec": "2026-12-09 09:00"},
            najemca=2,
        )
        self.assertEqual(status, 201)
        self.assertIn("id", dane)

    def test_rezerwacja_bez_najemcy(self):
        status, _ = self.zapytaj(
            "POST", "/api/rezerwacje",
            {"sala_id": 4, "poczatek": "2026-12-09 10:00", "koniec": "2026-12-09 11:00"},
        )
        self.assertEqual(status, 401)

    def test_rezerwacja_zly_format_czasu(self):
        status, dane = self.zapytaj(
            "POST", "/api/rezerwacje",
            {"sala_id": 4, "poczatek": "2026-12-09 8:00", "koniec": "2026-12-09 9:00"},
            najemca=2,
        )
        self.assertEqual(status, 400)
        self.assertIn("blad", dane)

    def test_rezerwacja_bez_sali(self):
        # Wcześniej int(None) kończyło się błędem 500.
        status, _ = self.zapytaj(
            "POST", "/api/rezerwacje",
            {"sala_id": None, "poczatek": "2026-12-09 08:00", "koniec": "2026-12-09 09:00"},
            najemca=2,
        )
        self.assertEqual(status, 400)

    def test_rezerwacja_kolizja_to_409(self):
        # Sala 2 jest zajęta 13:00–15:00 dnia 2026-12-07.
        status, _ = self.zapytaj(
            "POST", "/api/rezerwacje",
            {"sala_id": 2, "poczatek": "2026-12-07 12:00", "koniec": "2026-12-07 16:00"},
            najemca=1,
        )
        self.assertEqual(status, 409)

    def test_rownoczesne_rezerwacje_tej_samej_sali(self):
        # Przed blokadą w ok. 1/3 prób dwa równoczesne POST-y dostawały 201.
        for proba in range(5):
            dzien = f"2027-01-{proba + 1:02d}"
            cialo = {"sala_id": 3, "poczatek": f"{dzien} 09:00", "koniec": f"{dzien} 10:00"}
            bariera = threading.Barrier(8)
            statusy = []

            def wyslij():
                bariera.wait()
                statusy.append(self.zapytaj("POST", "/api/rezerwacje", cialo, najemca=1)[0])

            watki = [threading.Thread(target=wyslij) for _ in range(8)]
            for w in watki:
                w.start()
            for w in watki:
                w.join()
            with self.subTest(dzien=dzien):
                self.assertEqual(sorted(statusy), [201] + [409] * 7)

    def test_odwolanie_cudzej_rezerwacji(self):
        # Rezerwacja 3 należy do najemcy 3.
        status, dane = self.zapytaj("DELETE", "/api/rezerwacje/3", najemca=1)
        self.assertEqual(status, 403)
        self.assertIn("blad", dane)

    def test_odwolanie_wlasnej_rezerwacji(self):
        _, nowa = self.zapytaj(
            "POST", "/api/rezerwacje",
            {"sala_id": 3, "poczatek": "2026-12-10 08:00", "koniec": "2026-12-10 09:00"},
            najemca=2,
        )
        status, _ = self.zapytaj("DELETE", f"/api/rezerwacje/{nowa['id']}", najemca=2)
        self.assertEqual(status, 200)

    def test_wolne_sale(self):
        status, dane = self.zapytaj("GET", "/api/wolne-sale?dzien=2026-12-07&od=09:00&do=10:00")
        self.assertEqual(status, 200)
        self.assertEqual([s["id"] for s in dane], [2, 3, 4])
        self.assertEqual(set(dane[0]), {"id", "nazwa", "pietro", "miejsca", "czynna"})

    def test_wolne_sale_z_minimalna_liczba_miejsc(self):
        status, dane = self.zapytaj(
            "GET", "/api/wolne-sale?dzien=2026-12-07&od=09:00&do=10:00&miejsca=10"
        )
        self.assertEqual(status, 200)
        self.assertEqual([s["id"] for s in dane], [2, 4])

    def test_wolne_sale_puste_miejsca_to_brak_filtra(self):
        status, dane = self.zapytaj(
            "GET", "/api/wolne-sale?dzien=2026-12-07&od=09:00&do=10:00&miejsca="
        )
        self.assertEqual(status, 200)
        self.assertEqual([s["id"] for s in dane], [2, 3, 4])

    def test_wolne_sale_bledne_zapytania(self):
        for zapytanie in [
            "dzien=2026-12-07&od=09:00",  # brak "do"
            "od=09:00&do=10:00",  # brak dnia
            "dzien=2026-12-07&od=09:00&do=10:00&miejsca=abc",
            "dzien=2026-12-07&od=09:00&do=10:00&miejsca=-1",
            "dzien=2026-12-07&od=19:00&do=21:00",  # po zamknięciu budynku
            "dzien=2026-12-07&od=10:00&do=09:00",
            "dzien=07.12.2026&od=09:00&do=10:00",
        ]:
            with self.subTest(zapytanie=zapytanie):
                status, dane = self.zapytaj("GET", "/api/wolne-sale?" + zapytanie)
                self.assertEqual(status, 400)
                self.assertIn("blad", dane)

    def test_strona_glowna(self):
        with urllib.request.urlopen(self.adres + "/") as odp:
            self.assertIn("Rezerwacje sal", odp.read().decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
