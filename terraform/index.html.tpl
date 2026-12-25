<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>DansTonTube — Visionneuse</title>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; }
        body { background: #0f0f0f; color: #f1f1f1; min-height: 100vh; }

        header {
            background: #1a1a1a;
            padding: 16px 32px;
            display: flex;
            align-items: center;
            gap: 12px;
            border-bottom: 2px solid #ff0000;
            position: sticky;
            top: 0;
            z-index: 100;
        }
        header .logo { font-size: 22px; font-weight: bold; display: flex; align-items: center; gap: 8px; }
        header .logo i { color: #ff0000; }
        header .logo span { background: #ff0000; padding: 2px 8px; border-radius: 4px; }
        header .subtitle { color: #aaa; font-size: 13px; margin-left: auto; }

        .container { max-width: 1400px; margin: 0 auto; padding: 32px 24px; }

        .stats-bar { display: flex; gap: 16px; margin-bottom: 32px; flex-wrap: wrap; }
        .stat-card { background: #1f1f1f; border-radius: 8px; padding: 16px 24px; flex: 1; min-width: 140px; text-align: center; }
        .stat-card .number { font-size: 28px; font-weight: bold; color: #ff0000; }
        .stat-card .label { font-size: 12px; color: #888; margin-top: 4px; }

        .section-title { font-size: 18px; font-weight: bold; margin-bottom: 20px; display: flex; align-items: center; gap: 8px; }
        .section-title i { color: #ff0000; }

        .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 20px; }

        .card { background: #1f1f1f; border-radius: 10px; overflow: hidden; transition: transform 0.2s, box-shadow 0.2s; cursor: pointer; }
        .card:hover { transform: translateY(-4px); box-shadow: 0 8px 24px rgba(255,0,0,0.15); }

        .card-video { width: 100%; height: 180px; background: #111; display: flex; align-items: center; justify-content: center; position: relative; }
        .card-video video { width: 100%; height: 100%; object-fit: cover; }
        .card-video .play-overlay {
            position: absolute; inset: 0; background: rgba(0,0,0,0.4);
            display: flex; align-items: center; justify-content: center;
            font-size: 48px; color: white; opacity: 0; transition: opacity 0.2s;
        }
        .card:hover .play-overlay { opacity: 1; }

        .card-body { padding: 16px; }
        .card-title { font-size: 15px; font-weight: bold; margin-bottom: 8px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .card-desc { font-size: 12px; color: #888; margin-bottom: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

        .tags { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }
        .tag { font-size: 11px; padding: 3px 8px; border-radius: 12px; background: #2a2a2a; color: #ccc; display: flex; align-items: center; gap: 4px; }
        .tag.animal { background: #1a3a1a; color: #4caf50; }
        .tag.lang { background: #1a2a3a; color: #42a5f5; }
        .tag.status-completed { background: #1a3a1a; color: #4caf50; }

        .card-meta { font-size: 11px; color: #555; display: flex; justify-content: space-between; }

        .modal-overlay {
            display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.85);
            z-index: 1000; align-items: center; justify-content: center; padding: 24px;
        }
        .modal-overlay.active { display: flex; }
        .modal { background: #1f1f1f; border-radius: 12px; max-width: 800px; width: 100%; max-height: 90vh; overflow-y: auto; }
        .modal-header { padding: 20px 24px; border-bottom: 1px solid #333; display: flex; justify-content: space-between; align-items: center; }
        .modal-title { font-size: 18px; font-weight: bold; }
        .modal-close { background: none; border: none; color: #aaa; font-size: 24px; cursor: pointer; }
        .modal-close:hover { color: #ff0000; }
        .modal-body { padding: 24px; }
        .modal-body video { width: 100%; border-radius: 8px; margin-bottom: 20px; }

        .meta-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 20px; }
        .meta-item { background: #2a2a2a; padding: 12px; border-radius: 6px; }
        .meta-item .key { font-size: 11px; color: #888; margin-bottom: 4px; }
        .meta-item .value { font-size: 14px; font-weight: bold; }

        .subtitle-btn {
            display: inline-flex; align-items: center; gap: 8px; background: #333; color: #fff;
            border: none; padding: 8px 16px; border-radius: 6px; cursor: pointer;
            font-size: 13px; text-decoration: none; margin-top: 8px;
        }
        .subtitle-btn:hover { background: #ff0000; }

        .loading { text-align: center; padding: 60px; color: #555; font-size: 16px; }
        .loading i { font-size: 36px; color: #ff0000; display: block; margin-bottom: 12px; animation: spin 1s linear infinite; }
        @keyframes spin { to { transform: rotate(360deg); } }

        .empty { text-align: center; padding: 60px; color: #555; }
        .empty i { font-size: 48px; color: #333; display: block; margin-bottom: 16px; }

        .error-msg { background: #3a1a1a; border: 1px solid #ff0000; border-radius: 8px; padding: 16px; margin-bottom: 24px; color: #ff6666; font-size: 13px; }
    </style>
</head>
<body>

<header>
    <div class="logo">
        <i class="fa-solid fa-play-circle"></i> DansTon<span>Tube</span>
    </div>
    <div class="subtitle">Pipeline de traitement vidéo — Résultats</div>
</header>

<div class="container">
    <div id="error-container"></div>

    <div class="stats-bar">
        <div class="stat-card"><div class="number" id="stat-total">—</div><div class="label">Vidéos traitées</div></div>
        <div class="stat-card"><div class="number" id="stat-animals">—</div><div class="label">Avec animaux</div></div>
        <div class="stat-card"><div class="number" id="stat-langs">—</div><div class="label">Langues détectées</div></div>
        <div class="stat-card"><div class="number" id="stat-completed">—</div><div class="label">Complétées</div></div>
    </div>

    <div class="section-title"><i class="fa-solid fa-film"></i> Vidéos traitées</div>

    <div id="loading" class="loading">
        <i class="fa-solid fa-spinner"></i>
        Chargement des vidéos depuis OSS...
    </div>

    <div id="grid" class="grid" style="display:none"></div>
    <div id="empty" class="empty" style="display:none">
        <i class="fa-solid fa-inbox"></i>
        <p>Aucune vidéo traitée pour le moment.</p>
    </div>
</div>

<div class="modal-overlay" id="modal">
    <div class="modal">
        <div class="modal-header">
            <div class="modal-title" id="modal-title">Titre</div>
            <button class="modal-close" onclick="fermerModale()"><i class="fa-solid fa-xmark"></i></button>
        </div>
        <div class="modal-body" id="modal-body"></div>
    </div>
</div>

<script>
const PROXY = '/oss-proxy.php';

/**
 * Interroge le proxy pour lister les fichiers JSON dans le dossier metadata/ du bucket.
 */
async function listerFichiersMetadonnees() {
    const urlRequete = `${PROXY}?path=&prefix=metadata/&max-keys=100`;
    const reponse = await fetch(urlRequete);
    if (!reponse.ok) throw new Error(`Erreur lors du listing OSS : ${reponse.status}`);
    const texte = await reponse.text();
    const parseur = new DOMParser();
    const xml = parseur.parseFromString(texte, 'application/xml');
    return Array.from(xml.querySelectorAll('Key'))
        .map(k => k.textContent)
        .filter(k => k.endsWith('.json'));
}

/**
 * Récupère et parse le contenu d'un fichier JSON de métadonnées spécifique.
 */
async function recupererMetadonnees(cle) {
    const reponse = await fetch(`${PROXY}?path=${encodeURIComponent(cle)}`);
    if (!reponse.ok) throw new Error(`Erreur lors de la récupération ${reponse.status}`);
    return reponse.json();
}

/**
 * Construit l'URL complète pour accéder à la vidéo via le proxy.
 */
function obtenirUrlVideo(metadonnees) {
    const nomFichier = metadonnees.video_path.split('/').pop();
    return `${PROXY}?path=${encodeURIComponent('videos/' + nomFichier)}`;
}

/**
 * Construit l'URL complète pour accéder au sous-titre via le proxy.
 */
function obtenirUrlSousTitre(metadonnees) {
    if (!metadonnees.subtitle_path) return null;
    return `${PROXY}?path=${encodeURIComponent('subtitles/' + metadonnees.video_id + '.srt')}`;
}

/**
 * Formate un horodatage Unix en date lisible (jj/mm/aaaa hh:mm).
 */
function formaterDate(timestamp) {
    return new Date(timestamp * 1000).toLocaleDateString('fr-FR', {
        day: '2-digit', month: '2-digit', year: 'numeric',
        hour: '2-digit', minute: '2-digit'
    });
}

/**
 * Génère le composant HTML (la petite carte) pour une vidéo.
 */
function genererCarte(metadonnees) {
    const urlVideo = obtenirUrlVideo(metadonnees);
    const animaux = metadonnees.animal_detection?.classes || [];
    const langue = metadonnees.language || '?';
    const statut = metadonnees.status || 'inconnu';

    const carte = document.createElement('div');
    carte.className = 'card';
    carte.innerHTML = `
        <div class="card-video">
            <video src="${urlVideo}" preload="metadata" muted></video>
            <div class="play-overlay"><i class="fa-solid fa-circle-play"></i></div>
        </div>
        <div class="card-body">
            <div class="card-title">${metadonnees.title || 'Sans titre'}</div>
            <div class="card-desc">${metadonnees.description || '—'}</div>
            <div class="tags">
                <span class="tag lang"><i class="fa-solid fa-language"></i> ${langue.toUpperCase()}</span>
                ${animaux.map(a => `<span class="tag animal"><i class="fa-solid fa-paw"></i> ${a}</span>`).join('')}
                <span class="tag status-${statut}"><i class="fa-solid fa-check-circle"></i> ${statut}</span>
            </div>
            <div class="card-meta">
                <span>${formaterDate(metadonnees.timestamp)}</span>
                <span>${metadonnees.video_id?.substring(0,8) || ''}...</span>
            </div>
        </div>
    `;
    carte.onclick = () => ouvrirModale(metadonnees);
    return carte;
}

/**
 * Convertit un fichier .srt (SubRip) en format .vtt (WebVTT) supporté par les navigateurs.
 */
async function convertirSrtEnVtt(urlSrt) {
    const reponse = await fetch(urlSrt);
    const texteSrt = await reponse.text();
    // WebVTT requiert un en-tête et remplace les virgules par des points pour les millisecondes
    const texteVtt = 'WEBVTT\n\n' + texteSrt.replace(/(\d{2}:\d{2}:\d{2}),(\d{3})/g, '$1.$2');
    return URL.createObjectURL(new Blob([texteVtt], { type: 'text/vtt' }));
}

/**
 * Ouvre la fenêtre contextuelle (Modale) contenant le lecteur vidéo complet.
 */
async function ouvrirModale(metadonnees) {
    const urlVideo = obtenirUrlVideo(metadonnees);
    const urlSousTitre = obtenirUrlSousTitre(metadonnees);
    const animaux = metadonnees.animal_detection?.classes || [];

    document.getElementById('modal-title').textContent = metadonnees.title || 'Sans titre';

    let htmlPiste = '';
    if (urlSousTitre) {
        const urlVtt = await convertirSrtEnVtt(urlSousTitre);
        htmlPiste = `<track kind="subtitles" src="${urlVtt}" srclang="${metadonnees.language}" label="${(metadonnees.language || '').toUpperCase()}" default>`;
    }

    document.getElementById('modal-body').innerHTML = `
        <video controls src="${urlVideo}">${htmlPiste}</video>
        <div class="meta-grid">
            <div class="meta-item"><div class="key">Langue détectée</div><div class="value">${(metadonnees.language || '—').toUpperCase()}</div></div>
            <div class="meta-item"><div class="key">Statut</div><div class="value">${metadonnees.status || '—'}</div></div>
            <div class="meta-item"><div class="key">Animaux détectés</div><div class="value">${animaux.length > 0 ? animaux.join(', ') : 'Aucun'}</div></div>
            <div class="meta-item"><div class="key">Date de traitement</div><div class="value">${formaterDate(metadonnees.timestamp)}</div></div>
            <div class="meta-item"><div class="key">Description</div><div class="value">${metadonnees.description || '—'}</div></div>
            <div class="meta-item"><div class="key">ID</div><div class="value" style="font-size:11px">${metadonnees.video_id || '—'}</div></div>
        </div>
        ${urlSousTitre ? `<a href="${urlSousTitre}" class="subtitle-btn" download><i class="fa-solid fa-closed-captioning"></i> Télécharger les sous-titres (.srt)</a>` : ''}
    `;
    document.getElementById('modal').classList.add('active');
}

/**
 * Ferme la fenêtre contextuelle (Modale).
 */
function fermerModale() {
    document.getElementById('modal').classList.remove('active');
}

// Permet de fermer la modale en cliquant à côté (sur le fond sombre)
document.getElementById('modal').addEventListener('click', e => {
    if (e.target === document.getElementById('modal')) fermerModale();
});

/**
 * Fonction principale d'initialisation de la page.
 * Récupère les métadonnées de toutes les vidéos traitées et affiche les cartes.
 */
async function initialiser() {
    try {
        const cles = await listerFichiersMetadonnees();

        if (cles.length === 0) {
            document.getElementById('loading').style.display = 'none';
            document.getElementById('empty').style.display = 'block';
            return;
        }

        // Récupère le contenu JSON de tous les fichiers trouvés en parallèle
        const listeMetadonnees = await Promise.all(cles.map(cle => recupererMetadonnees(cle).catch(() => null)));
        const valides = listeMetadonnees.filter(Boolean);

        // Calcul des statistiques pour le bandeau supérieur
        const avecAnimaux = valides.filter(m => m.animal_detection?.animals_found).length;
        const languesUniques = new Set(valides.map(m => m.language).filter(Boolean)).size;
        const completes = valides.filter(m => m.status === 'completed').length;

        document.getElementById('stat-total').textContent = valides.length;
        document.getElementById('stat-animals').textContent = avecAnimaux;
        document.getElementById('stat-langs').textContent = languesUniques;
        document.getElementById('stat-completed').textContent = completes;

        // Tri des vidéos par date décroissante (plus récente en premier)
        valides.sort((a, b) => b.timestamp - a.timestamp);

        // Rendu de la grille vidéo
        const grille = document.getElementById('grid');
        valides.forEach(metadonnees => grille.appendChild(genererCarte(metadonnees)));

        document.getElementById('loading').style.display = 'none';
        document.getElementById('grid').style.display = 'grid';

    } catch (erreur) {
        document.getElementById('loading').style.display = 'none';
        document.getElementById('error-container').innerHTML = `
            <div class="error-msg">
                <i class="fa-solid fa-triangle-exclamation"></i>
                Erreur de chargement : ${erreur.message}
            </div>
        `;
        document.getElementById('empty').style.display = 'block';
    }
}

// Lancement au chargement de la page
initialiser();
</script>
</body>
</html>
