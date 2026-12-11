#!/usr/bin/env node
// SEO + GEO quick audit: robots.txt AI-crawler table, meta tags, JSON-LD, sitemap, llms.txt.
// No dependencies (Node 18+ for built-in fetch).
//
//   node audit.mjs <url> [more page urls on the same site] [--out audit.json] [--md audit.md]
//
// The first URL's origin is used for site-level files (robots.txt, sitemap.xml, llms.txt).
// Every value in the output was measured by this run. Nothing is estimated; if a fetch fails,
// the output says so instead of filling a value in.

import fs from 'node:fs';

// Crawler tokens as published by each vendor. Re-check the vendors' pages before quoting this table
// to a client: these lists change. Last reviewed by the kit author: Dec 2026.
export const BOTS = [
  ['*', 'any crawler without its own group'],
  ['Googlebot', 'Google Search'],
  ['Google-Extended', 'Google AI training / Gemini grounding opt-out token'],
  ['Bingbot', 'Bing Search (also feeds Copilot answers)'],
  ['GPTBot', 'OpenAI model training'],
  ['OAI-SearchBot', 'ChatGPT search results'],
  ['ChatGPT-User', 'ChatGPT fetching a page a user asked about'],
  ['ClaudeBot', 'Anthropic model training'],
  ['Claude-SearchBot', 'Claude search results'],
  ['Claude-User', 'Claude fetching a page a user asked about'],
  ['PerplexityBot', 'Perplexity search index'],
  ['Perplexity-User', 'Perplexity fetching a page a user asked about'],
  ['CCBot', 'Common Crawl (used by many AI datasets)'],
  ['Applebot-Extended', 'Apple AI training opt-out token'],
];

const UA = 'Mozilla/5.0 (compatible; studio-kit-audit/1.0)';

async function get(url) {
  const t0 = performance.now();
  try {
    const res = await fetch(url, { redirect: 'follow', headers: { 'user-agent': UA }, signal: AbortSignal.timeout(20000) });
    const body = await res.text();
    return { url, finalUrl: res.url, status: res.status, ms: Math.round(performance.now() - t0), body,
             contentType: res.headers.get('content-type') || '' };
  } catch (e) {
    return { url, error: String(e.cause?.code || e.message || e) };
  }
}

