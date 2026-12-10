// client/js/ws_client.js - WebSocket transport: reconnect, sync, pending list, dedup
const WSClient = (() => {
  let ws = null, token = null, shouldRun = false;
  let lastSeenId = Number(localStorage.getItem("last_seen_id") || 0);
  const pending = new Map();   // client_msg_id -> payload waiting for its ack
  const shown = new Set();     // server_ids already displayed (prevents duplicates)
  let onMessage = () => {}, onStatus = () => {};

  // fallback for browsers/phones where crypto.randomUUID is unavailable over plain http
  function newId() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return Date.now() + "-" + Math.random().toString(36).slice(2);
  }

  function connect(tok, handlers) {
    token = tok;
    shouldRun = true;
    onMessage = handlers.onMessage;
    onStatus = handlers.onStatus || (() => {});
    open();
  }

  function open() {
    ws = new WebSocket(`ws://${location.host}/ws?token=${encodeURIComponent(token)}`);
    ws.onopen = () => {
      onStatus("online");
      ws.send(JSON.stringify({type: "sync", last_seen_id: lastSeenId}));     // catch up
      for (const p of pending.values()) ws.send(JSON.stringify(p));          // resend unacked
    };
    ws.onmessage = (ev) => handle(JSON.parse(ev.data));
    ws.onclose = () => {
      onStatus("offline");
      if (shouldRun) setTimeout(open, 1000);                                 // reconnect after 1 s
    };
    ws.onerror = () => ws.close();
  }

  function handle(m) {
    if (m.type === "ack") pending.delete(m.client_msg_id);
    else if (m.type === "message") deliver(m);
    else if (m.type === "history") m.messages.forEach(deliver);
  }

  function deliver(m) {
    if (shown.has(m.server_id)) return;       // already displayed, skip
    shown.add(m.server_id);
    lastSeenId = Math.max(lastSeenId, m.server_id);
    localStorage.setItem("last_seen_id", lastSeenId);
    onMessage(m);
  }

  function sendChat(to, text, isGroup = false) {
    const payload = {type: "chat", client_msg_id: newId(), to, is_group: isGroup,
                     text, ts: Date.now() / 1000};
    pending.set(payload.client_msg_id, payload);
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(payload));
    return payload.client_msg_id;
  }

  return {connect, sendChat};
})();