import unittest

from serwer import baza, rezerwacje


class TestRezerwacje(unittest.TestCase):
    def setUp(self):
        self.db = baza.polacz(":memory:")

    def tearDown(self):
        self.db.close()

    def test_lista_sal(self):
        self.assertEqual(len(rezerwacje.lista_sal(self.db)), 5)

    def test_rezerwacje_dnia(self):
        wiersze = rezerwacje.rezerwacje_dnia(self.db, "2026-12-07")
        self.assertEqual([r["id"] for r in wiersze], [1, 2, 3])

    def test_zarezerwuj_wolny_termin(self):
        nowe_id = rezerwacje.zarezerwuj(self.db, 3, 3, "2026-12-07 12:00", "2026-12-07 13:00")
        self.assertIsNotNone(nowe_id)

    def test_rezerwacja_tuz_po_innej(self):
        # Sala 1 jest zajęta 9:00–10:00, od 10:00 można rezerwować.
        rezerwacje.zarezerwuj(self.db, 3, 1, "2026-12-07 10:00", "2026-12-07 10:30")

    def test_nie_mozna_zarezerwowac_tego_samego_terminu(self):
        with self.assertRaises(rezerwacje.BladRezerwacji):
            rezerwacje.zarezerwuj(self.db, 3, 1, "2026-12-07 09:00", "2026-12-07 10:00")

    def test_nie_mozna_zaczac_w_trakcie_innej(self):
        with self.assertRaises(rezerwacje.BladRezerwacji):
            rezerwacje.zarezerwuj(self.db, 3, 1, "2026-12-07 09:30", "2026-12-07 10:15")

    def test_nie_mozna_objac_innej_rezerwacji(self):
        # Sala 1 jest zajęta 9:00–10:00; 8:00–11:00 obejmuje ją w całości.
        with self.assertRaises(rezerwacje.BladRezerwacji):
            rezerwacje.zarezerwuj(self.db, 3, 1, "2026-12-07 08:00", "2026-12-07 11:00")

    def test_nie_mozna_skonczyc_w_trakcie_innej(self):
        with self.assertRaises(rezerwacje.BladRezerwacji):
            rezerwacje.zarezerwuj(self.db, 3, 1, "2026-12-07 08:30", "2026-12-07 09:30")

    def test_rezerwacja_tuz_przed_inna(self):
        # Kończy się dokładnie, gdy zaczyna się inna (9:00) — to nie kolizja.
        rezerwacje.zarezerwuj(self.db, 3, 1, "2026-12-07 08:00", "2026-12-07 09:00")

    def test_koniec_przed_poczatkiem(self):
        with self.assertRaises(rezerwacje.BladRezerwacji):
            rezerwacje.zarezerwuj(self.db, 3, 3, "2026-12-07 13:00", "2026-12-07 12:00")

    def test_poza_godzinami_budynku(self):
        with self.assertRaises(rezerwacje.BladRezerwacji):
            rezerwacje.zarezerwuj(self.db, 3, 3, "2026-12-07 19:30", "2026-12-07 20:30")

    def test_przed_otwarciem_budynku(self):
        with self.assertRaises(rezerwacje.BledneDane):
            rezerwacje.zarezerwuj(self.db, 3, 3, "2026-12-07 06:30", "2026-12-07 07:30")

    def test_caly_dzien_pracy_budynku(self):
        rezerwacje.zarezerwuj(self.db, 3, 3, "2026-12-07 07:00", "2026-12-07 20:00")

    def test_czas_bez_zera_wiodacego(self):
        # '8:00' jako tekst jest "większe" niż '10:00' — taki zapis psułby porównania.
        for poczatek, koniec in [
            ("2026-12-07 8:00", "2026-12-07 10:00"),
            ("2026-12-7 08:00", "2026-12-7 10:00"),
        ]:
            with self.subTest(poczatek=poczatek):
                with self.assertRaises(rezerwacje.BledneDane):
                    rezerwacje.zarezerwuj(self.db, 3, 3, poczatek, koniec)

    def test_sala_wylaczona(self):
        with self.assertRaises(rezerwacje.BladRezerwacji):
            rezerwacje.zarezerwuj(self.db, 3, 5, "2026-12-07 12:00", "2026-12-07 13:00")

    def test_nieistniejaca_sala(self):
        with self.assertRaises(rezerwacje.BladRezerwacji):
            rezerwacje.zarezerwuj(self.db, 3, 99, "2026-12-07 12:00", "2026-12-07 13:00")

    def test_odwolanie_wlasnej_rezerwacji(self):
        rezerwacje.odwolaj(self.db, 1, 1)
        wiersze = rezerwacje.rezerwacje_dnia(self.db, "2026-12-07")
        self.assertNotIn(1, [r["id"] for r in wiersze])

    def test_nie_mozna_odwolac_cudzej_rezerwacji(self):
        # Rezerwacja 1 należy do najemcy 1.
        with self.assertRaises(rezerwacje.BrakUprawnien):
            rezerwacje.odwolaj(self.db, 3, 1)
        wiersze = rezerwacje.rezerwacje_dnia(self.db, "2026-12-07")
        self.assertIn(1, [r["id"] for r in wiersze])

    def test_odwolanie_nieistniejacej_rezerwacji(self):
        with self.assertRaises(rezerwacje.BladRezerwacji):
            rezerwacje.odwolaj(self.db, 1, 999)


if __name__ == "__main__":
    unittest.main()
