import site from "../.cloudflare-build/site-config.json";

const clock = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit",
  hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
});
const messageDate = new Intl.DateTimeFormat("en-GB", {
  timeZone: "UTC", day: "2-digit", month: "long", year: "numeric",
});
const formFields = Object.keys(site.formErrors);
const slots = new Map(Object.entries(site.windows).flatMap(([session, window]) =>
  window.times.map(([time, label]) => [time, { session, label }]),
));
const closingTime = Object.values(site.windows).map(window => window.end).sort().at(-1);

function formClock() {
  const parts = Object.fromEntries(clock.formatToParts(new Date()).map(({ type, value }) => [type, value]));
  const today = `${parts.year}-${parts.month}-${parts.day}`;
  const lastDate = new Date(`${today}T00:00:00Z`);
  lastDate.setUTCDate(lastDate.getUTCDate() + site.requestWindowDays);
  return {
    today,
    time: `${parts.hour}:${parts.minute}:${parts.second}`,
    latest: lastDate.toISOString().slice(0, 10),
  };
}

function formHeaders(extra) {
  return { ...site.formHeaders, "Cache-Control": "no-store", ...extra };
}

function cookieName(url) {
  return url.protocol === "https:" ? "__Host-jhc-consultation" : "jhc-consultation";
}

function formToken(request, url) {
  const cookie = request.headers.get("Cookie") || "";
  const prefix = cookieName(url) + "=";
  const value = cookie.split(";").map(item => item.trim()).find(item => item.startsWith(prefix))?.slice(prefix.length);
  return /^[a-f0-9-]{36}$/.test(value || "") ? value : "";
}

async function renderForm(env, url, token, dates, { errors = {}, values = {}, status = 200, headers = {} } = {}) {
  const asset = await env.ASSETS.fetch(new URL("/appointment", url));
  if (!asset.ok) return asset;

  const form = new HTMLRewriter()
    .on('input[name="csrf"]', { element: element => element.setAttribute("value", token) })
    .on("#preferred_date", { element(element) {
      element.setAttribute("min", dates.today);
      element.setAttribute("max", dates.latest);
    } });

  for (const name of ["full_name", "phone", "preferred_date"]) {
    if (values[name]) form.on(`#${name}`, { element: element => element.setAttribute("value", values[name]) });
  }
  for (const name of ["preferred_session", "preferred_time"]) {
    if (values[name]) form.on(`#${name} option`, { element(element) {
      if (element.getAttribute("value") === values[name]) element.setAttribute("selected", "");
    } });
  }
  if (values.consent === "true") {
    form.on("#consent", { element: element => element.setAttribute("checked", "") });
  }
  if (Object.keys(errors).length) {
    form.on("[data-consultation]", { element: element => element.prepend(
      '<p class="notice notice-error" role="alert">Please check the highlighted fields and try again.</p>',
      { html: true },
    ) });
  }
  for (const name of Object.keys(errors)) {
    form.on(`#${name}`, { element(element) {
      element.setAttribute("aria-invalid", "true");
      const description = element.getAttribute("aria-describedby");
      element.setAttribute("aria-describedby", [description, `${name}-error`].filter(Boolean).join(" "));
    } });
    form.on(name === "consent" ? ".consultation-consent > div" : `label[for="${name}"]`, { element(element) {
      const hint = `<small class="field-error" id="${name}-error">${site.formErrors[name]}</small>`;
      if (name === "consent") element.append(hint, { html: true });
      else element.after(hint, { html: true });
    } });
  }
  const content = form.transform(asset);
  return new Response(content.body, { status, headers: formHeaders({
    "Content-Type": "text/html; charset=utf-8", ...headers,
  }) });
}

async function readForm(request) {
  if (request.headers.get("Content-Type")?.split(";")[0].trim() !== "application/x-www-form-urlencoded") return null;
  const reader = request.body?.getReader();
  if (!reader) return null;
  const decoder = new TextDecoder();
  let body = "";
  let size = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > 8192) {
      await reader.cancel();
      return null;
    }
    body += decoder.decode(value, { stream: true });
  }
  return new URLSearchParams(body + decoder.decode());
}

