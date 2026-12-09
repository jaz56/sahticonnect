package tn.sahticonnect.orchestrateur.init;

import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.CommandLineRunner;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;
import tn.sahticonnect.orchestrateur.entity.Etape;
import tn.sahticonnect.orchestrateur.entity.EtatWorkflow;
import tn.sahticonnect.orchestrateur.entity.NiveauAlerte;
import tn.sahticonnect.orchestrateur.entity.NomEtape;
import tn.sahticonnect.orchestrateur.entity.StatutEtape;
import tn.sahticonnect.orchestrateur.entity.StatutFacturation;
import tn.sahticonnect.orchestrateur.entity.TypeIntervention;
import tn.sahticonnect.orchestrateur.entity.TypeMesure;
import tn.sahticonnect.orchestrateur.entity.Workflow;
import tn.sahticonnect.orchestrateur.repository.WorkflowRepository;

import java.time.Clock;
import java.time.OffsetDateTime;
import java.time.temporal.ChronoUnit;

/**
 * Données de démonstration, chargées seulement si la base est vide : un workflow en ECHEC réaliste, relançable.
 * <p>
 * Scénario : alerte ELEVEE de Karim Jaziri (PAT-0003, FC 118 bpm) il y a 40 min ; l'alerte est enregistrée sur le
 * dashboard, les droits CNAM sont vérifiés (filière publique 80 %), puis le RDV d'urgence échoue : portail-patient
 * était indisponible. L'exécution s'est arrêtée là (pas de fiche ni de facture) ; une relance
 * ({@code POST /workflows/{id}/relancer}) reprend à INTERVENTION_DECLENCHEE et va jusqu'à FACTUREE, puisque le
 * portail tourne.
 * <p>
 * Identifiants en 9NNNNN (comme les autres données de démonstration), distincts de ceux de la séquence. Données
 * partagées : l'alerte ALR-AAAA-900005 existe aussi dans les données du dashboard (nécessaire à la fiche) et la
 * vignette VG-2026-000003 dans celles de dossier-cnam.
 */
@Component
@RequiredArgsConstructor
@Slf4j
public class DonneesDemonstration implements CommandLineRunner {

    /** Numéro des données de démonstration : WF-AAAA-900001 et ALR-AAAA-900005. */
    public static final int NUMERO_WORKFLOW = 900001;
    public static final int NUMERO_ALERTE = 900005;

    private final WorkflowRepository repository;
    private final Clock horloge;

    /** Identifiant du workflow de démonstration pour l'année donnée. */
    public static String identifiantWorkflow(int annee) {
        return "WF-%d-%06d".formatted(annee, NUMERO_WORKFLOW);
    }

    @Override
    @Transactional
    public void run(String... args) {
        if (repository.count() > 0) {
            log.info("Workflows déjà présents : données de démonstration ignorées");
            return;
        }
        OffsetDateTime alerte = OffsetDateTime.now(horloge).truncatedTo(ChronoUnit.SECONDS).minusMinutes(40);
        int annee = alerte.getYear();

        Workflow wf = new Workflow();
        wf.setId(identifiantWorkflow(annee));
        wf.setAlerteId("ALR-%d-%06d".formatted(annee, NUMERO_ALERTE));
        wf.setPatientId("PAT-0003");
        wf.setNiveau(NiveauAlerte.ELEVEE);
        wf.setTypeMesure(TypeMesure.FREQUENCE_CARDIAQUE);
        wf.setValeur(118);
        wf.setSeuilFranchi("FC ≥ 110");
        wf.setMessageAlerte("Alerte ELEVEE : fréquence cardiaque 118 bpm (FC ≥ 110)");
        wf.setHorodatageAlerte(alerte);
        wf.setDateCreation(alerte.plusSeconds(1));
        wf.setTentative(1);
        wf.setEnCours(false);
        // DROITS_VERIFIES réussie : couverture connue (mêmes valeurs que dossier-cnam pour PAT-0003)
        wf.setCodeVignette("VG-2026-000003");
        wf.setCouvert(true);
        wf.setTauxRemboursement(80);
        wf.setMotifCouverture("Filière publique 80 %");
        wf.setStatutFacturation(StatutFacturation.EN_ATTENTE);
        wf.setTypeIntervention(TypeIntervention.RDV_URGENCE);

        OffsetDateTime fin = alerte.plusSeconds(1);
        fin = etape(wf, fin, NomEtape.ALERTE_RECUE, StatutEtape.OK, 41,
                "Alerte " + wf.getAlerteId() + " enregistrée sur le dashboard");
        fin = etape(wf, fin, NomEtape.DROITS_VERIFIES, StatutEtape.OK, 126,
                "Couvert : Filière publique 80 % (acte CS 1)");
        fin = etape(wf, fin, NomEtape.INTERVENTION_DECLENCHEE, StatutEtape.ECHEC, 3042,
                "Service portail-patient indisponible : connexion refusée (3 tentatives) : intervention NON déclenchée");

        wf.setEtat(EtatWorkflow.ECHEC);
        wf.setEtapeEnEchec(NomEtape.INTERVENTION_DECLENCHEE);
        wf.setDateMiseAJour(fin);
        repository.save(wf);
        log.info("Données de démonstration chargées : workflow {} en ECHEC ({}), relançable", wf.getId(), wf.getPatientId());
    }

    /** Ajoute une étape terminée {@code dureeMs} après la précédente ; renvoie sa fin. */
    private static OffsetDateTime etape(Workflow wf, OffsetDateTime debut, NomEtape nom, StatutEtape statut, long dureeMs,
                                        String message) {
        OffsetDateTime fin = debut.plus(dureeMs, ChronoUnit.MILLIS);
        wf.ajouterEtape(new Etape(nom, statut, fin, dureeMs, 1, message));
        return fin;
    }
}
