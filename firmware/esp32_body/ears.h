// LES OREILLES : 2 servos SCS0009, gestes en %, avec un pas d'envoi limité.
#pragma once
#include <Arduino.h>

void earsBegin();                       // oreilles au centre
void earsUpdate();                      // à appeler dans loop()
bool earsPlay(String gesture);          // wave nod shake flex rest. false si inconnu
void earsCenter();                      // retour au centre si aucun geste n'est en cours
void earsRaw(uint8_t id, int position); // MODE_TEST : position brute 0..1023 (sans les limites HAUT/BAS)
