/**
 * OgaAI /chat — Cloudflare Pages Function
 *
 * Ported from:
 *   app/intent_parser.py   → parse()
 *   app/actions.py         → dispatch()
 *   app/response_engine.py → buildReply()
 *
 * LLM priority (zero-cost first, paid last):
 *   0. Pollinations.ai        — no key, no account, truly free
 *   1. Cloudflare Workers AI  — no key, Llama 3.1 8B (enable AI binding in CF dashboard)
 *   2. Groq / Gemini / OpenRouter / Cerebras — free-tier keys
 *   3. DeepSeek / Anthropic / OpenAI         — paid keys
 */

export async function onRequestPost(context) {
  const { request, env } = context;

  let body;
  try { body = await request.json(); }
  catch { return json({ reply: 'Invalid request', intent: 'UNKNOWN' }, 400); }

  const text      = (body.message || '').trim();
  const sessionId = body.session_id || 'web_user';

  if (!text) return json({ reply: 'Abeg type something na!', intent: 'UNKNOWN' });

  const parsed = parse(text);
  const action = await dispatch(parsed, sessionId);
  const reply  = await buildReply(parsed, action, text, env);

  return json({ reply, intent: parsed.intent, confidence: parsed.confidence, flags: parsed.flags });
}

// ─── Helpers ──────────────────────────────────────────────────────────────────

