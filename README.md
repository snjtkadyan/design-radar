# Design Radar

**Live board:** https://snjtkadyan.github.io/design-radar/ · **RSS:** https://snjtkadyan.github.io/design-radar/feed.xml

A job board for **Senior Product Designer** roles (5+ yrs) in **Bangalore (office / hybrid)** and **remote from India**,
read straight from company careers pages, usually before the role is reposted on LinkedIn or Naukri.

## How it gets jobs early

Most careers pages are hosted on an applicant tracking system (ATS). Each one has a public JSON feed that
updates the moment HR publishes the role. LinkedIn and job aggregators pick these up later, often hours or days later.
Design Radar reads those feeds directly:

| ATS | Example companies | Feed |
|---|---|---|
| Greenhouse | Postman, PhonePe, GitLab, Rippling | `boards-api.greenhouse.io` |
| Lever | CRED, Paytm, Upstox | `api.lever.co` |
| Ashby | Notion, Linear, Deel, Zepto | `api.ashbyhq.com` |
| SmartRecruiters | Freshworks, Visa, Bosch | `api.smartrecruiters.com` |
| Workable | smaller startups | `apply.workable.com` |
| Workday | Adobe, Salesforce, Walmart, PayPal, NVIDIA | `<tenant>.myworkdayjobs.com` |

```
config/companies.json   ← which careers feeds to watch
config/profile.json     ← what counts as a match (titles, levels, locations)
radar/                  ← scanner (Python, standard library only)
docs/                   ← the board (static site) + data/jobs.json + feed.xml (RSS)
.github/workflows/      ← runs a scan every 5 minutes and publishes the board
```

Each scan:
1. Fetches every feed in parallel (about 10 s for 200 companies).
2. Keeps titles like *Senior / Lead / Staff Product Designer, UX Designer, Design Lead*, and drops intern, junior,
   graphic, hardware "design engineer", and director-level roles.
3. Keeps Bangalore roles of any work mode, plus remote roles open to India, APAC or worldwide.
   Remote roles restricted to the US, EU and similar regions are dropped.
4. Records when each job was **first seen**, closes jobs that disappear, and sends an alert for each new one.

The first scan of a company is a silent **baseline**: roles already open are listed under
"Already open when tracking began" and don't trigger alerts. After that, every new role is announced.

## Setup (about 10 minutes, free)

1. Push this folder to a new GitHub repository.
2. **Settings → Pages → Source: GitHub Actions.**
3. **Settings → Actions → General → Workflow permissions: Read and write.**
4. Add alert secrets (**Settings → Secrets and variables → Actions**). All are optional:
   - **Telegram (recommended, instant phone push):** see [Telegram alerts](#telegram-alerts) below.
   - **Slack or Discord:** put an incoming webhook URL in `WEBHOOK_URL`.
   - **Email:** `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USER`, `SMTP_PASSWORD` (a Gmail app password), `ALERT_EMAIL_TO`.
5. **Actions → Scan careers pages → Run workflow.** The board is published at https://snjtkadyan.github.io/design-radar/.

GitHub Pages on a free account needs a **public** repo. The data is only public job postings, and your
saved, applied and hidden marks stay in your browser.

### Telegram alerts

1. In Telegram, open **@BotFather**, send `/newbot`, and choose a name and a username ending in `bot`.
   BotFather replies with a token like `123456789:AAF…`. Treat it like a password.
2. Open your new bot (BotFather links it) and tap **Start**. A bot can't message you until you've messaged it.
3. In a browser, open `https://api.telegram.org/bot<TOKEN>/getUpdates` (paste your token after `bot`).
   Find `"chat":{"id":123456789` and copy that number. If the page shows `"result":[]`, send the bot
   another message and reload.
4. In the repo, open **Settings → Secrets and variables → Actions → New repository secret** and add:
   `TELEGRAM_BOT_TOKEN` = the token, and `TELEGRAM_CHAT_ID` = the number.
5. Open **Actions → Scan careers pages → Run workflow**, tick **Send test alert**, and run it.
   A test message should arrive within a minute. If not, the "Send test alert" step's log
   gives Telegram's reason, for example `chat not found` (redo step 2) or `Unauthorized` (wrong token).

You then get one message per new role, with a link to the job on the company's careers page.

### Faster than every 5 minutes

GitHub's scheduler is free but can lag 5–15 minutes when busy. Also, most Workday careers sites
(Adobe, Walmart, PayPal, NVIDIA…) block GitHub's servers, so they are marked `"ci": false` and skipped there.
For near-real-time alerts that also cover those companies, run the scanner on any always-on machine
(a laptop, a Raspberry Pi, or a ₹400/month VPS):

```bash
python3 -m radar watch 120     # scan every 2 minutes, send Telegram alerts
```

## Day-to-day

```bash
python3 -m radar scan                      # one scan
python3 -m radar check                     # which feeds answer, and how many matches each has
python3 -m radar discover "Razorpay" "Zepto"   # find a company's ATS feed so you can add it
python3 -m radar test-alert                # send a sample alert to each configured channel
python3 -m unittest                        # check the matching rules
```

**Add a company:** run `discover`, then paste the printed line into `config/companies.json`.
For Workday companies, open their careers page. The URL looks like
`https://acme.wd5.myworkdayjobs.com/en-US/External`, which becomes
`{"name": "Acme", "ats": "workday", "slug": "acme", "host": "acme.wd5.myworkdayjobs.com", "site": "External"}`.

**Tune matching:** edit `config/profile.json`. For example, remove `"mid"` from `levels_wanted` to hide "Product Designer II" roles,
or set `include_india_unspecified` to `false` to drop roles that say only "India".

## Limits

- Companies with a fully custom careers site (for example Flipkart or Google) have no public feed, so they aren't covered.
  `discover` tells you when a company isn't on a supported ATS.
- Location text is free-form. A remote role that names no region is kept, so you may see the occasional US-only role.
