// LA BOUCHE : LCD 1602 RGB DFRobot (I2C). Repris de tests/lcd_test.
// Elle suit l'humeur (forme + couleur du fond = couleur des yeux), parle, et affiche des messages.
#pragma once
#include <Arduino.h>
#include "config.h"

void mouthBegin();                   // démarre le LCD et affiche le message de démarrage
void mouthUpdate();                  // à appeler dans loop()

void mouthMood(String mood);         // FACE : bouche + couleur de l'humeur (avec transition et fondu)
void mouthTalk(bool on);             // TALK : la bouche parle par-dessus l'humeur
bool mouthShape(String nom);         // MOUTH : forme seule (neutre content pascontent rire surpris
                                     //         sceptique fache gene endormi). false si inconnue
// SAY : texte pendant `ms`, puis retour à la bouche. "|" coupe en 2 lignes : "Salut !|Ca va ?"
void mouthSay(String texte, uint32_t ms = LCD_MESSAGE_MS);
