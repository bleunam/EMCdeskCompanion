// LA BOUCHE sur le LCD 1602 RGB.
//
// Une bouche = 2 lignes de 16 caractères. Caractères spéciaux (briques de 5x8 pixels) :
//   '#' plein   '_' moitié basse   '-' moitié haute   'o' trait en haut + trait en bas
// Le reste s'affiche tel quel. Modifie les dessins librement (16 caractères par ligne).
#include "mouth.h"
#include <Wire.h>
#include "DFRobot_RGBLCD1602.h"

static DFRobot_RGBLCD1602 lcd(LCD_RGB_ADDR, 16, 2);

// ---------- Briques personnalisées ----------
static uint8_t BRIQUE_BAS[8]   = {0x00, 0x00, 0x00, 0x00, 0x1F, 0x1F, 0x1F, 0x1F};  // '_'
static uint8_t BRIQUE_HAUT[8]  = {0x1F, 0x1F, 0x1F, 0x1F, 0x00, 0x00, 0x00, 0x00};  // '-'
static uint8_t BRIQUE_PLEIN[8] = {0x1F, 0x1F, 0x1F, 0x1F, 0x1F, 0x1F, 0x1F, 0x1F};  // '#'
static uint8_t BRIQUE_LEVRES[8] = {0x00, 0x1F, 0x1F, 0x00, 0x00, 0x1F, 0x1F, 0x00}; // 'o'

// ---------- Les bouches ----------
struct Forme {
  const char* nom;
  const char* l0;  // ligne du haut
  const char* l1;  // ligne du bas
};

//                                "0123456789012345"
static const Forme FORMES[] = {
  {"neutre",     "                ",
                 "  ____________  "},
  {"content",    " ##          ## ",
                 "   ##########   "},
  {"pascontent", "   ##########   ",
                 " ##          ## "},
  {"rire",       " ############## ",
                 "   ##########   "},
  {"surpris",    "     #----#     ",
                 "     #____#     "},
  {"sceptique",  "            ##  ",
                 "  __________    "},
  {"fache",      " ############## ",
                 " #_#_#_#_#_#_#_ "},
  {"gene",       "                ",
                 "  -_-_-_-_-_-_  "},
  {"endormi",    "           zZz  ",
                 "    ________    "},
};

// Parole : formes d'ouverture, tirées au hasard avec la bouche de l'humeur (= bouche fermée).
static const Forme PAROLE[] = {
  {"petit",      "                ",
                 "    #oooooo#    "},
  {"moyen",      "    ________    ",
                 "    #______#    "},
  {"grand",      "    #------#    ",
                 "    #______#    "},
};

// Entre deux humeurs : bouche fermée, très courte.
static const Forme TRANSITION = {"transition", "                ",
                                               "      ____      "};

// Humeur du brain -> bouche
struct HumeurBouche {
  const char* humeur;
  const char* bouche;
};
static const HumeurBouche HUMEURS[] = {
  {"neutral", "neutre"}, {"happy", "content"},   {"angry", "fache"},
  {"sad", "pascontent"}, {"tired", "endormi"},   {"listening", "surpris"},
  {"thinking", "sceptique"}, {"talking", "neutre"},
};

// ---------- État ----------
static const Forme* bouche = &FORMES[0];  // bouche de l'humeur actuelle
static const Forme* affichee = nullptr;   // ce qui est à l'écran (nullptr = du texte ou rien)
static bool parle = false;
static uint32_t prochaineParole = 0;
static uint32_t finTransition = 0;
static bool message = false;
static uint32_t finMessage = 0;

// Fondu de couleur
static uint8_t couleurDepart[3], couleurActuelle[3], couleurCible[3];
static uint32_t debutFondu = 0, prochainFondu = 0;

// ---------- Dessin ----------
static void dessinerLigne(uint8_t ligne, const char* motif) {
  lcd.setCursor(0, ligne);
  bool fin = false;
  for (uint8_t i = 0; i < 16; i++) {
    char c = fin ? ' ' : motif[i];
    if (c == '\0') { fin = true; c = ' '; }
    if      (c == '_') lcd.write((uint8_t)0);
    else if (c == '-') lcd.write((uint8_t)1);
    else if (c == '#') lcd.write((uint8_t)2);
    else if (c == 'o') lcd.write((uint8_t)3);
    else               lcd.write((uint8_t)c);
  }
}

static void montrer(const Forme* f) {
  if (f == affichee) return;  // déjà à l'écran : rien à renvoyer
  dessinerLigne(0, f->l0);
  dessinerLigne(1, f->l1);
  affichee = f;
}

static const Forme* trouver(const String& nom) {
  for (const Forme& f : FORMES)
    if (nom.equalsIgnoreCase(f.nom)) return &f;
  return nullptr;
}

static void viserCouleur(uint8_t r, uint8_t g, uint8_t b) {
  memcpy(couleurDepart, couleurActuelle, 3);
  couleurCible[0] = r; couleurCible[1] = g; couleurCible[2] = b;
  debutFondu = millis();
}

