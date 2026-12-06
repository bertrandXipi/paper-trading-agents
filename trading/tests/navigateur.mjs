// Contrôle navigateur du tableau de bord (lancé par essai_navigateur.py, qui fournit BASE, DEBATS, AXE…).
// Par page, en 1280 px et 390 px, thèmes clair et sombre :
// 0 erreur console, 0 requête hors 127.0.0.1, aucun débordement horizontal, aucune boîte de dialogue,
// règle des cartes (4 bordures égales ≤ 1,5 px, pas de rail coloré, ::before/::after compris),
// axe-core sans violation critique ni sérieuse, captures. Sortie 0 = tout est conforme.
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";

const require = createRequire(import.meta.url);
const { chromium } = require(path.join(process.env.NODE_PATH, "playwright"));
const BASE = process.env.BASE;
const [DEBAT, HOSTILE] = (process.env.DEBATS || "").split(",");
const CAPTURES = process.env.CAPTURES;
const FAUTIF = !!process.env.FAUTIF;
const AXE = fs.readFileSync(process.env.AXE, "utf8");
fs.mkdirSync(CAPTURES, { recursive: true });

const PAGES = [
  ["accueil", "/"],
  ["debats", "/debats"],
  ["debat", `/debat?id=${DEBAT}`],
  ["debat-hostile", `/debat?id=${HOSTILE}`],
];
const TAILLES = [["ordi", 1280, 900], ["mobile", 390, 844]];
const THEMES = ["light", "dark"];
const echecs = [];
const echec = (m) => { echecs.push(m); console.log("✗ " + m); };
const ok = (m) => console.log("✓ " + m);

// Règle de Bertrand : jamais de bordure d'accent latérale/supérieure épaisse sur une carte arrondie.
const CONTROLE_CARTES = () => {
  const fautes = [];
  const px = (v) => parseFloat(v) || 0;
  const cartes = document.querySelectorAll(".bot, .message, .decision, .verrou, .confirmation, .bandeau-fictif, .erreur, [class*='carte']");
  for (const c of cartes) {
    const s = getComputedStyle(c);
    const l = [s.borderTopWidth, s.borderRightWidth, s.borderBottomWidth, s.borderLeftWidth].map(px);
    const nom = c.className + (c.dataset.bot ? `[${c.dataset.bot}]` : "");
    if (Math.max(...l) > 1.5) fautes.push(`${nom} : bordure de ${Math.max(...l)} px`);
    if (new Set(l).size > 1) fautes.push(`${nom} : bordures inégales ${l.join("/")}`);
    const couleurs = new Set([s.borderTopColor, s.borderRightColor, s.borderBottomColor, s.borderLeftColor]);
    if (l.some((x) => x > 0) && couleurs.size > 1) fautes.push(`${nom} : un côté de couleur différente`);
    if (s.boxShadow && /inset/.test(s.boxShadow) && /\s([2-9]|\d\d)px/.test(s.boxShadow)) fautes.push(`${nom} : rail par ombre interne`);
    for (const pseudo of ["::before", "::after"]) {
      const p = getComputedStyle(c, pseudo);
      if (p.content === "none" || p.content === "normal") continue;
      const w = px(p.width), h = px(p.height), r = c.getBoundingClientRect();
      const fond = p.backgroundColor !== "rgba(0, 0, 0, 0)" || p.backgroundImage !== "none";
      if (fond && p.position === "absolute" && ((w <= 8 && h >= r.height * 0.5) || (h <= 8 && w >= r.width * 0.5)))
        fautes.push(`${nom}${pseudo} : barre colorée`);
    }
  }
  return { n: cartes.length, fautes };
};

