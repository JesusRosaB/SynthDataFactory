# Regenerating the README visuals

Everything in `docs/assets/` (screenshots and GIFs) was captured from the real running stack; nothing is mocked.

| Script | Produces | Needs |
|---|---|---|
| `capture_ui.py` | `01-...12-*.png`, `hero.gif`, `schema-builder.gif`, `run-control.gif` | Stack running on a **fresh** data volume at http://localhost, [`agent-browser`](https://www.npmjs.com/package/agent-browser) (`npm i -g agent-browser && agent-browser install`), `pip install pillow`, Internet for the Swagger page |
| `capture_terminal.py` | `install-terminal.gif` | Docker, `git`, `openssl`, Pillow. Runs the quick-start commands for real in a temp clone and renders the **real output** as terminal frames |

```bash
docker compose up -d                               # fresh volume: docker compose down -v first
python docs/assets/capture/capture_ui.py           # --base http://localhost --out docs/assets
python docs/assets/capture/capture_terminal.py --repo . --branch master   # stop the stack first (ports 80/8000)
```

The UI script registers a user called `demo` and launches a few small simulations, so run it against a throwaway
stack (`docker compose -p sdf-docs ...`) and remove the generated `data_output/` files afterwards.
The AI assistant is intentionally not captured: it needs a personal Groq key (without one its button is hidden).

The compose file uses fixed `container_name`s (`sdf_redis`, `sdf_api`, `sdf_frontend`), so the default stack and a
capture stack started with `-p sdf-docs` cannot coexist: stop the default stack first (`docker compose down`).

`docs/check_links.py` verifies that every relative link and image in the docs resolves.