function validate(form, dates) {
  const values = Object.fromEntries(formFields.map(name => [name, form.get(name) || ""]));
  const errors = {};
  const { full_name, phone, preferred_date, preferred_session, preferred_time, consent } = values;
  const name = full_name.trim().replace(/\s+/gu, " ");
  const digits = phone.replace(/[ ().-]/g, "");
  const day = new Date(`${preferred_date}T00:00:00Z`);
  const session = Object.hasOwn(site.windows, preferred_session) ? site.windows[preferred_session] : null;
  const slot = slots.get(preferred_time);
  const noPreference = preferred_session === "any";
  const sameDay = preferred_date === dates.today;

  if (Array.from(name).length < 2 || Array.from(name).length > 100 || /[<>\u0000-\u001f]/u.test(full_name)) errors.full_name = true;
  if (phone.length > 40 || !/^(?:\+91|0091|91|0)?[6-9][0-9]{9}$/.test(digits)) errors.phone = true;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(preferred_date) || Number.isNaN(day.getTime()) ||
      day.toISOString().slice(0, 10) !== preferred_date || preferred_date < dates.today || preferred_date > dates.latest) {
    errors.preferred_date = true;
  }
  if ((!session && !noPreference) || (sameDay && dates.time >= (session?.end || closingTime))) errors.preferred_session = true;
  if (preferred_time && (!slot || (!noPreference && slot.session !== preferred_session) ||
      (sameDay && `${preferred_time}:00` < dates.time))) errors.preferred_time = true;
  if (consent !== "true") errors.consent = true;

  if (Object.keys(errors).length) return { errors, values };
  const message = [
    `Hello ${site.clinic}, I would like to request a consultation with ${site.doctor}.`,
    "",
    `Patient name: ${name}`,
    `Mobile number: +91${digits.slice(-10)}`,
    `Preferred date: ${messageDate.format(day)}`,
    `Preferred session: ${session?.name || site.windows[slot?.session]?.name || "No preference"}`,
    `Preferred time (IST): ${slot?.label || "Flexible"}`,
    "",
    "Please confirm availability. Thank you.",
  ].join("\n");
  return { message };
}

async function submitConsultation(request, env, url) {
  const origin = request.headers.get("Origin");
  const token = formToken(request, url);
  const crossSite = request.headers.get("Sec-Fetch-Site") === "cross-site";
  // The form's no-referrer policy can cause browsers to send Origin: null.
  const differentOrigin = origin && origin !== "null" && origin !== url.origin;
  if (!token || crossSite || differentOrigin) return expiredForm();

  const form = await readForm(request);
  if (!form) return new Response("Please submit the consultation form.", { status: 400, headers: formHeaders() });
  if (form.get("csrf") !== token) return expiredForm();
  if (form.get("website")) return new Response("Please submit the consultation form.", { status: 400, headers: formHeaders() });

  const client = request.headers.get("CF-Connecting-IP") || token;
  const { success } = await env.CONSULTATION_LIMIT.limit({ key: client });
  if (!success) {
    return new Response("Please wait a minute and try again.", { status: 429, headers: formHeaders({ "Retry-After": "60" }) });
  }
  const dates = formClock();
  const result = validate(form, dates);
  if (result.errors) return renderForm(env, url, token, dates, { ...result, status: 422 });

  const whatsapp = new URL(`https://wa.me/${site.whatsapp}`);
  whatsapp.searchParams.set("text", result.message);
  return new Response(null, { status: 303, headers: formHeaders({ Location: whatsapp.href }) });
}

function expiredForm() {
  return new Response("Reopen the consultation form and try again.", { status: 403, headers: formHeaders() });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/api/appointments" && request.method === "POST") {
      return Response.json({ detail: "Please use the consultation form or call the clinic." }, {
        status: 503, headers: formHeaders(),
      });
    }
    if (url.pathname === "/appointment/whatsapp" && request.method === "POST") {
      return submitConsultation(request, env, url);
    }
    if (url.pathname === "/appointment" && request.method === "GET") {
      if (site.diagnosticSlugs.includes(url.searchParams.get("service"))) {
        return env.ASSETS.fetch(new URL("/appointment/online", url));
      }
      const token = formToken(request, url) || crypto.randomUUID();
      const secure = url.protocol === "https:" ? "; Secure" : "";
      const cookie = `${cookieName(url)}=${token}; Path=/; Max-Age=2700; HttpOnly; SameSite=Lax${secure}`;
      return renderForm(env, url, token, formClock(), { headers: { "Set-Cookie": cookie } });
    }
    return env.ASSETS.fetch(request);
  },
};
