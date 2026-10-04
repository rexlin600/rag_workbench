import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const require = createRequire(import.meta.url);
const MarkdownIt = require("../web/node_modules/markdown-it");

const sourcePath = process.argv[2]
  ? path.resolve(process.argv[2])
  : new URL("../docs/refactoring-optimization-design.md", import.meta.url);
const outputPath = process.argv[3]
  ? path.resolve(process.argv[3])
  : new URL("../docs/refactoring-optimization-design.html", import.meta.url);
const source = fs.readFileSync(sourcePath, "utf8");
const documentTitle = process.argv[4] ?? source.match(/^#\s+(.+)$/m)?.[1] ?? "RAG Workbench 设计文档";
const documentSubtitle = process.argv[5]
  ?? "面向模块化部署、Provider 插件、知识库流水线与产品体验的一体化设计文档。";
const md = new MarkdownIt({ html: true, linkify: true, typographer: true });
const toc = [];
const usedIds = new Map();
const defaultHeadingOpen = md.renderer.rules.heading_open
  ?? ((tokens, idx, options, _env, self) => self.renderToken(tokens, idx, options));

function uniqueId(text) {
  const base = text
    .toLowerCase()
    .replace(/<[^>]*>/g, "")
    .replace(/[“”‘’`*_~]/g, "")
    .replace(/[^\p{Letter}\p{Number}]+/gu, "-")
    .replace(/^-+|-+$/g, "") || "section";
  const count = usedIds.get(base) ?? 0;
  usedIds.set(base, count + 1);
  return count === 0 ? base : `${base}-${count + 1}`;
}

md.renderer.rules.heading_open = (tokens, idx, options, env, self) => {
  const level = Number(tokens[idx].tag.slice(1));
  const inline = tokens[idx + 1];
  const title = inline?.content ?? "";
  const id = uniqueId(title);
  tokens[idx].attrSet("id", id);
  if (level === 2) toc.push({ id, title });
  return defaultHeadingOpen(tokens, idx, options, env, self);
};

const content = md.render(source);
const navigation = toc
  .map(({ id, title }) => `<a href="#${id}">${md.utils.escapeHtml(title)}</a>`)
  .join("\n");

const html = `<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light dark">
  <title>${md.utils.escapeHtml(documentTitle)}</title>
  <style>
    :root { --bg:#f3f6f4; --paper:#fff; --ink:#17211d; --muted:#607069; --line:#d9e2dd; --brand:#176b52; --soft:#edf5f1; --code:#f1f5f3; --shadow:0 18px 55px rgba(32,55,45,.08); }
    * { box-sizing:border-box; }
    html { scroll-behavior:smooth; }
    body { margin:0; color:var(--ink); background:radial-gradient(circle at 8% 0%,rgba(23,107,82,.10),transparent 24rem),var(--bg); font-family:Inter,ui-sans-serif,-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif; line-height:1.7; }
    a { color:var(--brand); text-underline-offset:3px; }
    .shell { width:min(1260px,calc(100% - 32px)); margin:auto; }
    header { padding:56px 0 34px; }
    .eyebrow { color:var(--brand); font:700 12px/1.2 ui-monospace,SFMono-Regular,Menlo,monospace; letter-spacing:.15em; text-transform:uppercase; }
    header h1 { max-width:900px; margin:14px 0 16px; font-size:clamp(36px,6vw,68px); line-height:1.08; letter-spacing:-.04em; }
    header p { max-width:880px; color:var(--muted); font-size:18px; }
    .layout { display:grid; grid-template-columns:250px minmax(0,1fr); gap:32px; align-items:start; padding-bottom:64px; }
    nav { position:sticky; top:16px; max-height:calc(100vh - 32px); overflow:auto; padding:16px; border:1px solid var(--line); border-radius:16px; background:color-mix(in srgb,var(--paper) 90%,transparent); box-shadow:var(--shadow); backdrop-filter:blur(14px); }
    nav strong { display:block; margin:2px 8px 10px; font-size:13px; }
    nav a { display:block; padding:6px 8px; border-radius:8px; color:var(--muted); font-size:12px; text-decoration:none; }
    nav a:hover,nav a:focus-visible { color:var(--brand); background:var(--soft); outline:none; }
    article { min-width:0; padding:clamp(24px,4vw,50px); border:1px solid var(--line); border-radius:20px; background:var(--paper); box-shadow:var(--shadow); }
    article>h1:first-child { margin-top:0; font-size:clamp(30px,4vw,48px); line-height:1.15; }
    h2 { scroll-margin-top:22px; margin:54px 0 18px; padding-top:26px; border-top:1px solid var(--line); font-size:clamp(25px,3vw,34px); line-height:1.25; }
    h3 { scroll-margin-top:22px; margin:34px 0 12px; font-size:21px; }
    h4 { margin:26px 0 10px; font-size:17px; }
    p,ul,ol { margin:10px 0; }
    li+li { margin-top:5px; }
    blockquote { margin:20px 0; padding:14px 18px; border-left:4px solid var(--brand); border-radius:0 10px 10px 0; color:var(--muted); background:var(--soft); }
    blockquote p { margin:2px 0; }
    table { width:100%; border-collapse:collapse; margin:18px 0 24px; font-size:13px; }
    th,td { padding:11px 10px; border:1px solid var(--line); vertical-align:top; text-align:left; }
    th { color:var(--brand); background:var(--soft); }
    code { padding:.12em .35em; border:1px solid var(--line); border-radius:5px; background:var(--code); font:.9em ui-monospace,SFMono-Regular,Menlo,monospace; }
    pre { overflow:auto; padding:18px; border:1px solid var(--line); border-radius:12px; background:var(--code); }
    pre code { padding:0; border:0; background:transparent; }
    hr { margin:34px 0; border:0; border-top:1px solid var(--line); }
    @media (max-width:900px) { .layout { grid-template-columns:1fr; } nav { position:static; display:flex; gap:4px; max-height:none; overflow-x:auto; } nav strong { display:none; } nav a { flex:0 0 auto; } article { padding:24px 18px; } }
    @media (max-width:620px) { .shell { width:min(100% - 18px,1260px); } header { padding-top:38px; } article { overflow:hidden; } table { display:block; overflow-x:auto; white-space:nowrap; } }
    @media (prefers-color-scheme:dark) { :root { --bg:#101613; --paper:#171f1b; --ink:#edf5f1; --muted:#a8b8b0; --line:#34453d; --brand:#70c9a9; --soft:#203229; --code:#202b25; --shadow:none; } }
    @media print { body { background:#fff; color:#111; } .shell { width:100%; } header { padding:12px 0 24px; } .layout { display:block; } nav { display:none; } article { padding:0; border:0; box-shadow:none; } h2 { break-after:avoid; } table,pre,blockquote { break-inside:avoid; } a { color:#111; } }
  </style>
</head>
<body>
  <header class="shell">
    <div class="eyebrow">Architecture · Refactoring · Product design</div>
    <h1>${md.utils.escapeHtml(documentTitle)}</h1>
    <p>${md.utils.escapeHtml(documentSubtitle)}</p>
  </header>
  <div class="shell layout">
    <nav aria-label="文档目录"><strong>文档目录</strong>${navigation}</nav>
    <article>${content}</article>
  </div>
</body>
</html>
`;

fs.writeFileSync(outputPath, html);
console.log(`Rendered ${typeof outputPath === "string" ? outputPath : outputPath.pathname}`);
