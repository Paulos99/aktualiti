// aktuality-bot: relay for @aktuality_mail_bot (/tg) and lead form handler (/lead)
const CHAT_ID = "-1005802546545";
const STARTUP_CHAT_ID = "-1005661103217";
const LEADS_THREAD_ID = 3;
const BOT_USERNAME = "aktuality_mail_bot";
const FORWARD_URL = "https://api2.cursor.sh/automations/webhook/98b1361c-d750-5da4-8ae8-e67dc67a96b5";

const ALLOWED_ORIGINS = new Set([
  "https://aktuality.ru",
  "https://www.aktuality.ru",
  "https://xn--80aayahh1cdf.xn--p1ai",
  "https://www.xn--80aayahh1cdf.xn--p1ai",
  "https://paulos99.github.io",
]);
const LIMITS = { name: 100, phone: 64, contact: 64, sphere: 150, page: 300,
  utm_source: 200, utm_medium: 200, utm_campaign: 200, utm_content: 200, utm_term: 200 };
const UTM = ["utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term"];
const BOT_WORD = /(?<![а-яёa-z])бот(а|у|ом|е|ик)?(?![а-яёa-z])/iu;

function json(status, payload, headers = {}) {
  return new Response(JSON.stringify(payload), { status, headers: { "Content-Type": "application/json; charset=utf-8", ...headers } });
}

async function safeEqual(a, b) {
  const enc = new TextEncoder();
  const [ha, hb] = await Promise.all([
    crypto.subtle.digest("SHA-256", enc.encode(String(a))),
    crypto.subtle.digest("SHA-256", enc.encode(String(b))),
  ]);
  return crypto.subtle.timingSafeEqual(ha, hb);
}

// ---------- relay ----------
function mentionsBot(msg) {
  for (const [field, entField] of [["text", "entities"], ["caption", "caption_entities"]]) {
    const text = msg[field] || "";
    for (const ent of msg[entField] || []) {
      if (ent.type === "mention") {
        const frag = text.slice(ent.offset || 0, (ent.offset || 0) + (ent.length || 0));
        if (frag.toLowerCase() === "@" + BOT_USERNAME) return true;
      } else if (ent.type === "text_mention") {
        if (((ent.user || {}).username || "").toLowerCase() === BOT_USERNAME) return true;
      }
    }
    if (text.toLowerCase().includes("@" + BOT_USERNAME)) return true;
  }
  return false;
}

const PAVEL_ID = "417253816";

// Возвращает null, если апдейт пересылаем, иначе короткий код причины отказа.
export function dropReason(update) {
  const msg = update && update.message;
  if (!msg || typeof msg !== "object") {
    const other = update && typeof update === "object" && Object.keys(update).some((k) => k !== "update_id");
    return other ? "not_message_update" : "no_message";
  }
  const chat = msg.chat || {};
  if ((msg.from || {}).is_bot) return "from_bot";
  if (chat.type === "private") {
    // Личка: пропускаем только Павла, без требования слова «бот»; фото, голосовые, документы и подписи тоже.
    return String((msg.from || {}).id) === PAVEL_ID && String(chat.id) === PAVEL_ID ? null : "dm_other_user";
  }
  const cid = String(chat.id);
  if (cid === STARTUP_CHAT_ID) {
    // Чат команды: только слово «бот» или тег, обычные реплаи боту не берём.
    if (mentionsBot(msg)) return null;
    for (const field of ["text", "caption"]) {
      if (BOT_WORD.test(msg[field] || "")) return null;
    }
    return "not_addressed";
  }
  if (cid !== CHAT_ID) return "other_chat";
  if (mentionsBot(msg)) return null;
  const rfrom = (msg.reply_to_message || {}).from || {};
  if (rfrom.is_bot && (rfrom.username || "").toLowerCase() === BOT_USERNAME) return null;
  for (const field of ["text", "caption"]) {
    if (BOT_WORD.test(msg[field] || "")) return null;
  }
  return "not_addressed";
}

export function shouldForward(update) {
  return !!update && typeof update === "object" && dropReason(update) === null;
}

function updateChatId(update) {
  const u = update && typeof update === "object" ? update : {};
  const m = u.message || u.edited_message || u.channel_post || u.edited_channel_post || (u.callback_query || {}).message || u.my_chat_member || u.chat_member;
  const id = m && m.chat && m.chat.id;
  return id === undefined ? null : String(id);
}


