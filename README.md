# Coding Agent (Mistral Agents SDK)

Ein konversationeller Code-Agent für Softwareentwicklung: Du beschreibst eine
Programmieraufgabe in natürlicher Sprache, der Agent klärt offene Fragen,
versteht das vorhandene Repository, implementiert Änderungen, führt Tests und
Builds aus und erklärt seine Ergebnisse. Folgefragen laufen in derselben Session
— der Agent behält Repository und Kontext bei.

## Aufbau

- **main.py** — der Agent (`agents.Agent`, Modell `mistral-large-4`) mit:
  - **Environment:** `MistralSandbox` (Mistral-verwalteter Container; Werkzeuge:
    `read_file`, `write_file`, `edit`, `bash`; Image mit git, gh, rg, uv, Node).
  - **Bash-Netzwerk:** `Network.all()` — nötig für `git clone`, Paket-Installation
    und Tests, die externe Abhängigkeiten laden.
  - **Git-Identität:** `GitIdentity`-Sandbox-Hook, damit `git commit` funktioniert.
  - **Permission-Policy** (alles nicht Genannte fragt nach):
    - `read_file` läuft immer.
    - `write_file`/`edit` laufen immer — außer bei Änderungen an Git-Einstellungen
      (`.git/config`, `.gitattributes`, …), die nachfragen.
    - `bash`: eine feste Allowlist (Lesen/Suchen: `ls`, `cat`, `rg`, `git log`,
      …; Tests/Builds: `pytest`, `uv run pytest`, `npm test`, `cargo test`,
      `go test`, `make test`, …). Verkettete Befehle (`;`, `|`, `&`, `$`, Backtick,
      Umleitung) fragen immer. Alles andere fragt.
- **test_coding_agent.py** — testet die Permission-Policy mit `ScriptedModel`
  (ohne Modell, ohne API-Key, in einem temporären `DangerousLocalSandbox`).

## Lokal ausführen

Voraussetzung: dein Mistral-Account braucht **Pay-as-you-go** (API-Zugang);
das kostenlose Vibe-/Studio-Budget (z. B. 8,50 €/Monat) deckt die Agent-API
nicht. Modell-Verbrauch wird nach Token abgerechnet; ein Spending-Limit im
[Admin-Panel](https://admin.mistral.ai) begrenzt das Maximum.

Ohne Cloud-Sandbox, direkt im aktuellen Ordner (deinem Projekt-Repository):

```bash
echo 'MISTRAL_API_KEY=<dein-key>' > .env
echo 'CODING_AGENT_SANDBOX=local' >> .env
uv run --env-file .env agents chat      # interaktiver Chat im Terminal
uv run --env-file .env agents chat -m "Erkläre die Projektstruktur"
```

Jeder `agents chat`-Start ist eine eigene Session; innerhalb des Chats merkt
sich der Agent alles. Im Lokal-Modus laufen seine Befehle direkt auf deinem
Rechner im aktuellen Verzeichnis — die Permission-Policy erlaubt Lesen,
Editieren und die Befehls-Allowlist; alles andere (auch verkettete Befehle)
musst du im Chat freigeben. Nichts läuft außerhalb des Projektordners.

Tests (kein API-Key nötig):

```bash
ALLOW_DANGEROUS_LOCAL_HOST=1 uv run python -m unittest test_coding_agent -v
```

Modell: Standard ist `mistral-medium-latest` (`CODING_AGENT_MODEL` überschreibt,
z. B. `magistral-medium-latest` für stärkeres Reasoning). `mistral-large-4`
braucht einen höheren Tarif.

## Auf Mistral Cloud bereitstellen (verwaltetes Deployment, optional)

Voraussetzungen:

- **Pay-as-you-go aktiviert** (Free-Plan: Cap 0 managed Deployments → 403),
- GitHub-Repository mit diesem Projekt und verbundener GitHub-Connector im
  Mistral Studio (die Plattform klont das Projekt darüber).
- `MISTRAL_API_KEY` eines Nutzers mit Workflows-Rolle (z. B. Developer) und —
  wegen der Sandbox — der Rolle **Mistral Cloud User** (`cloud_user`).
- Mistral CLI (`mistral`).

```bash
git add -A && git commit -m "Coding agent" && git push
mistral agents deploy
```

Das Deployment baut den gepushten Commit mit dem mitgelieferten `Dockerfile`
und hostet den Agenten bei Mistral; Sessions sind dauerhaft und überstehen
Neustarts. Danach gilt:

```bash
mistral agents chat coding-agent        # direkt ausprobieren
mistral agents logs coding-agent        # Logs lesen
mistral agents shutdown coding-agent    # Depot stilllegen
```

Der Agent heißt `coding-agent` (siehe `name=` in `main.py`); der Name ist der
Schlüssel des Deployments. Programmatisch (aus deiner App):

```python
from mistralai import agents

agent = agents.Agent.load_from(agent_name="coding-agent")
session = await agent.start_session()
state = await session.run("Fix den fehlgeschlagenen Test in tests/test_api.py")
state = await session.run("Warum hast du Zeile 42 geändert?")
await session.cancel()
```

## Interaktion über Vibe

Nach dem Deployment ist der Agent unter **Managed Agents** in Mistral Studio
sichtbar; der Deploy-Befehl liefert eine URL der Form

```
https://chat.mistral.ai/managed-agents/coding-agent?source=agents_api&shareContext=...
```

Diesen Link in Vibe Code Web öffnen — dort chattest du mit dem Agenten wie in
einem Chat-Fenster: Aufgabe beschreiben, Folgefragen stellen, Freigaben
(approvals) für nachfragepflichtige Befehle direkt im Chat erteilen, laufende
Turns lenken oder stoppen. Jeder Turn erscheint zusätzlich als Trace in
Mistral Studio (Modell- und Tool-Aufrufe).

## Anpassen

- **Allowlist erweitern** (z. B. weiterer Testrunner): `READ_ONLY` bzw.
  `BUILD_AND_TEST` in `main.py`.
- **Strenger stellen**: in der `bash`-Regel `decision="ask"` belassen und die
  Allowlisten leeren; oder `permission_mode="ask"` auf dem Agent, damit jede
  Tool-Nutzung freigegeben werden muss.
- **Anderes Modell**: `model=` in `build_agent()` (z. B. `magistral-medium-latest`).
