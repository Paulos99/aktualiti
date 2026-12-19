import assert from "node:assert/strict";
import { validate, buildText, parseContact } from "./worker.js";

// 1. Valid phone without name and without sphere
{
  const r = validate({ phone: "+7 (999) 123-45-67", agree: true });
  assert.deepEqual(r.errors, []);
  assert.equal(r.out.contact_type, "phone");
  const txt = buildText(r.out, "https://aktuality.ru/");
  assert.match(txt, /Имя: не указано/);
  assert.match(txt, /Телефон: \+7 \(999\) 123-45-67/);
  assert.match(txt, /Сфера: не указана/);
  assert.ok(txt.startsWith("#заявка_сайт\nНовая заявка с aktuality.ru"));
}

// 2. Valid Telegram @username without name
{
  const r = validate({ contact: "@pavel_test", agree: true });
  assert.deepEqual(r.errors, []);
  assert.equal(r.out.contact_type, "telegram");
  assert.equal(r.out.contact, "@pavel_test");
  const txt = buildText(r.out, "https://aktuality.ru/");
  assert.match(txt, /Telegram: @pavel_test \(https:\/\/t\.me\/pavel_test\)/);
}

// 3. Valid t.me/username normalized to @username
{
  const r = validate({ phone: "https://t.me/alina_smm", name: "Алина", sphere: "Салон красоты", agree: "yes" });
  assert.deepEqual(r.errors, []);
  assert.equal(r.out.contact_type, "telegram");
  assert.equal(r.out.contact, "@alina_smm");
  const txt = buildText(r.out, "https://aktuality.ru/");
  assert.match(txt, /Имя: Алина/);
  assert.match(txt, /Telegram: @alina_smm/);
  assert.match(txt, /Сфера: Салон красоты/);
}

// 4. Empty contact fails
{
  const r = validate({ name: "Иван", agree: true });
  assert.ok(r.errors.includes("contact_required"));
}

// 5. Invalid contact formats fail
for (const bad of ["12345", "@ab", "@12345", "abc@mail.ru", "привет", "+7 (999) abc"]) {
  const r = validate({ phone: bad, agree: true });
  assert.ok(r.errors.includes("contact_invalid"), "Expected invalid for: " + bad);
}

// 6. Missing agree fails
{
  const r = validate({ phone: "@pavel_test", agree: false });
  assert.ok(r.errors.includes("agree_required"));
}

console.log("WORKER_TESTS_OK: all 6 groups passed");

// 7. Startup team chat: only «бот» word or @tag, no plain replies
{
  const { dropReason } = await import("./worker.js");
  const S = { id: -1005661103217, type: "supergroup" };
  const u = (m) => ({ update_id: 1, message: { message_id: 1, from: { id: 5 }, chat: S, ...m } });
  assert.equal(dropReason(u({ text: "бот, привет" })), null);
  assert.equal(dropReason(u({ caption: "Бот глянь" })), null);
  assert.equal(dropReason(u({ text: "эй @aktuality_mail_bot", entities: [{ type: "mention", offset: 3, length: 19 }] })), null);
  assert.equal(dropReason(u({ text: "ок", reply_to_message: { from: { is_bot: true, username: "aktuality_mail_bot" } } })), "not_addressed");
  assert.equal(dropReason(u({ text: "работа" })), "not_addressed");
  assert.equal(dropReason({ update_id: 2, message: { message_id: 1, from: { id: 5 }, chat: { id: -100123, type: "group" }, text: "бот" } }), "other_chat");
  console.log("WORKER_TESTS_OK: group 7 passed");
}