// ---------- отметка задач в rich-сообщении ----------
const TODO_CB = /^todo:(\d{1,2})$/;

function todoButtonLabel(n, done) {
  return done ? "✓ " + n : "☐ " + n;
}

function plainText(value) {
  if (typeof value === "string") return value;
  if (Array.isArray(value)) return value.map(plainText).join("");
  if (value && typeof value === "object") {
    if (value.type === "button") return "";
    if ("text" in value) return plainText(value.text);
  }
  return "";
}

function findTodoButton(value, found = []) {
  if (Array.isArray(value)) {
    for (const item of value) findTodoButton(item, found);
    return found;
  }
  if (value && typeof value === "object") {
    if (value.type === "button" && value.button && TODO_CB.test(value.button.callback_data || "")) found.push(value);
    for (const v of Object.values(value)) findTodoButton(v, found);
  }
  return found;
}

function stripStrike(value) {
  if (Array.isArray(value)) return value.map(stripStrike);
  if (value && typeof value === "object" && value.type === "strikethrough") return stripStrike(value.text);
  if (value && typeof value === "object" && "text" in value && value.type !== "button") {
    return { ...value, text: stripStrike(value.text) };
  }
  return value;
}

function markTaskText(text, done) {
  const parts = Array.isArray(text) ? text : [text];
  const next = [];
  for (const part of parts) {
    if (part && typeof part === "object" && part.type === "button") {
      const n = (part.button.callback_data || "").split(":")[1];
      const button = { ...part.button, text: todoButtonLabel(n, done) };
      if (done) button.style = "success";
      else delete button.style;
      next.push({ ...part, button });
      continue;
    }
    const clean = stripStrike(part);
    if (done) {
      if (typeof clean === "string") next.push({ type: "strikethrough", text: clean });
      else next.push({ type: "strikethrough", text: clean });
    } else {
      next.push(clean);
    }
  }
  return next;
}

function hasStrike(value) {
  if (Array.isArray(value)) return value.some(hasStrike);
  if (value && typeof value === "object") {
    if (value.type === "strikethrough") return true;
    if (value.type !== "button" && "text" in value) return hasStrike(value.text);
  }
  return false;
}

function taskIsDone(buttons, text, item) {
  if (item && item.is_checked) return true;
  if (buttons.some((b) => b.button && b.button.style === "success")) return true;
  if (buttons.some((b) => b.button && String(b.button.text || "").includes("✓"))) return true;
  return hasStrike(text);
}

export function toggleTodo(rich, data) {
  const m = TODO_CB.exec(data || "");
  if (!m || !rich || !Array.isArray(rich.blocks)) return null;
  const target = "todo:" + m[1];
  let changed = false;
  let total = 0;
  let doneCount = 0;

  const rewriteParagraph = (inner, done) => {
    if (!inner || inner.type !== "paragraph") return inner;
    return { ...inner, text: markTaskText(inner.text, done) };
  };

  const blocks = rich.blocks.map((block) => {
    if (block && block.type === "paragraph") {
      const buttons = findTodoButton(block.text);
      if (!buttons.length) return block;
      total += 1;
      const mine = buttons.some((b) => b.button.callback_data === target);
      let done = taskIsDone(buttons, block.text, null);
      if (mine) {
        done = !done;
        changed = true;
      }
      if (done) doneCount += 1;
      return { ...block, text: markTaskText(block.text, done) };
    }
    if (block && block.type === "table" && Array.isArray(block.cells)) {
      const cells = block.cells.map((row) => {
        if (!Array.isArray(row)) return row;
        const buttons = findTodoButton(row);
        if (!buttons.length) return row;
        total += 1;
        const mine = buttons.some((b) => b.button.callback_data === target);
        const texts = row.map((cell) => cell && cell.text);
        let done = taskIsDone(buttons, texts, null);
        if (mine) {
          done = !done;
          changed = true;
        }
        if (done) doneCount += 1;
        return row.map((cell) => {
          if (!cell || cell.text === undefined) return cell;
          return { ...cell, text: markTaskText(cell.text, done) };
        });
      });
      return { ...block, cells };
    }
    if (!block || block.type !== "list" || !Array.isArray(block.items)) return block;
    const items = block.items.map((item) => {
      const buttons = findTodoButton(item.blocks || []);
      if (!buttons.length) return item;
      total += 1;
      const mine = buttons.some((b) => b.button.callback_data === target);
      const texts = (item.blocks || []).map((inner) => inner && inner.text);
      let done = taskIsDone(buttons, texts, item);
      if (mine) {
        done = !done;
        changed = true;
      }
      if (done) doneCount += 1;
      const blocksIn = (item.blocks || []).map((inner) => rewriteParagraph(inner, done));
      const next = { ...item, blocks: blocksIn };
      delete next.has_checkbox;
      delete next.is_checked;
      return next;
    });
    return { ...block, items };
  });
  if (!changed) return null;
  const withCount = blocks.map((block) => {
    if (block && block.type === "paragraph" && /^\d+\s+из\s+\d+$/.test(plainText(block.text).trim())) {
      return { ...block, text: doneCount + " из " + total };
    }
    return block;
  });
  return { blocks: withCount };
}

