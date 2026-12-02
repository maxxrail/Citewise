# Citewise: 2-minute demo script

**Setup before recording:**
- Run `docker compose up` and wait for the demo seed, or use the live URL.
- Log in once, then sign out, so the recording starts on the login page.
- Browser at 1280×800, zoom 100%, Stridelab selected.
- Total length is about 2:00. Say less than you think you need.

| Time | Screen | Say |
|---|---|---|
| 0:00–0:12 | Login page | "When a buyer asks ChatGPT for the best running shoes for wide feet, there's one answer, not ten links. Citewise measures whether you're in that answer across four AI engines, explains why, and helps fix it." Click **Enter the demo**. |
| 0:12–0:30 | **Overview** | "Four weekly scans of the same 50-question panel. Mention rate is 54%, with a confidence interval: with 50 prompts you need one. Share of voice is 24%." Hover the trend. "And this is how each engine differs: same questions, different answers." |
| 0:30–0:50 | **Prompts & topics** → click the weakest topic → click a prompt | "The questions are clustered into topics, weakest first. Here's one prompt and all four engines' actual answers. Stridelab is highlighted, competitors are shaded, and these are the sources each engine cited." |
| 0:50–1:02 | **Competitors** | "Who gets named instead of us, including companies we weren't tracking. The engines surfaced those for us." |
| 1:02–1:18 | **FactCheck** | "Engines also get facts wrong. Every claim about the brand is checked against its knowledge base. This one says Stridelab sells on Amazon; the knowledge base says it doesn't. And here's the page the engine probably got it from." |
| 1:18–1:40 | **Content** → open the draft in the queue | "So Citewise drafts the fix. Every sentence cites the knowledge base, guardrails block invented stats and fake reviews, and an LLM judge scores each version. Here's what changed between revisions. A human approves." Click **Approve** (locally; the public demo is read-only). |
| 1:40–1:52 | **Crawlers** | "From the server logs: which AI bots read the site, which are real (we check their IPs against the ranges vendors publish), and which pages they crawl that no engine cites." |
| 1:52–2:00 | **Ops & evals** | "Every LLM call is costed, and every component has an eval that gates CI. The demo runs in mock mode, so it never spends a cent. The code is on GitHub." |

**After recording:**
1. Trim the dead time.
2. Add captions (most people watch muted).
3. Export at 1080p and upload unlisted.
4. Put the link in `README.md` (top) and `PROGRESS.md`.
