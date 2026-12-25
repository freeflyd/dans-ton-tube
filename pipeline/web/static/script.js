document.addEventListener('DOMContentLoaded', () => {
    // Récupération des éléments du DOM 
    
    const zoneDepot = document.getElementById('dropZone');
    const champFichier = document.getElementById('videoFile');
    const apercuFichier = document.getElementById('filePreview');
    const texteNomFichier = document.getElementById('fileName');
    const btnSupprimerFichier = document.getElementById('removeFile');
    const formulaireTeleversement = document.getElementById('uploadForm');
    const btnSoumettre = document.getElementById('submitBtn');
    
    const conteneurProgression = document.getElementById('progressContainer');
    const barreProgression = document.getElementById('progressBar');
    const pourcentageProgression = document.getElementById('progressPercent');
    const statutProgression = document.getElementById('progressStatus');

    // Déclencher le clic sur l'input masqué lors du clic sur la zone de dépôt
    zoneDepot.addEventListener('click', () => champFichier.click());

    // Effet visuel lors du survol par glisser (Drag & Drop)
    ['dragenter', 'dragover'].forEach(nomEvenement => {
        zoneDepot.addEventListener(nomEvenement, (e) => {
            e.preventDefault();
            zoneDepot.classList.add('drag-over');
        }, false);
    });

    ['dragleave', 'drop'].forEach(nomEvenement => {
        zoneDepot.addEventListener(nomEvenement, (e) => {
            e.preventDefault();
            zoneDepot.classList.remove('drag-over');
        }, false);
    });

    // Capture du fichier déposé en glisser-déposer
    zoneDepot.addEventListener('drop', (e) => {
        const donneesTransfert = e.dataTransfer;
        const fichiers = donneesTransfert.files;
        
        // Vérification basique qu'il s'agit bien d'une vidéo
        if (fichiers.length > 0 && fichiers[0].type.startsWith('video/')) {
            champFichier.files = fichiers;
            gererSelectionFichier(fichiers[0]);
        } else {
            alert("Veuillez déposer un fichier vidéo valide !");
        }
    });

    // Capture du fichier sélectionné via l'explorateur de fichiers classique
    champFichier.addEventListener('change', (e) => {
        if (champFichier.files.length > 0) {
            gererSelectionFichier(champFichier.files[0]);
        }
    });

    /**
     * Affiche l'aperçu du fichier (nom et poids) et masque la zone de dépôt.
     */
    function gererSelectionFichier(fichier) {
        texteNomFichier.textContent = `${fichier.name} (${(fichier.size / (1024 * 1024)).toFixed(1)} Mo)`;
        zoneDepot.style.display = 'none';
        apercuFichier.style.display = 'flex';
    }

    // Suppression du fichier sélectionné et retour à l'état initial
    btnSupprimerFichier.addEventListener('click', (e) => {
        e.stopPropagation(); // Évite de rouvrir l'explorateur en cliquant sur la croix
        champFichier.value = '';
        apercuFichier.style.display = 'none';
        zoneDepot.style.display = 'block';
    });

    // Soumission du formulaire et gestion du téléversement avec barre de progression
    formulaireTeleversement.addEventListener('submit', async (e) => {
        e.preventDefault();
        
        // 1. Sécurité : Vérifier si un fichier est bien présent avant l'envoi
        if (!champFichier.files || champFichier.files.length === 0) {
            alert("Veuillez sélectionner ou déposer un fichier vidéo avant de soumettre !");
            return;
        }
        
        const donneesFormulaire = new FormData();
        // La clé 'video' doit rester en anglais pour matcher `request.files.get("video")` côté Flask
        donneesFormulaire.append('video', champFichier.files[0]);
        
        // 2. Récupération dynamique et ajout du titre et de la description
        const champTitre = document.getElementById('videoTitle');
        const champDesc = document.getElementById('videoDescription');
        
        // Les clés 'title' et 'description' restent en anglais pour le backend
        if (champTitre && champTitre.value.trim() !== '') {
            donneesFormulaire.append('title', champTitre.value.trim());
        }
        if (champDesc && champDesc.value.trim() !== '') {
            donneesFormulaire.append('description', champDesc.value.trim());
        }
        
        // Désactiver le bouton et afficher la progression
        btnSoumettre.disabled = true;
        conteneurProgression.style.display = 'block';
        
        const requeteHttp = new XMLHttpRequest();
            
        // Écouteur d'évènement pour mettre à jour la barre de progression en temps réel
        requeteHttp.upload.addEventListener('progress', (e) => {
            if (e.lengthComputable) {
                const pourcentage = Math.round((e.loaded / e.total) * 100);
                barreProgression.style.width = `${pourcentage}%`;
                pourcentageProgression.textContent = `${pourcentage}%`;
            }
        });
        
        // Écouteur de fin de requête (succès ou erreur du serveur)
        requeteHttp.addEventListener('load', () => {
            if (requeteHttp.status === 200) {
                statutProgression.textContent = "Traitement terminé avec succès !";
                barreProgression.style.backgroundColor = '#4bb543'; // Vert
            } else {
                statutProgression.textContent = "Erreur lors du téléversement";
                barreProgression.style.backgroundColor = '#ff3333'; // Rouge
            }
            btnSoumettre.disabled = false;
        });
        
        // L'URL de la route Flask
        requeteHttp.open('POST', '/upload');
        requeteHttp.send(donneesFormulaire);
    });
});