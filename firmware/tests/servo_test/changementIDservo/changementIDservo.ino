// CHANGER L'ID : un seul servo branché ! Tape "go" dans le moniteur série.
const uint8_t ANCIEN_ID = 1;
const uint8_t NOUVEL_ID = 2;

// Écrit un octet dans un registre du servo (protocole Feetech SCS).
void ecrireRegistre(uint8_t id, uint8_t registre, uint8_t valeur) {
  uint8_t longueur = 4;                                     // 2 paramètres + 2
  uint8_t somme = id + longueur + 0x03 + registre + valeur; // 0x03 = "écrire"
  Serial0.write(0xFF); Serial0.write(0xFF);
  Serial0.write(id); Serial0.write(longueur); Serial0.write(0x03);
  Serial0.write(registre); Serial0.write(valeur);
  Serial0.write((uint8_t)~somme);
  delay(50);
}

void setup() {
  Serial.begin(115200);
  Serial0.begin(1000000, SERIAL_8N1, D0, D1);
  delay(1500);
  Serial.println("Un seul servo branche ? Tape go");
}

void loop() {
  if (!Serial.available()) return;
  String ligne = Serial.readStringUntil('\n');
  ligne.trim();
  if (ligne != "go") return;

  ecrireRegistre(ANCIEN_ID, 48, 0);         // déverrouille la mémoire du servo
  ecrireRegistre(ANCIEN_ID, 5, NOUVEL_ID);  // registre 5 = ID
  ecrireRegistre(NOUVEL_ID, 48, 1);         // reverrouille (avec le nouvel ID)
  Serial.printf("ID %d -> %d envoye. Remets le code de test et tape : %d 512\n",
                ANCIEN_ID, NOUVEL_ID, NOUVEL_ID);
}