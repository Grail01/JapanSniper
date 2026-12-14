# JapanSniper

Checks Japanese booking sites every ~10 minutes on GitHub Actions and sends a phone push (ntfy)
when a slot opens that wasn't open on the previous check. It only **watches**; you book by hand.

| Site | How it's checked |
|---|---|
| Nintendo Museum | Public calendar API: returned/leftover first-come days + new lottery rounds |
| Katsura / Shugakuin / Sento / Tokyo Imperial Palace | Imperial Household Agency calendar pages (seat counts) |
| Nissan Heritage Collection tour | Coubic booking API |
| SHIBUYA SKY | Official ticket API, per 20-minute slot |
| teamLab Borderless | Official ticket API, per day |
| Pokémon Café, Ghibli Museum | **Release-time reminder only** (see below) |

Pokémon Café (AWS WAF + CAPTCHA) and Ghibli/Lawson Ticket (Akamai, drops non-Japanese traffic)
block automated access, so this tool does not poll them. Instead it pings you an hour before new
dates are released (Pokémon Café: 1st of the month 18:00 JST; Ghibli: 10th, 10:00 JST).

Kyoto imperial sites: an open slot means you can **apply**; oversubscribed days are decided by lottery.

## Setup (about 10 minutes)

1. **Phone alerts:** install the **ntfy** app (iOS/Android) and subscribe to a topic with a long,
   unguessable name, e.g. `japan-sniper-7f3k9q2x`. Anyone who knows the name can read it.
2. **Repo:** create a new GitHub repository and push this folder to it. Make it **public**:
   public repos get unlimited Actions minutes; a private one would exceed the 2,000 free
   minutes/month at this frequency. Nothing secret is in the code.
3. **Secret:** repo → Settings → Secrets and variables → Actions → New secret
   `NTFY_TOPIC` = your topic name.
4. **Your trip:** edit [watches.toml](watches.toml): set `date_from` / `date_to` and `party_size`,
   and set `enabled = false` on anything you don't want.
5. **Start:** Actions tab → *check-availability* → *Run workflow*. The first run sends one
   "Now watching …" summary per site; after that you only hear about new openings.

**Missed one?** Every vacancy alert saves the raw pages the checker saw. Tap *What was seen* on the
push (or open the run on the Actions tab) and download the `evidence-…` artifact, kept 30 days:
`alert.txt` lists what fired and which file is which page; open the `.html` files in a browser.

If a site changes its page and a checker fails 3 runs in a row you get a "Checker broken" push.
GitHub pauses scheduled workflows after 60 days with no commits; any commit restarts it.

## Run locally

```powershell
pip install -r requirements.txt
python -m sniper            # prints alerts instead of sending (no NTFY_TOPIC set)
python -m unittest          # tests
```