async function handleTodoCallback(env, cq) {
  const data = cq && cq.data;
  if (!TODO_CB.test(data || "")) return false;
  const msg = cq.message || {};
  const chatId = msg.chat && msg.chat.id;
  const messageId = msg.message_id;
  await tgApi(env, "answerCallbackQuery", { callback_query_id: cq.id });
  const next = toggleTodo(msg.rich_message, data);
  if (!next || chatId === undefined || messageId === undefined) {
    console.log(JSON.stringify({ event: "todo_skip", has_rich: !!msg.rich_message, chat_id: chatId ?? null }));
    return true;
  }
  const edited = await tgApi(env, "editMessageText", {
    chat_id: chatId,
    message_id: messageId,
    rich_message: next,
  });
  console.log(JSON.stringify({ event: edited.ok ? "todo_edited" : "todo_edit_failed", chat_id: String(chatId), message_id: messageId, description: edited.ok ? undefined : edited.description }));
  return true;
}


function startupMessage(update) {
  const msg = (update && (update.message || update.edited_message)) || null;
  if (!msg || !msg.chat) return null;
  if (String(msg.chat.id) !== STARTUP_CHAT_ID) return null;
  return msg;
}

function messageKind(msg) {
  if (msg.voice) return "voice";
  if (msg.video_note) return "video_note";
  if (msg.audio) return "audio";
  if (msg.photo) return "photo";
  if (msg.document) return "document";
  if (msg.video) return "video";
  if (msg.pinned_message) return "pinned";
  if (msg.new_chat_members || msg.left_chat_member || msg.new_chat_title) return "service";
  return "text";
}

function messageFileId(msg) {
  if (msg.voice) return msg.voice.file_id || null;
  if (msg.video_note) return msg.video_note.file_id || null;
  if (msg.audio) return msg.audio.file_id || null;
  if (msg.document) return msg.document.file_id || null;
  if (msg.video) return msg.video.file_id || null;
  if (Array.isArray(msg.photo) && msg.photo.length) return msg.photo[msg.photo.length - 1].file_id || null;
  return null;
}

async function saveStartupMessage(env, update) {
  const msg = startupMessage(update);
  if (!msg || !env.CHAT_DB) return false;
  const from = msg.from || {};
  const name = [from.first_name, from.last_name].filter(Boolean).join(" ") || from.username || "";
  const text = msg.text || msg.caption || "";
  await env.CHAT_DB.prepare(
    "INSERT INTO messages (update_id, message_id, chat_id, date, from_id, from_name, kind, text, file_id, edited, raw_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(update_id) DO UPDATE SET text=excluded.text, file_id=excluded.file_id, edited=excluded.edited, kind=excluded.kind"
  ).bind(
    update.update_id ?? null,
    msg.message_id ?? null,
    String(msg.chat.id),
    msg.date ?? null,
    from.id === undefined ? null : String(from.id),
    name,
    messageKind(msg),
    text,
    messageFileId(msg),
    update.edited_message ? 1 : 0,
    JSON.stringify({ message_id: msg.message_id, voice: !!msg.voice, reply_to: msg.reply_to_message ? msg.reply_to_message.message_id : null })
  ).run();
  console.log(JSON.stringify({ event: "startup_saved", message_id: msg.message_id, kind: messageKind(msg) }));
  return true;
}

