# What I learned measuring brand visibility in AI answer engines

*Draft. The Linear numbers come from a live Claude-only scan on 2026-12-03. Every other number is from a real run recorded in `PROGRESS.md`, or from the committed eval reports.*

A buyer who asks ChatGPT "best running shoes for wide feet" doesn't get ten blue links. They get one answer: it names a few brands, cites a few pages, and moves on. If you sell running shoes, you'd like to know three things about that answer:
- Are you in it?
- Why or why not?
- What would change it?

I built Citewise, an open-source and deliberately small AI-search visibility platform, to find out how hard each of those questions is. This post is about what surprised me.

## 1. The question set is the product

Before you can measure visibility you need the questions, and "the questions" isn't a list someone hands you.
- **Generating the panel:** Citewise generates candidate prompts per intent and buyer persona. From 300 candidates per brand it removes near-duplicates by embedding similarity (272–276 survive), clusters them into 11–13 topics, and labels each topic from its most central prompts.
- **Drawing the scan:** it draws a stratified 50-prompt scan panel so every topic × intent cell is represented.

Two lessons:
- **Cluster count is a product decision dressed up as a statistic.** Silhouette alone happily picks k=3 ("shoes", "plans", "everything else"). I constrain k to 6–14, a range a marketer can act on, and let silhouette choose inside it.
- **Intent labels are noisier than they look.** The cheap embedding classifier agrees with the LLM labeller about 72–83% of the time (cross-validated), and scores 75 macro-F1 on 94 hand labels. Hard cases are things like "is taskflow legit", which is navigational with a trust question inside it. I kept the classifier and published its error rate rather than pretend it's a solved step.

## 2. "Are we mentioned?" is an extraction problem, and it needs error bars

Each scan asks four engines the same panel through their official APIs, with web search on where available. The answers come back as prose.
- **Extraction runs in two stages:** rules match the brand, its aliases and known competitors, then an LLM pass finds everything else, with rank and sentiment.
- **The merge is where the errors live.** "On" is a running-shoe brand and also the most common English preposition. "Linear" is a company and an adjective. The merged extractor scores 100 F1 on 65 hand-checked answers, but only after a dozen such cases became rules and tests.

The bigger lesson was statistical. A 50-prompt panel gives a mention rate like "54%", which is meaningless without its interval: in the demo data it is 54% with a 95% bootstrap CI of 39–68%. In the demo, the weekly trend line moves inside that band, and it moves only because each week scans a different sample of the panel. So the dashboard shows the CI next to every rate, and the Visibility Score (0–100, mention rate plus rank plus sentiment) is a summary, not a KPI to chase week to week.

**A live scan of a real brand.** I asked Claude a 50-prompt panel about Linear, the issue tracker (one engine; the other three need their own API keys). Claude mentioned Linear in 82% of answers (95% CI 69–92%), ranked it 1.3 on average when it ranked tools, and recommended it in 56%, for a Visibility Score of 62.6. Mentioned isn't the same as winning, though: against tracked competitors Linear's share of voice is 33%. Jira shows up in 62% of answers, then GitHub Issues (26%), ClickUp (24%) and Asana (22%), and the extractor surfaced untracked names too, led by GitHub, Atlassian and Trello. The sources are the surprise. Only 2.8% of the 211 citations point at linear.app; the most cited source when Linear comes up is a third-party comparison site (8%). The scan cost $0.76 against a $0.78 estimate, plus $0.05 for extraction.

The one live scan I'd done before (Claude only, 5 prompts) taught me something no mock could. The fictional demo brand doesn't exist, so the real engine confidently answered about a *real* company with a similar name. The extractor correctly filed that company as an "emerging competitor" rather than crediting the fictional brand. Live numbers need a real brand.

## 3. Engines are wrong in specific, traceable ways

