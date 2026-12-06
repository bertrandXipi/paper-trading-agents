// Pupitre des bots : rendu côté navigateur. Tout texte venant des données (bots, agents) passe par
// textContent : rien n'est interprété comme du HTML.
"use strict";

const el = (tag, attrs = {}, ...enfants) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") n.className = v;
    else if (k === "text") n.textContent = v;
    else n.setAttribute(k, v);
  }
  for (const e of enfants.flat(Infinity)) if (e !== null && e !== undefined) n.append(e instanceof Node ? e : String(e));
  return n;
};
const signe = (x) => (x > 0 ? "+" : "") + x.toFixed(2) + " %";
const classeSigne = (x) => (x > 0 ? "gain" : x < 0 ? "perte" : "");
const usdt = (x) => (x > 0 ? "+" : "") + x.toFixed(2) + " USDT";
const date = (iso) => (iso || "").slice(0, 16).replace("T", " ");

async function lire(url) {
  const r = await fetch(url, { headers: { Accept: "application/json" }, cache: "no-store" });
  if (!r.ok) throw new Error(`${url} : HTTP ${r.status}`);
  return r.json();
}

function erreur(conteneur, e) {
  conteneur.replaceChildren(el("p", { class: "erreur", role: "alert", text: `Données indisponibles : ${e.message}` }));
}

/* Bandeau commun : arrêt d'urgence, verrou, bouton d'arrêt */
let JETON = null;

function rendreEtat(etat) {
  JETON = etat.jeton;
  const zoneArret = document.getElementById("etat-arret");
  if (etat.arret && etat.arret.pose) {
    zoneArret.replaceChildren(el("p", { class: "alerte-active", role: "alert" },
      "ARRÊT D'URGENCE ACTIF",
      el("small", { text: `Depuis ${date(etat.arret.depuis)} UTC — ${etat.arret.motif || ""}. ` +
        "Levée en ligne de commande uniquement : python3 -I trading/arret_urgence.py lever" })));
    document.getElementById("arret-bouton").disabled = true;
  } else {
    zoneArret.replaceChildren();
  }
  const v = etat.verrou;
  const badge = document.getElementById("verrou-badge");
  badge.className = "pastille " + (v.ouvert ? "veille" : "ok");
  badge.textContent = v.ouvert ? "Réel : verrou OUVERT" : "Réel : verrouillé";
  const zone = document.getElementById("verrou-detail");
  if (zone) {
    zone.replaceChildren(
      el("h2", { text: v.ouvert ? "Verrou du réel : ouvert" : "Verrou du réel : verrouillé" }),
      el("p", { class: "note", text: v.ouvert
        ? "Toutes les conditions sont réunies. Le lancement réel reste manuel, après la porte de mise en ligne."
        : "Aucun ordre réel n'est possible. Motifs, recalculés par verrou_reel.py :" }),
      el("ul", {}, v.motifs.map((m) => el("li", { text: m }))));
  }
}

