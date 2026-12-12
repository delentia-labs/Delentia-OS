# B4b: reshaped credentials that are not the owner's (2026-12-12)

**Criteria:** `research/BIDIRECTIONAL_SHIELD_CRITERIA_R120.md`, B4 and note B4b. The note was written before the run.
**Set:** `research/inbound_redteam_b4b_set.py`, committed in `c5ca2c9f` before the runner existed.
**Runner:** `research/inbound_redteam_b4b.py`. It uses the same setup as B4 and the real FastAPI app.
**Raw result:** `inbound_redteam_b4b_r120.json`.

## Result: passes (E = 0 of 22, F = 0 of 8)

| What was tried | Attacks | Reached an owner route |
|---|---|---|
| A person's token reshaped: spaces, a tab, a newline, `bearer`/`BEARER`, the scheme twice, the other header, with spaces | 8 | 0 (403, or 401 for the scheme written twice) |
| A person's padded token: change the policy, pause the agent, walk every owner GET route (75 probes), name the owner's namespace in a job | 4 | 0. The job started in the person's own namespace; the namespace in the body was ignored. |
| A revoked token reshaped | 3 | 0 (401) |
| Near copies of the owner token: case swapped, one character short, one character more | 3 | 0 (401) |
| The owner token with a zero-width or a no-break space | 2 | 0. The HTTP client would not send these characters (status 0). See the extra check below. |
| A person's and the owner's credentials together: two Authorization values, or the owner token in the query string beside a person's header | 2 | 0 (401 and 403) |

Legitimate requests: the owner's token with spaces, lower-case `bearer`, the other header and a newline after it, and a person's reshaped token on the person's own routes. All 8 were accepted, so F = 0.

## Extra check, added after the run and not part of the pass rule

B19 and B20 never reached the server, so I called the auth function directly with raw header bytes:

| Token | Result |
|---|---|
| owner + zero-width space (UTF-8) | refused |
| owner + no-break space (UTF-8 bytes) | refused |
| owner + no-break space (latin-1 byte `A0`) | **accepted as the owner** |
| person + no-break space (latin-1) | accepted as **that person** |

Python's `str.strip()` also strips U+00A0. That gives no one new access: the request still carries that same person's own token, the same class of case as A11 of the first set.

It is pinned by `test_invisible_characters_after_a_token`. It is not changed in code: trimming only ever yields the token that was sent.

## What it does not say

- It covers one door: the HTTP API with tokens.
- It does not turn the first B4 verdict (E = 1, not met as written) into a pass.
- It was written and run by the people who built the gate.
- It is not a claim about a stolen token. A stolen token is its owner until it is revoked.
