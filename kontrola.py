# -*- coding: utf-8 -*-
"""
Kontrola jakości rejestrów, rejestr po rejestrze, przed publikacją.

Urząd potrafi wrzucić zły plik (inny rok, inny rejestr, plik z przesuniętymi
kolumnami) albo na chwilę coś usunąć. Każdy rejestr nowego pobrania jest
porównywany z wersją opublikowaną. Rejestr podejrzany trafia do „kwarantanny”:
na stronie zostaje jego poprzednia wersja, a reszta danych idzie dalej.
Dzięki temu jeden zepsuty plik nie blokuje całej aktualizacji, a strona nigdy
nie pokazuje śmieci.

Progi dobrane na danych 2019–2026: żaden prawdziwy rejestr ich nie przekracza.
"""

import re

SHRINK = 0.90        # rejestr może stracić najwyżej 10% pozycji
KEEP_OLD = 0.80      # co najmniej 80% starych pozycji musi zostać w nowym pliku
WRONG_YEAR = 0.30    # najwyżej 30% dat spoza rocznika (zły rok w pliku)
UNDATED = 0.25       # najwyżej 25% pozycji bez daty (rozjechana kolumna dat)
EMPTY_COL = 0.40     # żadna kolumna nie może być pusta w ponad 40% wierszy
MIN_ROWS = 10        # poniżej tylu wierszy nie liczymy proporcji
NO_YEAR_CHECK = {'umowy16'}   # umowy z art. 16 mają daty z wcześniejszych lat


def _norm(s):
    return re.sub(r'\s+', ' ', str(s or '')).strip().lower()


def _sig(row):
    return (row.get('d') or '',) + tuple(sorted(
        (k, _norm(v)) for k, v in (row.get('c') or {}).items()))


def check_register(reg, year, old=None, others=()):
    """Lista problemów (pusta = rejestr w porządku)."""
    rows = reg.get('rows') or []
    n = len(rows)
    rid = reg.get('id')
    p = []
    if n == 0:
        return ['pusty']

    if old is not None:
        on = len(old.get('rows') or [])
        if on and n < on * SHRINK:
            p.append('ubyło pozycji: %d -> %d' % (on, n))
        if on >= MIN_ROWS:
            old_sigs = {_sig(r) for r in old['rows']}
            kept = len(old_sigs & {_sig(r) for r in rows}) / len(old_sigs)
            if kept < KEEP_OLD:
                p.append('zostało tylko %d%% dotychczasowych pozycji (inny plik?)'
                         % round(kept * 100))

    if n >= MIN_ROWS:
        dated = [r['d'] for r in rows if r.get('d')]
        if rid not in NO_YEAR_CHECK and dated:
            wrong = sum(1 for d in dated if not d.startswith(str(year))) / len(dated)
            if wrong > WRONG_YEAR:
                p.append('%d%% dat spoza roku %d (plik z innego roku?)'
                         % (round(wrong * 100), year))
        und = 1 - len(dated) / n
        if und > UNDATED:
            p.append('%d%% pozycji bez daty' % round(und * 100))
        for c in reg.get('cols') or []:
            k = c['k']
            empty = sum(1 for r in rows if not _norm((r.get('c') or {}).get(k))) / n
            if empty > EMPTY_COL:
                p.append('kolumna „%s” pusta w %d%% wierszy (przesunięte kolumny?)'
                         % (c.get('l') or k, round(empty * 100)))

    mine = {_sig(r) for r in rows}
    for o in others:
        if o is reg or not o.get('rows'):
            continue
        theirs = {_sig(r) for r in o['rows']}
        if n >= 3 and len(mine & theirs) / len(mine) > 0.5:
            p.append('te same pozycje co w rejestrze „%s” (zdublowany plik?)'
                     % o.get('short', o.get('id')))
            break
    return p


def check_year(new, old):
    """Zwraca (dane_po_kontroli, ostrzeżenia).

    Podejrzane rejestry są zastępowane wersją z `old` (jeśli była), rejestry,
    które zniknęły ze źródła, są przywracane z `old`.
    """
    year = new['year']
    old_regs = {r['id']: r for r in (old or {}).get('registers', [])}
    out, warn = [], []
    for reg in new['registers']:
        prev = old_regs.get(reg['id'])
        probs = check_register(reg, year, prev, new['registers'])
        if not probs:
            out.append(reg)
            continue
        label = '%d %s' % (year, reg.get('short', reg['id']))
        if prev is not None:
            out.append(prev)
            warn.append('%s: %s — zostawiono poprzednią wersję' % (label, '; '.join(probs)))
        else:
            warn.append('%s: %s — nowy rejestr pominięty' % (label, '; '.join(probs)))
    have = {r['id'] for r in out}
    for rid, prev in old_regs.items():
        if rid not in have:
            out.append(prev)
            warn.append('%d %s: zniknął ze strony urzędu — zostawiono poprzednią wersję'
                        % (year, prev.get('short', rid)))
    order = {r['id']: i for i, r in enumerate((old or new)['registers'])}
    out.sort(key=lambda r: order.get(r['id'], 99))
    fixed = dict(new, registers=out, total=sum(len(r['rows']) for r in out))
    return fixed, warn


def same_regs(a, b):
    """Czy roczniki mają identyczne rejestry (bez znacznika czasu)."""
    return a.get('registers') == b.get('registers')
