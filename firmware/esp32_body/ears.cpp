// LES OREILLES
//
// Chaque oreille a une position actuelle (pos) et une position voulue (cible).
// Toutes les PAS_MS millisecondes, pos avance vers cible d'au plus PAS unités, et on l'envoie
// au servo. Un geste est une liste d'étapes : "mettre les cibles à X % et attendre N ms".
#include "ears.h"
#include "config.h"

// ---------- Les gestes (à modifier librement) ----------
// gauche / droite en % : 100 = HAUT, 0 = CENTRE, -100 = BAS. tenir = durée de l'étape en ms.
struct Etape {
  int8_t gauche, droite;
  uint16_t tenir;
};

const Etape NOD[]   = {{60, 60, 250}, {0, 0, 250}, {60, 60, 250}, {0, 0, 300}};            // battent ensemble
const Etape SHAKE[] = {{60, -60, 250}, {-60, 60, 300}, {60, -60, 300}, {-60, 60, 300}, {0, 0, 300}};  // alternent
const Etape WAVE[]  = {{80, 0, 200}, {-20, 0, 200}, {80, 0, 200}, {-20, 0, 200}, {0, 0, 250}};      // gauche seule
const Etape FLEX[]  = {{100, 100, 1500}, {0, 0, 400}};                                    // dressées puis retour
// Triste : les deux oreilles tombent doucement vers l'avant (BAS = vers l'avant, voir firmware/README.md)
// et restent en bas jusqu'au prochain FACE autre que sad.
const Etape REST[]  = {{-25, -25, 150}, {-50, -50, 150}, {-75, -75, 150}, {-100, -100, 300}};

struct Geste {
  const char* nom;
  const Etape* etapes;
  uint8_t nombre;
};
#define GESTE(nom, liste) {nom, liste, sizeof(liste) / sizeof(liste[0])}
const Geste GESTES[] = {GESTE("nod", NOD), GESTE("shake", SHAKE), GESTE("wave", WAVE),
                        GESTE("flex", FLEX), GESTE("rest", REST)};

// ---------- État ----------
const uint8_t IDS[2]    = {ID_GAUCHE, ID_DROITE};
const int16_t CENTRE[2] = {GAUCHE_CENTRE, DROITE_CENTRE};
const int16_t HAUT[2]   = {GAUCHE_HAUT, DROITE_HAUT};
const int16_t BAS[2]    = {GAUCHE_BAS, DROITE_BAS};

static int16_t pos[2], cible[2];
static uint32_t prochainPas = 0;

static const Etape* etapes = nullptr;  // geste en cours (nullptr = aucun)
static uint8_t nombreEtapes = 0, etapeSuivante = 0;
static uint32_t finEtape = 0;

// ---------- Envoi au servo (protocole Feetech SCS, comme tests/servo_test) ----------
static void envoyerPosition(uint8_t id, int position, uint16_t dureeMs) {
  uint8_t data[7] = {42,  // registre "position voulue"
                     (uint8_t)(position >> 8), (uint8_t)position,
                     (uint8_t)(dureeMs >> 8), (uint8_t)dureeMs,
                     0, 0};
  uint8_t longueur = 7 + 2;
  uint8_t somme = id + longueur + 0x03;  // 0x03 = "écrire"
  Serial0.write(0xFF);
  Serial0.write(0xFF);
  Serial0.write(id);
  Serial0.write(longueur);
  Serial0.write(0x03);
  for (int i = 0; i < 7; i++) {
    Serial0.write(data[i]);
    somme += data[i];
  }
  Serial0.write((uint8_t)~somme);
}

// % -> position brute, toujours entre HAUT et BAS.
static int16_t pourcentVersPosition(int cote, int pourcent) {
  pourcent = constrain(pourcent, -100, 100);
  int16_t extreme = pourcent >= 0 ? HAUT[cote] : BAS[cote];
  return CENTRE[cote] + (int32_t)(extreme - CENTRE[cote]) * abs(pourcent) / 100;
}

// ---------- Fonctions publiques ----------
void earsBegin() {
  Serial0.begin(BUS_BAUD, SERIAL_8N1, BUS_RX, BUS_TX);
  for (int c = 0; c < 2; c++) {
    pos[c] = cible[c] = CENTRE[c];
    envoyerPosition(IDS[c], pos[c], 500);  // position de départ inconnue : on y va doucement
  }
}

// Les oreilles sont-elles déjà tout en bas (fin de REST) ?
static bool dejaEnBas() {
  const Etape& fin = REST[sizeof(REST) / sizeof(REST[0]) - 1];
  return cible[0] == pourcentVersPosition(0, fin.gauche) && cible[1] == pourcentVersPosition(1, fin.droite);
}

bool earsPlay(String gesture) {
  gesture.toLowerCase();
  for (const Geste& g : GESTES) {
    if (gesture == g.nom) {
      // FACE sad puis MOVE rest (le brain envoie les deux) : ne pas remonter pour retomber.
      if (g.etapes == REST && (etapes == REST || (!etapes && dejaEnBas()))) return true;
      etapes = g.etapes;
      nombreEtapes = g.nombre;
      etapeSuivante = 0;
      finEtape = millis();  // première étape tout de suite
      return true;
    }
  }
  return false;
}

// Après REST les oreilles restent en bas : le prochain FACE (sauf sad) les remonte.
// Un geste en cours n'est pas coupé (il finit déjà au centre), sauf REST qui est arrêté.
void earsCenter() {
  if (etapes == REST) etapes = nullptr;
  if (etapes) return;
  for (int c = 0; c < 2; c++) cible[c] = CENTRE[c];
}

void earsRaw(uint8_t id, int position) {
  etapes = nullptr;  // arrête le geste en cours
  for (int c = 0; c < 2; c++) {
    if (IDS[c] == id) cible[c] = constrain(position, 0, 1023);
  }
}

void earsUpdate() {
  uint32_t maintenant = millis();

  // Geste : passer à l'étape suivante quand la précédente est finie.
  if (etapes && (int32_t)(maintenant - finEtape) >= 0) {
    if (etapeSuivante < nombreEtapes) {
      const Etape& e = etapes[etapeSuivante++];
      cible[0] = pourcentVersPosition(0, e.gauche);
      cible[1] = pourcentVersPosition(1, e.droite);
      finEtape = maintenant + e.tenir;
    } else {
      etapes = nullptr;
    }
  }

  // Pas d'envoi : avancer d'au plus PAS vers la cible, toutes les PAS_MS.
  if ((int32_t)(maintenant - prochainPas) < 0) return;
  prochainPas = maintenant + PAS_MS;
  for (int c = 0; c < 2; c++) {
    if (pos[c] == cible[c]) continue;
    pos[c] += constrain(cible[c] - pos[c], -PAS, PAS);
    envoyerPosition(IDS[c], pos[c], PAS_MS);
  }
}
