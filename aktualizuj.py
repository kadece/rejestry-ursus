#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Cotygodniowa aktualizacja wykazów Ursus — bez agenta AI.

Kolejno:
  1. git pull (lokalny klon = to, co jest na GitHubie, łącznie z szablonem),
  2. build.py --strict: pobiera tylko bieżący rocznik; w styczniu i lutym
     także poprzedni (urząd dopisuje wtedy jeszcze końcówkę roku). Starsze
     roczniki są zamknięte i zostają z data/ (--all pobiera je wszystkie),
  3. kontrola jakości (kontrola.py), rejestr po rejestrze: zły rok w pliku,
     ucięty albo podmieniony plik, rozjechane kolumny, zdublowany rejestr,
     rejestr znikający ze strony. Podejrzany rejestr zostaje w poprzedniej
     wersji, reszta idzie dalej (ostrzeżenie w panelu i w commicie). Na koniec
     progi całości: >= MIN_TOTAL pozycji, >= MIN_YEARS roczników, żaden
     rocznik nie traci więcej niż MAX_DROP,
  4. jeden commit + git push. GitHub Actions renderuje i publikuje stronę.
     Gdy dane się nie zmieniły, commit obejmuje tylko data/index.json, czyli
     datę ostatniego sprawdzenia widoczną na stronie.

Użycie:
  python aktualizuj.py              # normalny przebieg (z publikacją)
  python aktualizuj.py --dry-run    # bez commita i pusha
  python aktualizuj.py --all        # wymuś wszystkie roczniki
  python aktualizuj.py --all --akceptuj  # bez kontroli rejestrów — tylko po
                                        # świadomej zmianie parsera w build.py
  python aktualizuj.py --jesli-trzeba   # tryb Harmonogramu: nic nie rób, jeśli
                                        # w tym tygodniu (od poniedziałku) był
                                        # już udany przebieg

Harmonogram odpala --jesli-trzeba codziennie o 06:40, 13:40 i 19:40. Pierwsza
próba wypada w poniedziałek rano, a gdy się nie uda albo komputer był
wyłączony, kolejne próby same nadrabiają tydzień.

Stan ostatniego przebiegu: aktualizacja-state.json (czyta go panel Automaty),
log: logs/aktualizacja.log, wyjście build.py: build.log.

