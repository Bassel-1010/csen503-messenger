/**
 * auth.js - login/register logic (Person B).
 *
 * C builds the login/register HTML and calls these functions from ui.js.
 * Exposes one global object, `Auth`, so plain <script> tags are enough
 * (load this file BEFORE ui.js in index.html).
 *
 *   Auth.register(user, pass)  -> {ok, error?}
 *   Auth.login(user, pass)     -> {ok, error?}   (stores token, fires onLogin)
 *   Auth.restore()             -> true/false     (re-login after page reload)
 *   Auth.logout()
 *   Auth.getToken(), Auth.getUsername(), Auth.authHeaders()
 *   Auth.setOnLogin(fn)        -> fn(username) is called after every login
 */
const Auth = (() => {
  const TOKEN_KEY = "chat_token";
  const USER_KEY = "chat_username";
  let onLoginCallback = null;

  // localStorage can throw (private mode), so every access is guarded.
  function store(key, value) {
    try { localStorage.setItem(key, value); } catch (e) { /* ignore */ }
  }
  function load(key) {
    try { return localStorage.getItem(key); } catch (e) { return null; }
  }
  function remove(key) {
    try { localStorage.removeItem(key); } catch (e) { /* ignore */ }
  }

  // POST JSON to the server and return {status, data}.
  // Relative URLs work because the server also serves this page.
  async function postJson(path, body) {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    let data = {};
    try { data = await res.json(); } catch (e) { /* non-JSON error body */ }
    return { status: res.status, data };
  }

  function validInput(username, password) {
    if (!username || !username.trim()) return "Enter a username";
    if (!password || password.length < 4) return "Password must be 4+ characters";
    return null;
  }

  async function register(username, password) {
    const problem = validInput(username, password);
    if (problem) return { ok: false, error: problem };
    try {
      const { status, data } = await postJson("/register",
        { username: username.trim(), password });
      if (status === 200) return { ok: true };
      if (status === 409) return { ok: false, error: "Username already taken" };
      return { ok: false, error: data.detail || "Registration failed" };
    } catch (e) {
      return { ok: false, error: "Cannot reach the server" };
    }
  }

  async function login(username, password) {
    const problem = validInput(username, password);
    if (problem) return { ok: false, error: problem };
    try {
      const { status, data } = await postJson("/login",
        { username: username.trim(), password });
      if (status !== 200) {
        return { ok: false, error: status === 401
          ? "Wrong username or password" : (data.detail || "Login failed") };
      }
      store(TOKEN_KEY, data.token);
      store(USER_KEY, data.username);
      if (onLoginCallback) onLoginCallback(data.username);
      return { ok: true };
    } catch (e) {
      return { ok: false, error: "Cannot reach the server" };
    }
  }

  // After a page reload: reuse the saved token if the server still accepts it.
  async function restore() {
    const token = load(TOKEN_KEY);
    const username = load(USER_KEY);
    if (!token || !username) return false;
    try {
      const res = await fetch("/users", { headers: authHeaders() });
      if (res.status !== 200) { logout(); return false; }   // token expired/unknown
    } catch (e) {
      return false;   // server unreachable: keep the token, caller can retry
    }
    if (onLoginCallback) onLoginCallback(username);
    return true;
  }

  function logout() {
    remove(TOKEN_KEY);
    remove(USER_KEY);
  }

  function getToken() { return load(TOKEN_KEY); }
  function getUsername() { return load(USER_KEY); }

  // Header for HTTP calls; the real-time connection uses ?token=<getToken()>.
  function authHeaders() {
    return { Authorization: "Bearer " + (getToken() || "") };
  }

  function setOnLogin(fn) { onLoginCallback = fn; }

  return { register, login, restore, logout, getToken, getUsername,
           authHeaders, setOnLogin };
})();
