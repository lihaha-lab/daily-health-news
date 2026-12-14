import { readFileSync, writeFileSync } from "node:fs";

const [input, output] = process.argv.slice(2);
if (!input || !output) {
  throw new Error("Usage: node scripts/health/render-issue.mjs ISSUE.json OUTPUT.html");
}

const issue = JSON.parse(readFileSync(input, "utf8"));
const red = "#A32D2D";
const warm = "#F7F5F0";
const border = "#E8E4DB";
const escape = (text) => String(text).replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
})[char]);

function required(value, field) {
  if (typeof value !== "string" || !value.trim()) {
    throw new Error(`Missing ${field}`);
  }
  return escape(value);
}

function https(value, field) {
  const url = new URL(value);
  if (url.protocol !== "https:" || url.username || url.password) {
    throw new Error(`Expected an HTTPS URL for ${field}`);
  }
  return url;
}

function image(value, alt) {
  return `<img src="${escape(https(value, "image").href)}" alt="${alt}" style="display:block;width:100%;max-width:100%;height:auto;margin:10px 0">`;
}

function original(value) {
  const url = https(value, "source URL");
  const stablePath = /^\/s\/[A-Za-z0-9_-]+$/.test(url.pathname);
  const stableQuery = url.pathname === "/s" &&
    ["__biz", "mid", "idx", "sn"].every((key) => url.searchParams.get(key));
  if (url.host !== "mp.weixin.qq.com" || (!stablePath && !stableQuery)) {
    throw new Error("Expected a WeChat article URL");
  }
  return escape(url.href);
}

function articleCard(article) {
  const title = required(article.title, "article title");
  const sourceDate = required(article.date, "publication date");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(sourceDate)) {
    throw new Error("Expected publication date in YYYY-MM-DD format");
  }
  return `<section style="border:1px solid ${border};border-radius:12px;margin:0 0 16px;overflow:hidden">
    <section style="background:${warm};border-bottom:1px solid ${border};padding:12px 16px;font-size:15px;font-weight:700;line-height:1.5"><span style="background:${red};color:#fff;border-radius:4px;padding:1px 8px;margin-right:7px;font-size:11px;white-space:nowrap">${required(article.topic, "article topic")}</span>${title}</section>
    <section style="padding:0 16px;color:#000;font-size:14px;line-height:1.8">
      ${image(article.imageUrl, title)}
      <p style="margin:0 0 10px"><strong style="font-size:12px;color:${red}">Summary</strong> ${required(article.summary, "summary")}</p>
      <p style="margin:0"><strong style="font-size:12px;color:${red}">Takeaway</strong> ${required(article.takeaway, "takeaway")}</p>
    </section>
    <section style="padding:12px 16px 14px;font-size:12px;line-height:1.7;color:#95928A">Source | ${required(article.source, "publisher")} · ${sourceDate} · <a style="color:${red};text-decoration:underline" href="${original(article.url)}">Read the original article</a></section>
  </section>`;
}

function productCard(product) {
  const title = required(product.title, "product title");
  const qr = product.qrUrl ? `<img src="${escape(https(product.qrUrl, "product QR code").href)}" alt="${title} QR code" style="display:block;width:128px;max-width:100%;height:auto;margin:10px auto 0">` : "";
  return `<section style="box-sizing:border-box;width:100%;background:${warm};border-radius:12px;margin:0 0 12px;padding:16px">
    <p style="font-size:18px;font-weight:700;margin:0 0 8px">${title}</p>
    ${image(product.imageUrl, title)}
    <p style="font-size:13px;color:#777;margin:0 0 8px">${required(product.description, "product description")}</p>
    <p style="margin:0;text-align:left"><a href="${escape(https(product.url, "product link").href)}" style="font-size:14px;color:${red};font-weight:700;text-decoration:underline">View details ↗</a></p>
    ${qr}
  </section>`;
}

function interaction(title, value, color, background) {
  return `<section style="background:${background};color:${color};border-radius:12px;padding:16px;margin:0 0 14px;font-size:16px;line-height:1.6">
    <strong>${title}</strong><p style="margin:6px 0 0">${required(value, title)}</p>
  </section>`;
}

const { number, articles, products = [] } = issue;
if (!Number.isInteger(number) || number < 1 || !Array.isArray(articles) || articles.length !== 5 ||
    !Array.isArray(products) || products.length > 4) {
  throw new Error("Expected a positive issue number, five articles and up to four products");
}
const edition = String(number).padStart(3, "0");
const title = required(issue.title, "issue title");
const headlines = articles.map((article, index) => `<tr>
  <td style="width:35.2px;min-width:35.2px;vertical-align:top;color:${red}">${String(index + 1).padStart(2, "0")}</td>
  <td style="vertical-align:top">${required(article.title, "article title")}</td>
</tr>`).join("");
const firstIssueDate = number === 1 && issue.displayDate
  ? `<p style="margin:3px 0;font-size:12px">${escape(issue.displayDate)}</p>` : "";
const productSection = products.length ? `<section>
  <p style="color:#9E3535;font-weight:700;font-size:15px">Products in this issue</p>
  ${products.map(productCard).join("")}
</section>` : "";

const html = `<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${title}</title>
<body><section style="box-sizing:border-box;max-width:680px;margin:auto;padding:16px;color:#222;line-height:1.6;font-family:sans-serif">
  <section style="background:${red};color:#fff;border-radius:14px;padding:26px 22px 22px;margin-bottom:16px">
    <p style="font-size:12px;margin:0">Daily Health News · Issue ${edition}</p>
    <h1 style="font-size:22px;line-height:1.4;margin:4px 0">${title}</h1>
    ${firstIssueDate}
    <p style="font-size:12px;margin:0">Heart and brain health | 5 selected stories</p>
  </section>
  <p style="font-size:15px;line-height:2;padding:0 14px"><span style="background:#EDF7F1">${required(issue.intro, "intro")}</span></p>
  <section style="background:#FDF3F0;border-radius:12px;padding:16px;margin:16px 0 18px">
    <strong style="font-size:16px">30-second overview</strong>
    <table role="presentation" style="border-collapse:collapse;width:100%;font-size:16px;font-weight:700;line-height:1.75"><tbody>${headlines}</tbody></table>
  </section>
  ${articles.map(articleCard).join("")}
  ${interaction("Today's action", issue.action, "#3B6D11", "#EEF3EA")}
  ${interaction("Discussion", issue.discussion, "#185FA5", "#EEF4FB")}
  ${productSection}
  <p style="font-size:12px;color:#777">${required(issue.footer, "footer")} · Daily Health NewsIssue ${edition}</p>
</section></body></html>`;

writeFileSync(output, html, { encoding: "utf8", flag: "wx" });