Kody wyjścia: 0 = OK (także „bez zmian”), 1 = błąd builda / źródło niedostępne,
2 = kontrola jakości nie przeszła, 3 = błąd gita.
"""

import datetime as dt
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kontrola  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(ROOT, 'aktualizacja-state.json')
LOGDIR = os.path.join(ROOT, 'logs')
LOG = os.path.join(LOGDIR, 'aktualizacja.log')
BUILD_LOG = os.path.join(ROOT, 'build.log')

MIN_TOTAL = 4500
MIN_YEARS = 8
MAX_DROP = 0.05          # rocznik może stracić najwyżej 5% pozycji naraz

GIT_CANDIDATES = [
    'git',
    r'C:\Program Files\Git\cmd\git.exe',
    os.path.expanduser(r'~\.vibe\work\portable\git\cmd\git.exe'),
]


def log(msg):
    os.makedirs(LOGDIR, exist_ok=True)
    line = '%s  %s' % (dt.datetime.now().isoformat(timespec='seconds'), msg)
    print(line, flush=True)
    with open(LOG, 'a', encoding='utf-8') as f:
        f.write(line + '\n')


def find_git():
    for c in GIT_CANDIDATES:
        p = shutil.which(c) or (c if os.path.isfile(c) else None)
        if p:
            return p
    raise RuntimeError('nie znaleziono gita (sprawdzone: %s)' % ', '.join(GIT_CANDIDATES))


def git(*args, check=True):
    r = subprocess.run([GIT] + list(args), cwd=ROOT, capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    if check and r.returncode != 0:
        raise RuntimeError('git %s: %s' % (' '.join(args), (r.stderr or r.stdout).strip()))
    return r.stdout.strip()


def read_manifest():
    p = os.path.join(ROOT, 'data', 'index.json')
    if not os.path.exists(p):
        return {}
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def fix_manifest():
    """Po kwarantannie: liczby w data/index.json zgodne z plikami roczników."""
    p = os.path.join(ROOT, 'data', 'index.json')
    m = read_manifest()
    for e in m.get('years', []):
        with open(os.path.join(ROOT, 'data', e['file']), encoding='utf-8') as f:
            d = json.load(f)
        e['total'], e['registers'] = d['total'], len(d['registers'])
        e['generated'] = d['generated']
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(m, f, ensure_ascii=False, indent=1)


def save_state(**kw):
    st = {}
    if os.path.exists(STATE):
        try:
            with open(STATE, encoding='utf-8') as f:
                st = json.load(f)
        except Exception:
            st = {}
    st.update(kw)
    with open(STATE, 'w', encoding='utf-8') as f:
        json.dump(st, f, ensure_ascii=False, indent=2)


def main():
    global GIT
    dry = '--dry-run' in sys.argv
    today = dt.date.today()
    if '--jesli-trzeba' in sys.argv and os.path.exists(STATE):
        monday = today - dt.timedelta(days=today.weekday())
        try:
            with open(STATE, encoding='utf-8') as f:
                last_ok = json.load(f).get('last_ok')
        except Exception:
            last_ok = None
        if last_ok and dt.date.fromisoformat(last_ok[:10]) >= monday:
            return 0            # w tym tygodniu już zrobione
    if '--all' in sys.argv:
        year_list = list(range(2019, today.year + 1))
    elif today.month <= 2:
        year_list = [today.year - 1, today.year]
    else:
        year_list = [today.year]
    years = ','.join(map(str, year_list))
    started = dt.datetime.now().isoformat(timespec='seconds')
    save_state(last_start=started, running=True)
    log('== start (roczniki: %s%s) ==' % (years, ', dry-run' if dry else ''))

    def fail(code, why):
        log('!! ' + why)
        save_state(running=False, last_end=dt.datetime.now().isoformat(timespec='seconds'),
                   result='FAIL', message=why)
        return code

    # 1. synchronizacja z GitHubem
    try:
        GIT = find_git()
        git('checkout', '--', 'data', 'site', 'build.log', check=False)
        git('pull', '--ff-only', '-q')
        log('git pull OK (%s)' % git('rev-parse', '--short', 'HEAD'))
    except Exception as e:
        return fail(3, 'git: %s' % e)

    before = {e['year']: e['total'] for e in read_manifest().get('years', [])}

    # 2. build — rocznik po roczniku (osobno, żeby brak nowego rocznika
    #    w styczniu nie blokował domknięcia poprzedniego)
    env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
    out = ''
    for y in year_list:
        r = subprocess.run([sys.executable, 'build.py', '--years', str(y), '--strict'],
                           cwd=ROOT, capture_output=True, text=True, env=env,
                           encoding='utf-8', errors='replace')
        out += (r.stdout or '') + (r.stderr or '')
        if r.returncode == 0:
            continue
        new_year_missing = (y == today.year and today.month <= 2 and not os.path.exists(
            os.path.join(ROOT, 'data', 'wykazy-%d.json' % y)))
        if new_year_missing:
            log('rocznika %d jeszcze nie ma na stronie urzędu — pomijam' % y)
            continue
        with open(BUILD_LOG, 'w', encoding='utf-8', newline='\n') as f:
            f.write(out)
        tail = [l for l in out.splitlines() if l.strip()][-1:] or ['?']
        git('checkout', '--', 'data', 'site', 'build.log', check=False)
        return fail(1, 'build.py (%d): %s' % (y, tail[0].strip()))
    with open(BUILD_LOG, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)

    # 3a. kontrola rejestr po rejestrze (kwarantanna podejrzanych plików)
    warnings = []
    if '--akceptuj' not in sys.argv:
        touched = []
        for f in git('diff', '--name-only', '--', 'data').splitlines():
            if not f.startswith('data/wykazy-'):
                continue
            path = os.path.join(ROOT, *f.split('/'))
            with open(path, encoding='utf-8') as fh:
                new = json.load(fh)
            try:
                old = json.loads(git('show', 'HEAD:' + f))
            except Exception:
                old = None
            fixed, warn = kontrola.check_year(new, old)
            if warn:
                warnings += warn
                if old is not None and kontrola.same_regs(fixed, old):
                    git('checkout', '--', f)            # nic dobrego nie przyszło
                else:
                    with open(path, 'w', encoding='utf-8') as fh:
                        json.dump(fixed, fh, ensure_ascii=False, indent=1)
                touched.append(new['year'])
        if warnings:
            for w in warnings:
                log('kwarantanna: ' + w)
            fix_manifest()
            r2 = subprocess.run([sys.executable, 'build.py', '--all', '--render-only'],
                                cwd=ROOT, capture_output=True, text=True, env=env,
                                encoding='utf-8', errors='replace')
            if r2.returncode != 0:
                git('checkout', '--', 'data', 'site', 'build.log', check=False)
                return fail(1, 'render po kwarantannie nie powiódł się')

    # 3b. progi całości
    m = read_manifest()
    after = {e['year']: e['total'] for e in m.get('years', [])}
    total = sum(after.values())
    problems = []
    if total < MIN_TOTAL:
        problems.append('razem %d < %d' % (total, MIN_TOTAL))
    if len(after) < MIN_YEARS:
        problems.append('roczników %d < %d' % (len(after), MIN_YEARS))
    for y, n in before.items():
        if after.get(y, 0) < n * (1 - MAX_DROP):
            problems.append('rocznik %d: %d -> %d' % (y, n, after.get(y, 0)))
    if problems:
        git('checkout', '--', 'data', 'site', 'build.log', check=False)
        return fail(2, 'kontrola jakości: ' + '; '.join(problems))

    diff = {y: after[y] - before.get(y, 0) for y in after if after[y] != before.get(y, 0)}
    changed_years = [f[len('data/wykazy-'):-len('.json')]
                     for f in git('diff', '--name-only', '--', 'data').splitlines()
                     if f.startswith('data/wykazy-')]
    summary = ('Pozycji: %d w %d rocznikach.' % (total, len(after)) +
               (' Zmiany: ' + ', '.join('%d %+d' % kv for kv in sorted(diff.items()))
                if diff else '') +
               (' Kwarantanna: %d rej.' % len(warnings) if warnings else ''))
    log(summary + (' Zmienione pliki roczników: %s' % ', '.join(changed_years)
                   if changed_years else ' Treść roczników bez zmian.'))

    # 4. commit + push
    if changed_years:
        paths = ['data', 'site/index.html', 'build.log']
        subject = 'Aktualizacja wykazów %s' % today.isoformat()
    else:
        # tylko data sprawdzenia — bez 1,2 MB strony w historii
        git('checkout', '--', 'site', 'build.log', check=False)
        paths = ['data/index.json']
        subject = 'Wykazy sprawdzone %s — bez zmian' % today.isoformat()

    if dry:
        log('dry-run: commit pominięty (%s)' % ', '.join(paths))
        git('checkout', '--', 'data', 'site', 'build.log', check=False)
    else:
        try:
            git('add', '--', *paths)
            if git('diff', '--cached', '--name-only'):
                msg = ['-m', subject, '-m', summary]
                if warnings:
                    msg += ['-m', 'Pominięte (zostawiona poprzednia wersja):\n' +
                            '\n'.join('- ' + w for w in warnings)]
                git('-c', 'user.name=Rejestry Ursus (automat)',
                    '-c', 'user.email=kadece@users.noreply.github.com',
                    'commit', '-q', *msg)
                git('push', '-q', 'origin', 'HEAD')
                log('wypchnięto: %s (%s)' % (subject, git('rev-parse', '--short', 'HEAD')))
            else:
                log('nic do wypchnięcia')
        except Exception as e:
            return fail(3, 'git: %s' % e)

    save_state(running=False, last_end=dt.datetime.now().isoformat(timespec='seconds'),
               result='UWAGI' if warnings else 'OK', message=summary, last_ok=started,
               warnings=warnings, data_changed=bool(changed_years), years=years)
    log('== koniec: %s ==' % ('OK z uwagami (kwarantanna)' if warnings else 'OK'))
    return 0


GIT = 'git'

if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as e:      # ostatnia deska ratunku: zawsze zostaw ślad
        log('!! nieoczekiwany błąd: %r' % e)
        save_state(running=False, result='FAIL', message=repr(e),
                   last_end=dt.datetime.now().isoformat(timespec='seconds'))
        sys.exit(1)
