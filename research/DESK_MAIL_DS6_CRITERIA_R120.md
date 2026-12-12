# DS6: mail settings and the outbound ledger in the Desk (Round 120P)

Written before any code. Follows #376 (send after a signature): today mail can be set up only with environment variables,
and nothing in the Desk shows what was sent.

## What is built

- `rct_control_plane/mail_settings.py`: the non-secret settings (sender address, SMTP host, port, STARTTLS, the allow list of
  recipients) in `<data>/mail.json`; the password sealed like the model keys (DPAPI on Windows, a 0600 file elsewhere) in
  `<data>/keys/mail_password.dat`. Both are loaded into the process's environment at start; a variable already set in the
  environment wins, and the view says so.
- `GET /v1/desk/mail` (state + ledger), `POST /v1/desk/mail` (save settings), `POST /v1/desk/mail/password` and
  `POST /v1/desk/mail/password/forget`. Owner routes only.
- `outbound_send.ledger(persistence, limit)`: the rows of `outbound_messages` (recipients, status, times, message id,
  approval id, error). Subject and body exist only as hashes there, so none is shown.
- A "Mail" panel on the Connect page: the form, whether sending is ready (and what is missing), and the ledger.

## Rules (each a test; a failed rule is reported as failed)

- **M1** The password is never returned by any route, never written to `mail.json`, never in an audit row, and never in the
  page; the view says only whether one is saved.
- **M2** `mail_password.dat` is left out of every backup (also with `--include-keys`) and refused by the agent's read
  tools and shell (`secret_paths`), like `model_keys.dat`.
- **M3** Validation: an address must match the same address rule as `outbound_send`; the port is 1-65535; the host is a
  host name or an address with no scheme, path, space or line break; at most 50 allowed recipients, each a valid address
  or `@domain`. Invalid input is refused with a reason and nothing is saved.
- **M4** Saving takes effect in the running process for the variables it set before; a variable set from outside the Desk
  is not overwritten, and the view marks it `from_environment`.
- **M5** After saving, `outbound_send.ready()` is None when address, host and password are present; the view's `ready`
  matches it.
- **M6** Each save and each password change writes an audit row (`mail_settings`, action `saved` / `password_saved` /
  `password_forgotten`) with the field names that changed, never values of the password.
- **M7** The ledger lists what `outbound_send.send` wrote, newest first, without subject or body text.
- **M8** A person token gets 403 on every mail route (owner only).
- **M9** The panel passes axe (WCAG 2.2 AA) in Thai and English at 1280 and 375 px with no sideways scroll; the password
  field is `type=password` with `autocomplete=off`.

## Not claimed

That mail is delivered by any provider; that the sealed file resists someone who can act as this Windows account (DPAPI
binds the file to the account, not to a separate secret).
