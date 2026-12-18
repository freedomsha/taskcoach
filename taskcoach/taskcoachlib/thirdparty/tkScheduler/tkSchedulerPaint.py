#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Module tkSchedulerPaint
=======================

Ce module, converti de la version wxPython (wxSchedulerPaint), gère le rendu
graphique du planificateur (scheduler) en utilisant le canevas Tkinter.

Il a un rôle de moteur de rendu :
- Dessin des vues journalières, hebdomadaires et mensuelles.
- Gestion des interactions utilisateur (clic, glisser-déposer) sur le canevas.
- Calcul des coordonnées et des dimensions des événements.
- Rendu des en-têtes et des grilles horaires.

La logique est basée sur un objet "drawer" (tkDrawer) qui abstrait les
opérations de dessin sur le canevas Tkinter.
"""
# Voici la conversion du fichier wxSchedulerPaint.py de wxPython vers Tkinter.
# J'ai adapté la logique de dessin, la gestion des événements et les calculs
# de taille pour qu'ils fonctionnent avec les widgets et les bibliothèques
# standards de Tkinter.
#
# Le fichier tkSchedulerPaint.py converti
#
# Ce code réimplémente la logique de rendu pour un widget de planification
# en utilisant le canevas de Tkinter. La structure de la classe est conservée,
# mais les appels spécifiques à wxPython sont remplacés par leurs équivalents Tkinter.

# Explications et prochaines étapes
#
#     Initialisation : La classe prend maintenant un widget tk.Canvas en argument.
#     C'est sur ce canevas que tout sera dessiné. Les événements de la souris
#     (<Button-1>, <B1-Motion>, etc.) sont liés à des méthodes internes
#     pour gérer les interactions.
#
#     Remplacement du "Device Context" (DC) : En wxPython, le dessin se fait
#     via un "Device Context" (wx.PaintDC, wx.MemoryDC).
#     Avec Tkinter, on dessine directement sur le Canvas.
#     J'ai créé une classe tkDrawer (dans le fichier tkDrawer.py)
#     qui encapsule les appels de dessin du canevas (create_rectangle, create_text, etc.).
#     La méthode DoPaint reçoit une instance de ce tkDrawer.
#
#     Gestion des événements :
#
#         Les gestionnaires d'événements wxPython (OnPaint, OnMouseMove)
#         sont remplacés par des méthodes liées aux événements Tkinter
#         (_on_motion, _on_left_down).
#
#         La génération d'événements personnalisés (wx.PyCommandEvent)
#         est remplacée par canvas.event_generate().
#         C'est un moyen simple de signaler des actions comme la sélection d'un événement.
#
#     Logique de dessin :
#
#         La méthode DrawBuffer est simplifiée. Elle efface le canevas
#         (canvas.delete("all")) puis appelle DoPaint pour tout redessiner.
#
#         Les méthodes _paintDaily, _paintDay et _paintPeriod conservent
#         la même logique de haut niveau, mais les appels de dessin passent par l'objet drawer.
#
#         Les vues journalière, hebdomadaire et mensuelle sont rendues par
#         _paintDaily, _paintWeekly et _paintMonthly.
#
#     Coordonnées et calculs : La logique pour calculer la position des événements
#     (_computeCoords, _splitSchedules, _getSchedInPeriod) a été conservée
#     mais adaptée pour utiliser les objets datetime de Python au lieu de wx.DateTime.
#
# Les dimensions virtuelles du canevas et les coordonnées des événements
# sont recalculées à chaque rendu pour prendre en charge le défilement et les clics.
#     Gérer les événements générés (ex: <<ScheduleActivated>>)
#     dans votre code principal en utilisant widget.bind("<<ScheduleActivated>>", votre_fonction).
#
# Ce code constitue une base solide pour votre composant de planification Tkinter.

import logging
import math
import calendar
import tkinter as tk
from datetime import datetime, timedelta

from .tkSchedule import tkSchedule
from .tkDrawer import tkBaseDrawer, tkDrawer
from .tkSchedulerConstants import (
    SCHEDULER_VERTICAL,
    SCHEDULER_HORIZONTAL,
    DAY_BACKGROUND_BRUSH,
    DAY_SIZE_MIN,
    LEFT_COLUMN_SIZE,
    MONTH_CELL_SIZE_MIN,
    SCHEDULE_INSIDE_MARGIN,
    SCHEDULER_BACKGROUND_BRUSH,
    SCHEDULE_OUTSIDE_MARGIN,
    FOREGROUND_PEN,
    WEEK_SIZE_MIN,
    SCHEDULER_DAILY,
    SCHEDULER_WEEKLY,
    SCHEDULER_MONTHLY,
)
from . import tkScheduleUtils as Utils

log = logging.getLogger(__name__)

# --- Constantes pour les états d'interaction ---
STATE_NONE = 0
STATE_CLICKED = 1
STATE_DRAGGING = 2
STATE_HOVER_RESIZE_START = 3
STATE_HOVER_RESIZE_END = 4
STATE_DRAGGING_RESIZE_START = 5
STATE_DRAGGING_RESIZE_END = 6


class tkSchedulerPaint(object):
    """
    Classe principale responsable de la gestion du rendu graphique
    du planificateur (scheduler) pour Tkinter.

    Gère l'affichage, le dessin, l'interaction avec les événements souris
    et le redimensionnement. Utilisée comme mixin dans la classe principale
    du Scheduler.
    """

    def __init__(self, canvas, *args, **kwds):
        """
        Initialise les paramètres graphiques et les états d'interaction.

        Args:
            canvas (tk.Canvas): Le widget canevas sur lequel dessiner.
        """
        log.debug(f"tkSchedulerPaint.__init__ : args={args}, kwargs={kwds}")
        super().__init__(*args, **kwds)

        self.canvas = canvas
        self._resizable = False
        self._style = SCHEDULER_VERTICAL
        self._drawerClass = tkBaseDrawer
        self._headerPanel = None  # Ce sera un Canvas Tkinter

        self._schedulesCoords = []
        self._schedulesPages = {}
        self._datetimeCoords = []

        self._minSize = None
        self._drawHeaders = True
        self._guardRedraw = False

        self._periodWidth = 150
        self._headerBounds = []
        self._headerCursorState = 0
        self._headerDragOrigin = None
        self._headerDragBase = None
        self._headerCanvas = None
        self._headerPanelDrawHeaders = None
        self._virtualSize = (0, 0)

        # --- États d'interaction ---
        self._scheduleDraggingState = STATE_NONE
        self._scheduleDragged = None
        self._scheduleDraggingOrigin = None
        self._scheduleDraggingPrevious = None
        self._dragging_preview_id = None
        self._scheduleDraggingStick = False

        self._highlightColor = "#ADD8E6"  # Bleu clair

        self.pageNumber = None
        self.pageCount = 1

        self._bind_events()
        log.info("tkSchedulerPaint initialisé !")

    def _bind_events(self):
        """Lie les événements du canevas aux méthodes de gestion."""
        self.canvas.bind("<Button-1>", self._on_left_down)
        self.canvas.bind("<ButtonRelease-1>", self._on_left_up)
        self.canvas.bind("<B1-Motion>", self._on_motion)
        self.canvas.bind("<Motion>", self._on_motion) # Pour le survol
        self.canvas.bind("<Button-3>", self._on_right_click)
        self.canvas.bind("<Double-Button-1>", self._on_double_click)

    # --- Gestionnaires d'événements Tkinter ---
    def _on_left_down(self, event):
        point = self._canvasPoint(event)
        shiftDown = bool(event.state & 0x0001)
        self._doClickControl(point, shiftDown)

    def _on_left_up(self, event):
        point = self._canvasPoint(event)
        self._doEndClickControl(point)

    def _on_motion(self, event):
        point = self._canvasPoint(event)
        self._doMove(point)

    def _on_right_click(self, event):
        point = self._canvasPoint(event)
        self._doRightClickControl(point)

    def _on_double_click(self, event):
        point = self._canvasPoint(event)
        self._doDClickControl(point)

    def _canvasPoint(self, event):
        return self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)

    # --- Logique de contrôle (adaptée de wxPython) ---

    def _doClickControl(self, point, shiftDown=False):
        """Gère le clic de souris sur le planificateur."""
        if self._scheduleDraggingState in [STATE_HOVER_RESIZE_START, STATE_HOVER_RESIZE_END]:
            self._scheduleDraggingState += 2  # Passe en mode DRAGGING_RESIZE
            self._scheduleDraggingOrigin = self._computeCoords(point, 0, 0)
            self._scheduleDraggingStick = shiftDown
        else:
            found = self._findSchedule(point)
            if not found:
                return

            pMin, pMax, schedule = found
            if isinstance(schedule, tkSchedule):
                self._scheduleDragged = pMin, pMax, schedule
                self._scheduleDraggingState = STATE_CLICKED
                self._scheduleDraggingOrigin = self._computeCoords(point, 0, 0)
                self._scheduleDraggingStick = shiftDown
            else:
                self._processEvt("<<ScheduleActivated>>", point)

    def _doEndClickControl(self, point):
        """Gère la fin du clic (relâchement souris).

        Gère la fin du clic et finalise le déplacement ou le redimensionnement.

        La remise à zéro des états d'interaction est garantie, même si le calcul
        des coordonnées ou la modification du planning déclenche une exception.

        Args:
            point (tuple): Coordonnées du relâchement de la souris sur le Canvas.
        """
        # Récupère l'identifiant du rectangle de prévisualisation.
        preview_id = self._dragging_preview_id
        try:
            # Supprime le rectangle de prévisualisation s'il existe.
            if preview_id is not None:
                # Efface le rectangle du Canvas.
                self.canvas.delete(preview_id)
                # Indique que le rectangle n'existe plus.
                self._dragging_preview_id = None

            # Traite le simple clic sans déplacement.
            if self._scheduleDraggingState == STATE_CLICKED:
                # Déclenche l'événement d'activation du planning.
                self._processEvt("<<ScheduleActivated>>", point)

            # Traite le déplacement complet d'un planning.
            elif self._scheduleDraggingState == STATE_DRAGGING:
                # Calcule la nouvelle date correspondant au relâchement.
                _, date_time = self._computeCoords(point, 0, 0)
                # Récupère le planning sélectionné.
                schedule = self._scheduleDragged[2]
                # self._drawDragging(None, self._computeAllCoords) # Le redessin est géré par Refresh
                # Récupère la date initiale du déplacement.
                origin_dt = self._scheduleDraggingOrigin[1]
                # Calcule le décalage temporel à appliquer.
                offset = date_time - origin_dt
                # Déplace le planning sans modifier directement ses dates.
                schedule.Offset(offset)
                # if preview_id is not None:
                #     self.canvas.delete(preview_id)
                #     self._dragging_preview_id = None
                # Rafraîchit l'affichage après la modification.
                self.Refresh()

            # Traite le redimensionnement du début ou de la fin.
            elif self._scheduleDraggingState in [STATE_DRAGGING_RESIZE_START, STATE_DRAGGING_RESIZE_END]:
                # Sélectionne la méthode de calcul adaptée au redimensionnement.
                coords_func = {
                    STATE_DRAGGING_RESIZE_START: self._computeStartCoords,
                    STATE_DRAGGING_RESIZE_END: self._computeEndCoords
                }[self._scheduleDraggingState]
                # Calcule la nouvelle date de début ou de fin.
                _, _, date_time = coords_func(point)

                # Récupère le planning sélectionné.
                schedule = self._scheduleDragged[2]
                # Vérifie si le début du planning doit être modifié.
                if self._scheduleDraggingState == STATE_DRAGGING_RESIZE_START:
                    # Modifie le début via l'API du planning.
                    # schedule.SetStart(dateTime)
                    schedule.SetStart(Utils.copyDateTime(date_time))
                    # schedule.
                # Traite le redimensionnement de la fin.
                else:
                    # Modifie la fin via l'API du planning.
                    # schedule.SetEnd(dateTime)
                    schedule.SetEnd(Utils.copyDateTime(date_time))

                self.canvas.config(cursor="")
                # if preview_id is not None:
                #     self.canvas.delete(preview_id)
                #     self._dragging_preview_id = None
                # Rafraîchit l'affichage après la modification.
                self.Refresh()

        finally:
            # if preview_id is not None:
            #     self.canvas.delete(preview_id)
            #     self._dragging_preview_id = None
            # Réinitialise l'identifiant du rectangle de prévisualisation.
            self._dragging_preview_id = None

            # Réinitialise l'état d'interaction du planificateur.
            self._scheduleDraggingState = STATE_NONE

            # Libère la référence au planning sélectionné.
            self._scheduleDragged = None

            # Libère les coordonnées de départ du déplacement.
            self._scheduleDraggingOrigin = None

            # Libère les coordonnées précédentes du déplacement.
            self._scheduleDraggingPrevious = None

            # Désactive le maintien de l'alignement horaire.
            self._scheduleDraggingStick = False

            # Restaure le curseur standard si le Canvas existe toujours.
            try:
                # Réinitialise le curseur du Canvas.
                self.canvas.config(cursor="")

            # Ignore uniquement une erreur Tkinter liée à la destruction du widget.
            except tk.TclError:
                # Le widget n'existe probablement plus : aucun nettoyage graphique possible.
                pass

            # Supprime une éventuelle prévisualisation encore présente.
            if preview_id is not None:
                # Tente de supprimer le rectangle une seconde fois si nécessaire.
                try:
                    # Efface le rectangle du Canvas.
                    self.canvas.delete(preview_id)

                # Ignore une erreur si le Canvas a été détruit entre-temps.
                except tk.TclError:
                    # Le nettoyage graphique n'est plus possible.
                    pass
        # Pourquoi deux tentatives de suppression du rectangle ?
        # La première intervient avant la modification du planning,
        # pour conserver le comportement actuel.
        # La seconde, dans le finally, sert de sécurité
        # si la première suppression a échoué.
        # Si le Canvas est détruit, l'erreur Tkinter est ignorée
        # uniquement pour le nettoyage graphique.

    def _doRightClickControl(self, point):
        """
        Traite un clic droit sur le planificateur.

        L'événement virtuel est généré sur le Canvas afin que la classe
        intégratrice puisse le recevoir avec bind().
        """
        self._processEvt("<<ScheduleRightClick>>", point)

    def _doDClickControl(self, point):
        """
        Traite un double clic sur le planificateur.

        L'événement virtuel est généré sur le Canvas afin de conserver
        l'équivalent du comportement wxPython.
        """
        self._processEvt("<<ScheduleDClick>>", point)

    def _doMove(self, point):
        """Gère le déplacement de la souris."""
        if self._scheduleDraggingState in [STATE_NONE, STATE_HOVER_RESIZE_START, STATE_HOVER_RESIZE_END]:
            original_state = self._scheduleDraggingState
            self._scheduleDraggingState = STATE_NONE
            self.canvas.config(cursor="")
            self._scheduleDragged = None

            for sched, pointMin, pointMax in self._schedulesCoords:
                px, py = point
                # minX, minY = pointMin
                min_x, min_y = pointMin
                # maxX, maxY = pointMax
                max_x, max_y = pointMax

                # if minX < px < maxX:

                if self._style == SCHEDULER_VERTICAL:
                    if not min_x < px < max_x:
                        continue
                    if abs(py - min_y) < 4:
                        self._scheduleDraggingState = STATE_HOVER_RESIZE_START
                        self.canvas.config(cursor="sb_v_double_arrow")
                        self._scheduleDragged = (pointMin, pointMax, sched.clientdata)
                        return
                    if abs(py - max_y) < 4:
                        self._scheduleDraggingState = STATE_HOVER_RESIZE_END
                        self.canvas.config(cursor="sb_v_double_arrow")
                        self._scheduleDragged = (pointMin, pointMax, sched.clientdata)
                        return
                else:
                    if not min_y < py < max_y:
                        continue

                    if abs(px - min_x) < 4:
                        self._scheduleDraggingState = STATE_HOVER_RESIZE_START
                        self.canvas.configure(cursor="sb_h_double_arrow")
                        self._scheduleDragged = (
                            pointMin,
                            pointMax,
                            sched.clientdata,
                        )
                        return

                    if abs(px - max_x) < 4:
                        self._scheduleDraggingState = STATE_HOVER_RESIZE_END
                        self.canvas.configure(cursor="sb_h_double_arrow")
                        self._scheduleDragged = (
                            pointMin,
                            pointMax,
                            sched.clientdata,
                        )
                        return

        # elif self._scheduleDraggingState in [STATE_DRAGGING_RESIZE_START, STATE_DRAGGING_RESIZE_END]:
        #     # Le redessin se fera dans un appel à Refresh pour éviter le scintillement
        #     pass
        elif self._scheduleDraggingState in (
            STATE_DRAGGING_RESIZE_START,
            STATE_DRAGGING_RESIZE_END,
        ):
            coords_func = {
                STATE_DRAGGING_RESIZE_START: self._computeStartCoords,
                STATE_DRAGGING_RESIZE_END: self._computeEndCoords,
            }[self._scheduleDraggingState]

            self._drawDragging(point, coords_func)

        # elif self._scheduleDraggingState == STATE_CLICKED:
        #     origin_x, origin_y = self._scheduleDraggingOrigin[0]
        #     point_x, point_y = point
        #     # Démarre le glisser-déposer si la souris a bougé suffisamment
        #     if abs(origin_x - point_x) >= 4 or abs(origin_y - point_y) >= 4:
        #         self._scheduleDraggingState = STATE_DRAGGING
        elif self._scheduleDraggingState == STATE_CLICKED:
            origin_x, origin_y = self._scheduleDraggingOrigin[0]
            point_x, point_y = point

            if (
                abs(origin_x - point_x) >= 4
                or abs(origin_y - point_y) >= 4
            ):
                self._scheduleDraggingState = STATE_DRAGGING
                self._drawDragging(point, self._computeAllCoords)

        # elif self._scheduleDraggingState == STATE_DRAGGING:
        #     # Idem, on attend le relâchement pour rafraîchir
        #     pass
        elif self._scheduleDraggingState == STATE_DRAGGING:
            self._drawDragging(point, self._computeAllCoords)

    def _computeCoords(self, point, dx, dy):
        """
        Calculer les coordonnées et l'heure correspondante dans le planificateur.

        Quelques corrections. Calcule les coordonnées et l'heure correspondant
        à un point du canevas.

        Le point est d'abord déplacé du décalage demandé, puis ramené dans
        la cellule horaire la plus proche si le curseur se trouve hors de la grille.

        Args:
            point (tuple): Position (x, y) de base.
            dx (int | float): Décalage horizontal en X.
            dy (int | float): Décalage vertical en Y.

        Returns:
            tuple: ((x, y), datetime) - Coordonnées et heure correspondante.
        """
        # Applique le déplacement demandé au point d'origine.
        px, py = point
        # Conserve le point déplacé sous forme de coordonnées flottantes.
        pp = (px + dx, py + dy)

        # Refuse le calcul si aucune cellule horaire n'a été dessinée.
        if not self._datetimeCoords:
            raise ValueError("Aucune coordonnée horaire disponible.")

        # Prépare la recherche de la cellule contenant le point.
        selected_cell = None

        # Mémorise la distance minimale pour les points hors de la grille.
        min_distance = float("inf")

        # Cherche la case horaire correspondante
        for dt, point_min, point_max in self._datetimeCoords:
            # Décompose les coordonnées du coin supérieur gauche.
            min_x, min_y = point_min
            # Décompose les coordonnées du coin inférieur droit.
            max_x, max_y = point_max
            # Vérifie si le point se trouve dans cette cellule.
            if min_y <= pp[1] <= max_y and min_x <= pp[0] <= max_x:
                # Conserve directement la cellule contenant le point.
                selected_cell = (dt, point_min, point_max, pp)

                # Interrompt la recherche : la cellule est trouvée.
                break
                # theTime = Utils.copyDateTime(dt)
                # if (
                #     self._viewType == SCHEDULER_MONTHLY
                #     and self._style == SCHEDULER_VERTICAL
                # ):
                #     return pp, theTime
                # if self._style == SCHEDULER_VERTICAL:
                #     # Interpolation du temps en fonction de la position Y
                #     ratio = (pp[1] - min_y) / (max_y - min_y)
                #     theTime += timedelta(minutes=30 * ratio)
                # else:
                #     # Interpolation du temps en fonction de la position X
                #     ratio = (pp[0] - min_x) / (max_x - min_x)
                #     theTime += timedelta(minutes=30 * ratio)
                # return pp, theTime

            # Ramène horizontalement le point dans les limites de la cellule.
            clamped_x = min(max(pp[0], min_x), max_x)

            # Ramène verticalement le point dans les limites de la cellule.
            clamped_y = min(max(pp[1], min_y), max_y)

            # Calcule la distance au carré entre le point et la cellule.
            distance = (pp[0] - clamped_x) ** 2 + (pp[1] - clamped_y) ** 2

            # Vérifie si cette cellule est la plus proche rencontrée.
            if distance < min_distance:
                # Mémorise la nouvelle distance minimale.
                min_distance = distance

                # Mémorise la cellule et le point corrigé correspondant.
                selected_cell = (
                    dt,
                    point_min,
                    point_max,
                    (clamped_x, clamped_y),
                )

        # Récupère les informations de la cellule retenue.
        dt, point_min, point_max, corrected_point = selected_cell

        # Décompose les coordonnées corrigées.
        corrected_x, corrected_y = corrected_point

        # Décompose les limites de la cellule retenue.
        min_x, min_y = point_min
        max_x, max_y = point_max

        # Applique le comportement de maintien sur l'axe horaire si Shift est actif.
        if self._scheduleDraggingStick:
            # En vue verticale, le déplacement reste aligné sur le début de la cellule.
            if self._style == SCHEDULER_VERTICAL:
                # Replace le point sur le bord supérieur de la cellule.
                corrected_y = min_y

            # En vue horizontale, le déplacement reste aligné sur le bord gauche.
            else:
                # Replace le point sur le bord gauche de la cellule.
                corrected_x = min_x

        # Construit le point final corrigé.
        corrected_point = (corrected_x, corrected_y)

        # Copie la date de la cellule pour ne pas modifier l'objet d'origine.
        the_time = Utils.copyDateTime(dt)

        # En vue mensuelle verticale, chaque cellule représente une date entière.
        if (
            self._viewType == SCHEDULER_MONTHLY
            and self._style == SCHEDULER_VERTICAL
        ):
            # Retourne la date sans interpolation horaire.
            return corrected_point, the_time

        # Calcule l'heure en fonction de la position verticale.
        if self._style == SCHEDULER_VERTICAL:
            # Calcule la hauteur réelle de la cellule.
            cell_height = max_y - min_y

            # Évite une division par zéro si la cellule n'a aucune hauteur.
            ratio = (corrected_y - min_y) / cell_height if cell_height else 0.0

        # Calcule l'heure en fonction de la position horizontale.
        else:
            # Calcule la largeur réelle de la cellule.
            cell_width = max_x - min_x

            # Évite une division par zéro si la cellule n'a aucune largeur.
            ratio = (corrected_x - min_x) / cell_width if cell_width else 0.0

        # Convertit la position relative en minutes dans la tranche de 30 minutes.
        the_time += timedelta(minutes=30 * ratio)

        # # Si aucune case n'est trouvée (rare), retourner la dernière coordonnée
        # if self._datetimeCoords:
        #     dt, _, _ = self._datetimeCoords[-1]
        #     return pp, Utils.copyDateTime(dt)

        # raise ValueError(f"Coordonnées non trouvées : {pp}")
        # Retourne les coordonnées corrigées et l'heure calculée.
        return corrected_point, the_time

    # Manque _computeAllCoords, _computeStartCoords et _computeEndCoords
    # et _drawDraggind
    def _computeAllCoords(self, point):
        """
        Calcule les nouvelles coordonnées pour un planning lors d'un déplacement complet.

        Calcule le rectangle d'un événement pendant un déplacement complet.

        Le déplacement conserve les dimensions initiales de l'événement.
        Le temps retourné correspond au nouveau début calculé à partir
        de la position de la souris.

        Args:
            point: Position de la souris

        Returns:
            Tuple (r_min, r_max, start_time)
        """

        p_min, p_max, schedule = self._scheduleDragged

        origin_point = self._scheduleDraggingOrigin[0]
        # dx = point.x - self._scheduleDraggingOrigin[0].x
        dx = point[0] - origin_point[0]
        # dy = point.y - self._scheduleDraggingOrigin[0].y
        dy = point[1] - origin_point[1]

        r_min, start_time = self._computeCoords(p_min, dx, dy)
        # rMax = wx.Point(rMin.x + pMax.x - pMin.x, rMin.y + pMax.y - pMin.y)
        r_max = (r_min[0] + p_max[0] - p_min[0], r_min[1] + p_max[1] - p_min[1])

        return r_min, r_max, start_time

    def _computeStartCoords(self, point):
        """
        Calcule les coordonnées lors du redimensionnement du début d'un planning (gauche/haut).
        Args:
            point: Position de la souris
        Returns:
            Tuple (r_min, r_max, theTime)
        """
        log.debug(
            "tkSchedulerPaint._computeStartCoords : Lancé avec point(%s, %s).",
            point[0],
            point[1],
        )
        p_min, p_max, schedule = self._scheduleDragged

        origin_point = self._scheduleDraggingOrigin[0]
        # dx = point.x - self._scheduleDraggingOrigin[0].x
        dx = point[0] - origin_point[0]
        # dy = point.y - self._scheduleDraggingOrigin[0].y
        dy = point[1] - origin_point[1]

        if self._style == SCHEDULER_VERTICAL:
            # x = self._scheduleDraggingOrigin[0].x
            # y = pMin.y
            reference_point = (origin_point[0], p_min[1])
        else:
            # x = pMin.x
            # y = self._scheduleDraggingOrigin[0].y
            reference_point = (p_min[0], origin_point[1])

        # # rMin, theTime = self._computeCoords(wx.Point(x, y), dx, dy)
        # rMin, theTime = self._computeCoords((x, y), dx, dy)
        r_min, start_time = self._computeCoords(
            reference_point, dx, dy)
        # rMax = pMax
        r_max = p_max

        if self._style == SCHEDULER_VERTICAL:
            # rMin.x = pMin.x
            r_min = (p_min[0], r_min[1])
        else:
            # rMin.y = pMin.y
            r_min = (r_min[0], p_min[1])

        log.debug(
            f"tkSchedulerPaint._computeStartCoords : Retourne r_min={r_min}, r_max={r_max}, start_time={start_time}."
        )
        # return rMin, r_max, theTime
        return r_min, r_max, start_time

    def _computeEndCoords(self, point):
        """
        Calcule les coordonnées lors du redimensionnement de la fin
        d'un planning (droite/bas).

        Args:
            point (tuple): Position courante de la souris sur le canevas.

        Returns:
            Tuple (r_min, r_max, end_time), avec les coordonnées et la fin calculée.

        Raises:
            ValueError: Si le calcul des coordonnées horaires échoue.
        """
        # Trace le début du calcul pour faciliter le diagnostic.
        log.debug(
            "tkSchedulerPaint._computeEndCoords : Lancé par self=%s avec point=(%s, %s).",
            self,
            point[0],
            point[1],
        )
        # Récupère les coordonnées initiales du planning et l'objet concerné.
        # pMin, pMax, sch = self._scheduleDragged
        p_min, p_max, schedule = self._scheduleDragged

        # Récupère le point où le redimensionnement a commencé.
        origin_point = self._scheduleDraggingOrigin[0]
        # Calcule le déplacement horizontal depuis le début du redimensionnement.
        # dx = point.x - self._scheduleDraggingOrigin[0].x
        dx = point[0] - origin_point[0]
        # Calcule le déplacement vertical depuis le début du redimensionnement.
        # dy = point.y - self._scheduleDraggingOrigin[0].y
        dy = point[1] - origin_point[1]

        # Conserve le début du planning à sa position initiale.
        # rMin = pMin
        r_min = p_min
        # Calcule la nouvelle position de la fin du planning.
        # rMax, theTime = self._computeCoords(pMax, dx, dy)
        r_max, end_time = self._computeCoords(p_max, dx, dy)

        # En mode vertical, la largeur du planning doit rester inchangée.
        if self._style == SCHEDULER_VERTICAL:
            # Conserve la coordonnée horizontale de la limite initiale.
            r_max = (p_max[0], r_max[1])
        # En mode horizontal, la hauteur du planning doit rester inchangée.
        else:
            # Conserve la coordonnée verticale de la limite initiale.
            r_max = (r_max[0], p_max[1])
        # TODO : Vérifier le type et la logique de _lstDisplayedHours
        #  avant d'utiliser les lignes suivantes.
        #  Il doit certainement s'agir de _last_event_point.
        # Vérifie que des heures sont disponibles pour calculer la fin de journée.
        if self._lstDisplayedHours:
            # Récupère la première heure affichée.
            first_time = self._lstDisplayedHours[0]

            # Récupère la dernière heure affichée.
            last_time = self._lstDisplayedHours[-1]

            # Vérifie si la fin est positionnée au début de la première tranche.
            if (
                # theTime.GetHour() == firstTime.GetHour()
                end_time.hour == first_time.hour
                # and theTime.GetMinute() == firstTime.GetMinute()
                and end_time.minute == first_time.minute
            ):
                # Repositionne la date sur la veille.
                previous_day = end_time - timedelta(days=1)
                # Positionne l'heure sur la fin de la dernière tranche affichée.
                # # theTime.SubtractTS(wx.TimeSpan.Days(1))
                # # theTime -= wx.TimeSpan.Days(1)
                # end_time -= timedelta(days=1)
                # # # theTime.SetHour(lastTime.GetHour() + 1)
                # # theTime = theTime.replace(hour=lastTime.GetHour() + 1)
                # end_time = end_time.replace(hour=lastTime.hour() + 1)
                # # Sinon essayer ceci :
                # # theTime.hour(lastTime.hours()+ 1)
                # # theTime.SetMinute(0)
                # end_time = end_time.replace(minute=0)
                end_time = previous_day.replace(
                    hour=last_time.hour,
                    minute=0,
                    second=0,
                    microsecond=0,
                ) + timedelta(hours=1)

        # Trace les valeurs calculées pour faciliter le diagnostic.
        log.debug(
            "tkSchedulerPaint._computeEndCoords : Retourne r_min=%s, r_max=%s, end_time=%s.",
            r_min,
            r_max,
            end_time,
        )
        # Retourne les coordonnées et la nouvelle heure de fin.
        # return rMin, rMax, theTime
        return r_min, r_max, end_time

    # --- Méthodes de dessin (logique de haut niveau) ---
    # La version wxPython appelle _drawDragging() pendant le déplacement,
    # puis redessine l’ancien rectangle lorsqu’il est abandonné.
    # Avec Tkinter, il ne faut pas dessiner directement avec un contexte
    # temporaire comme en wxPython. La solution la plus simple et fiable consiste à :
    #
    #    stocker un identifiant de rectangle temporaire ;
    #    le supprimer avant chaque nouvelle prévisualisation ;
    #    le recréer à la nouvelle position ;
    #    le supprimer après le relâchement ;
    #    effectuer ensuite un rafraîchissement complet.
    def _drawDragging(self, point, coords):
        """
        Dessine le planning pendant une opération de déplacement ou de redimensionnement.

        Dessine la prévisualisation d'un déplacement ou d'un redimensionnement.

        Le rectangle temporaire est affiché directement sur le Canvas.
        Il est supprimé au prochain déplacement ou à la fin de l'opération.

        Args:
            point: Position courante de la souris.
            coords: Fonction de calcul des coordonnées à utiliser.
        """
        # Remarque
        #
        # Pendant que wx.ClientDC peut également être utilisé
        # pour dessiner sur la zone client d’une fenêtre
        # à partir de l’extérieur d’un gestionnaire EVT_PAINT()
        # dans certains ports, cela ne fonctionne pas sur toutes les plates-formes
        # (ni wxOSX ni wxGTK avec GTK 3 Wayland backend ne le supportent,
        # donc dessiner en utilisant wx.ClientDC n’a tout simplement aucun effet là-bas)
        # et la seule façon portable de dessiner est via wx.PaintDC.
        # Pour redessiner une petite partie de la fenêtre,
        # utilisez wx.Window.RefreshRect pour invalider uniquement cette partie
        # et vérifier wx.Window.GetUpdateRegion dans le gestionnaire d’événements
        # paint pour redessiner cette partie uniquement.
        log.info(
            "tkSchedulerPaint._drawDragging : Dessine le planning pendant une opération de déplacement ou de redimensionnement."
        )
        # if self._scheduleDraggingPrevious is not None:
        #     x, y = (
        #         self.GetViewStart()
        #     )  # Soit de ScrolledWindowBase, soit deScrolledCanvas, dePropertyGrid ou de Scrolled ?
        #     mx, my = (
        #         self.GetScrollPixelsPerUnit()
        #     )  # Soit de ScrolledWindowBase, soit deScrolledCanvas, dePropertyGrid ou de Scrolled ?
        #     x *= mx
        #     y *= my
        #     rMin, rMax, _ = coords(self._scheduleDraggingPrevious)
        #     self.RefreshRect(  # De Window !
        #         # wx.Rect(
        #         tkDrawer.DrawRectangle(
        #             rMin.x - x, rMin.y - y, rMax.x - rMin.x, rMax.y - rMin.y
        #         )
        #     )
        #     try:
        #         wx.Yield()
        #     except:
        #         pass
        if self._dragging_preview_id is not None:
            self.canvas.delete(self._dragging_preview_id)
            self._dragging_preview_id = None

        if point is None:
            return

        # self._scheduleDraggingPrevious = point
        #
        # if point is not None:
        #     rMin, rMax, _ = coords(point)
        r_min, r_max, _ = coords(point)

        # TODO : A VERIFIER !
        # dc = wx.ClientDC(self)
        # # dc = wx.PaintDC(self)  # A la place ?
        # self.PrepareDC(
        #     dc
        # )  # Plus besoin de preparer avec DC ? Si, Soit de ScrolledWindowBase, soit deScrolledCanvas, dePropertyGrid ou de Scrolled ?
        # # self.DoPrepareDC(dc)  # Plus besoin de preparer avec DC ? Si, Soit de ScrolledWindowBase, soit deScrolledCanvas, dePropertyGrid ou de Scrolled ?
        # dc.SetBrush(wx.Brush(self._scheduleDragged[2].GetColor()))
        # dc.SetPen(wx.BLACK_PEN)
        # dc.DrawRoundedRectangle(
        #     rMin.x, rMin.y, rMax.x - rMin.x, rMax.y - rMin.y, 5
        # )
        schedule = self._scheduleDragged[2]

        color = getattr(schedule, "color", None)
        if not color:
            color = getattr(schedule, "_color", "#ADD8E6")

        # Ne serait-il pas mieux d'utiliser tkDrawer.DrawRectangle ?
        self._dragging_preview_id = self.canvas.create_rectangle(
            r_min[0],
            r_min[1],
            r_max[0],
            r_max[1],
            fill=color,
            outline="black",
            width=1,
            dash=(4, 2),
            tags=("scheduler-dragging-preview",),
        )
        log.info(
            "wxSchedulerPaint._drawDragging : A fini de redessiner le planning après le déplacement."
        )

    def DoPaint(self, drawer, x, y, width, height):
        """
        Effectue le rendu principal du planificateur selon la vue courante.
        """
        log.debug("tkSchedulerPaint.DoPaint: Démarrage du rendu.")
        self._schedulesCoords = []
        self._datetimeCoords = []

        day = self.GetDate().date()  # Utilise un objet date
        day_dt = datetime(day.year, day.month, day.day)  # Convertit en datetime

        if self._viewType == SCHEDULER_DAILY:
            return self._paintDaily(drawer, day_dt, x, y, width, height)
        elif self._viewType == SCHEDULER_WEEKLY:
            return self._paintWeekly(drawer, day_dt, x, y, width, height)
        elif self._viewType == SCHEDULER_MONTHLY:
            return self._paintMonthly(drawer, day_dt, x, y, width, height)

        return width, height

    # def SetResizable(self, value):
    #     """
    #     Définit si la vue doit être redimensionnable proportionnellement à la zone disponible.
    #
    #     Args:
    #         value: booléen
    #     """
    #     self._resizable = bool(value)

    def _paintDaily(self, drawer, day, x, y, width, height):
        """Affiche les plannings de la journée."""
        minWidth = minHeight = 0

        if self._style == SCHEDULER_VERTICAL:
            x += LEFT_COLUMN_SIZE
            width -= LEFT_COLUMN_SIZE

        theDay = Utils.copyDateTime(day)

        if self._drawHeaders:
            maxDY = 0
            for idx in range(self._periodCount):
                w, h = self._paintDailyHeaders(
                    drawer,
                    theDay,
                    x + width / self._periodCount * idx,
                    y,
                    width / self._periodCount,
                    height,
                    )
                maxDY = max(maxDY, h)
                theDay += timedelta(days=1)
            minHeight += maxDY
            y += maxDY
            height -= maxDY

        if self._style == SCHEDULER_VERTICAL:
            w, h = drawer.DrawHours(x - LEFT_COLUMN_SIZE, y, width + LEFT_COLUMN_SIZE, height, self._style)
            minWidth += w
            x += w
            width -= w
        else:
            max_hour_height = 0
            for idx in range(self._periodCount):
                _, hour_height = drawer.DrawHours(
                    x + width * idx / self._periodCount,
                    y,
                    width / self._periodCount,
                    height,
                    self._style,
                )
                max_hour_height = max(max_hour_height, hour_height)
            minHeight += max_hour_height
            y += max_hour_height
            height -= max_hour_height

        theDay = Utils.copyDateTime(day)
        for idx in range(self._periodCount):
            dw, dh = self._paintDay(
                drawer,
                theDay,
                x + width / self._periodCount * idx,
                y,
                width / self._periodCount,
                height,
                )
            minWidth += dw
            minHeight += dh
            theDay += timedelta(days=1)

        return (
            max(minWidth, DAY_SIZE_MIN[0] * self._periodCount),
            max(minHeight, DAY_SIZE_MIN[1]),
        )

    def _paintDay(self, drawer, day, x, y, width, height):
        """Dessine les plannings d'une journée."""
        start = Utils.copyDateTime(day)
        color = self._highlightColor if day.date() == datetime.now().date() else None
        return self._paintPeriod(drawer, start, 1, x, y, width, height, highlight=color)

    def _paintDailyHeaders(self, drawer, day, x, y, width, height, includeText=True):
        """Dessine les en-têtes de la vue journalière."""
        if not self._drawHeaders or not includeText:
            return width, 0

        color = self._highlightColor if day.date() == datetime.now().date() else None
        w, h = drawer.DrawDayHeader(day, x, y, width, height, highlight=color)
        return w, h

    #  Partenaire de code
    #
    # Absolument ! Voici la conversion des méthodes _paintWeekly et _paintWeeklyHeaders pour votre classe tkSchedulerPaint.
    #
    # La logique reste très similaire à la version wxPython.
    # On détermine d'abord le premier jour de la semaine,
    # puis on dessine soit 7 colonnes verticales (une pour chaque jour),
    # soit une longue bande horizontale si le style est HORIZONTAL.

    # Explications du fonctionnement
    #
    #     _paintWeeklyHeaders :
    #
    #         La fonction trouve le premier jour de la semaine (par exemple, Lundi) en utilisant Utils.setToWeekDayInSameWeek.
    #
    #         Elle boucle 7 fois, une fois pour chaque jour.
    #
    #         À chaque itération, elle calcule la date du jour (the_day), vérifie si c'est aujourd'hui pour appliquer une couleur de surbrillance, puis appelle drawer.DrawDayHeader pour dessiner l'en-tête de ce jour.
    #
    #         La largeur de chaque en-tête de jour est simplement la largeur totale divisée par 7.
    #
    #     _paintWeekly (Style Vertical) :
    #
    #         Après avoir dessiné les en-têtes, la méthode dessine la colonne des heures sur le côté gauche en appelant drawer.DrawHours.
    #
    #         Ensuite, elle boucle sur le nombre total de jours à afficher (7 * self._periodCount).
    #
    #         Pour chaque jour, elle appelle self._paintDay, qui est la méthode de base pour dessiner une seule colonne de jour avec ses événements. Chaque jour occupe une fraction de la largeur totale disponible.
    #
    #     _paintWeekly (Style Horizontal) :
    #
    #         Comme pour la vue mensuelle, ce mode est plus simple. Il délègue tout le travail à _paintPeriod.
    #
    #         Il lui demande de dessiner une période de 7 * self._periodCount jours, en commençant par le premier jour de la semaine. Le résultat est une longue bande horizontale de jours.
    def _paintWeekly(self, drawer, day, x, y, width, height):
        """
        Dessine les plannings de la semaine courante (version Tkinter).

        Args:
            drawer: L'objet de dessin (tkDrawer).
            day (datetime): Une date dans la semaine à afficher.
            x, y, width, height: Dimensions de la zone de dessin.

        Returns:
            tuple: Dimensions minimales requises (min_width, min_height).
        """
        log.debug(f"tkSchedulerPaint._paintWeekly: Affichage de la grille pour la semaine du {day.strftime('%Y-%m-%d')}")

        # Détermine le premier jour de la période à afficher
        first_day = Utils.setToWeekDayInSameWeek(
            day, 0, self._weekstart - 1 if self._weekstart else 6
        )
        # firstDay.SetHour(0)
        # firstDay.SetMinute(0)
        # firstDay.SetSecond(0)

        # minWidth = minHeight = 0
        min_width = min_height = 0

        # Ajustement pour la colonne des heures en mode vertical
        if self._style == SCHEDULER_VERTICAL:
            x += LEFT_COLUMN_SIZE
            width -= LEFT_COLUMN_SIZE

        # 1. Dessiner les en-têtes
        # theDay = Utils.copyDateTime(day)
        # maxDY = 0
        max_dy = 0
        header_h = 0

        if self._drawHeaders:
            # maxDY = 0
            # theDay = Utils.copyDateTime(day)
            current_day = Utils.copyDateTime(day)
            for idx in range(self._periodCount):
                # # w, h = self._paintDailyHeaders(
                # #     drawer,
                # #     theDay,
                # #     x + width / self._periodCount * idx,
                # #     y,
                # #     width / self._periodCount,
                # #     height,
                # #     )
                # # maxDY = max(maxDY, h)
                # maxDY = max(
                #     maxDY,
                #     self._paintWeeklyHeaders(
                #         drawer,
                #         theDay,
                #         int(x + 1.0 * width / self._periodCount * idx),
                #         int(y),
                #         int(1.0 * width / self._periodCount),
                #         int(height),
                #     ),
                # )
                period_x = x + (idx * width / self._periodCount)
                period_width = width / self._periodCount

                h = self._paintWeeklyHeaders(
                    drawer, current_day, period_x, y, period_width, height
                )
                max_dy = max(max_dy, h)
                current_day += timedelta(weeks=1)

            header_h += max_dy

        # Ajuster la zone de dessin principale sous les en-têtes
        min_height += header_h
        y += header_h
        height -= header_h

        # --- Mode d'affichage principal (colonnes verticales) ---
        if self._style == SCHEDULER_VERTICAL:
            # Dessiner la colonne des heures à gauche
            # w, h = drawer.DrawHours(x - LEFT_COLUMN_SIZE, y, width + LEFT_COLUMN_SIZE, height, self._style)
            hour_col_w, _ = drawer.DrawHours(
                x - LEFT_COLUMN_SIZE, y, width + LEFT_COLUMN_SIZE, height, self._style
            )
            # minWidth += w
            min_width += hour_col_w
            # # x += w
            # x -= LEFT_COLUMN_SIZE
            # # width -= w
            # width += LEFT_COLUMN_SIZE

            # Dessiner chaque jour de la semaine
            # minHeight += maxDY
            # y += maxDY
            # height -= maxDY
            current_day = Utils.copyDateTime(first_day)
            num_days_total = 7 * self._periodCount
            day_width = width / num_days_total

            for i in range(num_days_total):
                day_to_paint = current_day + timedelta(days=i)
                day_x = x + i * day_width

                self._paintDay(
                    drawer,
                    day_to_paint,
                    day_x,
                    y,
                    day_width,
                    height,
                )

            min_w = max(WEEK_SIZE_MIN[0] * self._periodCount + LEFT_COLUMN_SIZE, width)
            min_h = max(WEEK_SIZE_MIN[1], height)
            return min_w, min_h + header_h

        # --- Mode d'affichage horizontal (bandeau de jours) ---
        else:  # SCHEDULER_HORIZONTAL
            w, h = self._paintPeriod(
                drawer,
                first_day,
                7 * self._periodCount,
                x,
                y,
                width,
                height,
                )

            min_width += w
            min_height += h

            # self.Refresh()

            log.debug(
                f"wxSchedulerPaint._paintWeekly a minWidth={min_width}, minHeight={min_height} avant retour."
            )
            return (
                max(self._periodWidth * self._periodCount, min_width),
                max(0, min_height),
            )

    def _paintWeeklyHeaders(self, drawer, day, x, y, width, height):
        """
        Dessine les en-têtes des jours pour la vue hebdomadaire (version Tkinter).

        Args:
            drawer: L'objet de dessin (tkDrawer).
            day (datetime): Une date dans la semaine à afficher.
            x, y, width, height: Dimensions de la zone d'en-tête.

        Returns:
            int: La hauteur maximale occupée par les en-têtes.
        """
        # log.debug("wxScheduler._paintWeeklyHeaders: pour _drawHeaders:%s day:%s x=%s y=%s width=%s height=%s avec %s", self._drawHeaders, day, x, y, width, height, drawer)
        log.debug(f"tkSchedulerPaint._paintWeeklyHeaders: Dessin des en-têtes pour la semaine du {day.strftime('%Y-%m-%d')}")

        # Trouve le premier jour de la semaine (lundi ou dimanche)
        firstDay = Utils.setToWeekDayInSameWeek(
            day, 0, self._weekstart - 1 if self._weekstart else 6
        )
        # firstDay.SetHour(0)
        # firstDay.SetMinute(0)
        # firstDay.SetSecond(0)

        maxDY = 0
        day_width = width / 7

        for weekday in range(7):
            # Calcule la date pour chaque jour de la semaine
            # theDay = Utils.setToWeekDayInSameWeek(
            #     Utils.copyDateTime(firstDay), weekday, self._weekstart
            # )
            theDay = firstDay + timedelta(days=weekday)

            # # if theDay.IsSameDate(wx.DateTime.Now()):
            # color = self._highlightColor if day.date() == datetime.now().date() else None
            is_today = theDay.date() == datetime.now().date()
            color = self._highlightColor if is_today else None

            day_x = x + (weekday * day_width)

            # Dessine l'en-tête pour un jour (ex: "Lundi 13 Octobre")
            w, h = drawer.DrawDayHeader(
                theDay,
                int(x + weekday * 1.0 * width / 7),
                int(y),
                int(1.0 * width / 7),
                int(height),
                highlight=color,
            )
            self._headerBounds.append(
                (int(x + (weekday + 1) * 1.0 * width / 7), int(y), int(height))
            )  # Si nécessaire pour le redimensionnement
            maxDY = max(maxDY, h)

        # self.Refresh()
        log.debug(f"wxSchedulerPaint._paintWeeklyHeaders retourne maxDY={maxDY}")
        return maxDY

    # Comment ça marche et ce qu'il faut vérifier
    #
    #     Dépendances : Ce code suppose que votre tkDrawer
    #     (et plus spécifiquement le HeaderDrawerMixin) contient les méthodes
    #     DrawMonthHeader, DrawSimpleDayHeader et DrawSchedulesCompact.
    #     Ces méthodes sont cruciales :
    #
    #         DrawMonthHeader: Doit dessiner le titre du mois (ex: "Octobre 2025").
    #
    #         DrawSimpleDayHeader: Doit dessiner une version compacte du jour (ex: "Ven 10").
    #
    #         DrawSchedulesCompact: C'est la méthode la plus complexe.
    #         Elle doit dessiner le fond d'une cellule de jour,
    #         afficher le numéro du jour,
    #         puis lister les événements de manière compacte à l'intérieur de la cellule.
    #
    #     _paintMonthly (Style Vertical) :
    #
    #         C'est la vue "calendrier" classique.
    #
    #         On utilise calendar.monthcalendar pour obtenir une liste de listes,
    #         représentant parfaitement la grille.
    #
    #         On parcourt cette grille et on calcule la position (cell_x, cell_y)
    #         et la taille (cell_w, cell_h) de chaque "case" du calendrier.
    #
    #         Si le jour est 0, la case est vide (elle appartient au mois précédent ou suivant).
    #         Sinon, on récupère les événements du jour et on appelle drawer.DrawSchedulesCompact.
    #
    #         Les coordonnées des jours (_datetimeCoords) et des événements
    #         dessinés (_schedulesCoords) sont stockées pour permettre de
    #         détecter sur quoi l'utilisateur clique.
    #
    #     _paintMonthly (Style Horizontal) :
    #
    #         Cette vue est beaucoup plus simple.
    #         Elle affiche tous les jours du mois les uns à la suite des autres, horizontalement.
    #
    #         On utilise la méthode _paintPeriod que vous avez déjà convertie,
    #         en lui demandant simplement de dessiner tous les jours du mois.
    def _paintMonthly(self, drawer, day, x, y, width, height):
        """
        Affiche la grille du mois et les planifications (version Tkinter).

        Args:
            drawer: L'objet de dessin (tkDrawer).
            day (datetime): Une date dans le mois à afficher.
            x, y, width, height: Dimensions de la zone de dessin.

        Returns:
            tuple: Dimensions minimales requises (min_width, min_height).
        """
        log.debug(f"tkSchedulerPaint._paintMonthly: Affichage de la grille pour {day.strftime('%B %Y')}")

        # 1. Dessiner les en-têtes et obtenir leur hauteur
        header_w, header_h = 0, 0
        if self._drawHeaders:
            header_w, header_h = self._paintMonthlyHeaders(drawer, day, x, y, width, height)

        # Ajuster la zone de dessin pour la grille
        y += header_h
        height -= header_h

        # --- Mode d'affichage principal (grille verticale) ---
        if self._style == SCHEDULER_VERTICAL:
            # Obtenir la matrice du mois depuis le module calendar
            # Ex: [[0, 0, 1, 2, 3, 4, 5], [6, 7, ...]]
            first_weekday = self._weekstart - 1 if self._weekstart else 6
            month_grid = calendar.Calendar(firstweekday=first_weekday).monthdayscalendar(
                day.year, day.month
            )
            num_weeks = len(month_grid)

            # Calculer les dimensions de chaque cellule
            cell_w = width / 7
            cell_h = height / num_weeks

            for week_idx, week in enumerate(month_grid):
                for day_idx, month_day in enumerate(week):

                    cell_x = x + day_idx * cell_w
                    cell_y = y + week_idx * cell_h

                    # Un jour à 0 signifie qu'il n'appartient pas à ce mois
                    if month_day == 0:
                        drawer.DrawSchedulesCompact(None, [], cell_x, cell_y, cell_w, cell_h, self._highlightColor)
                        continue

                    # C'est un jour valide, on le traite
                    the_day = datetime(day.year, day.month, month_day)
                    end_of_day = the_day + timedelta(days=1)

                    schedules = self._getSchedInPeriod(self._schedules, the_day, end_of_day)

                    # Enregistrer les coordonnées pour la détection de clic
                    self._datetimeCoords.append(
                        (the_day, (cell_x, cell_y), (cell_x + cell_w, cell_y + cell_h))
                    )

                    # Demander au drawer de dessiner la cellule et les événements compacts
                    displayed_coords = drawer.DrawSchedulesCompact(
                        the_day, schedules, cell_x, cell_y, cell_w, cell_h, self._highlightColor
                    )
                    self._schedulesCoords.extend(displayed_coords)

            # Retourner les dimensions minimales calculées
            min_w = max(MONTH_CELL_SIZE_MIN[0] * 7, width)
            min_h = max(MONTH_CELL_SIZE_MIN[1] * num_weeks, height) + header_h
            return min_w, min_h

        # --- Mode d'affichage horizontal (bandeau de jours) ---
        else: # SCHEDULER_HORIZONTAL
            first_day_of_month = day.replace(day=1)
            _, days_in_month = calendar.monthrange(day.year, day.month)

            # Utiliser _paintPeriod pour dessiner tous les jours séquentiellement
            w, h = self._paintPeriod(drawer, first_day_of_month, days_in_month, x, y, width, height)

            return w, h + header_h

    def _paintMonthlyHeaders(self, drawer, day, x, y, width, height):
        """
        Dessine les en-têtes pour la vue mensuelle (version Tkinter).

        Args:
            drawer: L'objet de dessin (tkDrawer).
            day (datetime): Une date dans le mois à afficher.
            x, y, width, height: Dimensions de la zone d'en-tête.

        Returns:
            tuple: (largeur, hauteur) occupées par l'en-tête.
        """
        log.debug(f"tkSchedulerPaint._paintMonthlyHeaders: Dessin de l'en-tête pour {day.strftime('%B %Y')}")

        # 1. Dessiner l'en-tête principal du mois (ex: "Octobre 2025")
        w, h = drawer.DrawMonthHeader(day, x, y, width, height)

        # 2. Si le style est horizontal, dessiner un en-tête pour chaque jour
        if self._style == SCHEDULER_HORIZONTAL:
            first_day_of_month = day.replace(day=1)
            # Obtenir le nombre de jours dans le mois
            _, days_in_month = calendar.monthrange(day.year, day.month)

            max_dy = 0
            header_y = y + h # Positionner les en-têtes des jours sous l'en-tête principal

            for day_num in range(days_in_month):
                current_day = first_day_of_month + timedelta(days=day_num)
                is_today = current_day.date() == datetime.now().date()
                color = self._highlightColor if is_today else None

                day_width = width / days_in_month
                day_x = x + day_num * day_width

                # Dessine "Ven 10", "Sam 11", etc.
                dw, dh = drawer.DrawSimpleDayHeader(
                    current_day,
                    day_x,
                    header_y,
                    day_width,
                    height, # Hauteur disponible restante
                    highlight=color
                )
                # self._headerBounds.append(...) # Si nécessaire pour la redimension des colonnes
                max_dy = max(max_dy, dh)

            h += max_dy # Ajouter la hauteur des en-têtes de jour à la hauteur totale

        log.debug(f"tkSchedulerPaint._paintMonthlyHeaders: Dimensions retournées: w={w}, h={h}")
        return w, h
    # La prochaine étape serait de connecter les actions de l'interface utilisateur
    # (boutons "Semaine", "Mois") pour changer l'attribut self._viewType
    # et appeler self.Refresh() afin de redessiner le canevas avec la nouvelle vue.

    def _paintPeriod(self, drawer, start, daysCount, x, y, width, height, highlight=None):
        """Effectue le rendu des plannings pour une période donnée."""
        end = start + timedelta(days=daysCount)

        schedules_in_period = self._getSchedInPeriod(self._schedules, start, end)
        blocks = self._splitSchedules(schedules_in_period)

        # Dessiner le fond des jours
        for dayN in range(daysCount):
            theDay = start + timedelta(days=dayN)
            is_today = theDay.date() == datetime.now().date()
            day_color = self._highlightColor if is_today else None
            drawer.DrawDayBackground(
                x + width / daysCount * dayN, y, width / daysCount, height, highlight=day_color
            )

        if self._style == SCHEDULER_VERTICAL:
            if blocks and (
                not getattr(self, "_paginationEnabled", False)
                or self.pageNumber in (None, 1)
            ):
                day_width = width / len(blocks)
                for idx, block in enumerate(blocks):
                    for schedule in block:
                        xx, yy, w, h = drawer.DrawScheduleVertical(
                            schedule, start, self._get_working_hours(),
                            x + day_width * idx, y, day_width, height
                        )
                        self._schedulesCoords.append(
                            (schedule, (xx, yy), (xx + w, yy + h))
                        )
                        if getattr(self, "_paginationEnabled", False):
                            original = schedule.clientdata or schedule
                            self._schedulesPages[id(original)] = 1
        else:
            offset_y = 0
            for block in blocks:
                if (
                    getattr(self, "_paginationEnabled", False)
                    and self.pageNumber is not None
                    and self._schedulesPages.get(
                        id(block[0].clientdata or block[0])
                    ) != self.pageNumber
                ):
                    continue

                block_height = 0
                for schedule in block:
                    xx, yy, w, h = drawer.DrawScheduleHorizontal(
                        schedule,
                        start,
                        daysCount,
                        self._get_working_hours(),
                        x,
                        y + offset_y,
                        width,
                        height,
                    )
                    self._schedulesCoords.append(
                        (schedule, (xx, yy), (xx + w, yy + h))
                    )
                    block_height = max(block_height, h)

                if getattr(self, "_paginationEnabled", False):
                    current_height = self._printCurrentPageHeight
                    if current_height is None:
                        current_height = y
                    page_height = self.canvas.winfo_height()
                    if page_height <= 1:
                        page_height = self.canvas.winfo_reqheight()
                    page_height = max(y + 1, page_height - 20)
                    if (
                        self.pageNumber is None
                        and current_height > y
                        and current_height + block_height > page_height
                    ):
                        self.pageCount += 1
                        current_height = y

                    page_number = (
                        self.pageCount if self.pageNumber is None else self.pageNumber
                    )
                    if self.pageNumber is None:
                        for schedule in block:
                            original = schedule.clientdata or schedule
                            self._schedulesPages[id(original)] = page_number
                        self._printCurrentPageHeight = current_height + block_height

                offset_y += block_height

        # Enregistrer les coordonnées pour la détection de clics
        nbHours = len(self._lstDisplayedHours)
        if nbHours == 0:
            return width, height

        now = datetime.now()
        for dayN in range(daysCount):
            theDay = start + timedelta(days=dayN)
            for hour_idx, hour in enumerate(self._lstDisplayedHours):
                dt = theDay.replace(hour=hour.hour, minute=hour.minute, second=0)
                if self._style == SCHEDULER_VERTICAL:
                    px = x + width * dayN / daysCount
                    py = y + height * hour_idx / nbHours
                    pw = width / daysCount
                    ph = height / nbHours
                else:
                    slot_index = nbHours * dayN + hour_idx
                    px = x + width * slot_index / (nbHours * daysCount)
                    py = y
                    pw = width / (nbHours * daysCount)
                    ph = height
                self._datetimeCoords.append((dt, (px, py), (px + pw, py + ph)))

                if (
                    getattr(self, "_showNow", False)
                    and now.date() == theDay.date()
                    and dt <= now < dt + timedelta(minutes=30)
                ):
                    fraction = (now - dt).total_seconds() / 1800
                    if self._style == SCHEDULER_VERTICAL:
                        drawer.DrawNowHorizontal(
                            px, py + ph * fraction, pw
                        )
                    else:
                        marker_x = px + pw * fraction
                        drawer.DrawNowVertical(marker_x, y, height)

        return width, height

    # --- Méthodes utilitaires ---

    def _get_working_hours(self):
        """Retourne les plages horaires de travail."""
        if self._showOnlyWorkHour:
            return [
                (self._startingHour, self._startingPauseHour),
                (self._endingPauseHour, self._endingHour),
            ]
        return [(self._startingHour, self._endingHour)]

    def Refresh(self):  # Remplace RefreshSchedule
        """Rafraîchit le canevas en redessinant tout."""
        log.info("tkSchedulerPaint.Refresh: Redessine le canevas.")
        self.DrawBuffer()
        # DrawBuffer() supprime tous les objets du Canvas puis redessine la vue complète.
        # Ce fonctionnement est correct pour stabiliser d’abord la conversion,
        # mais il ne constitue pas une équivalence complète de RefreshSchedule() de wxPython.
        #
        # Recommandation immédiate
        # Ne pas introduire tout de suite un rafraîchissement partiel.
        # Il faut d’abord stabiliser :
        #    le déplacement ;
        #    le redimensionnement ;
        #    le calcul des coordonnées ;
        #    la synchronisation avec tkSchedule.
        #
        # Ensuite, il sera possible d’ajouter des tags Canvas par événement :
        # tags=(f"schedule:{id(schedule)}",)
        # et de ne redessiner que les objets concernés.
        # Une première optimisation raisonnable serait simplement
        # d’éviter les appels multiples à Refresh() pendant un mouvement.
        # La prévisualisation temporaire proposée ci-dessus réduit déjà ce coût,
        # car le canevas complet n’est redessiné qu’au relâchement.

    def SetResizable(self, value):
        """Choisit entre le rendu ajusté à la fenêtre et la taille minimale."""
        self._resizable = bool(value)
        self.Refresh()

    def SetStyle(self, style):
        if style not in (SCHEDULER_VERTICAL, SCHEDULER_HORIZONTAL):
            raise ValueError("Style de calendrier invalide.")
        self._style = style
        self.Refresh()

    def GetStyle(self):
        return self._style

    def SetDrawer(self, drawerClass):
        if not callable(drawerClass):
            raise TypeError("drawerClass doit être une classe ou fabrique de drawer.")
        self._drawerClass = drawerClass
        self.Refresh()

    def GetDrawer(self):
        return self._drawerClass

    def SetHeaderPanel(self, panel):
        """Dessine les en-têtes dans un panneau fixe, séparé du Canvas défilant."""
        if self._headerCanvas is not None:
            self._headerCanvas.destroy()
            self._headerCanvas = None

        if panel is None:
            self._headerPanel = None
            if self._headerPanelDrawHeaders is not None:
                self._drawHeaders = self._headerPanelDrawHeaders
                self._headerPanelDrawHeaders = None
            self.Refresh()
            return

        if self._headerPanel is None:
            self._headerPanelDrawHeaders = self._drawHeaders
        self._headerPanel = panel
        self._drawHeaders = False
        self._headerCanvas = tk.Canvas(
            panel, width=max(1, self.canvas.winfo_reqwidth()), height=50,
            bg=self.canvas.cget("background"),
            highlightthickness=0,
        )
        self._headerCanvas.pack(side="left", fill="y")
        self._headerCanvas.bind("<Configure>", self._drawHeaderPanel, add="+")
        self.Refresh()

    def _drawHeaderPanel(self, event=None):
        if self._headerCanvas is None or not self._headerCanvas.winfo_exists():
            return

        canvas = self._headerCanvas
        canvas.delete("all")
        width = self.canvas.winfo_width()
        if width <= 1:
            width = self.canvas.winfo_reqwidth()
        if int(canvas.cget("width")) != width:
            canvas.configure(width=width)
        height = max(canvas.winfo_height(), canvas.winfo_reqheight(), 1)
        drawer = self._drawerClass(canvas, self._lstDisplayedHours)
        day = self.GetDate().replace(hour=0, minute=0, second=0, microsecond=0)

        self._headerBounds = []
        if self._viewType == SCHEDULER_DAILY:
            if self._style == SCHEDULER_VERTICAL:
                x = LEFT_COLUMN_SIZE
                available_width = max(1, width - LEFT_COLUMN_SIZE)
            else:
                x = 0
                available_width = width
            for index in range(self._periodCount):
                current_day = day + timedelta(days=index)
                drawer.DrawDayHeader(
                    current_day,
                    x + available_width * index / self._periodCount,
                    0,
                    available_width / self._periodCount,
                    height,
                    highlight=(
                        self._highlightColor
                        if current_day.date() == datetime.now().date()
                        else None
                    ),
                )
        elif self._viewType == SCHEDULER_WEEKLY:
            if self._style == SCHEDULER_VERTICAL:
                x = LEFT_COLUMN_SIZE
                available_width = max(1, width - LEFT_COLUMN_SIZE)
            else:
                x = 0
                available_width = width
            for index in range(self._periodCount):
                current_week = day + timedelta(weeks=index)
                self._paintWeeklyHeaders(
                    drawer,
                    current_week,
                    x + available_width * index / self._periodCount,
                    0,
                    available_width / self._periodCount,
                    height,
                )
        elif self._viewType == SCHEDULER_MONTHLY:
            self._paintMonthlyHeaders(drawer, day, 0, 0, width, height)

        canvas.configure(scrollregion=(0, 0, self._virtualSize[0], height))

    def DrawBuffer(self):
        """Prépare et dessine le contenu dans le canevas."""
        viewport_width = self.canvas.winfo_width()
        viewport_height = self.canvas.winfo_height()
        if viewport_width <= 1:
            viewport_width = self.canvas.winfo_reqwidth()
        if viewport_height <= 1:
            viewport_height = self.canvas.winfo_reqheight()

        log.info(
            "tkSchedulerPaint.DrawBuffer : Canvas=%sx%s, mapped=%s",
            viewport_width,
            viewport_height,
            self.canvas.winfo_ismapped(),
        )

        if viewport_width <= 1 or viewport_height <= 1:
            log.warning(
                "tkSchedulerPaint.DrawBuffer ignoré : le Canvas n'a pas encore de taille exploitable"
            )
            return

        self.canvas.delete("all")
        self.canvas._tkSchedulerImages = []
        drawer = self._drawerClass(self.canvas, self._lstDisplayedHours)
        min_width, min_height = self.DoPaint(
            drawer, 0, 0, viewport_width, viewport_height
        )
        target_width = viewport_width
        target_height = viewport_height
        if not self._resizable:
            target_width = max(viewport_width, int(min_width))
            target_height = max(viewport_height, int(min_height))

        if (target_width, target_height) != (viewport_width, viewport_height):
            self.canvas.delete("all")
            self.canvas._tkSchedulerImages = []
            drawer = self._drawerClass(self.canvas, self._lstDisplayedHours)
            min_width, min_height = self.DoPaint(
                drawer, 0, 0, target_width, target_height
            )

        self._virtualSize = (
            max(viewport_width, target_width, int(min_width)),
            max(viewport_height, target_height, int(min_height)),
        )

        log.info(
            "tkSchedulerPaint.DrawBuffer terminé : taille minimale calculée=%sx%s, objets=%s",
            self._virtualSize[0],
            self._virtualSize[1],
            len(self.canvas.find_all()),
        )
        self._drawHeaderPanel()

    @staticmethod
    def _getSchedInPeriod(schedules, start, end):
        """Retourne les plannings qui intersectent la période donnée."""
        results = []
        for schedule in schedules:
            if schedule.start >= end or schedule.end <= start:
                continue

            newSchedule = schedule.Clone()
            newSchedule.clientdata = schedule # Garder une référence à l'original

            if newSchedule.start < start:
                newSchedule.start = Utils.copyDateTime(start)
            if newSchedule.end > end:
                newSchedule.end = Utils.copyDateTime(end)

            results.append(newSchedule)
        return results

    def _splitSchedules(self, schedules):
        """Sépare les plannings en groupes qui ne se chevauchent pas."""
        results = []
        schedules = sorted(schedules, key=lambda s: s.start)

        while schedules:
            current_column = []
            current_column.append(schedules.pop(0))
            last_schedule_in_column = current_column[0]

            remaining_schedules = []
            for schedule in schedules:
                if schedule.start >= last_schedule_in_column.end:
                    current_column.append(schedule)
                    last_schedule_in_column = schedule
                else:
                    remaining_schedules.append(schedule)

            results.append(current_column)
            schedules = remaining_schedules

        return results

    def _findSchedule(self, point):
        """Trouve le planning ou la date aux coordonnées données.

        Recherche un planning ou une date à partir d'un point du Canvas.

        Retourne :
            - (pMin, pMax, schedule) si un planning occupe le point ;
            - (pMin, pMax, date) si le point se trouve dans une case horaire ;
            - None si le point ne correspond à aucune zone connue.
        """
        if point is None:
            return None
        px, py = point
        # Chercher d'abord un événement. On renvoie le wrapper Schedule,
        # pas schedule.clientdata, car calendarwidgettk attend TaskSchedule.
        for schedule, p_min, p_max in self._schedulesCoords:
            min_x, min_y = p_min
            max_x, max_y = p_max
            if min_x <= px <= max_x and min_y <= py <= max_y:
                original = schedule.clientdata
                if isinstance(original, tkSchedule):
                    schedule = original
                return p_min, p_max, schedule

        # Sinon, chercher la date associée à la case horaire.
        for dt, p_min, p_max in self._datetimeCoords:
            min_x, min_y = p_min
            max_x, max_y = p_max

            if min_x <= px <= max_x and min_y <= py <= max_y:
                return p_min, p_max, dt
        return None

    def _processEvt(self, event_name, point=None):
        """Génère un événement virtuel Tkinter.

        Les coordonnées du clic sont conservées dans l'instance afin que
        le gestionnaire applicatif puisse les récupérer.

        Prépare les données du clic sur le Canvas puis génère l'événement
        virtuel attendu par calendarwidgettk.py.

        Un événement planifié renseigne canvas.schedule_object.
        Une case horaire libre renseigne canvas.date_object.
        """
        self._last_event_point = point

        # Éviter qu'un clic en dehors des zones connues réutilise les données
        # du clic précédent.
        self.canvas.schedule_object = None
        self.canvas.date_object = None

        found = self._findSchedule(point)
        # if not found:
        #     return
        if found is not None:
            _, _, schedule_or_date = found

            # Pour passer des données complexes, on peut attacher des attributs à l'objet canevas
            if isinstance(schedule_or_date, tkSchedule):
                self.canvas.schedule_object = schedule_or_date
                self.canvas.date_object = None
            else:
                self.canvas.schedule_object = None
                self.canvas.date_object = schedule_or_date

        elif point is not None:
            # Si le point n'est pas couvert par les rectangles horaires
            # calculés, tenter une conversion directe depuis les coordonnées.
            try:
                _, date_time = self._computeCoords(point, 0, 0)
            except (ValueError, ZeroDivisionError):
                date_time = None

            self.canvas.date_object = date_time

        # Générer l'événement même si aucun élément n'est trouvé.
        # Pour une zone vide, date_object pourra être None si la conversion
        # des coordonnées a échoué.
        # self.canvas.event_generate(event_name)
        self.canvas.event_generate(event_name, when="tail")

    # # --- Méthodes à implémenter pour les autres vues ---
    # def _paintWeekly(self, drawer, day, x, y, width, height):
    #     log.warning("_paintWeekly non implémenté")
    #     return width, height
    #
    # def _paintMonthly(self, drawer, day, x, y, width, height):
    #     log.warning("_paintMonthly non implémenté")
    #     return width, height
