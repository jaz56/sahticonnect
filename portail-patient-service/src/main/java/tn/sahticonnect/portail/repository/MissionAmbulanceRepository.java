package tn.sahticonnect.portail.repository;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import tn.sahticonnect.portail.entity.MissionAmbulance;
import tn.sahticonnect.portail.entity.StatutMission;

import java.util.Collection;
import java.util.List;
import java.util.Optional;

public interface MissionAmbulanceRepository extends JpaRepository<MissionAmbulance, String> {

    Optional<MissionAmbulance> findFirstByPatientIdAndStatutIn(String patientId, Collection<StatutMission> statuts);

    List<MissionAmbulance> findByStatutIn(Collection<StatutMission> statuts);

    /** Liste GET /urgences/ambulances : patient facultatif (null = tous), plus récentes d'abord. */
    @Query("""
            select m from MissionAmbulance m
            where (:patientId is null or m.patient.id = :patientId) and m.statut in :statuts
            order by m.dateDemande desc, m.id desc
            """)
    List<MissionAmbulance> rechercher(@Param("patientId") String patientId,
                                      @Param("statuts") Collection<StatutMission> statuts);
}