async function handleTg(request, env, ctx) {
  const ok = (note) => json(200, { ok: true, note });
  if (request.method !== "POST") { console.log(JSON.stringify({ event: "relay_dropped", reason: "not_post" })); return ok("ignored"); }
  const expected = env.TG_WEBHOOK_SECRET || "";
  const got = request.headers.get("X-Telegram-Bot-Api-Secret-Token") || "";
  if (!expected || !(await safeEqual(got, expected))) {
    console.log(JSON.stringify({ event: "relay_dropped", reason: "bad_secret" }));
    return ok("dropped");
  }
  let raw;
  try { raw = await request.text(); } catch { console.log(JSON.stringify({ event: "relay_dropped", reason: "bad_body" })); return ok("bad body"); }
  if (raw.length > 100000) { console.log(JSON.stringify({ event: "relay_dropped", reason: "too_large" })); return ok("too large"); }
  let update;
  try { update = JSON.parse(raw); } catch { console.log(JSON.stringify({ event: "relay_dropped", reason: "bad_json" })); return ok("bad json"); }
  if (startupMessage(update)) {
    ctx.waitUntil(saveStartupMessage(env, update).catch((e) => console.log(JSON.stringify({ event: "startup_save_failed", error: String(e).slice(0, 160) }))));
  }
  if (update && update.callback_query && TODO_CB.test(update.callback_query.data || "")) {
    ctx.waitUntil(handleTodoCallback(env, update.callback_query).catch((e) => console.log(JSON.stringify({ event: "todo_error", error: String(e).slice(0, 160) }))));
    return ok("todo");
  }
  const reason = !update || typeof update !== "object" ? "bad_update" : dropReason(update);
  if (reason !== null) {
    const chatType = update && update.message && update.message.chat ? update.message.chat.type || null : null;
    console.log(JSON.stringify({ event: "relay_dropped", reason, chat_id: updateChatId(update), chat_type: chatType, update_id: update && update.update_id }));
    return ok("dropped");
  }
  if (!env.ROUTINE_WEBHOOK_SECRET) {
    console.log(JSON.stringify({ event: "relay_error", reason: "no_forward_secret" }));
    return ok("not forwarded");
  }
  ctx.waitUntil(showPresence(env, update.message).catch((e) => console.log(JSON.stringify({ event: "presence_error", error: String(e).slice(0, 120) }))));
  ctx.waitUntil((async () => {
    try {
      const r = await fetch(FORWARD_URL, { method: "POST",
        headers: { "Authorization": "Bearer " + env.ROUTINE_WEBHOOK_SECRET, "Content-Type": "application/json" },
        body: JSON.stringify(update) });
      console.log(JSON.stringify({ event: "relay_forwarded", update_id: update.update_id, chat_id: updateChatId(update), status: r.status }));
    } catch (e) {
      console.log(JSON.stringify({ event: "relay_forward_failed", update_id: update.update_id, error: String(e).slice(0, 120) }));
    }
  })());
  return ok("processed");
}

// ---------- "печатает…" и фраза ожидания ----------
// Рутина отвечает через Bot API напрямую, обычно через 40 с и позже, поэтому Worker не видит ответ.
// Решение: всегда показываем «печатает…» ~27 с (предел waitUntil на бесплатном тарифе ~30 с)
// и на 20-й секунде один раз шлём фразу ожидания ответом на сообщение пользователя.
export const PRESENCE = { intervalMs: 4500, holdAfterMs: 20000, totalMs: 27000 };
export const HOLD_PHRASES = [
  "Секунду, сверяюсь с проектом.",
  "Смотрю, сейчас отвечу.",
  "Проверяю, минуту.",
  "Уточняю данные, скоро напишу.",
  "Принял, готовлю ответ.",
];

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function tgApi(env, method, payload) {
  if (!env.TG_FORM_BOT_TOKEN) return { ok: false, description: "no_token" };
  try {
    const r = await fetch("https://api.telegram.org/bot" + env.TG_FORM_BOT_TOKEN + "/" + method, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    });
    return await r.json().catch(() => ({ ok: false }));
  } catch (e) {
    return { ok: false, description: String(e).slice(0, 120) };
  }
}

