"""L'OpenAPI généré par FastAPI est compatible avec le contrat docs/openapi/assistant.yaml :
mêmes chemins et méthodes, mêmes codes de réponse, mêmes schémas (propriétés, champs obligatoires, énumérations)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

CONTRAT = Path(__file__).resolve().parents[2] / "docs" / "openapi" / "assistant.yaml"
METHODES = {"get", "post", "put", "delete", "patch"}


@pytest.fixture(scope="module")
def contrat() -> dict:
    return yaml.safe_load(CONTRAT.read_text(encoding="utf-8"))


@pytest.fixture
def genere(client) -> dict:
    return client.get("/openapi.json").json()


def _operations(spec: dict) -> dict[tuple[str, str], dict]:
    return {(chemin, m): op for chemin, item in spec["paths"].items() for m, op in item.items() if m in METHODES}


def test_memes_chemins_et_methodes(contrat, genere):
    assert set(_operations(genere)) == set(_operations(contrat))


def test_memes_codes_de_reponse_et_operation_id(contrat, genere):
    attendues, generees = _operations(contrat), _operations(genere)
    for cle, op in attendues.items():
        assert set(generees[cle]["responses"]) == set(op["responses"]), cle
        assert generees[cle]["operationId"] == op["operationId"], cle


def test_flux_sse_en_text_event_stream(genere):
    contenu = genere["paths"]["/conversations/messages"]["post"]["responses"]["200"]["content"]
    assert list(contenu) == ["text/event-stream"]


def _proprietes(schema: dict) -> set[str]:
    return set(schema.get("properties", {}))


def _enum(schema: dict) -> list | None:
    return schema.get("enum")


def test_memes_schemas(contrat, genere):
    attendus = contrat["components"]["schemas"]
    generes = genere["components"]["schemas"]
    manquants = set(attendus) - set(generes)
    assert not manquants, f"schémas du contrat absents de l'OpenAPI généré : {manquants}"
    for nom, schema in attendus.items():
        g = generes[nom]
        assert _proprietes(g) == _proprietes(schema), nom
        assert set(g.get("required", [])) == set(schema.get("required", [])), nom
        if _enum(schema):
            assert sorted(_enum(g)) == sorted(_enum(schema)), nom


def test_corps_de_requete_du_message(contrat, genere):
    op = genere["paths"]["/conversations/messages"]["post"]
    assert op["requestBody"]["content"]["application/json"]["schema"]["$ref"].endswith("/MessageRequete")


def test_le_contrat_reste_la_source_de_verite(contrat):
    # garde-fou : le contrat déclare bien les événements demandés (outil_appele, action_proposee)
    evenement = contrat["components"]["schemas"]["EvenementOutilAppele"]
    assert {"outil", "service", "protocole", "duree_ms"} <= set(evenement["required"])
    assert {"actionId", "resume", "details"} <= set(contrat["components"]["schemas"]["EvenementActionProposee"]["required"])
