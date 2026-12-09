import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { signal } from '@angular/core';
import { EventSourceMessage, FetchEventSourceInit } from '@microsoft/fetch-event-source';
import { provideApi } from '../../api/assistant';
import { Authentification } from '../auth/authentification.service';
import { OUVREUR_SSE } from '../flux-workflows.service';
import { AssistantConversation } from './assistant.service';

/** Réponse SSE scénarisée : la fausse connexion rejoue ces événements puis ferme le flux (comme fetch-event-source). */
let scenario: [string, object][] = [];
let statut = 200;
let requetes: { url: string; init: FetchEventSourceInit }[] = [];

const ouvreur = (url: string, init: FetchEventSourceInit) =>
  new Promise<void>((resolve, reject) => {
    requetes.push({ url, init });
    const echec = (e: unknown) => {
      try {
        init.onerror!(e);
      } catch (relance) {
        reject(relance);
      }
    };
    (async () => {
      try {
        await init.onopen!(new Response(statut === 200 ? null : JSON.stringify({ code: 'TROP_DE_REQUETES', message: 'Trop de messages' }),
          { status: statut, headers: { 'Content-Type': statut === 200 ? 'text/event-stream' : 'application/json' } }));
        for (const [event, data] of scenario) {
          init.onmessage!({ id: '', event, data: JSON.stringify(data) } as EventSourceMessage);
        }
        init.onclose!();
        resolve();
      } catch (e) {
        echec(e);
      }
    })();
  });

describe('AssistantConversation', () => {
  let conv: AssistantConversation;
  let http: HttpTestingController;

  beforeEach(() => {
    scenario = [];
    statut = 200;
    requetes = [];
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(), provideHttpClientTesting(), provideApi('http://gw/api/assistant'),
        { provide: OUVREUR_SSE, useValue: ouvreur },
        { provide: Authentification, useValue: { utilisateur: signal({ login: 'ahmed' }), jeton: async () => 'jeton-ahmed' } },
      ],
    });
    conv = TestBed.inject(AssistantConversation);
    http = TestBed.inject(HttpTestingController);
    TestBed.tick();
  });

  it('envoie le message en POST avec le jeton, puis assemble texte, appels et action', async () => {
    scenario = [
      ['meta', { conversationId: 'c1', mode: 'REGLES' }],
      ['texte', { texte: 'Je vous ' }],
      ['texte', { texte: 'propose :' }],
      ['outil_appele', { outil: 'prendre_rdv', service: 'portail-patient', protocole: 'REST', duree_ms: 84, succes: true }],
      ['action_proposee', { actionId: 'a1', outil: 'prendre_rdv', resume: 'Prendre le RDV', details: { Date: 'lundi' }, expireLe: '2026-12-09T10:05:00+01:00' }],
      ['fin', { conversationId: 'c1' }],
    ];
    await conv.envoyer('Je voudrais un rendez-vous');

    const { url, init } = requetes[0];
    expect(url).toBe('http://localhost:8080/api/assistant/conversations/messages');
    expect(init.method).toBe('POST');
    expect((init.headers as Record<string, string>)['Authorization']).toBe('Bearer jeton-ahmed');
    expect(JSON.parse(init.body as string)).toEqual({ message: 'Je voudrais un rendez-vous' });

    const [question, reponse] = conv.messages();
    expect(question).toMatchObject({ auteur: 'utilisateur', texte: 'Je voudrais un rendez-vous' });
    expect(reponse).toMatchObject({ auteur: 'assistant', texte: 'Je vous propose :', enCours: false });
    expect(reponse.appels[0]).toMatchObject({ protocole: 'REST', service: 'portail-patient', duree_ms: 84 });
    expect(reponse.actions[0]).toMatchObject({ actionId: 'a1', etat: 'PROPOSEE' });
    expect(conv.mode()).toBe('REGLES');
    expect(requetes).toHaveLength(1); // fin du flux : jamais de reconnexion (le message serait renvoyé)

    // le message suivant reste dans la même conversation
    await conv.envoyer('Et demain ?');
    expect(JSON.parse(requetes[1].init.body as string)).toEqual({ conversationId: 'c1', message: 'Et demain ?' });
  });

  it("n'exécute l'action qu'à la confirmation, puis affiche le résultat", async () => {
    scenario = [['action_proposee', { actionId: 'a1', outil: 'relancer_workflow', resume: 'Relancer', details: {}, expireLe: '2026-12-09T10:05:00+01:00' }]];
    await conv.envoyer('Relance WF-2026-000013');
    http.expectNone(() => true);

    const confirmation = conv.confirmer('a1');
    const req = http.expectOne('http://gw/api/assistant/actions/a1/confirmer');
    expect(req.request.method).toBe('POST');
    req.flush({ actionId: 'a1', outil: 'relancer_workflow', statut: 'EXECUTEE', message: 'Workflow relancé.' });
    await confirmation;
    expect(conv.messages()[1].actions[0]).toMatchObject({ etat: 'EXECUTEE', message: 'Workflow relancé.' });
  });

  it('action expirée (410) : la carte affiche la raison', async () => {
    scenario = [['action_proposee', { actionId: 'a1', outil: 'annuler_rdv', resume: 'Annuler', details: {}, expireLe: '2026-12-09T10:05:00+01:00' }]];
    await conv.envoyer('Annuler mon rendez-vous');
    const confirmation = conv.confirmer('a1');
    http.expectOne('http://gw/api/assistant/actions/a1/confirmer')
      .flush({ statut: 410, code: 'ACTION_EXPIREE', message: 'Action expirée : redemandez-la.' }, { status: 410, statusText: 'Gone' });
    await confirmation;
    expect(conv.messages()[1].actions[0]).toMatchObject({ etat: 'REFUSEE', message: 'Action expirée : redemandez-la.' });
  });

  it('refus du service (429) : message lisible dans la réponse', async () => {
    statut = 429;
    await conv.envoyer('Bonjour');
    expect(conv.messages()[1]).toMatchObject({ erreur: 'Trop de messages', enCours: false });
  });
});
