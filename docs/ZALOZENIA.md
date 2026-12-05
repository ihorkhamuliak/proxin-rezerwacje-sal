# Założenia

Rejestr decyzji. Nowa decyzja na dół, z datą.

1. **Budynek jest otwarty 7:00–20:00.** Rezerwacje tylko w tych godzinach, w obrębie jednego dnia.
2. **Sala wyłączona z użytku (`czynna = 0`, np. remont) nie jest dostępna.** Nie da się jej
   zarezerwować i nie pokazujemy jej jako wolnej. Na liście sal widać ją jako „wyłączona”.
3. **Rezerwacje mogą stykać się końcami.** Spotkanie 9:00–10:00 i 10:00–11:00 w tej samej sali to nie kolizja.
4. **Najemca widzi wszystkie rezerwacje w budynku**, ale odwołać może tylko swoje.
5. **Logowanie jest poza zakresem tej wersji.** Najemcę wskazuje nagłówek `X-Najemca-Id`.
6. **Czas zapisujemy jako tekst `RRRR-MM-DD GG:MM`** (czas lokalny), bez stref czasowych.
7. **2026-12-05 — Format czasu jest ścisły, z zerami wiodącymi.** `8:00` albo `2026-12-7` to błąd
   (400), a nie coś do poprawiania po cichu: czas porównujemy jako tekst, a `'8:00' > '10:00'`.
8. **2026-12-05 — Wyszukiwanie wolnych sal** (`GET /api/wolne-sale?dzien=&od=&do=&miejsca=`).
   Sala jest wolna, gdy jest czynna, ma co najmniej `miejsca` miejsc i żadna rezerwacja nie nachodzi
   na przedział od–do. Obowiązują te same reguły co przy rezerwacji (pkt 1, 2, 3, 7) i ta sama
   funkcja `koliduje()`, żeby wynik wyszukiwania zawsze zgadzał się z tym, co da się zarezerwować.
9. **2026-12-05 — Kody błędów API:** 400 błędne dane, 401 brak najemcy, 403 cudza rezerwacja,
   404 nie ma takiej rezerwacji lub adresu, 409 sala zajęta, wyłączona albo nieistniejąca.
10. **2026-12-05 — Jedno połączenie z bazą + blokada w serwerze.** Serwer jest wielowątkowy, więc
    wywołania logiki idą przez jedną blokadę (sprawdzenie kolizji i zapis muszą być atomowe).
    Przy jednym budynku ruch jest mały, więc to wystarczy. Przy większym ruchu: połączenie na wątek
    i `BEGIN IMMEDIATE`.

## Odrzucone

- PostgreSQL zamiast SQLite: przy jednym budynku zbędne.
- React na stronie: za mała strona, żeby to się opłacało.