function json(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

// ─── Intent constants ─────────────────────────────────────────────────────────

const I = {
  GREETING: 'GREETING',
  UNKNOWN:  'UNKNOWN',
};

// ─── Normalisation (Pidgin + Yoruba + Hausa + Igbo) ──────────────────────────

function normalise(text) {
  let t = text.toLowerCase().trim();
  // "2k" → "2000"
  t = t.replace(/(\d+)\s*k\b/g, (_, n) => String(parseInt(n, 10) * 1000));
  // Yoruba
  t = t.replace(/\bsan owo\b/gi,       'pay')
       .replace(/\bowo\b/gi,            'money')
       .replace(/\bina\b/gi,            'electricity')
       .replace(/\bomi\b/gi,            'water')
       .replace(/j[eẹ] k[ií] n\b/gi,   'let me');
  // Hausa
  t = t.replace(/\bkudin?\b/gi,        'money')   // kudi / kudin (genitive)
       .replace(/\basusun?\b/gi,        'account')
       .replace(/\bduba\b/gi,           'check')
       .replace(/\bsaya\b/gi,           'buy')
       .replace(/\baika(?: da)?\b/gi,   'send')
       .replace(/\bcanja\b/gi,          'transfer')
       .replace(/\bbiya\b/gi,           'pay')
       .replace(/\blissafi\b/gi,        'bill')
       .replace(/\bwuta\b/gi,           'electricity')
       .replace(/\bintanet\b/gi,        'data')
       .replace(/\blokaci\b/gi,         'airtime');
  // Igbo
  t = t.replace(/\bego\b/gi,           'money')
       .replace(/\basa[sṣ]u\b/gi,      'account')
       .replace(/\blelee\b/gi,          'check')
       .replace(/\bz[uụ]ta\b/gi,       'buy')
       .replace(/\bz[iị]p[ua]\b/gi,    'send')
       .replace(/\bzipu\b/gi,           'send')
       .replace(/\bzigara\b/gi,         'send')
       .replace(/\bkw[uụ][oọ]\b/gi,    'pay')
       .replace(/\b[uụ]gw[oọ]\b/gi,    'bill')
       .replace(/\b[oọ]k[uụ]\b/gi,     'electricity');
  // Pidgin
  t = t.replace(/\babeg\b/gi, '')
       .replace(/\boya\b/gi,  '')
       .replace(/\bnaira\b/gi, 'NGN')
       .replace(/₦/g, 'NGN ');
  return t.replace(/\s+/g, ' ').trim();
}


function detectLang(raw) {
  const words = new Set(raw.toLowerCase().split(/\s+/));
  const yoruba = ['owo','ina','san','gba','emi','jẹ','kí','bawo'];
  const hausa  = ['kudi','saya','duba','aika','biya','sannu','lissafi','wuta'];
  const igbo   = ['ego','lelee','zụta','zipu','zigara','kwụọ','ndewo','kedu'];
  const pidgin = ['abeg','oya','wetin','dey','na','shey','wahala'];
  if (yoruba.some(w => words.has(w))) return 'yo';
  if (hausa.some(w  => words.has(w))) return 'ha';
  if (igbo.some(w   => words.has(w))) return 'ig';
  if (pidgin.some(w => words.has(w))) return 'pcm';
  return 'en';
}

const GREETING_WORDS = [
  // English / Pidgin
  'how far','howfar','hafa','how body','wetin dey','sup','hi','hello','hey',
  'good morning','good afternoon','good evening','how now',
  // Yoruba
  'bawo ni','ẹ kaaro','ẹ kaasan','ẹ kaale',
  // Hausa
  'sannu','ina kwana','ina wuni','ya kake','yaya kake',
  // Igbo
  'ndewo','kedu','kedu ka ọ dị',
];

// ─── Parser ───────────────────────────────────────────────────────────────────

function parse(text) {
  const base = { raw: text, language: detectLang(text), confidence: 0, flags: [] };
  const rawLower = text.toLowerCase().trim();
  if (GREETING_WORDS.some(t => rawLower.includes(t)))
    return { ...base, intent: I.GREETING, confidence: 0.95 };
  return { ...base, intent: I.UNKNOWN, flags: ['needs_llm'] };
}

// ─── Response engine ──────────────────────────────────────────────────────────

const GREETINGS = [
  'How far! I be OgaAI. I fit talk with you in Pidgin, Hausa, Igbo, or Yoruba — just chat however you like!',
  'E don do, my people! OgaAI dey here. Wetin you wan talk about today?',
  'Oya na! Talk to me in your language — Pidgin, Hausa, Igbo, Yoruba, I sabi all!',
];
let greetIdx = 0;

const SYS = 'You are OgaAI, a friendly Nigerian AI chat assistant. You understand and reply in Nigerian Pidgin, Yoruba, Hausa, and Igbo. Always match the language the user writes in. You are warm, funny, and culturally aware of Nigerian life. Keep replies short and conversational.';

async function buildReply(parsed, _action, raw, env) {
  if (parsed.intent === I.GREETING)
    return GREETINGS[greetIdx++ % GREETINGS.length];
  return await llm(raw, env);
}

// ─── LLM chain ────────────────────────────────────────────────────────────────
// Free first: CF Workers AI → Groq → Gemini → OpenRouter → Cerebras
// Paid last:  DeepSeek → Anthropic → OpenAI

const FREE_PROVIDERS = [
  ['GROQ_API_KEY',       'https://api.groq.com/openai/v1/chat/completions',                         'llama-3.1-8b-instant'],
  ['GEMINI_API_KEY',     'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions', 'gemini-2.0-flash-lite'],
  ['OPENROUTER_API_KEY', 'https://openrouter.ai/api/v1/chat/completions',                           'meta-llama/llama-3.1-8b-instruct:free'],
  ['CEREBRAS_API_KEY',   'https://api.cerebras.ai/v1/chat/completions',                             'llama3.1-8b'],
];

const PAID_PROVIDERS = [
  ['DEEPSEEK_API_KEY', 'https://api.deepseek.com/v1/chat/completions', 'deepseek-chat'],
  ['OPENAI_API_KEY',   'https://api.openai.com/v1/chat/completions',   'gpt-4o-mini'],
];

async function llm(message, env) {
  // 0. Pollinations.ai — no key, no account, truly free
  try {
    const r = await fetch('https://text.pollinations.ai/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        messages: [{ role: 'system', content: SYS }, { role: 'user', content: message }],
        model: 'openai', private: true,
      }),
    });
    const text = (await r.text()).trim();
    if (text) return text;
  } catch { /* fall through */ }

  // CF Workers AI — free, no key needed (enable AI binding in CF Pages dashboard)
  if (env?.AI) {
    try {
      const r = await env.AI.run('@cf/meta/llama-3.1-8b-instruct', {
        messages: [{ role: 'system', content: SYS }, { role: 'user', content: message }],
        max_tokens: 300,
      });
      if (r?.response) return r.response;
    } catch { /* fall through */ }
  }

  // Free + paid providers (all OpenAI-compatible except Anthropic)
  for (const [envKey, url, model] of [...FREE_PROVIDERS, ...PAID_PROVIDERS]) {
    const key = env?.[envKey];
    if (key) {
      const reply = await openAICompat(url, key, model, message);
      if (reply) return reply;
    }
  }

  // Anthropic (different request format)
  if (env?.ANTHROPIC_API_KEY) {
    try {
      const r = await fetch('https://api.anthropic.com/v1/messages', {
        method: 'POST',
        headers: { 'x-api-key': env.ANTHROPIC_API_KEY,
                   'anthropic-version': '2023-06-01',
                   'content-type': 'application/json' },
        body: JSON.stringify({ model: 'claude-haiku-4-5-20251001', max_tokens: 300,
                               system: SYS, messages: [{ role: 'user', content: message }] }),
      });
      const d = await r.json();
      if (d?.content?.[0]?.text) return d.content[0].text;
    } catch { /* fall through */ }
  }

  return 'Hmm, I no fully understand wetin you mean. Try: *check my balance*, *buy 500 airtime*, or *send 2k to 08012345678*.';
}

async function openAICompat(url, apiKey, model, message) {
  try {
    const r = await fetch(url, {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${apiKey}`, 'Content-Type': 'application/json' },
      body: JSON.stringify({
        model, max_tokens: 300,
        messages: [{ role: 'system', content: SYS }, { role: 'user', content: message }],
      }),
    });
    const d = await r.json();
    return d?.choices?.[0]?.message?.content || '';
  } catch { return ''; }
}