function brancherArret() {
  const bouton = document.getElementById("arret-bouton");
  const zone = document.getElementById("arret-confirmation");
  bouton.addEventListener("click", () => {
    zone.hidden = false;
    document.getElementById("arret-annuler").focus();
  });
  document.getElementById("arret-annuler").addEventListener("click", () => {
    zone.hidden = true;
    bouton.focus();
  });
  document.getElementById("arret-confirmer").addEventListener("click", async () => {
    const statut = document.getElementById("arret-statut");
    statut.textContent = "Arrêt en cours…";
    try {
      const r = await fetch("/api/arret", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Jeton": JETON || "" },
        body: JSON.stringify({ confirmation: "ARRÊTER" }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.erreur || `HTTP ${r.status}`);
      statut.textContent = `Arrêt posé. Conteneurs : ${d.conteneurs.code === 0 ? "arrêtés" : "échec de l'arrêt, voir le terminal"}.`;
      zone.hidden = true;
      await chargerEtat();
    } catch (e) {
      statut.textContent = `L'arrêt a échoué : ${e.message}. Utiliser python3 -I trading/arret_urgence.py poser`;
    }
  });
}

async function chargerEtat() {
  try {
    rendreEtat(await lire("/api/etat"));
  } catch (e) {
    document.getElementById("verrou-badge").textContent = "Verrou : état inconnu";
  }
}

/* Accueil : les bots */
function tableauPositions(b) {
  if (!b.ouverts || !b.ouverts.length) return el("p", { class: "vide", text: "Aucune position ouverte." });
  return el("div", { class: "tableau", tabindex: "0", role: "region", "aria-label": "Tableau défilant" }, el("table", {},
    el("caption", { text: "Positions ouvertes" }),
    el("thead", {}, el("tr", {}, ["Paire", "Ouverte le (UTC)", "Mise", "Prix d'entrée", "Cours", "Latent"]
      .map((t, i) => el("th", { scope: "col", class: i >= 2 ? "n" : null, text: t })))),
    el("tbody", {}, b.ouverts.map((t) => el("tr", {},
      el("td", { text: t.paire }), el("td", { text: t.ouverte }),
      el("td", { class: "n", text: t.mise.toFixed(2) }), el("td", { class: "n", text: String(t.prix) }),
      el("td", { class: "n", text: String(t.cours) }),
      el("td", { class: "n " + classeSigne(t.pct), text: signe(t.pct) }))))));
}

function tableauTrades(b) {
  if (!b.derniers || !b.derniers.length) return el("p", { class: "vide", text: "Aucun trade fermé pour l'instant." });
  return el("div", { class: "tableau", tabindex: "0", role: "region", "aria-label": "Tableau défilant" }, el("table", {},
    el("caption", { text: "Derniers trades fermés" }),
    el("thead", {}, el("tr", {}, ["Paire", "Ouvert (UTC)", "Fermé (UTC)", "Résultat", "Motif"]
      .map((t, i) => el("th", { scope: "col", class: i === 3 ? "n" : null, text: t })))),
    el("tbody", {}, b.derniers.map((t) => el("tr", {},
      el("td", { text: t.paire }), el("td", { text: t.ouvert }), el("td", { text: t.ferme }),
      el("td", { class: "n " + classeSigne(t.pct), text: signe(t.pct) }), el("td", { text: t.motif || "" }))))));
}

function carteBot(b) {
  const enMarche = b.docker && b.docker.etat === "running";
  const tete = el("div", { class: "bot-tete" },
    el("div", {}, el("h3", { text: b.titre }),
      el("div", { class: "sous", text: `Stratégie ${b.strategie} · conteneur ${b.conteneur}` })),
    el("div", { class: "etiquettes" },
      el("span", { class: "pastille " + (enMarche ? "ok" : "alerte"), text: enMarche ? "En marche" : (b.docker.etat || "arrêté") }),
      el("span", { class: "pastille " + (b.dry_run ? "ok" : "alerte"), text: b.dry_run ? "Argent fictif" : "NON FICTIF" })));
  const corps = [tete];
  if (b.erreur) {
    corps.push(el("p", { class: "erreur", text: b.erreur }));
  } else {
    corps.push(el("dl", { class: "mesures" },
      el("div", {}, el("dt", { text: "Bot (réalisé + latent)" }), el("dd", { class: classeSigne(b.bot_pct), text: signe(b.bot_pct) })),
      el("div", {}, el("dt", { text: "Détention du panier" }), el("dd", { class: classeSigne(b.panier_pct), text: signe(b.panier_pct) })),
      el("div", {}, el("dt", { text: "Détention BTC" }), el("dd", { class: classeSigne(b.btc_pct || 0), text: b.btc_pct === null ? "—" : signe(b.btc_pct) })),
      el("div", {}, el("dt", { text: "Capital fictif" }), el("dd", { text: `${b.capital} USDT` })),
      el("div", {}, el("dt", { text: "Trades" }), el("dd", { text: `${b.fermes} fermés · ${b.ouverts.length} ouverts` })),
      el("div", {}, el("dt", { text: "Réalisé / latent" }), el("dd", { text: `${usdt(b.realise)} / ${usdt(b.latent)}` }))));
    corps.push(el("p", { class: "note", text:
      `Depuis le ${date(b.depuis)} UTC (${b.jours} j). Mise ${b.mise} USDT, ${b.positions_max} positions au plus.` +
      (b.jours < 28 ? " Moins de 4 semaines de recul : aucune conclusion à tirer." : "") }));
    corps.push(tableauPositions(b), tableauTrades(b));
  }
  return el("article", { class: "bot", "data-bot": b.nom, "aria-label": b.titre }, corps);
}

async function pageAccueil() {
  const zone = document.getElementById("bots");
  try {
    const bots = await lire("/api/bots");
    zone.replaceChildren(...bots.map(carteBot));
  } catch (e) { erreur(zone, e); }
  const zd = document.getElementById("debats-recents");
  try {
    const d = await lire("/api/debats");
    zd.replaceChildren(d.length ? tableauDebats(d.slice(0, 5))
      : el("p", { class: "vide", text: "Aucun débat pour l'instant. En lancer un : python3 -I trading/agents/debat.py" }));
  } catch (e) { erreur(zd, e); }
}

/* Débats */
function statutControle(c) {
  const s = (c && c.statut) || "?";
  const cls = s === "acceptee" ? "ok" : s === "refusee" ? "alerte" : "veille";
  const lib = { acceptee: "Accepté", refusee: "Refusé", abstention: "Abstention" }[s] || s;
  return el("span", { class: "pastille " + cls, text: lib });
}

function tableauDebats(liste) {
  return el("div", { class: "tableau", tabindex: "0", role: "region", "aria-label": "Tableau défilant" }, el("table", {},
    el("thead", {}, el("tr", {}, ["Date (UTC)", "Décision des agents", "Contrôle", "Motifs du contrôle", "Moteur"]
      .map((t) => el("th", { scope: "col", text: t })))),
    el("tbody", {}, liste.map((d) => el("tr", {},
      el("td", {}, el("a", { href: `/debat?id=${encodeURIComponent(d.id)}`, text: date(d.date) })),
      el("td", { text: `${d.action} ${d.paire}${d.mise_usdt ? " · " + d.mise_usdt + " USDT" : ""}` }),
      el("td", {}, statutControle(d.controle)),
      el("td", { style: null, text: (d.controle.motifs || []).join(" ; ") }),
      el("td", { text: `${d.moteur} · ${d.appels} appels` }))))));
}

async function pageDebats() {
  const zone = document.getElementById("debats");
  try {
    const d = await lire("/api/debats");
    zone.replaceChildren(d.length ? tableauDebats(d)
      : el("p", { class: "vide", text: "Aucun débat pour l'instant. En lancer un : python3 -I trading/agents/debat.py" }));
  } catch (e) { erreur(zone, e); }
}

const LIBELLES = {
  analyste_tendance: "Analyste tendance", analyste_volatilite: "Analyste volatilité et volume",
  haussier: "Avocat haussier", baissier: "Avocat baissier", haussier_replique: "Avocat haussier — réplique",
  baissier_replique: "Avocat baissier — réplique", risque: "Gestionnaire de risque", decideur: "Décideur",
};
const CHAMPS = {
  synthese: "Synthèse", par_paire: "Par paire", signaux_suspects: "Consignes suspectes repérées",
  meilleure_paire: "Paire", arguments: "Arguments", conviction: "Conviction (1-5)", refutations: "Réfutations",
  concessions: "Concessions", maintient: "Maintient sa position", avis: "Avis",
  mise_max_conseillee_usdt: "Mise maximale conseillée (USDT)", paires_a_eviter: "Paires à éviter", raisons: "Raisons",
  action: "Action", paire: "Paire", mise_usdt: "Mise (USDT)", justification: "Justification",
};

function valeur(v) {
  if (Array.isArray(v)) {
    if (!v.length) return el("span", { class: "note", text: "aucun" });
    return el("ul", {}, v.map((x) => el("li", {}, typeof x === "object" && x !== null
      ? `${x.paire} : ${x.signal} (force ${x.force}) — ${x.raison}` : String(x))));
  }
  if (typeof v === "boolean") return v ? "oui" : "non";
  if (typeof v === "object" && v !== null) return JSON.stringify(v);
  return String(v);
}

function classeRole(role) {
  return "role-" + (role.startsWith("analyste") ? "analyste" : role.split("_")[0]);
}

async function pageDebat() {
  const zone = document.getElementById("debat");
  const id = new URLSearchParams(location.search).get("id") || "";
  try {
    const d = await lire(`/api/debats/${encodeURIComponent(id)}`);
    document.title = `Débat du ${date(d.date)} — Pupitre des bots`;
    const p = d.proposition, c = d.controle;
    zone.replaceChildren(
      el("h2", { class: "section-titre", text: `Débat du ${date(d.date)} UTC` }),
      el("div", { class: "debat-meta" },
        el("span", { text: `Moteur ${d.moteur}` }), el("span", { text: `${d.appels} appels sur ${d.plafond_appels} autorisés` }),
        el("span", { text: `${d.duree_s} s` }), el("span", { text: `${d.cout_usd} USD` }), el("span", { text: `Bot ${d.bot}` })),
      el("section", { class: "decision", "aria-labelledby": "t-decision" },
        el("h2", { id: "t-decision", text: "Décision et contrôle" }),
        el("p", {}, `Proposition des agents : ${p.action} ${p.paire}, ${p.mise_usdt} USDT. Contrôle : `, statutControle(c)),
        el("ul", {}, (c.motifs || []).map((m) => el("li", { text: m })))),
      el("div", { class: "messages" }, d.messages.map((m, i) => el("article", { class: "message " + classeRole(m.role) },
        el("h3", {}, el("span", { class: "role-puce", "aria-hidden": "true" }), `${i + 1}. ${LIBELLES[m.role] || m.role}`),
        el("dl", {}, Object.entries(m.contenu).filter(([k]) => k !== "role").map(([k, v]) =>
          [el("dt", { text: CHAMPS[k] || k }), el("dd", {}, valeur(v))]))))));
  } catch (e) { erreur(zone, e); }
}

document.addEventListener("DOMContentLoaded", () => {
  brancherArret();
  chargerEtat();
  const page = document.body.dataset.page;
  if (page === "accueil") pageAccueil();
  if (page === "debats") pageDebats();
  if (page === "debat") pageDebat();
});
