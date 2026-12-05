// Isolated world, top frame. The worker sends this only to a tab it owns.
chrome.runtime.onMessage.addListener((message, sender, respond) => {
  if (sender.id !== chrome.runtime.id || !["follow_link", "links"].includes(message.op)) return;
  if (location.href !== message.from) { respond(false); return; }
  // Generic document traversal: HTML tables may render their links in same-origin frames.
  const documents = [];
  function collect(doc) {
    documents.push(doc);
    for (const frame of doc.querySelectorAll("iframe")) {
      try { if (frame.contentDocument) collect(frame.contentDocument); } catch (_) { /* cross-origin frame */ }
    }
  }
  collect(document);
  const anchors = documents.flatMap(doc => Array.from(doc.links));
  if (message.op === "links") {
    respond({ url: location.href, links: anchors.filter(anchor => anchor.getClientRects().length > 0)
      .map(anchor => ({ href: anchor.href })) });
    return;
  }
  const link = anchors.find(anchor =>
    anchor.href === message.url && anchor.getClientRects().length > 0);
  if (!link) {
    respond(false);
    return;
  }
  link.scrollIntoView({ block: "center", inline: "center" });
  link.target = "_top"; // A link in a frame must open in the owned tab, never leave the store embedded.
  link.click();
  respond(true);
});