// ---------------------------------------------------------------- robots.txt (RFC 9309 subset)
export function parseRobots(txt) {
  const groups = []; let cur = null; let lastAgent = false; const sitemaps = [];
  for (const raw of txt.split(/\r?\n/)) {
    const line = raw.replace(/#.*/, '').trim();
    if (!line) continue;
    const m = line.match(/^([A-Za-z-]+)\s*:\s*(.*)$/);
    if (!m) continue;
    const key = m[1].toLowerCase(), val = m[2].trim();
    if (key === 'sitemap') { sitemaps.push(val); continue; }
    if (key === 'user-agent') {
      if (!cur || !lastAgent) { cur = { agents: [], rules: [] }; groups.push(cur); }
      cur.agents.push(val.toLowerCase()); lastAgent = true; continue;
    }
    lastAgent = false;
    if (cur && (key === 'allow' || key === 'disallow')) cur.rules.push({ type: key, path: val });
  }
  return { groups, sitemaps };
}

function pathMatches(rulePath, path) {
  if (rulePath === '') return false;                       // "Disallow:" (empty) allows everything
  let rx = rulePath.replace(/[.+?^${}()|[\]\\]/g, '\\$&').replace(/\*/g, '.*');
  if (rx.endsWith('\\$')) rx = rx.slice(0, -2) + '$';
  return new RegExp('^' + rx).test(path);
}

// Decide one bot + one path: the group naming the bot wins, else "*"; longest matching rule wins, allow wins ties.
export function verdict(parsed, bot, path = '/') {
  const b = bot.toLowerCase();
  let groups = parsed.groups.filter(g => g.agents.includes(b));
  let group = bot;
  if (!groups.length) { groups = parsed.groups.filter(g => g.agents.includes('*')); group = groups.length ? '*' : '(none)'; }
  let best = null;
  for (const r of groups.flatMap(g => g.rules)) {
    if (!pathMatches(r.path, path)) continue;
    const len = r.path.length;
    if (!best || len > best.len || (len === best.len && r.type === 'allow')) best = { len, type: r.type, rule: `${r.type}: ${r.path}` };
  }
  return { bot, group, allowed: !best || best.type === 'allow', rule: best ? best.rule : '(no rule matches)' };
}

// ---------------------------------------------------------------- HTML
const decode = s => s.replace(/&amp;/g, '&').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>').trim();
function attr(tag, name) {
  const m = tag.match(new RegExp(`\\b${name}\\s*=\\s*("([^"]*)"|'([^']*)'|([^\\s>]+))`, 'i'));
  return m ? decode(m[2] ?? m[3] ?? m[4] ?? '') : null;
}
export function pageFacts(html) {
  const head = html.match(/<head[\s\S]*?<\/head>/i)?.[0] || html;
  const metas = [...head.matchAll(/<meta\b[^>]*>/gi)].map(m => m[0]);
  const meta = n => { const t = metas.find(x => (attr(x, 'name') || attr(x, 'property') || '').toLowerCase() === n); return t ? attr(t, 'content') : null; };
  const links = [...head.matchAll(/<link\b[^>]*>/gi)].map(m => m[0]);
  const canonical = links.find(l => (attr(l, 'rel') || '').toLowerCase() === 'canonical');
  const title = html.match(/<title[^>]*>([\s\S]*?)<\/title>/i)?.[1];
  const h1s = [...html.matchAll(/<h1\b[^>]*>([\s\S]*?)<\/h1>/gi)].map(m => decode(m[1].replace(/<[^>]+>/g, '')));
  const jsonld = []; const jsonldErrors = [];
  for (const m of html.matchAll(/<script\b[^>]*type\s*=\s*["']application\/ld\+json["'][^>]*>([\s\S]*?)<\/script>/gi)) {
    try {
      const data = JSON.parse(m[1]);
      const items = Array.isArray(data) ? data : data['@graph'] ? data['@graph'] : [data];
      for (const it of items) jsonld.push({ type: [].concat(it['@type'] || '(no @type)').join(', '), keys: Object.keys(it).filter(k => !k.startsWith('@')) });
    } catch (e) { jsonldErrors.push(String(e.message).slice(0, 120)); }
  }
  const lang = html.match(/<html\b[^>]*>/i)?.[0];
  const imgs = [...html.matchAll(/<img\b[^>]*>/gi)].map(m => m[0]);
  return {
    title: title ? decode(title) : null,
    titleLength: title ? decode(title).length : 0,
    description: meta('description'),
    descriptionLength: meta('description')?.length || 0,
    robotsMeta: meta('robots'),
    canonical: canonical ? attr(canonical, 'href') : null,
    lang: lang ? attr(lang, 'lang') : null,
    ogTitle: meta('og:title'), ogImage: meta('og:image'),
    h1: h1s,
    imagesWithoutAlt: imgs.filter(t => attr(t, 'alt') === null).length, images: imgs.length,
    jsonld, jsonldErrors,
  };
}

// ---------------------------------------------------------------- findings
function findings(site, pages) {
  const out = [];
  const add = (severity, where, issue, fix) => out.push({ severity, where, issue, fix });
  if (site.robots.error || site.robots.status >= 400) add('info', 'robots.txt', `robots.txt not available (${site.robots.error || site.robots.status})`, 'Without robots.txt every crawler is allowed. Fine unless the client wants to opt out of AI training.');
  const v = site.bots;
  const blockedSearch = v.filter(x => !x.allowed && ['OAI-SearchBot', 'Claude-SearchBot', 'PerplexityBot', 'Bingbot', 'Googlebot'].includes(x.bot));
  for (const b of blockedSearch) add('high', 'robots.txt', `${b.bot} is blocked (${b.rule}, group "${b.group}")`, `This keeps the site out of ${BOTS.find(x => x[0] === b.bot)[1]}. If the intent was only to opt out of AI training, block the training tokens (GPTBot, ClaudeBot, Google-Extended, CCBot) and allow the search ones.`);
  for (const p of pages) {
    if (p.error) { add('high', p.url, `page did not load: ${p.error}`, 'Check the URL.'); continue; }
    if (p.status >= 400) { add('high', p.url, `HTTP ${p.status}`, 'Fix or redirect.'); continue; }  // an error page's tags say nothing about the site
    const f = p.facts; if (!f) continue;
    if (!f.title) add('high', p.url, 'no <title>', 'Add a specific title (about 50 to 60 characters).');
    else if (f.titleLength > 60) add('low', p.url, `title is ${f.titleLength} characters; search results usually cut around 60`, 'Shorten, keep the business name at the end.');
    if (!f.description) add('medium', p.url, 'no meta description', 'Write one from the page\'s own text (about 140 to 155 characters).');
    else if (f.descriptionLength > 160) add('low', p.url, `meta description is ${f.descriptionLength} characters`, 'Shorten to about 155.');
    if (f.h1.length !== 1) add('low', p.url, `${f.h1.length} <h1> elements`, 'Use exactly one h1 that says what the page is.');
    if (!f.canonical) add('low', p.url, 'no canonical link', 'Add <link rel="canonical"> to the preferred URL.');
    if (/noindex/i.test(f.robotsMeta || '')) add('high', p.url, `meta robots says "${f.robotsMeta}"`, 'Remove noindex if this page should appear in search and AI answers.');
    if (!f.jsonld.length && !f.jsonldErrors.length) add('medium', p.url, 'no JSON-LD structured data', 'Add the type that fits the business (e.g. LocalBusiness or a subtype, Product, Organization).');
    for (const e of f.jsonldErrors) add('high', p.url, `JSON-LD does not parse: ${e}`, 'Fix the JSON; search engines ignore a block that does not parse.');
    if (f.imagesWithoutAlt) add('low', p.url, `${f.imagesWithoutAlt} of ${f.images} images have no alt attribute`, 'Add short alt text (or alt="" for decoration).');
    if (!f.lang) add('low', p.url, 'no lang attribute on <html>', 'Add lang="en" (or the page language).');
  }
  if (!site.sitemap.ok) add('medium', 'sitemap', 'no sitemap found (robots.txt Sitemap line or /sitemap.xml)', 'Generate one and list it in robots.txt.');
  return out;
}

export function toMarkdown(r) {
  const L = [];
  L.push(`# Quick SEO + GEO audit: ${r.origin}`, '', `Measured ${r.measuredAt} from the machine running the script. ${r.pages.length} page(s).`, '');
  L.push('## AI and search crawlers (robots.txt, path "/")', '', '| Crawler | What it is | Allowed? | Rule used |', '|---|---|---|---|');
  for (const b of r.site.bots) L.push(`| ${b.bot} | ${BOTS.find(x => x[0] === b.bot)[1]} | ${b.allowed ? 'yes' : '**no**'} | ${b.group === b.bot ? '' : `group "${b.group}": `}${b.rule} |`);
  L.push('', `llms.txt: ${r.site.llms.ok ? 'present' : 'not found'} (optional, low priority: check each AI vendor's own docs before promising a client anything from it). Sitemap: ${r.site.sitemap.ok ? r.site.sitemap.url : 'not found'}.`, '');
  L.push('## Pages', '', '| Page | Status | Title (chars) | Description (chars) | H1 | Canonical | JSON-LD types |', '|---|---|---|---|---|---|---|');
  for (const p of r.pages) {
    const f = p.facts || {};
    L.push(`| ${p.url} | ${p.error || p.status} | ${f.titleLength ?? '-'} | ${f.descriptionLength ?? '-'} | ${f.h1?.length ?? '-'} | ${f.canonical ? 'yes' : 'no'} | ${(f.jsonld || []).map(j => j.type).join('; ') || 'none'} |`);
  }
  L.push('', '## Findings', '');
  if (!r.findings.length) L.push('No findings from the automated checks. That does not mean the site is perfect: content and local listings were not checked.');
  for (const s of ['high', 'medium', 'low', 'info']) for (const f of r.findings.filter(x => x.severity === s)) L.push(`- **${s}** · ${f.where}: ${f.issue}. ${f.fix}`);
  L.push('', '## Not checked by this script', '', '- Page speed and Core Web Vitals (use PageSpeed Insights and quote its date).', '- Whether AI assistants actually cite the site today (ask them the client\'s real customer questions and record the answers with dates).', '- Content quality, backlinks, Google Business Profile.');
  return L.join('\n') + '\n';
}

export async function audit(urls) {
  const origin = new URL(urls[0]).origin;
  const robots = await get(origin + '/robots.txt');
  const parsed = robots.error || robots.status >= 400 ? { groups: [], sitemaps: [] } : parseRobots(robots.body);
  const bots = BOTS.map(([b]) => verdict(parsed, b, '/'));
  const sitemapUrl = parsed.sitemaps[0] ? new URL(parsed.sitemaps[0], origin + '/').href : origin + '/sitemap.xml';
  const sm = await get(sitemapUrl);
  const llms = await get(origin + '/llms.txt');
  const pages = [];
  for (const u of urls) {
    const r = await get(u);
    pages.push(r.error ? { url: u, error: r.error } : { url: u, status: r.status, ms: r.ms, facts: pageFacts(r.body) });
  }
  const site = {
    robots: { status: robots.status, error: robots.error, body: robots.body?.slice(0, 5000) },
    bots, sitemap: { url: sitemapUrl, ok: !sm.error && sm.status === 200 && /<(urlset|sitemapindex)\b/i.test(sm.body) },
    llms: { ok: !llms.error && llms.status === 200 && !/<html/i.test(llms.body) },
  };
  const report = { origin, measuredAt: new Date().toISOString(), site, pages };
  report.findings = findings(site, pages);
  return report;
}

// ---------------------------------------------------------------- CLI
if (import.meta.url === `file://${process.argv[1]}`) {
  const args = process.argv.slice(2); const urls = []; let out = null, md = null;
  for (let i = 0; i < args.length; i++) {
    if (args[i] === '--out') out = args[++i]; else if (args[i] === '--md') md = args[++i]; else urls.push(args[i]);
  }
  if (!urls.length) { console.error('usage: node audit.mjs <url> [more urls] [--out audit.json] [--md audit.md]'); process.exit(2); }
  const r = await audit(urls);
  if (out) fs.writeFileSync(out, JSON.stringify(r, null, 2));
  const text = toMarkdown(r);
  if (md) fs.writeFileSync(md, text); else process.stdout.write(text);
  console.error(`done: ${r.pages.length} page(s), ${r.findings.length} finding(s)`);
}