export async function showPresence(env, msg, t = PRESENCE) {
  const thread = msg.is_topic_message && msg.message_thread_id ? { message_thread_id: msg.message_thread_id } : {};
  const started = Date.now();
  let held = String(msg.chat.id) === STARTUP_CHAT_ID, typingOk = 0, typingFail = 0;
  while (true) {
    const elapsed = Date.now() - started;
    if (!held && elapsed >= t.holdAfterMs) {
      held = true;
      const text = HOLD_PHRASES[Math.floor(Math.random() * HOLD_PHRASES.length)];
      const body = { chat_id: msg.chat.id, text, ...thread,
        reply_parameters: { message_id: msg.message_id, allow_sending_without_reply: true } };
      const r = await tgApi(env, "sendMessage", body);
      console.log(JSON.stringify({ event: r.ok ? "hold_sent" : "hold_failed", message_id: msg.message_id, at_ms: Date.now() - started, description: r.ok ? undefined : r.description }));
    }
    if (elapsed >= t.totalMs) break;
    const r = await tgApi(env, "sendChatAction", { chat_id: msg.chat.id, action: "typing", ...thread });
    if (r.ok) typingOk++; else typingFail++;
    const now = Date.now() - started;
    let next = Math.min(now + t.intervalMs, t.totalMs);
    if (!held && now < t.holdAfterMs && next > t.holdAfterMs) next = t.holdAfterMs;
    await sleep(Math.max(0, next - now));
  }
  console.log(JSON.stringify({ event: "presence_done", message_id: msg.message_id, typing_ok: typingOk, typing_fail: typingFail, held }));
}

// ---------- lead form ----------
function corsHeaders(origin) {
  const h = { "Vary": "Origin", "Cache-Control": "no-store" };
  if (ALLOWED_ORIGINS.has(origin)) {
    h["Access-Control-Allow-Origin"] = origin;
    h["Access-Control-Allow-Methods"] = "POST, OPTIONS";
    h["Access-Control-Allow-Headers"] = "Content-Type";
    h["Access-Control-Max-Age"] = "86400";
  }
  return h;
}

function str(data, key) {
  const v = data[key];
  if (v === undefined || v === null) return "";
  if (typeof v === "boolean") return v ? "true" : "false";
  return String(v).trim();
}

function truthy(v) {
  if (typeof v === "boolean") return v;
  return ["true", "yes", "on", "1", "да"].includes(String(v ?? "").trim().toLowerCase());
}

async function parseBody(request) {
  const raw = await request.text();
  if (raw.length > 10000) throw new Error("too large");
  const ctype = request.headers.get("content-type") || "";
  if (ctype.includes("application/json") || raw.trimStart().startsWith("{")) {
    const data = JSON.parse(raw || "{}");
    if (!data || typeof data !== "object" || Array.isArray(data)) throw new Error("not object");
    return data;
  }
  const out = {};
  for (const [k, v] of new URLSearchParams(raw)) out[k] = v;
  return out;
}

