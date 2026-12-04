// Isolated world, top frame. The worker sends this only to a tab it owns.
chrome.runtime.onMessage.addListener((message, sender, respond) => {
  if (sender.id !== chrome.runtime.id || message.op !== "follow_link") return;
  const link = location.href === message.from && Array.from(document.links).find(anchor =>
    anchor.href === message.url && anchor.getClientRects().length > 0);
  if (!link) {
    respond(false);
    return;
  }
  link.target = "_self";
  link.click();
  respond(true);
});
