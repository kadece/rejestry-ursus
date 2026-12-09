# Aktualizacja wykazów Ursus

```
ursus.um.warszawa.pl ──► komputer domowy: aktualizuj.py ──► git push ──► GitHub Actions ──► GitHub Pages
   (XLSX / PDF)          pobranie, kontrola, commit           (data/*.json)   (render strony)
```

## Kto co robi

| Element | Gdzie | Kiedy |
|---|---|---|
| `aktualizuj.py` — pobranie, kontrola jakości, commit + push | komputer domowy, `C:\rejestry-ursus` (klon tego repo) | zadanie Harmonogramu `Rejestry-Ursus-Tydzien` |
| `.github/workflows/update.yml` — render z `data/*.json` i publikacja Pages | GitHub Actions | po każdym pushu do `data/`, `templates/`, `build.py` |

Urząd odrzuca adresy runnerów GitHuba (HTTP 403), dlatego pobiera komputer
domowy, a Actions tylko renderują. Agent AI nie bierze w tym udziału.

## Harmonogram

Zadanie odpala `aktualizuj.py --jesli-trzeba` codziennie o 06:40, 13:40 i 19:40.
Skrypt kończy się od razu, jeśli w tym tygodniu (od poniedziałku) był już udany
przebieg. W praktyce: aktualizacja w poniedziałek rano, a gdy komputer był
wyłączony albo urząd nie odpowiadał, kolejne próby same nadrabiają tydzień.

Zakres pobrania: tylko bieżący rocznik. W styczniu i lutym także poprzedni,
bo urząd dopisuje jeszcze końcówkę roku (a nowy rocznik może się jeszcze nie
pojawić na stronie — wtedy jest pomijany bez błędu). Starsze roczniki są
zamknięte; `python aktualizuj.py --all` pobierze je wszystkie na żądanie.

## Kontrola jakości (`kontrola.py`)

Każdy rejestr nowego pobrania jest porównywany z wersją opublikowaną.
Rejestr trafia do **kwarantanny** (na stronie zostaje poprzednia wersja,
reszta danych idzie dalej), gdy:

- ubyło w nim ponad 10% pozycji albo zostało < 80% dotychczasowych (podmieniony plik),
- ponad 30% dat jest spoza rocznika (plik z innego roku),
- ponad 25% pozycji nie ma daty albo któraś kolumna jest pusta w > 40% wierszy
  (rozjechane kolumny),
- ma te same pozycje co inny rejestr (zdublowany plik),
- zniknął ze strony urzędu.

Potem progi całości: ≥ 4500 pozycji, ≥ 8 roczników, żaden rocznik nie traci
ponad 5%. Gdy nie przejdą, nic nie jest publikowane.

Ostrzeżenia trafiają do panelu Automaty (wynik „UWAGI”), do
`logs/aktualizacja.log` i do treści commita.

Po **świadomej zmianie parsera** w `build.py` (wszystkie wiersze wyglądają
inaczej) kontrola zablokowałaby zmianę. Wtedy jednorazowo:

```
python aktualizuj.py --all --akceptuj
```

## Ręcznie

```
cd C:\rejestry-ursus
python aktualizuj.py --dry-run     # wszystko bez commita
python aktualizuj.py               # pełny przebieg z publikacją
python aktualizuj.py --all         # wszystkie roczniki
```

Kody wyjścia: 0 OK, 1 źródło niedostępne / błąd builda, 2 kontrola całości
nie przeszła, 3 błąd gita. Stan: `aktualizacja-state.json`, log:
`logs/aktualizacja.log`, wyjście builda: `build.log`.

`build.py --strict` (używane przez automat) przerywa, gdy strona urzędu nie
odpowiada, zamiast po cichu brać stare pliki z `raw/`.
