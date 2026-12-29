# PrepFox

AI-powered practice for AWS Certified Solutions Architect – Professional (SAP-C03).
This is the first implementation of the PrepFox mockup, not an official AWS test simulator.

## Install and run on Ubuntu

Requires Python 3.10+ with the venv module, Git, and (for remote access) an authenticated Tailscale installation. Enable HTTPS certificates on your tailnet beforehand. Codex CLI is optional until you select ChatGPT.

```bash
mkdir -p ~/yamada_arcana
cd ~/yamada_arcana
git clone https://github.com/yamadaarcana/PrepFox.git
cd PrepFox
bash run.sh 8504 8444
```

The script creates a private virtual environment, installs requirements when they change, starts Streamlit at 127.0.0.1:8504, waits for the health endpoint and enables **private** Tailscale Serve on HTTPS port 8444. It prints the actual Tailscale URL. If a local port or Tailscale HTTPS route is used by another app, choose unused ports; the script does not reset existing routes or use Funnel. Only allow trusted tailnet devices to access this single-user app. There is no separate in-app user authentication.

For localhost only: `PREPFOX_LOCAL_ONLY=1 bash run.sh 8504`.

### Every subsequent update

Stop the running PrepFox with Ctrl+C first. Then:

```bash
cd ~/yamada_arcana/PrepFox
git pull --ff-only origin main
bash run.sh 8504 8444
```

Tailscale keeps the configured private route when Streamlit stops. If you want to remove that route, first verify the port still belongs to PrepFox, then use `sudo tailscale serve --https=8444 off`. Do not reset unrelated routes.

## Features in v0.1.0

- SAP-C03 → domain → task → skill hierarchy, with paraphrased study criteria and direct AWS source links. Covers 5 domains, 21 tasks, 115 skills.
- Generate original practice questions for a selected scope or practice already saved questions.
- Independent ChatGPT/Codex or NanoGPT choices for generation and evaluation; searchable Streamlit dropdowns and model catalog refresh.
- Free-text scoring: technical accuracy (40), completeness (30), architecture reasoning (20), terminology (10). Model output is validated, and the score is recomputed from the four criteria.
- Questions and answer history with local timestamps in YYYY/MM/DD HH:mm (JST), persistent bookmarks and the Bookmarks tab.
- Mastery uses latest per-question scores averaged per practiced skill, then across practiced skills. Coverage is shown separately; these are not AWS exam scores.

## Providers

Install/authenticate Codex CLI for ChatGPT with `codex login`. PrepFox invokes it with the selected model using read-only sandbox and never approval, without an OpenAI API key. For NanoGPT, supply a session-only key in Settings or the server environment:
```bash
read -rsp "NanoGPT API key: " NANOGPT_API_KEY
echo
export NANOGPT_API_KEY
bash run.sh
```
Refresh the catalogs to view the models the provider lists. Availability of a model in a dropdown does not guarantee access or successful requests. Provider calls send your prompts and answers to the selected provider and can consume allowance or credits. No credentials are written to study data. The adapter is based on the integration approach in [Story Discovery Multiple Models](https://github.com/yamadaarcana/story_discovery_multiplemodel).

## Data storage (no database)

Study records and preferences live in one human-readable JSON text file:
```text
.prepfox/study.json
```
Writes are file-locked and atomic. You can export a copy from Settings or back up the file with the app stopped. Restore a compatible backup by replacing this file with the app stopped. Set PREPFOX_DATA_DIR to choose an alternative location. The directory is gitignored; never commit your study data or credentials. GitHub code synchronization is ready via git pull; remote study-data sync is deferred until a private backup destination is chosen. Public source code is kept separate from private records.

## Test

```bash
.venv/bin/python -m unittest discover -s tests -v
```
Tests use fake AI responses and don't access paid providers. Confirm live provider access and Tailscale on your Ubuntu host.

## Sources

[Official SAP-C03 guide](https://docs.aws.amazon.com/aws-certification/latest/solutions-architect-professional-03/solutions-architect-professional-03.html). The syllabus uses independently phrased summaries of AWS criteria; click the source links for exact official wording. AI feedback can be incorrect; verify service details against official documentation. These practice questions are original, not actual exam items.
