// TEST SERVO : taper "ID POSITION" dans le Moniteur série (115200, "Nouvelle ligne").
//   1 512   -> servo 1 au milieu
//   1 600   -> servo 1 tourne d'environ 25°
//   2 400   -> servo 2 à 400
// ID : 1 ou 2.  POSITION : 0 à 1023 (environ 300°, 512 = milieu).

const bool SWAP_TX_RX = false;  // si le servo ne bouge pas : mettre true et re-téléverser
const int  DUREE_MS   = 500;    // temps du mouvement

// Envoie l'ordre "va à position en DUREE_MS" au servo (protocole Feetech SCS).
void bougerServo(uint8_t id, int position) {
  uint8_t data[7] = {42,                                    // registre "position voulue"
                     (uint8_t)(position >> 8), (uint8_t)position,
                     (uint8_t)(DUREE_MS >> 8), (uint8_t)DUREE_MS,
                     0, 0};
  uint8_t longueur = 7 + 2;
  uint8_t somme = id + longueur + 0x03;                       // 0x03 = "écrire"
  Serial0.write(0xFF);
  Serial0.write(0xFF);
  Serial0.write(id);
  Serial0.write(longueur);
  Serial0.write(0x03);
  for (int i = 0; i < 7; i++) {
    Serial0.write(data[i]);
    somme += data[i];
  }
  Serial0.write((uint8_t)~somme);                            // somme de contrôle
}

void setup() {
  Serial.begin(115200);                                      // USB : le PC
  if (SWAP_TX_RX) Serial0.begin(1000000, SERIAL_8N1, D1, D0); // fils D0/D1 : la carte Waveshare
  else            Serial0.begin(1000000, SERIAL_8N1, D0, D1);
  delay(1500);
  Serial.println("Pret. Tape : ID POSITION   (ex : 1 512)");
}

void loop() {
  if (!Serial.available()) return;

  String ligne = Serial.readStringUntil('\n');               // ex : "1 600"
  int espace = ligne.indexOf(' ');
  if (espace < 0) {
    Serial.println("Format : ID POSITION   (ex : 1 512)");
    return;
  }
  int id = ligne.substring(0, espace).toInt();
  int position = ligne.substring(espace + 1).toInt();

  if (id < 1 || id > 2 || position < 0 || position > 1023) {
    Serial.println("ID = 1 ou 2, POSITION = 0 a 1023");
    return;
  }

  bougerServo(id, position);
  Serial.printf("Servo %d -> %d\n", id, position);
}