// ---------- Texte ----------
// Le LCD n'a pas d'accents : é -> e, à -> a, ç -> c... (UTF-8). Les autres symboles sont enlevés.
static String sansAccents(const String& s) {
  String out;
  for (unsigned i = 0; i < s.length(); i++) {
    uint8_t c = s[i];
    if (c < 0x80) { out += (char)c; continue; }
    if (c == 0xC3 && i + 1 < s.length()) {
      uint8_t d = s[++i];
      if      (d >= 0xA0 && d <= 0xA5) out += 'a';
      else if (d == 0xA7)              out += 'c';
      else if (d >= 0xA8 && d <= 0xAB) out += 'e';
      else if (d >= 0xAC && d <= 0xAF) out += 'i';
      else if (d >= 0xB2 && d <= 0xB6) out += 'o';
      else if (d >= 0xB9 && d <= 0xBC) out += 'u';
      else if (d >= 0x80 && d <= 0x85) out += 'A';
      else if (d == 0x87)              out += 'C';
      else if (d >= 0x88 && d <= 0x8B) out += 'E';
      else if (d >= 0x8C && d <= 0x8F) out += 'I';
      else if (d >= 0x92 && d <= 0x96) out += 'O';
      else if (d >= 0x99 && d <= 0x9C) out += 'U';
      continue;
    }
    // autre caractère non ASCII : on saute ses octets de suite (10xxxxxx)
    while (i + 1 < s.length() && ((uint8_t)s[i + 1] & 0xC0) == 0x80) i++;
  }
  return out;
}

static String centrer(String s) {
  s.trim();
  if (s.length() > 16) s = s.substring(0, 16);
  String pad;
  for (unsigned i = 0; i < (16 - s.length()) / 2; i++) pad += ' ';
  return pad + s;
}

static void ecrireLigneTexte(uint8_t ligne, const String& s) {
  lcd.setCursor(0, ligne);
  for (uint8_t i = 0; i < 16; i++) lcd.write(i < s.length() ? (uint8_t)s[i] : (uint8_t)' ');
}

// ---------- Fonctions publiques ----------
void mouthBegin() {
  lcd.init();
  lcd.customSymbol(0, BRIQUE_BAS);
  lcd.customSymbol(1, BRIQUE_HAUT);
  lcd.customSymbol(2, BRIQUE_PLEIN);
  lcd.customSymbol(3, BRIQUE_LEVRES);

  const CouleurHumeur& c = couleurHumeur("neutral");
  couleurActuelle[0] = c.r; couleurActuelle[1] = c.g; couleurActuelle[2] = c.b;
  memcpy(couleurCible, couleurActuelle, 3);
  lcd.setRGB(c.r, c.g, c.b);

  mouthSay(String(MESSAGE_DEMARRAGE_1) + "|" + MESSAGE_DEMARRAGE_2, 2500);
}

void mouthMood(String mood) {
  mood.toLowerCase();
  const char* nom = "neutre";
  for (const HumeurBouche& h : HUMEURS)
    if (mood == h.humeur) nom = h.bouche;
  bouche = trouver(nom);
  if (!bouche) bouche = &FORMES[0];
  parle = (mood == "talking");  // comme les yeux : FACE coupe TALK, sauf FACE talking
  finTransition = millis() + LCD_TRANSITION_MS;
  const CouleurHumeur& c = couleurHumeur(mood);
  viserCouleur(c.r, c.g, c.b);
}

void mouthTalk(bool on) {
  parle = on;
  prochaineParole = millis();
}

bool mouthShape(String nom) {
  const Forme* f = trouver(nom);
  if (!f) return false;
  bouche = f;
  message = false;
  return true;
}

void mouthSay(String texte, uint32_t ms) {
  texte = sansAccents(texte);
  String l0, l1;
  int barre = texte.indexOf('|');
  if (barre >= 0) {                       // l'utilisateur a choisi la coupure
    l0 = texte.substring(0, barre);
    l1 = texte.substring(barre + 1);
  } else if (texte.length() <= 16) {
    l0 = texte;
  } else {                                // coupe au dernier espace avant 16 caractères
    int coupe = texte.lastIndexOf(' ', 16);
    if (coupe <= 0) coupe = 16;
    l0 = texte.substring(0, coupe);
    l1 = texte.substring(coupe);
  }
  ecrireLigneTexte(0, centrer(l0));
  ecrireLigneTexte(1, centrer(l1));
  affichee = nullptr;
  message = true;
  finMessage = millis() + ms;
}

void mouthUpdate() {
  uint32_t maintenant = millis();

  // Fondu de couleur du fond, un pas toutes les 20 ms.
  if (memcmp(couleurActuelle, couleurCible, 3) != 0 && (int32_t)(maintenant - prochainFondu) >= 0) {
    prochainFondu = maintenant + 20;
    uint32_t t = maintenant - debutFondu;
    for (int i = 0; i < 3; i++) {
      couleurActuelle[i] = t >= LCD_FONDU_MS
          ? couleurCible[i]
          : couleurDepart[i] + ((int)couleurCible[i] - couleurDepart[i]) * (int32_t)t / LCD_FONDU_MS;
    }
    lcd.setRGB(couleurActuelle[0], couleurActuelle[1], couleurActuelle[2]);
  }

  // Un message est affiché : on le laisse jusqu'à la fin.
  if (message) {
    if ((int32_t)(maintenant - finMessage) < 0) return;
    message = false;
  }

  // Transition entre deux humeurs.
  if ((int32_t)(maintenant - finTransition) < 0) {
    montrer(&TRANSITION);
    return;
  }

  // Parole : une forme au hasard (jamais deux fois la même), durée au hasard.
  if (parle) {
    if ((int32_t)(maintenant - prochaineParole) >= 0) {
      const Forme* choix;
      do {
        int n = random(0, 4);  // 0 = bouche de l'humeur, 1..3 = ouvertures
        choix = n == 0 ? bouche : &PAROLE[n - 1];
      } while (choix == affichee);
      montrer(choix);
      prochaineParole = maintenant + random(LCD_PAROLE_MIN_MS, LCD_PAROLE_MAX_MS + 1);
    }
    return;
  }

  montrer(bouche);
}
