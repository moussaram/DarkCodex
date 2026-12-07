// Navigation multipage commune à toutes les pages DarkCodex.
(function () {
  "use strict";
  var liens = [
    ["/", "Accueil", "⌂"],
    ["/fonctionnalites", "Fonctionnalités", "⌘"],
    ["/fonctionnement", "Fonctionnement", "⚡"],
    ["/installation", "Installation", "⇩"],
    ["/utilisation", "Guide", "▤"],
    ["/abonnements", "Tarifs", "◇"],
    ["/faq", "FAQ", "?"],
    ["/formation", "Formation", "▣"],
    ["/fondateur", "Fondateur", "◆"],
    ["/apropos", "À propos", "◈"]
  ];
  var chemin = location.pathname.replace(/\/+$/, "") || "/";
  function node(tag, cls, value) {
    var el = document.createElement(tag);
    if (cls) el.className = cls;
    if (value !== undefined) el.textContent = value;
    return el;
  }
  function construire() {
    var header = node("header", "entete");
    var inner = node("div", "entete-in");
    var brand = node("a", "logo", "");
    brand.href = "/";
    brand.setAttribute("aria-label", "DarkCodex — Accueil");
    var dark = node("span", "logo-dark", "DARK");
    var codex = node("span", "logo-codex", "CODEX");
    brand.append(dark, codex);
    var toggle = node("button", "burger", "☰");
    toggle.type = "button";
    toggle.setAttribute("aria-label", "Ouvrir le menu");
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-controls", "navigation-principale");
    var menu = node("nav", "menu");
    menu.id = "navigation-principale";
    menu.setAttribute("aria-label", "Navigation principale");
    liens.forEach(function (item) {
      var a = node("a", item[0] === chemin ? "actif" : "");
      a.href = item[0];
      if (item[0] === chemin) a.setAttribute("aria-current", "page");
      var icon = node("span", "menu-icone", item[2]);
      icon.setAttribute("aria-hidden", "true");
      var label = node("span", "menu-label", item[1]);
      a.append(icon, label);
      menu.appendChild(a);
    });
    var account = node("a", chemin === "/compte" ? "actif" : "");
    account.href = "/compte";
    account.append(node("span", "menu-icone", "◉"), node("span", "menu-label", "Mon compte"));
    menu.appendChild(account);
    var login = node("a", "cta");
    login.href = "/connexion";
    login.append(node("span", "menu-icone", "↗"), node("span", "menu-label", "Connexion"));
    menu.appendChild(login);
    toggle.addEventListener("click", function () {
      var open = menu.classList.toggle("ouvert");
      toggle.setAttribute("aria-expanded", String(open));
      toggle.textContent = open ? "×" : "☰";
    });
    menu.addEventListener("click", function (event) {
      if (event.target.closest("a")) {
        menu.classList.remove("ouvert");
        toggle.setAttribute("aria-expanded", "false");
        toggle.textContent = "☰";
      }
    });
    inner.append(brand, toggle, menu);
    header.appendChild(inner);
    document.body.insertBefore(header, document.body.firstChild);
    var footer = node("footer", "pied");
    var grid = node("div", "pied-in");
    var identity = node("div", "");
    identity.append(node("strong", "footer-brand", "DARKCODEX"), node("p", "", "Assistant IA de développement logiciel."));
    var explore = node("div", "");
    explore.append(node("h4", "", "Explorer"));
    [["/fonctionnalites","Fonctionnalités"],["/fonctionnement","Fonctionnement"],["/formation","Formation"],["/fondateur","Fondateur"],["/apropos","À propos"]].forEach(function(x){var a=node("a","",x[1]);a.href=x[0];explore.append(a);});
    var help = node("div", "");
    help.append(node("h4", "", "Ressources"));
    [["/installation","Installation"],["/utilisation","Guide d'utilisation"],["/faq","FAQ"],["/statut","État du service"]].forEach(function(x){var a=node("a","",x[1]);a.href=x[0];help.append(a);});
    var accountCol = node("div", "");
    accountCol.append(node("h4", "", "Compte"));
    [["/abonnements","Tarifs"],["/connexion","Connexion"],["/compte","Mon compte"],["/legal","Conditions et confidentialité"]].forEach(function(x){var a=node("a","",x[1]);a.href=x[0];accountCol.append(a);});
    var base = node("div", "bas", "© " + new Date().getFullYear() + " DARKCODEX");
    grid.append(identity, explore, help, accountCol, base);
    footer.appendChild(grid);
    document.body.appendChild(footer);
  }
  function copier() {
    document.querySelectorAll("pre").forEach(function (pre) {
      if (pre.querySelector(".copier")) return;
      var button = node("button", "copier secondaire", "Copier");
      button.type = "button";
      button.addEventListener("click", function () {
        var code = pre.querySelector("code");
        var value = code ? code.innerText : pre.innerText;
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(value).then(function(){button.textContent="Copié ✓";}).catch(function(){button.textContent="Copie impossible";});
        } else { button.textContent = "Copie non prise en charge"; }
        window.setTimeout(function(){button.textContent="Copier";},1800);
      });
      pre.appendChild(button);
    });
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function(){construire();copier();});
  } else { construire(); copier(); }
})();
