# extension/: naver-scrap adapter (beta)

A thin Chrome MV3 extension that lets `server/ext_bridge.py` drive the owner's own Chrome. It holds no Naver
logic: it takes `{id, op, args}` over `ws://127.0.0.1:8765` and answers `{id, ok, result | error}`.
Why it exists and how the listing uses it: [server/docs/EXTENSION.md](../server/docs/EXTENSION.md).

## Install (once)

1. Chrome -> `chrome://extensions` -> turn on **Developer mode** (top right).
2. **Load unpacked** -> choose this `extension/` folder.
3. The card "naver-scrap adapter" appears. It connects by itself whenever a bridge runs (an alarm wakes it every
   30 s, so a server started later is found within ~30 s); with no bridge running, Chrome logs
   `ERR_CONNECTION_REFUSED`: harmless.

After any change in this folder: **reload** the card (circular arrow) and check the version: the card shows it, and
the server log prints `ext-bridge: extension connected (v<version>)` once it connects (`/health` then says
`"extension": "connected"`; the version should equal `extension/manifest.json`).

## Ops

| Op | Does |
|---|---|
| `hello` | version |
| `tab_open {url}` / `tab_close {tabId}` / `tabs` | its own tabs (and the tabs they open) |
| `links {tabId, sourceUrl}` | read visible anchor URLs on the unchanged source page, including same-origin frames |
| `follow_link {tabId, sourceUrl, url}` | click the exact visible anchor on the unchanged source page, including same-origin frames, in the top tab and wait for navigation |
| `wait_load {tabId, timeoutMs}` | until the tab's load is complete |
| `page {tabId, headChars}` | url, title, the first `headChars` of the HTML |
| `query {tabId, selector}` | first visible match: rect, text, value, href |
| `click {tabId, selector}` | mouse move + click (debugger input); returns `newTabId` if a tab opened |
| `type {tabId, text}` / `key {tabId, key}` | key-by-key text; Enter / Escape / Tab |
| `scroll {tabId, dy}` | mouse wheel (debugger input) |
| `back {tabId}` | the browser's Back in that tab (a category tab after a product read, 0.4.9) |
| `captures {tabId, pattern}` | the page's own answers copied since the last call: `/ns/v1/` (listing), `/channels/` + `/products/` (a product page's product answer) and `/channels/` + `/categories/` + `/products?` (a seller category page's products, 0.4.8) |
| `screenshot {tabId}` | PNG data URL (debugger) |

## Safety

- Host permission covers `*.naver.com`. A separate generic content script reads/clicks links on Google redirect notices, Google Sheets HTML views (`/spreadsheets/d/*/htmlview*`; the server selects `NAVER_STORE_SHEET_URL`), and Naver. Google editors and other document types are outside its scope; only tabs it opened can be driven.
- The bridge listens on 127.0.0.1 and accepts `chrome-extension://` origins only.
- While a tab is driven Chrome shows "naver-scrap adapter started debugging this browser": expected; closing it
  stops the input.

Offline link-operation checks: `node --test extension/test_follow_link.cjs`.

Version 0.4.7 removes the fixed spreadsheet ID: after this one upgrade/reload, changing
`NAVER_STORE_SHEET_URL` only requires a server restart. No extension changes for a new Sheet.