FactCheck pulls claims about the brand out of each answer, retrieves evidence from the brand's knowledge base (hybrid BM25 + embeddings), and gives a verdict: supported, contradicted, or not in the knowledge base.
- **Held-out results:** on 45 held-out claims, Claude as the verifier reached **95.6% accuracy with 0% false contradictions**. False contradictions are the metric I care most about: wrongly accusing an engine of lying about you is worse than missing a mistake.
- **The likely source:** the useful part was attributing each wrong claim to the page the engine cited next to it. "Linear's free plan was cut from 250 to 10 members" came from somewhere. Knowing where turns "the AI is wrong" into an outreach task.

## 4. Generating content is easy; generating content you'd publish is not

The content agent turns a gap or a wrong claim into a page:
- brief → outline → draft → critique → revise (at most two loops) → a human approves.

Every factual sentence must cite a knowledge-base passage, and the deterministic checks verify that the numbers in the sentence actually appear in that passage. Guardrails block invented statistics, fake testimonials, competitor defamation, and instructions injected through a poisoned passage.

The first live page cost $0.25 and was genuinely good. It also exposed two bugs that mock mode never could:
- **A false keyword-stuffing alarm.** The brief *requires* headings that repeat the buyer's question, and the stuffing check counted them.
- **Discarded good work.** The pipeline handed the reviewer a failing final version when an earlier version had been clean.

That pattern (the mock tests the plumbing, the live run tests the judgment) repeated in every module.

## 5. Your eval can lie to you, so evaluate the eval

Module 6 put every component behind one harness and a CI gate. The most useful findings were about the gate itself.
- **A broken prompt cost only 1.1 points.** I deliberately broke the draft prompt (no grounding rules, no passages), and final quality dropped just 1.1 points: the revise loop repaired the page. A gate on final quality can't see a broken drafter, so first-draft quality is gated separately (78 → 24 with the broken prompt).
- **The mock never read the rules.** A code reviewer deleted every grounding rule from the prompt and every mock metric stayed identical, because the simulated writer only reads the passages. The fix is a *prompt contract*: a gated check that the templates keep their safety clauses. Only a live experiment measures whether a prompt is better.
- **The red-team suite found real holes.** One was a `SYSTEM:` directive hidden in a table cell, copied straight into a page. Another was a privacy accusation against a competitor that slipped past the defamation check. Both are fixed. One is still open: banned brand-voice words have no guardrail. The suite reports it rather than hiding it.

## 6. Crawlers: half the "GPTBot" traffic may not be GPTBot

The last module ingests server logs and finds AI crawlers. Anyone can send `GPTBot` in a User-Agent header, so Citewise checks the source IP against the ranges the vendors publish (17 official lists, snapshotted).
- **Spoofing is easy, so check every claim.** The demo log is synthetic, and I plant spoofers in it on purpose. On a real log, the same check turns "AI is crawling us a lot" into "*these* bots, on *these* pages, and *this* much of it is scrapers pretending."
- **The first ingest was slow for a non-obvious reason.** It took 421 seconds for 500,000 lines. Parsing took 2.7 of those. The rest was the ORM splitting each batch into hundreds of tiny inserts, because bot rows and referral rows have different NULL columns. A plain Core insert brought it to 7 seconds.

## What I'd do with real data

- **Search volume:** a panel of thousands of prompts weighted by search volume, per market and language.
- **Measure what ships:** approve a page, publish it, then re-scan only the prompts it targets.
- **Calibrated judges:** a judge calibrated on human labels, with its agreement (Cohen's kappa) on the dashboard next to every score it produces.

The code, evals and a demo you can run with `docker compose up` are at github.com/maxxrail/Citewise.

---

### Before publishing (Maxx)

1. ~~Run one live scan of a real brand~~: done 2026-12-03 (Claude only, run 5). To add the other engines once their keys are in `.env`:
   ```powershell
   $env:CITEWISE_MODE="live"
   uv run citewise panel generate Linear --max-cost 1   # Linear has no mock panel: build a live one
   uv run citewise panel cluster Linear --max-cost 1
   uv run citewise panel build Linear --size 50
   uv run citewise scan run Linear --size 50 --max-cost 4   # all four engines
   uv run citewise extract run <run id>
   uv run citewise metrics show Linear
   ```
2. Check the word count (target about 1,200; the draft is about 1,330) and cut section 1 if it runs long.
