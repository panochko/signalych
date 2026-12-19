# Signalych: SkyNet's mascot and voice agent

Team **epo{tech}**, SkyNet Signal hackathon. Combines task 02 "Choosing home internet and placing an order"
and task 05 "Mascot for choosing a tariff and checking the router".

The customer writes to the mascot or calls (the call is emulated in the browser). The agent checks the address, offers 1–2 available
tariffs with price and conditions, checks the router, repeats the summary and, after the customer agrees, places a demo order.
Speed is explained through a comparison: the starting one depends on the group (teenager, adult, pensioner) and on the customer's words.
When the customer retells the meaning in their own words, the comparison is recorded in that group's knowledge base.

Presentation: [docs/signalych.pptx](docs/signalych.pptx) · Video (sped up 1.15x): [docs/demo.mp4](docs/demo.mp4) · Cost estimate: [docs/cost.xlsx](docs/cost.xlsx)

## Language

This is a Russian-language product. The agent understands and speaks Russian, so the demo dialogue (customer lines, agent replies,
the tariff catalog, addresses, knowledge-base comparisons, tests and `docs/simulation.json`) is in Russian. Examples below are
quoted in Russian on purpose, with English glosses where useful. The documentation, code comments and UI chrome are in English.

## Running

Requires Python 3.10.12+ (or 3.11.4+, 3.12+) and about 1 GB of disk.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python scripts/download_models.py  # speech models; without them only text works
python -m app.server               # http://127.0.0.1:8000, panel: /manager
```

## Replay the scenarios from the video (text works too)

All customer lines are in Russian (glosses in parentheses).

1. Chat `/`: «Мне 15 лет. Морская, дом 12» (I'm 15. Morskaya, house 12) → «Нас трое, играю в игры» (there are three of us, I play games) → «Значит, всё скачается быстрее и не будет лагать» (so everything will download faster and won't lag).
2. New conversation: «Мне 34 года. Морская, дом 12» (I'm 34) → «Мы с мужем работаем из дома, у нас созвоны» (my husband and I work from home, we have calls) → «А когда акция закончится, сколько мы будем платить?» (and when the promo ends, how much will we pay?) → «Давайте первый» (let's take the first) → «Роутер с портами на 100 мегабит» (a router with 100-megabit ports) → «Да» (yes).
3. Call `/phone` (microphone): «Я на пенсии. Парковая, дом пять» (I'm retired. Parkovaya, house five) → «Живу одна, смотрю фильмы» (I live alone, I watch films) → «Не понимаю, объясните проще» (I don't understand, explain more simply) → «Я целый день на кухне» (I'm in the kitchen all day) → «Значит, всё будет готовиться сразу» (so everything will cook at once).
4. Panel `/manager`: knowledge base, queue of new images, reasons for leaving.

Other cases: «Садовая, 18, корпус 2» (Sadovaya, 18, building 2; triggers an address check request), «позовите оператора» (call an operator).
The choice of comparison depends on the accumulated knowledge base (`runtime/knowledge.json`; delete it to start over).

## How it works

| Part | File | How it works |
|---|---|---|
| Recognition and synthesis | `app/speech.py` | GigaAM-v3 and Piper via sherpa-onnx, locally |
| Utterance parsing | `app/nlu.py` | rules: address, tasks, router, consent, group by wording, retelling |
| Knowledge base | `app/knowledge.py` | vetted comparisons; order: customer's words → confirmed in the group → default |
| Dialogue and order | `app/agent.py` | one agent for chat and call; only tariffs available at the address |
| Analytics | `app/analytics.py` | funnel, what was not understood, reasons for leaving, new images for review |

No large language model is used and no models are fine-tuned per group: "learning" is just counters
of understood and not-understood comparisons per group. The retelling is checked by keywords, which is a rough check.

## Research background

- Talevski et al. (2020), teach-back, PLoS ONE: https://journals.plos.org/plosone/article/file?id=10.1371%2Fjournal.pone.0231350&type=printable
- Tetzlaff et al. (2025), expertise reversal, Learning and Instruction: https://www.pedocs.de/frontdoor.php?la=en&source_opus=34113&nr=1&anker=start&zeitschriftentitel=Learning+and+instruction&zeitschriftenjahr=2025&zeitschriftenband=98
- Gentner, Loewenstein (2002), analogies: https://groups.psych.northwestern.edu/gentner/papers/GentnerLoewenstein02a.pdf
- Shaw, Gordon (2021), elderspeak, Innovation in Aging: https://academic.oup.com/innovateage/article/5/3/igab023/6314228
- Pashler et al. (2008), "learning styles": https://pubmed.ncbi.nlm.nih.gov/26162104/
- Novofon survey (2025, ages 18–55, **pensioners not covered**): https://www.cnews.ru/news/line/2025-10-15_novofon_raskryto_otnoshenie

These support the hypothesis from medicine and education; they are not proof that it works in selling internet access.

## Checks

```bash
python -m unittest                  # dialogue scenarios
python scripts/simulate.py          # 12 synthetic voices → docs/simulation.json
python scripts/phone_check.py       # telephone band (needs ffmpeg)
python scripts/cost_model.py        # cost estimate (needs openpyxl)
```

Recording the video needs `playwright`, Chromium, `ffmpeg`, a running server and an empty `runtime/`.

Results as of 29.11.2026: 12 of 12 voice scenarios, word error rate 9%; on 18 caller lines, 10% in normal
audio and 11% in the telephone band. This is **not an independent evaluation**: the phrases were invented by the authors, the voices are synthetic,
and the scenarios were used during debugging.

## Data and limitations

- Tariffs and router: the public SkyNet website, viewed 28.11.2026, links in `data/catalog.json`. Some promotions are open for connection until 30.11.2026; the catalog is a snapshot and does not update itself.
- Prices of the T-tariffs differ between pages of the site; taken from `/internet/tarify/`.
- Addresses and coverage in `data/addresses.json` are **demo data**.
- Persona age is imitated by pitch and tempo; these are not recordings of people. The agent does not determine age from voice.
- The Mbit/s need estimate is a heuristic. Personal data in a pilot requires consent and protection.
- The call is emulated in the browser; telephony is not connected.
- Orders and dialogues are kept in process memory. The panel has no authentication; the server listens on `127.0.0.1` only.

## Third-party model licenses

GigaAM is MIT. Piper voices: `denis`, `dmitri` use a CC0 dataset; `ruslan` is CC BY-NC-SA 4.0 (non-commercial);
the dataset license of `irina` is not stated. In the product the mascot speaks with the `denis` voice; `ruslan` and `irina`
are used only for demo visitors. The models are not included in the repository.

On 27.11.2026 the GigaAM repository got v4 with streaming recognition. It is a candidate for the pilot and was not tested here.
