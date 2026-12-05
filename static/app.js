// Strona rezerwacji: pobiera dane z /api/... i odświeża tabele.

const $ = (sel) => document.querySelector(sel);

// Dane z API wstawiamy przez innerHTML, więc tekst trzeba escapować
// (nazwa najemcy typu <img onerror=...> wykonałaby się jako kod).
const escapuj = (tekst) =>
  String(tekst).replace(/[&<>"']/g, (z) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[z]);

function najemcaId() {
  return $("#najemca").value;
}

async function api(metoda, adres, cialo) {
  const odp = await fetch(adres, {
    method: metoda,
    headers: { "Content-Type": "application/json", "X-Najemca-Id": najemcaId() },
    body: cialo ? JSON.stringify(cialo) : undefined,
  });
  const dane = await odp.json();
  if (!odp.ok) throw new Error(dane.blad || "Błąd serwera");
  return dane;
}

function pokazKomunikat(tekst, czyBlad = false) {
  const el = $("#komunikat");
  el.textContent = tekst;
  el.className = czyBlad ? "blad" : "";
}

async function wczytajNajemcow() {
  const najemcy = await api("GET", "/api/najemcy");
  $("#najemca").innerHTML = najemcy
    .map((n) => `<option value="${escapuj(n.id)}">${escapuj(n.nazwa)}</option>`)
    .join("");
}

async function wczytajSale() {
  const sale = await api("GET", "/api/sale");
  $("#sale tbody").innerHTML = sale
    .map(
      (s) => `<tr class="${s.czynna ? "" : "nieczynna"}">
        <td>${escapuj(s.nazwa)}</td><td>${escapuj(s.pietro)}</td><td>${escapuj(s.miejsca)}</td>
        <td>${s.czynna ? "czynna" : "wyłączona"}</td></tr>`
    )
    .join("");
  $("#sala-wybor").innerHTML = sale
    .filter((s) => s.czynna)
    .map((s) => `<option value="${escapuj(s.id)}">${escapuj(s.nazwa)} (${escapuj(s.miejsca)} os.)</option>`)
    .join("");
}

async function wczytajRezerwacje() {
  const dzien = $("#dzien").value;
  const lista = await api("GET", `/api/rezerwacje?dzien=${encodeURIComponent(dzien)}`);
  if (lista.length === 0) {
    $("#rezerwacje tbody").innerHTML = `<tr><td colspan="4">Brak rezerwacji</td></tr>`;
    return;
  }
  $("#rezerwacje tbody").innerHTML = lista
    .map(
      (r) => `<tr>
        <td>${escapuj(r.poczatek.slice(11))}–${escapuj(r.koniec.slice(11))}</td>
        <td>${escapuj(r.sala)}</td><td>${escapuj(r.najemca)}</td>
        <td>${String(r.najemca_id) === najemcaId()
          ? `<button class="odwolaj" data-id="${escapuj(r.id)}">Odwołaj</button>` : ""}</td></tr>`
    )
    .join("");
}

$("#rezerwacje").addEventListener("click", async (e) => {
  const id = e.target.dataset.id;
  if (!id) return;
  try {
    await api("DELETE", `/api/rezerwacje/${id}`);
    pokazKomunikat("Rezerwacja odwołana");
    wczytajRezerwacje();
  } catch (err) {
    pokazKomunikat(err.message, true);
  }
});

$("#nowa").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  const dzien = $("#dzien").value;
  try {
    const wynik = await api("POST", "/api/rezerwacje", {
      sala_id: f.get("sala_id"),
      poczatek: `${dzien} ${f.get("od")}`,
      koniec: `${dzien} ${f.get("do")}`,
    });
    pokazKomunikat(`Zarezerwowano, numer ${wynik.id}`);
    wczytajRezerwacje();
  } catch (err) {
    pokazKomunikat(err.message, true);
  }
});

// --- wolne sale ---

let ostatnieSzukanie = null; // {dzien, od, do, miejsca} — do ponownego sprawdzenia i rezerwacji

function pokazWolneKomunikat(tekst, czyBlad = false) {
  const el = $("#wolne-komunikat");
  el.textContent = tekst;
  el.className = czyBlad ? "blad" : "";
}

async function szukajWolnych() {
  const p = new URLSearchParams(ostatnieSzukanie);
  if (!ostatnieSzukanie.miejsca) p.delete("miejsca");
  const tabela = $("#wolne");
  try {
    const sale = await api("GET", `/api/wolne-sale?${p}`);
    tabela.hidden = sale.length === 0;
    tabela.querySelector("tbody").innerHTML = sale
      .map(
        (s) => `<tr><td>${escapuj(s.nazwa)}</td><td>${escapuj(s.pietro)}</td><td>${escapuj(s.miejsca)}</td>
          <td><button class="zarezerwuj" data-id="${escapuj(s.id)}">Zarezerwuj</button></td></tr>`
      )
      .join("");
    const { dzien, od, do: doGodz } = ostatnieSzukanie;
    pokazWolneKomunikat(
      sale.length ? `Wolne ${dzien}, ${od}–${doGodz}: ${sale.length}` : "Brak wolnych sal w tym czasie"
    );
  } catch (err) {
    tabela.hidden = true;
    pokazWolneKomunikat(err.message, true);
  }
}

$("#szukaj").addEventListener("submit", (e) => {
  e.preventDefault();
  ostatnieSzukanie = Object.fromEntries(new FormData(e.target));
  szukajWolnych();
});

$("#wolne").addEventListener("click", async (e) => {
  const salaId = e.target.dataset.id;
  if (!salaId) return;
  const { dzien, od, do: doGodz } = ostatnieSzukanie;
  try {
    const wynik = await api("POST", "/api/rezerwacje", {
      sala_id: salaId,
      poczatek: `${dzien} ${od}`,
      koniec: `${dzien} ${doGodz}`,
    });
    await szukajWolnych();
    pokazWolneKomunikat(`Zarezerwowano, numer ${wynik.id}`);
    // Pokaż nową rezerwację w tabeli poniżej.
    $("#dzien").value = dzien;
    wczytajRezerwacje();
  } catch (err) {
    pokazWolneKomunikat(err.message, true);
    szukajWolnych(); // ktoś mógł zająć salę w międzyczasie — odśwież listę
  }
});

$("#dzien").addEventListener("change", wczytajRezerwacje);
$("#najemca").addEventListener("change", wczytajRezerwacje);

(async () => {
  await wczytajNajemcow();
  await wczytajSale();
  await wczytajRezerwacje();
})();
