"""Logika rezerwacji sal. Bez HTTP, same operacje na bazie."""

import sqlite3
from datetime import datetime

FORMAT_CZASU = "%Y-%m-%d %H:%M"
GODZINA_OTWARCIA = "07:00"
GODZINA_ZAMKNIECIA = "20:00"


class BladRezerwacji(Exception):
    pass


class BrakUprawnien(BladRezerwacji):
    """Najemca próbuje zmienić coś, co nie należy do niego."""


class BledneDane(BladRezerwacji):
    """Zapytanie jest niepoprawne (format, godziny budynku), niezależnie od stanu bazy."""


def _odczytaj_czas(tekst: str) -> datetime:
    """Ścisły format RRRR-MM-DD GG:MM, z zerami wiodącymi.

    strptime przyjmuje też '8:00' i '2026-12-7', a czas porównujemy jako tekst
    (ZALOZENIA.md, pkt 6), więc taki zapis zepsułby porównania i wyszukiwanie po dniu.
    """
    try:
        wynik = datetime.strptime(tekst, FORMAT_CZASU)
    except (TypeError, ValueError):
        wynik = None
    if wynik is None or wynik.strftime(FORMAT_CZASU) != tekst:
        raise BledneDane("Czas podaj w formacie RRRR-MM-DD GG:MM")
    return wynik


def sprawdz_czas(poczatek: str, koniec: str) -> None:
    p = _odczytaj_czas(poczatek)
    k = _odczytaj_czas(koniec)
    if k <= p:
        raise BledneDane("Koniec musi być później niż początek")
    if p.date() != k.date():
        raise BledneDane("Rezerwacja musi zaczynać się i kończyć tego samego dnia")
    if poczatek[11:] < GODZINA_OTWARCIA or koniec[11:] > GODZINA_ZAMKNIECIA:
        raise BledneDane(f"Budynek jest otwarty {GODZINA_OTWARCIA}–{GODZINA_ZAMKNIECIA}")


def koliduje(poczatek_a: str, koniec_a: str, poczatek_b: str, koniec_b: str) -> bool:
    """Czy dwa przedziały czasu na siebie nachodzą.

    Przedziały są lewostronnie domknięte [poczatek, koniec), więc stykanie się końcami
    (9:00–10:00 i 10:00–11:00) nie jest kolizją (ZALOZENIA.md, pkt 3).
    """
    return poczatek_a < koniec_b and poczatek_b < koniec_a


def lista_sal(polaczenie: sqlite3.Connection) -> list[dict]:
    wiersze = polaczenie.execute("SELECT * FROM sale ORDER BY pietro, nazwa").fetchall()
    return [dict(w) for w in wiersze]


def lista_najemcow(polaczenie: sqlite3.Connection) -> list[dict]:
    wiersze = polaczenie.execute("SELECT * FROM najemcy ORDER BY nazwa").fetchall()
    return [dict(w) for w in wiersze]


def rezerwacje_dnia(polaczenie: sqlite3.Connection, dzien: str) -> list[dict]:
    wiersze = polaczenie.execute(
        """
        SELECT r.id, r.sala_id, s.nazwa AS sala, r.najemca_id, n.nazwa AS najemca,
               r.poczatek, r.koniec
        FROM rezerwacje r
        JOIN sale s ON s.id = r.sala_id
        JOIN najemcy n ON n.id = r.najemca_id
        WHERE substr(r.poczatek, 1, 10) = ?
        ORDER BY r.poczatek, s.nazwa
        """,
        (dzien,),
    ).fetchall()
    return [dict(w) for w in wiersze]


def wolne_sale(
    polaczenie: sqlite3.Connection, dzien: str, od: str, do: str, miejsca: int | None = None
) -> list[dict]:
    """Sale, które można zarezerwować dnia `dzien` w godzinach od–do.

    Te same reguły co przy rezerwacji: godziny budynku i ścisły format (pkt 1, 6),
    sala wyłączona z użytku nigdy nie jest wolna (pkt 2), stykanie się końcami
    z inną rezerwacją nie jest kolizją (pkt 3). `miejsca` = minimalna liczba miejsc.
    """
    poczatek, koniec = f"{dzien} {od}", f"{dzien} {do}"
    sprawdz_czas(poczatek, koniec)
    if miejsca is not None and miejsca < 1:
        raise BledneDane("Minimalna liczba miejsc musi być dodatnia")

    sale = polaczenie.execute(
        "SELECT * FROM sale WHERE czynna = 1 AND miejsca >= ? ORDER BY pietro, nazwa",
        (miejsca or 0,),
    ).fetchall()
    zajete = {
        r["sala_id"]
        for r in polaczenie.execute(
            "SELECT sala_id, poczatek, koniec FROM rezerwacje WHERE substr(poczatek, 1, 10) = ?",
            (dzien,),
        )
        if koliduje(poczatek, koniec, r["poczatek"], r["koniec"])
    }
    return [dict(s) for s in sale if s["id"] not in zajete]


def zarezerwuj(
    polaczenie: sqlite3.Connection, najemca_id: int, sala_id: int, poczatek: str, koniec: str
) -> int:
    sprawdz_czas(poczatek, koniec)

    sala = polaczenie.execute("SELECT * FROM sale WHERE id = ?", (sala_id,)).fetchone()
    if sala is None:
        raise BladRezerwacji(f"Nie ma sali o id {sala_id}")
    if not sala["czynna"]:
        raise BladRezerwacji(f"Sala {sala['nazwa']} jest wyłączona z użytku")

    istniejace = polaczenie.execute(
        "SELECT poczatek, koniec FROM rezerwacje WHERE sala_id = ?", (sala_id,)
    ).fetchall()
    for r in istniejace:
        if koliduje(poczatek, koniec, r["poczatek"], r["koniec"]):
            raise BladRezerwacji("Sala jest w tym czasie zajęta")

    kursor = polaczenie.execute(
        "INSERT INTO rezerwacje (sala_id, najemca_id, poczatek, koniec) VALUES (?, ?, ?, ?)",
        (sala_id, najemca_id, poczatek, koniec),
    )
    polaczenie.commit()
    return kursor.lastrowid


def odwolaj(polaczenie: sqlite3.Connection, najemca_id: int, rezerwacja_id: int) -> None:
    """Najemca odwołuje swoją rezerwację. Cudzej odwołać nie może (ZALOZENIA.md, pkt 4)."""
    rezerwacja = polaczenie.execute(
        "SELECT najemca_id FROM rezerwacje WHERE id = ?", (rezerwacja_id,)
    ).fetchone()
    if rezerwacja is None:
        raise BladRezerwacji(f"Nie ma rezerwacji o id {rezerwacja_id}")
    if rezerwacja["najemca_id"] != najemca_id:
        raise BrakUprawnien("Możesz odwołać tylko swoją rezerwację")
    polaczenie.execute(
        "DELETE FROM rezerwacje WHERE id = ? AND najemca_id = ?", (rezerwacja_id, najemca_id)
    )
    polaczenie.commit()
