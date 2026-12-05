# EMCdeskCompanion

Hackathon Karlsruhe: a desk companion robot that keeps your Obsidian second brain and holds you accountable.

- Design: [docs/design.md](docs/design.md)
- Build plan and task split: [docs/plan.md](docs/plan.md)

## Setup (macOS)

```bash
brew install python@3.12 portaudio
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in keys
```

Run the tests:

```bash
pytest -v
```
