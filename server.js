require("dotenv").config();
const express = require("express");
const helmet = require("helmet");
const rateLimit = require("express-rate-limit");
const Database = require("better-sqlite3");
const crypto = require("crypto");
const path = require("path");

const app = express();
const db = new Database("monter.sqlite");
const PORT = Number(process.env.PORT || 3000);
const PREFIX = (process.env.KEY_PREFIX || "MONTER").replace(/[^A-Z0-9_-]/gi, "").toUpperCase();
const TTL_HOURS = Math.max(1, Number(process.env.KEY_TTL_HOURS || 24));
const ADMIN_USER = process.env.ADMIN_USER || "admin";
const ADMIN_PASSWORD = process.env.ADMIN_PASSWORD || "change-this-password";
const SESSION_SECRET = process.env.SESSION_SECRET || "development-only-change-me";

db.pragma("journal_mode = WAL");
db.exec(`
CREATE TABLE IF NOT EXISTS keys (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  key_value TEXT UNIQUE NOT NULL,
  created_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL,
  revoked INTEGER NOT NULL DEFAULT 0,
  note TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS gate_sessions (
  token TEXT PRIMARY KEY,
  created_at INTEGER NOT NULL,
  completed INTEGER NOT NULL DEFAULT 0,
  used INTEGER NOT NULL DEFAULT 0
);
`);
app.use(helmet({ contentSecurityPolicy: false }));
app.use(express.json({ limit: "20kb" }));
app.use(express.static(path.join(__dirname, "public")));
app.use("/api/", rateLimit({ windowMs: 60_000, limit: 90, standardHeaders: true, legacyHeaders: false }));

function safeEqual(a, b) {
  const aa = Buffer.from(String(a || ""));
  const bb = Buffer.from(String(b || ""));
  return aa.length === bb.length && crypto.timingSafeEqual(aa, bb);
}
function admin(req, res, next) {
  const header = req.headers.authorization || "";
  const encoded = header.startsWith("Basic ") ? header.slice(6) : "";
  let pair = "";
  try { pair = Buffer.from(encoded, "base64").toString("utf8"); } catch {}
  const i = pair.indexOf(":");
  const user = i >= 0 ? pair.slice(0, i) : "";
  const pass = i >= 0 ? pair.slice(i + 1) : "";
  if (safeEqual(user, ADMIN_USER) && safeEqual(pass, ADMIN_PASSWORD)) return next();
  res.set("WWW-Authenticate", 'Basic realm="MONTER Admin"');
  return res.status(401).json({ error: "Admin authentication required" });
}
function makeKey() {
  return `${PREFIX}-${crypto.randomBytes(4).toString("hex").toUpperCase()}-${crypto.randomBytes(4).toString("hex").toUpperCase()}`;
}
function createKey(note = "") {
  const now = Date.now();
  const key = makeKey();
  db.prepare("INSERT INTO keys(key_value,created_at,expires_at,note) VALUES(?,?,?,?)")
    .run(key, now, now + TTL_HOURS * 3600_000, String(note).slice(0,120));
  return { key, expiresAt: now + TTL_HOURS * 3600_000 };
}
function gateUrls() {
  return [1,2,3,4].map(n => process.env[`GATE_URL_${n}`] || "");
}
function sign(value) {
  return crypto.createHmac("sha256", SESSION_SECRET).update(value).digest("hex");
}
function validGateToken(token) {
  if (!token || typeof token !== "string" || token.length > 200) return false;
  const row = db.prepare("SELECT * FROM gate_sessions WHERE token=?").get(token);
  return !!row && !row.completed && Date.now() - row.created_at < 2 * 3600_000;
}
app.get("/api/config", (req,res) => {
  res.json({ steps: 4, configured: gateUrls().every(Boolean), keyTtlHours: TTL_HOURS });
});
app.post("/api/gate/start", (req,res) => {
  const urls = gateUrls();
  if (!urls.every(Boolean)) return res.status(503).json({ error: "Admin chưa cấu hình đủ 4 đường dẫn." });
  const raw = crypto.randomBytes(24).toString("hex");
  const token = `${raw}.${sign(raw)}`;
  db.prepare("INSERT INTO gate_sessions(token,created_at) VALUES(?,?)").run(token, Date.now());
  res.json({ token, links: urls });
});
// This demo records a user's return/click. It is NOT proof that an external shortener
// completion occurred. For production, replace this with signed callbacks from the
// authorized link provider.
app.post("/api/gate/step", (req,res) => {
  const { token, step } = req.body || {};
  if (!validGateToken(token)) return res.status(400).json({ error: "Phiên không hợp lệ hoặc đã hết hạn." });
  if (![1,2,3,4].includes(Number(step))) return res.status(400).json({ error: "Bước không hợp lệ." });
  const row = db.prepare("SELECT * FROM gate_sessions WHERE token=?").get(token);
  const prior = row.completed || 0;
  if (Number(step) !== prior + 1) return res.status(409).json({ error: "Hãy hoàn thành các bước theo thứ tự." });
  if (step === 4) {
    db.prepare("UPDATE gate_sessions SET completed=1 WHERE token=?").run(token);
    return res.json({ completed: true });
  }
  // Store progress in completed as the number of steps returned from.
  db.prepare("UPDATE gate_sessions SET completed=? WHERE token=?").run(Number(step), token);
  res.json({ completed: false, nextStep: Number(step)+1 });
});
app.post("/api/gate/claim", (req,res) => {
  const { token } = req.body || {};
  const row = db.prepare("SELECT * FROM gate_sessions WHERE token=?").get(token);
  if (!row || !row.completed || row.used || Date.now()-row.created_at > 2*3600_000)
    return res.status(400).json({ error: "Chưa hoàn thành đủ 4 bước hoặc phiên đã được sử dụng." });
  const result = createKey("Issued through four-step MONTER gate");
  db.prepare("UPDATE gate_sessions SET used=1 WHERE token=?").run(token);
  res.json({ key: result.key, expiresAt: result.expiresAt });
});
app.post("/api/keys/verify", (req,res) => {
  const { key } = req.body || {};
  if (!key || typeof key !== "string") return res.status(400).json({ valid: false, reason: "missing_key" });
  const row = db.prepare("SELECT * FROM keys WHERE key_value=?").get(key.trim());
  const valid = !!row && !row.revoked && row.expires_at > Date.now();
  res.json({ valid, expiresAt: row ? row.expires_at : null, reason: valid ? "valid" : "invalid_or_expired" });
});
app.get("/api/admin/keys", admin, (req,res) => {
  const rows = db.prepare("SELECT id,key_value,created_at,expires_at,revoked,note FROM keys ORDER BY id DESC LIMIT 300").all();
  res.json(rows);
});
app.post("/api/admin/keys", admin, (req,res) => {
  const result = createKey(req.body?.note || "Created by admin");
  res.json(result);
});
app.post("/api/admin/keys/:id/revoke", admin, (req,res) => {
  const info = db.prepare("UPDATE keys SET revoked=1 WHERE id=?").run(Number(req.params.id));
  res.json({ revoked: info.changes === 1 });
});
app.get("/health", (req,res) => res.json({ ok: true }));
app.listen(PORT, () => console.log(`MONTER running on port ${PORT}`));
