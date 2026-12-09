# Desk D6: the Connect page (Round 120O; written before any code)

Source: plan item D6 in `DELENTIA_ROUND120O_OPENBOT_UI_TEARDOWN_AND_DESK_DESIGN_PLAN.md` (E11: a page of connected tools with a trust level each). The structure comes from OpenBot; the trust levels are Delentia's own and are read from the owner's configuration, never guessed.

## What is built

1. **`desk_connect.build()` and `GET /v1/desk/connect`.** Owner-only and read-only. The response has three parts.
   - **External tool servers** from `external_mcp` (the owner's `mcp_servers.json`), one entry per server:
     - its name and whether it is on;
     - the kind:
       - "local program": the command's file name only, never its arguments;
       - "remote": the scheme and host only, never the path or the query;
       - "your HTTP service": the OpenAPI bridge, recognised by its module name;
     - the declared region and whether it is persistent;
     - whether the tool list is pinned by hash;
     - whether OAuth is set;
     - the names of the environment variables it receives. Names only, never their values.
   - **Trust levels per server**, as the owner configured them:
     - **read-only tools**: run after the gate judges them;
     - **taint-exempt tools**: still run after the episode has read outside text;
     - **all other tools**: wait for a signature on every call.
   - **Config state:**
     - the config file path, and whether it exists;
     - a broken file gives zero servers plus its error text (the runtime exposes nothing in that case either).
   - **Bundled starter skills:** how many exist and how many are installed in the skill library.
   - **Forged tools:** active and turned-off counts. The page links to the Forge page.
2. **The Desk page `/connect`**, in the Connect group. It shows:
   - one card per server, with its trust levels as badges;
   - how to add a server: the config path, `delentia mcp list` and `inspect`, and the bridge command that prints a config entry;
   - the starter-skills line and the forged-tools line.

   The page has no delete button and no button that changes anything (zero-delete: a server is turned off by `"enabled": false` in the file).

## Pass rules

- **N1.** With no config file: zero servers, `config_exists = false`, and no error.
- **N2.** A config with:
  - a local server whose arguments hold a token-like string;
  - a remote server whose URL has a path and a query;
  - a bridge server.

  The response never contains the arguments, the URL path or query, or any environment variable value (the test sets one). The kinds and trust lists are right.
- **N3.** A broken config: zero servers and the error text. The route still answers 200.
- **N4.** Owner-only (the route is not in `PERSON_ROUTES`) and read-only (a POST gets 405).
- **N5.** The nav-model reach test passes with `/connect` added.
- **N6.** axe (WCAG 2.2 AA) reports 0 violations on `/connect`, both with servers and with none, in TH and EN, at 1280 px and 375 px, with no sideways scroll.
- **N7.** `tsc`, `eslint`, the GUI node tests and `next build` pass.

## Not in this item

- Adding or editing a server from the Desk. The file stays the owner's to edit.
- Connecting to a server to list its tools live. `delentia mcp inspect` does that, and it starts the server's program.