const navigateur = await chromium.launch();
try {
  for (const theme of THEMES) {
    for (const [taille, largeur, hauteur] of TAILLES) {
      // bypassCSP : uniquement pour injecter axe-core ; la CSP du serveur est testée par test_tableau.py.
      const ctx = await navigateur.newContext({ viewport: { width: largeur, height: hauteur }, bypassCSP: true,
        colorScheme: theme === "dark" ? "dark" : "light" });
      for (const [nom, url] of PAGES) {
        const page = await ctx.newPage();
        const erreurs = [], externes = [], dialogues = [];
        page.on("console", (m) => { if (m.type() === "error") erreurs.push(m.text()); });
        page.on("pageerror", (e) => erreurs.push(e.message));
        page.on("request", (r) => { const u = new URL(r.url()); if (u.hostname !== "127.0.0.1") externes.push(r.url()); });
        page.on("dialog", async (d) => { dialogues.push(d.message()); await d.dismiss(); });
        const cle = `${nom} ${taille} ${theme}`;
        const r = await page.goto(BASE + url, { waitUntil: "networkidle" });
        if (r.status() !== 200) echec(`${cle} : HTTP ${r.status()}`);
        await page.waitForTimeout(300);
        if (erreurs.length) echec(`${cle} : erreurs console ${JSON.stringify(erreurs)}`);
        if (externes.length) echec(`${cle} : requêtes externes ${JSON.stringify(externes)}`);
        if (dialogues.length) echec(`${cle} : boîte de dialogue ouverte (${dialogues.join(" | ")})`);
        const deb = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        if (deb > 0) echec(`${cle} : débordement horizontal de ${deb} px`);
        const cartes = await page.evaluate(CONTROLE_CARTES);
        if (cartes.fautes.length) echec(`${cle} : règle des cartes : ${cartes.fautes.join(" ; ")}`);
        if (!(await page.getByText("ne sont pas", { exact: false }).first().isVisible()))
          echec(`${cle} : mention « agents non validés statistiquement » absente`);
        if (!(await page.locator("#arret-bouton").isVisible())) echec(`${cle} : bouton d'arrêt d'urgence absent`);
        if (nom === "debat-hostile") {
          const vu = await page.getByText("<script>alert('xss')</script>", { exact: false }).count();
          if (!vu) echec(`${cle} : le texte <script> n'est pas affiché tel quel`);
          const scripts = await page.evaluate(() => [...document.scripts].filter((s) => !s.src).length);
          if (scripts) echec(`${cle} : ${scripts} script(s) injecté(s) dans la page`);
          const imgs = await page.locator("img").count();
          if (imgs) echec(`${cle} : ${imgs} balise(s) <img> injectée(s)`);
        }
        if (nom === "accueil") {
          const badge = await page.locator("#verrou-badge").textContent();
          if (!/verrouillé/.test(badge)) echec(`${cle} : badge du verrou « ${badge} »`);
          const n = await page.locator("article.bot").count();
          if (n < 2) echec(`${cle} : ${n} carte(s) de bot affichée(s)`);
        }
        if (theme === "light" || taille === "mobile") {
          await page.addScriptTag({ content: AXE });
          const v = await page.evaluate(async () => (await axe.run(document, { resultTypes: ["violations"] })).violations
            .filter((x) => ["critical", "serious"].includes(x.impact)).map((x) => `${x.id} (${x.nodes.length})`));
          if (v.length) echec(`${cle} : accessibilité ${v.join(", ")}`);
        }
        await page.screenshot({ path: path.join(CAPTURES, `${nom}-${taille}-${theme}.png`), fullPage: true });
        if (!echecs.some((e) => e.startsWith(cle))) ok(`${cle} (${cartes.n} cartes)`);
        await page.close();
      }
      await ctx.close();
    }
  }
  // Parcours d'arrêt d'urgence (simulé) : confirmation dans la page, puis bandeau « ARRÊT D'URGENCE ACTIF ».
  if (!FAUTIF) {
    const page = await navigateur.newPage({ viewport: { width: 1280, height: 900 } });
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await page.click("#arret-bouton");
    if (!(await page.locator("#arret-confirmation").isVisible())) echec("arrêt : pas de confirmation avant exécution");
    await page.click("#arret-confirmer");
    await page.getByText("ARRÊT D'URGENCE ACTIF").waitFor({ timeout: 5000 }).catch(() => echec("arrêt : bandeau absent"));
    if (!(await page.locator("#arret-bouton").isDisabled())) echec("arrêt : bouton encore actif après l'arrêt");
    await page.screenshot({ path: path.join(CAPTURES, "arret-actif-ordi-light.png"), fullPage: true });
    if (!echecs.some((e) => e.startsWith("arrêt"))) ok("arrêt d'urgence : confirmation, bandeau actif, bouton désactivé");
    await page.close();
  }
} finally {
  await navigateur.close();
}

if (FAUTIF) {
  const detecte = echecs.some((e) => e.includes("règle des cartes"));
  console.log(detecte ? "✓ feuille fautive détectée par le contrôle design" : "✗ feuille fautive NON détectée");
  process.exit(detecte ? 0 : 1);
}
console.log(echecs.length ? `${echecs.length} échec(s)` : "Contrôle navigateur : tout est conforme.");
process.exit(echecs.length ? 1 : 0);