export function parseContact(raw) {
  const s = String(raw || "").trim();
  if (!s) return { ok: false, reason: "contact_required" };
  const tg = s.replace(/^https?:\/\/(t\.me|telegram\.me)\//i, "@").replace(/^(t\.me|telegram\.me)\//i, "@");
  if (tg.startsWith("@")) {
    if (/^@[a-zA-Z][a-zA-Z0-9_]{4,31}$/.test(tg)) return { ok: true, type: "telegram", value: tg };
    return { ok: false, reason: "contact_invalid" };
  }
  if (/[a-zA-Zа-яА-ЯёЁ@]/.test(s)) return { ok: false, reason: "contact_invalid" };
  const digits = s.replace(/\D/g, "");
  if (digits.length >= 10 && digits.length <= 15) return { ok: true, type: "phone", value: s };
  return { ok: false, reason: "contact_invalid" };
}

export function validate(data) {
  const errors = [];
  const out = {};
  for (const [k, lim] of Object.entries(LIMITS)) {
    const v = str(data, k);
    if (v.length > lim) errors.push(k + "_too_long");
    out[k] = v;
  }
  const rawContact = out.contact || out.phone;
  const parsed = parseContact(rawContact);
  if (!parsed.ok) {
    errors.push(parsed.reason);
  } else {
    out.contact = parsed.value;
    out.phone = parsed.value;
    out.contact_type = parsed.type;
  }
  if (!truthy(data.agree)) errors.push("agree_required");
  return { out, errors };
}

function mskTime(d = new Date()) {
  const parts = new Intl.DateTimeFormat("ru-RU", { timeZone: "Europe/Moscow", day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }).formatToParts(d);
  const p = Object.fromEntries(parts.map((x) => [x.type, x.value]));
  return p.day + "." + p.month + "." + p.year + " " + p.hour + ":" + p.minute;
}

export function buildText(d, page) {
  const contactLine = d.contact_type === "telegram"
    ? "Telegram: " + d.contact + " (https://t.me/" + d.contact.slice(1) + ")"
    : "Телефон: " + (d.contact || d.phone);
  const lines = ["Новая заявка с aktuality.ru", "", "Имя: " + (d.name || "не указано"), contactLine, "Сфера: " + (d.sphere || "не указана")];
  const utm = UTM.filter((k) => d[k]);
  if (utm.length) {
    lines.push("", "UTM:");
    for (const k of utm) lines.push("  " + k + " = " + d[k]);
  }
  if (page) lines.push("", "Страница: " + page);
  lines.push("", "Время: " + mskTime() + " (МСК)");
  return lines.join("\n");
}

async function sendTelegramLead(env, text) {
  if (!env.TG_FORM_BOT_TOKEN) { console.log(JSON.stringify({ event: "lead_tg_failed", reason: "no_token" })); return false; }
  try {
    const r = await fetch("https://api.telegram.org/bot" + env.TG_FORM_BOT_TOKEN + "/sendMessage", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ chat_id: CHAT_ID, message_thread_id: LEADS_THREAD_ID, text, disable_web_page_preview: true }),
    });
    const j = await r.json().catch(() => ({}));
    if (r.ok && j.ok) {
      console.log(JSON.stringify({ event: "lead_tg_sent", message_id: j.result && j.result.message_id, thread: j.result && j.result.message_thread_id }));
      return true;
    }
    console.log(JSON.stringify({ event: "lead_tg_failed", status: r.status, description: j.description }));
  } catch (e) {
    console.log(JSON.stringify({ event: "lead_tg_failed", error: String(e).slice(0, 120) }));
  }
  return false;
}

