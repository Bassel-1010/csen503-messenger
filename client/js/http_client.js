// client/js/http_client.js - HTTP polling transport, same interface as WSClient (Person C)
const HTTPClient = (() => {
  let token, handlers, lastSeenId = 0, sending = false;
  const pending = new Map();   // client_msg_id -> message not yet confirmed

  const headers = () => ({"Content-Type": "application/json", Authorization: "Bearer " + token});

  function connect(tok, h) {
    token = tok;
    handlers = h;
    poll();
  }

  // Send waiting messages one at a time, so their order is kept.
  async function flush() {
    if (sending) return;
    sending = true;
    try {
      for (const [id, msg] of pending) {
        const res = await fetch("/api/send", {method: "POST", headers: headers(), body: JSON.stringify(msg)});
        if (res.ok) pending.delete(id);
        else if (res.status === 403 || res.status === 404) {   // rejected: retrying will not help
          pending.delete(id);
          handlers.onError((await res.json()).detail);
        } else break;
      }
    } catch {}                  // network down: keep them and retry on the next poll
    sending = false;
  }

  async function poll() {
    await flush();
    try {
      const res = await fetch("/api/poll?since=" + lastSeenId, {headers: headers()});
      if (res.status === 401) { sessionStorage.clear(); location.reload(); return; }
      if (!res.ok) throw new Error();
      for (const m of (await res.json()).messages) {
        lastSeenId = Math.max(lastSeenId, m.server_id);
        handlers.onMessage(m);
      }
      handlers.onStatus("online");
    } catch { handlers.onStatus("offline"); }
    setTimeout(poll, 1000);     // wait for this request to finish before scheduling the next
  }

  function sendChat(to, text, isGroup = false) {
    const id = Date.now() + "-" + Math.random().toString(36).slice(2);
    pending.set(id, {client_msg_id: id, to, is_group: isGroup, text});
    flush();
    return id;
  }

  return {connect, sendChat};
})();
