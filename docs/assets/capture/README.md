# Regenerating the README visuals

Everything in `docs/assets/` (screenshots and GIFs) was captured from the real running stack; nothing is mocked.
UI visuals exist per language: `docs/assets/es/` (used by `README.md`) and `docs/assets/en/` (used by `README.en.md`). `install-terminal.gif` is language-neutral and shared.

| Script | Produces | Needs |
|---|---|---|
| `capture_ui.py --lang es\|en` | `01-...12-*.png`, `hero.gif`, `schema-builder.gif`, `run-control.gif` (+ `13-ai-assistant.png`, `14-ai-result.png`, `ai-assistant.gif` when the AI call succeeds) | Stack running on a **fresh** data volume at http://localhost, [`agent-browser`](https://www.npmjs.com/package/agent-browser) (`npm i -g agent-browser && agent-browser install`), `pip install pillow`, Internet for the Swagger page |
| `capture_terminal.py` | `install-terminal.gif` | Docker, `git`, `openssl`, Pillow. Runs the quick-start commands for real in a temp clone and renders the **real output** as terminal frames |

```bash
docker compose up -d                               # fresh volume: docker compose down -v first
python docs/assets/capture/capture_ui.py --lang es # one run per language, on a fresh volume each time
docker compose down -v && docker compose up -d
python docs/assets/capture/capture_ui.py --lang en # --base http://localhost --out docs/assets/<lang>
python docs/assets/capture/capture_terminal.py --repo . --branch master   # stop the stack first (ports 80/8000)
```

The UI script registers a user called `demo` and launches a few small simulations, so run it against a throwaway
stack (`docker compose -p sdf-docs ...`) and remove the generated `data_output/` files afterwards.
The AI part needs the stack to run with a real `GROQ_API_KEY` (check `GET /api/config/features` -> `ai_enabled: true`); without a key the button is hidden and the AI captures are skipped. If the Groq call fails the script reports it and produces no AI assets (nothing is faked); the model defaults to `openai/gpt-oss-120b` and can be set with `GROQ_MODEL`. The English run switches the UI with the in-app ES/EN toggle and shoots `/en/docs` for Swagger.
On Windows start the `agent-browser` daemon from a plain shell first (e.g. `agent-browser open http://localhost`), otherwise the Python subprocess pipes can hang.

The compose file uses fixed `container_name`s (`sdf_redis`, `sdf_api`, `sdf_frontend`), so the default stack and a
capture stack started with `-p sdf-docs` cannot coexist: stop the default stack first (`docker compose down`).

`docs/check_links.py` verifies that every relative link and image in the docs resolves.
