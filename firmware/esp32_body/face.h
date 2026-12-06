// L'ÉCRAN : yeux animés (bibliothèque FluxGarage RoboEyes), repris de tests/face_test.
#pragma once
#include <Arduino.h>

void faceBegin();
void faceUpdate();                // à appeler dans loop()

bool faceSet(String mood);        // neutral happy angry sad tired listening thinking talking
void faceTalk(bool on);           // sautillements de parole par-dessus l'humeur actuelle
bool faceLook(String dir);        // N NE E SE S SW W NW, ou C (centre)
void faceLaugh();
void faceConfused();
void faceBlink();
void faceRotate();                // retourne l'image de 180° (rotation 0 <-> 2, 1 <-> 3)
void faceTestPattern();           // mire : sens, couleurs, bords
void facePrintPos();              // diagnostic de la position des yeux
