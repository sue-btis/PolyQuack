# M05 — Private dashboard VM QA log

## Deploy, 2026-12-09
- VM checkout switched to `feat/private-dashboard/josueDev` at `093448d`, then pulled to `1f99089` (DEC-13/DEC-14). The `switch` first failed with `invalid reference` because the branch had not been pushed yet; it succeeded after the push.
- Ingestion not restarted (its code did not change); the hourly evaluation picked up the new code (`18:22` run: `0 runs started, 38 decisions, 0 deferred`).

## Tunnel
- `duma-sidon` does not resolve from the author's computer; the tunnel uses the VM address.
- Local port 8765 on the author's computer was already taken by an unrelated local `python -m http.server` (PID 56856), and Windows let `ssh -L 8765` bind beside it, so the browser reached that server ("Directory listing for /"). With local port 8766 (`ssh -t -L 8766:127.0.0.1:8765 …`) the dashboard answered. README updated: any free local port.

## Page with real data
- `093448d`: `200` in 0.52 s (`curl.exe`), 42 KB; sources up to date; run 7 (E1 variant 2) day 1 of 28 with its 38 pairs. Observations that led to DEC-13 and DEC-14: pairs without a position showed "no data", and each pair listed the same ~8 per-instrument gaps.
- `1f99089`: `200` in 0.26 s (main thread's `curl` through the tunnel). Sources list each source's gaps of the last 24 h once (e.g. Polymarket book: 10 final gaps, mostly `empty_book`); pairs without a position show "flat" and "—"; the pair gap column shows a count (8); spread hour shown (18:00, the latest decided hour at 19:11).
- Checked through the tunnel in the main thread's built-in browser; the request log shows no request from the author's own browser in that session.

## Process lifecycle
- After an earlier session ended, a dashboard process stayed alive on the VM and held port 8765 (`OSError: [Errno 98] Address already in use` on the next start); it was stopped by hand. How that session was closed is unknown.
- Session closed with Ctrl-C at 19:1x: `sudo ss -ltnp | grep 8765` afterwards prints nothing — the process ends cleanly on Ctrl-C.

## Coexistence with ingestion (ASM-1)
- `journalctl -u polyquack-ingestion --since "1 hour ago" | grep -Ei "write failed|locked|traceback"`: no output.
- Evaluation journal: `18:22:04 … 0 runs started, 38 decisions, 0 deferred`.

## Not captured
- `sudo ss -ltnp | grep 8765` while the dashboard is running (expected `127.0.0.1:8765` only). Repository evidence: the server binds `HOST = "127.0.0.1"` and the bind mutation is killed by `test_ac1_the_server_binds_to_loopback_only`.