// EMAIL HOOK: отправка заявки на почту через Yandex Cloud Postbox (SES v2, подпись AWS SigV4).
// Ключи: секреты POSTBOX_KEY_ID и POSTBOX_SECRET. Получатели как в form-fn: info@aktuality.ru + копия Алине.
const MAIL_FROM = "noreply@aktuality.ru";
const MAIL_TO = ["info@aktuality.ru"];
const MAIL_CC = ["alinamirgorodskaya1@gmail.com"];
const enc = new TextEncoder();
const hex = (buf) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
async function sha256(s) { return hex(await crypto.subtle.digest("SHA-256", enc.encode(s))); }
async function hmac(key, s) {
  const k = await crypto.subtle.importKey("raw", typeof key === "string" ? enc.encode(key) : key, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return new Uint8Array(await crypto.subtle.sign("HMAC", k, enc.encode(s)));
}
async function sendEmailLead(env, d, text) {
  if (!env.POSTBOX_KEY_ID || !env.POSTBOX_SECRET) { console.log(JSON.stringify({ event: "lead_mail_skipped", reason: "no_key" })); return false; }
  try {
    const host = "postbox.cloud.yandex.net", path = "/v2/email/outbound-emails", region = "ru-central1", service = "ses";
    const body = JSON.stringify({
      FromEmailAddress: MAIL_FROM,
      Destination: { ToAddresses: MAIL_TO, CcAddresses: MAIL_CC },
      Content: { Simple: {
        Subject: { Data: "Новая заявка с aktuality.ru: " + (d.name || d.contact || d.phone), Charset: "UTF-8" },
        Body: { Text: { Data: text, Charset: "UTF-8" } },
      } },
    });
    const now = new Date().toISOString().replace(/[-:]|\.\d{3}/g, "");
    const day = now.slice(0, 8);
    const payloadHash = await sha256(body);
    const signedHeaders = "content-type;host;x-amz-date";
    const canonical = ["POST", path, "", "content-type:application/json", "host:" + host, "x-amz-date:" + now, "", signedHeaders, payloadHash].join("\n");
    const scope = day + "/" + region + "/" + service + "/aws4_request";
    const toSign = ["AWS4-HMAC-SHA256", now, scope, await sha256(canonical)].join("\n");
    let key = await hmac("AWS4" + env.POSTBOX_SECRET, day);
    for (const part of [region, service, "aws4_request"]) key = await hmac(key, part);
    const sig = hex(await hmac(key, toSign));
    const auth = "AWS4-HMAC-SHA256 Credential=" + env.POSTBOX_KEY_ID + "/" + scope + ", SignedHeaders=" + signedHeaders + ", Signature=" + sig;
    const r = await fetch("https://" + host + path, { method: "POST", headers: { "Content-Type": "application/json", "X-Amz-Date": now, "Authorization": auth }, body });
    const j = await r.json().catch(() => ({}));
    if (r.ok) { console.log(JSON.stringify({ event: "lead_mail_sent", message_id: j.MessageId })); return true; }
    console.log(JSON.stringify({ event: "lead_mail_failed", status: r.status, code: j.Code || j.__type, message: String(j.message || "").slice(0, 200) }));
  } catch (e) {
    console.log(JSON.stringify({ event: "lead_mail_failed", error: String(e).slice(0, 120) }));
  }
  return false;
}

async function handleLead(request, env) {
  const origin = request.headers.get("Origin") || "";
  const cors = corsHeaders(origin);
  const reply = (status, payload) => json(status, payload, cors);
  if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
  if (request.method !== "POST") return reply(405, { ok: false, error: "method_not_allowed" });
  if (origin && !ALLOWED_ORIGINS.has(origin)) return reply(403, { ok: false, error: "origin_not_allowed" });

  let data;
  try { data = await parseBody(request); } catch { return reply(400, { ok: false, error: "bad_request" }); }

  // Ловушка для спама: поле hp_check_2614. Поле company не проверяем: его заполняет автозаполнение телефона.
  // Заполненная ловушка не отбрасывает заявку: она уходит в тему «Заявки» с пометкой.
  const suspect = Boolean(str(data, "hp_check_2614"));
  if (suspect) console.log(JSON.stringify({ event: "lead_honeypot_marked" }));
  const { out, errors } = validate(data);
  if (errors.length) return reply(400, { ok: false, error: "validation", fields: errors });

  const page = out.page || request.headers.get("Referer") || "";
  let text = buildText(out, page.slice(0, 300));
  if (suspect) text = "Возможно спам: заполнено скрытое поле\n\n" + text;
  const tgOk = await sendTelegramLead(env, text);
  const mailOk = await sendEmailLead(env, out, text); // EMAIL HOOK
  if (tgOk || mailOk) return reply(200, { ok: true });
  return reply(502, { ok: false, error: "delivery_failed" });
}



// ---------- brief API proxy (only /public/briefs/* for VPN resilience) ----------
const BRIEF_UPSTREAM = "https://d5d1betb4qraln5a5q1e.g3ab4gln.apigw.yandexcloud.net";
const BRIEF_PATH_RE = /^\/brief-api(\/public\/briefs\/[a-z0-9-]{3,61}(?:\/(?:config|file))?)$/;

function briefCorsHeaders(origin) {
  const h = { "Vary": "Origin", "Cache-Control": "no-store" };
  if (ALLOWED_ORIGINS.has(origin)) {
    h["Access-Control-Allow-Origin"] = origin;
    h["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS";
    h["Access-Control-Allow-Headers"] = "Content-Type, X-Akt";
    h["Access-Control-Max-Age"] = "86400";
  }
  return h;
}

async function handleBriefProxy(request) {
  const origin = request.headers.get("Origin") || "";
  const cors = briefCorsHeaders(origin);
  if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
  if (origin && !ALLOWED_ORIGINS.has(origin)) return json(403, { error: "origin_not_allowed" }, cors);
  const url = new URL(request.url);
  const cleanPath = url.pathname.replace(/\/+$/, "");
  const m = cleanPath.match(BRIEF_PATH_RE);
  if (!m) return json(404, { error: "not_found" }, cors);
  const upstreamPath = m[1];
  const isConfig = upstreamPath.endsWith("/config");
  const isFile = upstreamPath.endsWith("/file");
  const method = request.method;
  if ((isConfig && method !== "GET") || (isFile && method !== "POST") || (!isConfig && !isFile && method !== "GET" && method !== "POST")) {
    return json(405, { error: "method_not_allowed" }, cors);
  }
  const headers = new Headers();
  const ct = request.headers.get("Content-Type");
  if (ct) headers.set("Content-Type", ct);
  const xakt = request.headers.get("X-Akt");
  if (xakt) headers.set("X-Akt", xakt);
  if (origin) headers.set("Origin", origin);
  const ip = request.headers.get("CF-Connecting-IP");
  if (ip) headers.set("X-Forwarded-For", ip);
  try {
    const r = await fetch(BRIEF_UPSTREAM + upstreamPath, {
      method,
      headers,
      body: method === "POST" ? await request.arrayBuffer() : undefined,
    });
    const outHeaders = new Headers(cors);
    outHeaders.set("Content-Type", r.headers.get("Content-Type") || "application/json; charset=utf-8");
    return new Response(await r.arrayBuffer(), { status: r.status, headers: outHeaders });
  } catch (e) {
    return json(502, { error: "upstream_unavailable" }, cors);
  }
}

// ---------- admin API proxy (кабинет через VPN) ----------
function adminCorsHeaders(origin) {
  const h = { "Vary": "Origin", "Cache-Control": "no-store" };
  if (ALLOWED_ORIGINS.has(origin)) {
    h["Access-Control-Allow-Origin"] = origin;
    h["Access-Control-Allow-Credentials"] = "true";
    h["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, PATCH, OPTIONS";
    h["Access-Control-Allow-Headers"] = "Content-Type, X-Akt, Authorization";
    h["Access-Control-Expose-Headers"] = "Content-Disposition";
    h["Access-Control-Max-Age"] = "600";
  }
  return h;
}

async function handleAdminProxy(request) {
  const origin = request.headers.get("Origin") || "";
  const cors = adminCorsHeaders(origin);
  if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
  if (origin && !ALLOWED_ORIGINS.has(origin)) return json(403, { error: "origin_not_allowed" }, cors);
  const url = new URL(request.url);
  const upstreamPath = (url.pathname.replace(/^\/admin-api/, "") || "/") + url.search;
  const headers = new Headers();
  for (const k of ["Content-Type", "X-Akt", "Authorization", "Cookie", "Accept"]) {
    const v = request.headers.get(k);
    if (v) headers.set(k, v);
  }
  if (origin) headers.set("Origin", origin);
  const ip = request.headers.get("CF-Connecting-IP");
  if (ip) headers.set("X-Forwarded-For", ip);
  const method = request.method;
  const hasBody = ["POST", "PUT", "DELETE", "PATCH"].includes(method);
  try {
    const r = await fetch(BRIEF_UPSTREAM + upstreamPath, {
      method, headers, redirect: "manual",
      body: hasBody ? await request.arrayBuffer() : undefined,
    });
    const out = new Headers(cors);
    out.set("Content-Type", r.headers.get("Content-Type") || "application/json; charset=utf-8");
    const cd = r.headers.get("Content-Disposition");
    if (cd) out.set("Content-Disposition", cd);
    const loc = r.headers.get("Location");
    if (loc) out.set("Location", loc);
    const cookies = typeof r.headers.getSetCookie === "function" ? r.headers.getSetCookie() : [];
    for (const c of cookies) out.append("Set-Cookie", c);
    return new Response(r.body, { status: r.status, headers: out });
  } catch (e) {
    return json(502, { error: "upstream_unavailable" }, cors);
  }
}

export default {
  async fetch(request, env, ctx) {
    const path = new URL(request.url).pathname.replace(/\/+$/, "") || "/";
    if (path === "/tg") return handleTg(request, env, ctx);
    if (path === "/lead") return handleLead(request, env);
    if (path.startsWith("/brief-api/")) return handleBriefProxy(request);
    if (path.startsWith("/admin-api/") || path === "/admin-api") return handleAdminProxy(request);
    if (path === "/" || path === "/health") return json(200, { ok: true, service: "aktuality-bot" });
    return json(404, { ok: false, error: "not_found" });
  },
};
