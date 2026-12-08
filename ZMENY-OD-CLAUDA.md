# 📦 Změny od Clauda z chatu (8. 12. 2026) – k revizi a převzetí

Tahle složka (`letenky-deals-claude`) je kopie projektu `letenky-deals`, ve které Claude v chatu
dodělal zbytek plánu. **Originál nebyl změněn.** Úkol pro Claude Code: projít změny, vysvětlit je
Adamovi a po jeho schválení je převzít do originálu.

## Co se udělalo (každý bod = 1 commit, `git log --oneline 7c527fb..HEAD`)
| Commit | Obsah |
|---|---|
| Krok 4a | Rozpracovaný krok 4a z originálu (necommitnuté změny) – **beze změn**, jen uložený jako commit |
| Krok 4b | `src/returns.py`: cesta zpět z Ryanairu u 30 nejlepších dealů (3 úseky pobytu: 1–3, 4–7, 8–14 dní), výlety, 🔥 hity; tabulky `returns`, `return_searches`; config `stay_by_price`, `returns`, `hits` |
| Doplňky | ⭐ oblíbené (`favorites` / `FAVORITES`, práh −15 bodů), `src/czech_calendar.py` (svátky vč. Velikonoc, víkendové výlety ± 1 den) |
| Krok 5 | `app.py` + `src/web_data.py`: web – 🔥 hity, tabulka dealů, filtry, řazení, seskupení podle destinace, grafy, stav; `find_deals(include_expired=True)` pro ⌛ |
| Krok 6 | `src/notify.py`: denní e-mail přes Gmail, každý deal jen 1× (znovu když zlevní), upozornění na vyčerpané SerpApi (`notices`) |
| Krok 7 | `.github/workflows/fetch.yml` (rozvrh, DB ve větvi `data`), `tests.yml`; `NASAZENI.md` (návod pro Adama) |
| Úklid | drobnosti, přehled struktury v CLAUDE.md |

Testy: **134 prošlo** (`python -m pytest -q`), workflow zkontrolované nástrojem actionlint.
PLAN.md a CLAUDE.md jsou aktualizované (u každého kroku ✅ a co přesně se udělalo).

## ⚠️ Co Claude v chatu NEMOHL ověřit (z jeho prostředí jsou Ryanair/Wizz blokované)
- **Živé volání Ryanairu pro cestu zpět** – testováno jen s falešným Ryanairem. Ověřit: `python -m src.returns`
- **Odeslání e-mailu** – testováno s falešným SMTP. Ověřit: `python -m src.notify --dry-run`, pak bez `--dry-run`
- **GitHub Actions naostro** – jen kontrola syntaxe. Ověřit podle NASAZENI.md
- Web běžel lokálně (Streamlit AppTest + skutečný server) nad Adamovou DB ✅

## 🤔 Rozhodnutí, která by měl Adam potvrdit
1. **Obvyklá cena výletu u hitů** = 2 × obvyklá cena tam + 2 × cesta na letiště (obvyklou cenu cesty zpět zatím neznáme). Hrubý odhad – doladit podle dat.
2. **Cesta zpět jen z Ryanairu.** Wizz Air, fast-flights a SerpApi Calendar jsou v PLAN.md → Později.
3. **Posuvník délky pobytu na webu** pracuje s úseky 1–3 / 4–7 / 8–14 dní (1 dotaz na úsek vrací nejlevnější let do každého našeho letiště), ne s každým dnem zvlášť.
4. **Víkendový výlet** = max 1 pracovní den mezi odletem a návratem, aspoň 1 volný den, max 5 nocí.
5. **DB ve větvi `data`** (1 commit, přepisuje se) místo commitování do master.
6. **Doporučeno veřejné repo** – u soukromého hrozí přečerpání 2 000 minut Actions.
7. E-mail: max 30 dealů, bez novinek se neposílá.
8. Hotové zpáteční dealy ze SerpApi (PRG) zatím **neudělané** (byly v plánu jako doplněk).

## 🔍 Doporučený postup revize (pro Claude Code)
Revidovat **po commitech**, ať to Adam stíhá: u každého commitu ukázat `git show <commit> --stat`,
projít hlavní soubory, vysvětlit, a zeptat se Adama, jestli souhlasí.

V originální složce (`C:\Hry\FUN\letenky-deals`):
```
git remote add claude ../letenky-deals-claude
git fetch claude
git log --oneline master..claude/master
git diff master claude/master --stat
```
- `remote add claude ../letenky-deals-claude` = „vedlejší složka je zdroj změn jménem claude“
- `fetch claude` = stáhne commity odtamtud, ale nic nemění v souborech
- `log master..claude/master` = commity, které jsou v claude a nejsou v originálu
- `diff --stat` = které soubory se změnily a o kolik řádků

## ✅ Převzetí (až Adam schválí)
Originál má necommitnuté změny z kroku 4a, které jsou **totožné** s prvním commitem tady.
```
git stash push -u -m "4a rozpracované (je i v letenky-deals-claude)"
git merge --ff-only claude/master
pip install -r requirements.txt
python -m pytest -q
git stash drop
```
- `stash push -u` = schová rozpracované změny včetně nových souborů (`-u` = i nesledované soubory)
- `merge --ff-only` = jen „posune“ master na commity z claude; když by to nešlo bez slučování, zastaví se (nic nerozbije)
- `pip install -r requirements.txt` = doinstaluje streamlit a pandas
- `stash drop` = smaže schované změny – **až když testy prošly** (jsou stejné jako commit „Krok 4a“)
- Kdyby Adam chtěl jen část: místo merge `git cherry-pick <commit>` po jednom.
- Po převzetí: `git remote remove claude` a složku `letenky-deals-claude` lze smazat.

## Dál
- NASAZENI.md: heslo aplikace Gmailu → GitHub repo → Secrets → první běh → Streamlit Cloud
- Po 2–3 týdnech běhu doladit prahy (hity −70 %, pásma) podle reálných dat
