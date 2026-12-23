# 🚀 Nasazení (kroky 6–8) – co musí udělat Adam

Kód je hotový. Tohle jsou věci, které se dají udělat jen s tvými účty. Postupně, každý bod zvlášť.

## 1. E-mail: heslo aplikace Gmailu
1. Google účet → **Zabezpečení** → zapni **Dvoufázové ověření** (bez něj hesla aplikací nejdou).
2. Google účet → vyhledej **„Hesla aplikací“** → vytvoř heslo (název třeba „Letenky Deals“).
3. Do `.env` doplň (vzor je v `.env.example`):
   ```
   GMAIL_USER=tvuj@gmail.com
   GMAIL_APP_PASSWORD=xxxx xxxx xxxx xxxx
   EMAIL_TO=kam@posilat.cz
   ```
4. Test:
   ```
   python -m src.notify --dry-run
   python -m src.notify
   ```
   - `--dry-run` = nic neodešle, jen uloží náhled do `data/email_preview.html` (otevři v prohlížeči).
   - bez `--dry-run` = opravdu pošle. Co odešlo, si appka pamatuje → podruhé to samé nepošle.

## 2. GitHub repo
1. Na github.com → **New repository** → název např. `letenky-deals`.
   - **Public** = Actions zdarma bez limitu minut (doporučeno). Klíče jsou v Secrets, nejsou vidět.
   - Private = limit 2 000 minut/měsíc pro celý účet (4 běhy denně ≈ 500–1 000 min, vešlo by se), ALE web na Streamlit Cloud si pak DB přes `raw.githubusercontent.com` nestáhne → pro web je potřeba Public.
   - V databázi nejsou osobní údaje (e-mail, oblíbené destinace jsou jen v Secrets), takže veřejná DB nevadí.
2. Před prvním pushem zkontroluj, že v gitu nejsou klíče:
   ```
   git log -p | grep -i -E "serpapi_key=|app_password=|api_key="
   ```
   - `git log -p` = celá historie včetně změn v souborech; `grep -i -E` = hledej (bez ohledu na velikost písmen) některý z výrazů.
   - Nesmí nic najít (kromě `.env.example` se vzorovými hodnotami).
3. Propojit a nahrát:
   ```
   git remote add origin https://github.com/<uživatel>/letenky-deals.git
   git push -u origin master
   ```
   - `remote add origin` = „tahle adresa na GitHubu se jmenuje origin“.
   - `push -u origin master` = nahraj větev master a zapamatuj si, kam se má příště pushovat.

## 3. GitHub Secrets
Repo → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**:

| Název | Hodnota |
|---|---|
| `SERPAPI_KEY` | klíč ze SerpApi |
| `GMAIL_USER` | tvůj Gmail |
| `GMAIL_APP_PASSWORD` | heslo aplikace |
| `EMAIL_TO` | kam posílat (víc adres oddělit čárkou → skrytá kopie) |
| `FAVORITES` | nepovinné, např. `AGP,LIS,OPO` |

## 4. První běh
1. Repo → **Actions** → **Stahování dealů** → **Run workflow** → mode `free`.
2. Počkej, až doběhne (zelená fajfka). Otevři běh a podívej se do kroku „Stáhnout dealy“:
   - vidíš lety z Ryanairu → Ryanair z GitHubu funguje ✅
   - samé chyby → Ryanair GitHub blokuje → napiš Claudovi, přepneme Ryanair na notebook
3. V repu přibude větev **`data`** se souborem `deals.db`.
4. Pak zkus `full` (stojí 6 hledání SerpApi a pošle e-mail).
5. Dál už to běží samo. Workflow startuje každé 2 hodiny, ale stahuje jen asi 4–5× denně: první běh po 7:00 je full (SerpApi + e-mail se souhrnem, max 1× denně), další free (e-mail jen když je nový 🚨 deal), a když Ryanair běžel před méně než 5 h, běh hned skončí. GitHub rozvrhy zpožďuje i o hodiny – proto to rozhoduje appka podle databáze, ne čas v rozvrhu.
6. Když některý zdroj 3 běhy po sobě nic nestáhne, přijde v ranním e-mailu ⚠️ upozornění.

## 5. Web online (Streamlit Community Cloud)
1. share.streamlit.io → přihlásit přes GitHub → **Create app** → repo `letenky-deals`, větev `master`, soubor `app.py`.
2. **Advanced settings** → **Secrets**:
   ```
   DB_URL = "https://raw.githubusercontent.com/<uživatel>/letenky-deals/data/deals.db"
   ```
   (funguje jen u veřejného repa; web si databázi stáhne a každých 10 minut obnoví)
3. Deploy → dostaneš adresu webu.

## Když něco nejde
- Actions → otevři červený běh → klikni na krok s chybou → zkopíruj výpis Claudovi.
- GitHub ve veřejných repech vypne naplánované běhy po 60 dnech bez aktivity v repu. Workflow se proto při každém běhu sám „znovu zapne“ (krok *Udržet rozvrh zapnutý*), což počítadlo vynuluje. Kdyby to přesto vypnul (přijde e-mail od GitHubu), stačí v Actions kliknout **Enable workflow**.

## 💰 Ať to nic nestojí (zkontroluj 1×)
- **GitHub**: Settings → Billing and plans → *Budgets and alerts* → u Actions musí být rozpočet **0 $** (u osobních účtů je to výchozí). Když dojdou minuty, běhy se jen zastaví, nic se nezaplatí. Veřejné repo minuty nepočítá vůbec.
- **SerpApi**: free plán nemá kartu → nejde nic naúčtovat; appka sama končí na 245 hledáních/měsíc.
- **Gmail, Streamlit Community Cloud, Ryanair**: zdarma, bez karty.
- Nikde nezadávej platební kartu – nic z toho ji nepotřebuje.
