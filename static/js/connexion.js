const formulaire = document.getElementById("connexion");
const bouton = formulaire.querySelector('button[type="submit"]');
const erreur = document.getElementById("erreur-chiffrement");
const champs = formulaire.elements;

function afficherErreur(message) {
  erreur.textContent = message;
  erreur.hidden = false;
}

function base64(octets) {
  return btoa(String.fromCharCode(...new Uint8Array(octets)));
}

if (!globalThis.crypto?.subtle) {
  afficherErreur("Ouvre la page en HTTPS ou sur localhost pour te connecter.");
} else {
  bouton.disabled = false;
  formulaire.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (bouton.disabled) return;
    bouton.disabled = true;
    erreur.hidden = true;

    try {
      const subtile = globalThis.crypto.subtle;
      const encoder = new TextEncoder();
      const der = Uint8Array.from(atob(formulaire.dataset.cle), (caractere) => caractere.charCodeAt(0));
      const cleServeur = await subtile.importKey(
        "spki", der, { name: "RSA-OAEP", hash: "SHA-256" }, false, ["wrapKey"],
      );
      const cle = await subtile.generateKey({ name: "AES-GCM", length: 256 }, true, ["encrypt"]);
      const iv = globalThis.crypto.getRandomValues(new Uint8Array(12));
      const chiffre = await subtile.encrypt(
        { name: "AES-GCM", iv, additionalData: encoder.encode(champs.csrf_token.value) },
        cle, encoder.encode(document.getElementById("mot_de_passe").value),
      );
      const cleChiffree = await subtile.wrapKey("raw", cle, cleServeur, "RSA-OAEP");
      champs.cle_connexion.value = base64(cleChiffree);
      champs.iv_connexion.value = base64(iv);
      champs.connexion_chiffree.value = base64(chiffre);
      // Le champ visible n’a pas de name. Seuls les champs chiffrés sont envoyés.
      formulaire.submit();
    } catch {
      afficherErreur("Impossible de préparer la connexion. Recharge la page et réessaie.");
      bouton.disabled = false;
    }
  });
}
