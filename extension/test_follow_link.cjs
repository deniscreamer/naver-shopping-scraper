// Offline: the generic link reader/clicker must use the current document, including its table frame.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const source = fs.readFileSync(__dirname + '/follow_link.js', 'utf8');

function harness() {
  let handler;
  const anchor = { href: 'https://www.google.com/url?q=https://smartstore.naver.com/cellardoor',
    target: '_blank', getClientRects: () => [1], scrollIntoView() {}, click() { this.clicked = true; } };
  const child = { links: [anchor], querySelectorAll: () => [] };
  const document = { links: [], querySelectorAll: () => [{ contentDocument: child }] };
  vm.runInNewContext(source, { document, location: { href: 'https://example.test/list' },
    chrome: { runtime: { id: 'ours', onMessage: { addListener(fn) { handler = fn; } } } } });
  return { anchor, send(op, more = {}, sender = 'ours') {
    let response;
    handler({ op, from: 'https://example.test/list', ...more }, { id: sender }, r => { response = r; });
    return response;
  } };
}

test('lists the actual anchor in a same-origin frame and clicks it in the top tab', () => {
  const h = harness();
  assert.equal(h.send('links').links[0].href, h.anchor.href);
  assert.equal(h.send('follow_link', { url: h.anchor.href }), true);
  assert.equal(h.anchor.clicked, true);
  assert.equal(h.anchor.target, '_top');
});

test('does not click a missing, hidden, stale-source or foreign-sender link', () => {
  const h = harness();
  assert.equal(h.send('follow_link', { url: 'https://other.test' }), false);
  assert.equal(h.send('follow_link', { url: h.anchor.href, from: 'https://other.test' }), false);
  assert.equal(h.send('follow_link', { url: h.anchor.href }, 'foreign'), undefined);
  h.anchor.getClientRects = () => [];
  assert.equal(h.send('follow_link', { url: h.anchor.href }), false);
  assert.equal(h.anchor.clicked, undefined);
});
