# Omnichat Lead Radar

An independent demo by Chirag Kode. It is not an Omnichat tool, it uses public sources only, and no company listed has been contacted.

## What it does, in one line

It finds retail, beauty, fashion and F&B brands in Hong Kong, Taiwan, Singapore, Malaysia and Thailand at the moment their WhatsApp, LINE and Instagram chats are about to multiply, and tells an SDR who to message, why now and what to say first.

## The idea

Brands rarely pick a chat CRM on a quiet day. They pick one when something changes: a first store in a new country, a fast store rollout, a pop-up testing demand, or a new membership programme. In those first months, customer questions arrive on WhatsApp and Instagram and store staff answer them from their own phones. Those moments are public. The radar watches for them and ranks the accounts that fit Omnichat best.

## How it works

1. **Collect.** Scans Google News across Omnichat's five markets for first stores, flagship openings, pop-ups and membership launches.
2. **Read.** Pulls the company, country, buyer type and trigger from each headline, and drops companies already on the list.
3. **Score out of 100.** Every point can be checked:

| Part | Points | Rule |
|---|---|---|
| Trigger | 8–30 | New market entry 30, opening soon 26, store expansion 24, membership launch 24, pop-up 18, announced 8 |
| Timing | 3–20 | Peak within 3 months after the trigger, or 4 months before a store opens |
| Buyer fit | 6–25 | Fashion and beauty brands 25, brand groups 24, multi-brand retailers 22, lifestyle and electronics 18, F&B 14, retailers that just bought a loyalty platform 10 |
| Market | 5–15 | Hong Kong, Taiwan, Singapore, Malaysia, Thailand 15; Japan, Korea, Australia 10 |
| Contact | 3–10 | Named decision maker 10, warm path through an existing Omnichat customer 8, role only 3 |

Tier A is 88+, tier B 75–87. **Gate:** leads found automatically can't reach tier A until a person checks the proof link.

4. **Route.** Each lead comes with who to message, why now, a first line for outreach and a link to the source. The CSV imports into a CRM.

## Current read (9 Dec 2026)

- 17 hand-checked accounts: 5 tier A, 10 tier B, 2 tier C
- Top accounts: Gentlewoman (new in Singapore and Malaysia this year), Skims (first Hong Kong store plus a Bangkok pop-up), Palace (first SEA store), Mucent (three Taiwan stores in three months, owned by the same group as Fila)

## Run it

```bash
python omnichat_lead_radar.py              # live news scan + seed leads
python omnichat_lead_radar.py --no-live    # score the seed leads only
```

Python 3.9+, standard library only, runs in Google Colab.

## Limits

- It finds accounts, not people. An SDR still names the right person on each account.
- Existing Omnichat customers should be removed before use. I can't see your customer list.
- Headline parsing is rough. Auto-found leads are candidates until someone checks the proof.
- Some opening dates aren't confirmed and are marked as such.
- The weights are a starting guess, to be reset after the first 50 conversations.
