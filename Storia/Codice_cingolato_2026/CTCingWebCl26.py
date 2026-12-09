from picamera2 import Picamera2, Preview
from libcamera import controls, Transform
from threading import Thread
import cv2
import numpy as np
import time
import warnings
from ultralytics import YOLO
import torch
from ultralytics.utils import LOGGER
from datetime import datetime
import CTCingDtConf26 as RwdConf
LOGGER.handlers.clear()

torch.set_num_threads(4)
torch.set_num_interop_threads(1)



warnings.simplefilter("ignore")

IdCamAr =0
IdCamSL =1
    
Immagine=None

RisX=360   #320
RisY=260    #240
CentroX = int(RisX/2)
CentroY = int(RisY/2)

ErrPre=0


NumFoto=0

# Range verde
lower_green = np.array([40, 55, 55])
upper_green = np.array([80, 255, 255])

# Range rosso
lower_red1 = np.array([0, 100, 100])
upper_red1 = np.array([10, 255, 255])
lower_red2 = np.array([160, 100, 100])
upper_red2 = np.array([180, 255, 255])

border_thickness = 30

# Range Nero
lower_black = np.array([0, 0, 0])
upper_black = np.array([180, 150, 80]) #120  130 60

#175, 120

AreaSigBkVe=10
AreaSigBk=600 #1500
AreaSigVerde=4000
AreaSigRed=15000
##### CAM VERTICALE PER ULTIMA STANZA ##############

CamSL = Picamera2(IdCamSL)
print('Carica camera Zero')
vidconfig = CamSL.create_preview_configuration(main={"format": 'XRGB8888', "size": (RisX,RisY)})
#vidconfig["transform"] = Transform(hflip=1, vflip=1) 
vidconfig["size"] = (RisX,RisY)
CamSL.configure(vidconfig)
CamSL.start()
print('avvio camera Zero')
CamSL.set_controls({"AfMode": controls.AfModeEnum.Continuous})
with CamSL.controls as controls:
    #controls.ExposureTime = 1000#10000 
    #controls.AnalogueGain = 0.9 
    #controls.Brightness = 0.05 #-0.15
    #controls.ExposureValue = 1.5
    #controls.Contrast = 1  
    controls.AwbEnable = True
    #controls.AfMode: 2 
    controls.AeEnable: True
    controls.HdrEnable: True
    controls.FrameRate = 10
#DatiCam= CamSL.capture_metadata()


##### CAM ORIZZONTALE PER ULTIMA STANZA ##############

RisXAr=440  #440
RisYAr=260

CamAr = Picamera2(IdCamAr)
vidconfig = CamAr.create_preview_configuration(main={"format": 'XRGB8888', "size": (RisXAr,RisYAr)})
vidconfig["transform"] = Transform(hflip=1, vflip=1)
vidconfig["size"] = (RisXAr,RisYAr)
CamAr.configure(vidconfig)
CamAr.start()
#CamAr.set_controls({"AfMode": controls.AfModeEnum.Continuous})
with CamAr.controls as controls:
    controls.ExposureTime = 10000#1000#10000 
    #controls.AnalogueGain = 0.9 
    #controls.Brightness = 0.05 #-0.15
    #controls.ExposureValue = 1.5
    controls.Contrast = 2  
    #controls.AwbEnable = True
    controls.AfMode: 2 
    #controls.AeEnable: True
    #controls.HdrEnable: True
    controls.FrameRate = 10
#DatiCam= CamAr.capture_metadata() 





def CercaBlocchiCol(frame, colore, AreaSigCol=100): # colore : 'verde', 'rosso', 'nero'
    """
    Converte il frame in HSV, rileva e disegna i due blocchi più grandi di un colore specifico.

    Parametri:
        frame  : immagine BGR dalla webcam
        colore : 'verde', 'rosso', 'nero'

    Ritorna:
        (presente1, cx1, cy1, area1),
        (presente2, cx2, cy2, area2),
        frame_disegnato
    """
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

    if colore == "nero":
        mask = cv2.inRange(hsv, lower_black, upper_black)
        colore_contorno = (100, 100, 0)  # bianco per visibilità

    elif colore == "verde":
        mask = cv2.inRange(hsv, lower_green, upper_green)
        colore_contorno = (255, 255, 0)

    elif colore == "rosso":
        mask1 = cv2.inRange(hsv, lower_red1, upper_red1)
        mask2 = cv2.inRange(hsv, lower_red2, upper_red2)
        mask = cv2.bitwise_or(mask1, mask2)
        colore_contorno = (0, 0, 255)

    else:
        raise ValueError("Colore non supportato.")

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)

    risultati = []

    for i in range(2):
        if i < len(contours):
            cnt = contours[i]
            area = cv2.contourArea(cnt)
            M = cv2.moments(cnt)
            if M["m00"] != 0:
                cx = int(M["m10"] / M["m00"])
                cy = int(M["m01"] / M["m00"])
            else:
                cx, cy = -1, -1
            
            '''
            if area > AreaSigCol:
                # Disegno
                cv2.drawContours(frame, [cnt], -1, colore_contorno, 2)
                cv2.circle(frame, (cx, cy), 5, colore_contorno, -1)
                cv2.putText(frame, f"A:{int(area)}", (cx + 10, cy), cv2.FONT_HERSHEY_SIMPLEX, 0.5, colore_contorno, 2)
            '''
            risultati.append((True, cx, cy, int(area)))
        else:
            risultati.append((False, -1, -1, 0))
            
    (presente1, cX1, cY1, area1) = risultati[0]
    (presente2, cX2, cY2, area2) = risultati[1]
    Trov1 = presente1 and area1 > AreaSigCol
    Trov2 = presente2 and area2 > AreaSigCol
    
    return Trov1, (cX1,cY1), Trov2, (cX2, cY2)


def LeggiCross(Img):
    Lv=80  #70
    Lt=15
    cv2.destroyAllWindows()
    TipoAzione=""
    angle=0
    print("Leggo Verde")
    Img_ruotata=Img
    cv2.imshow('Linea', Img)
    key = cv2.waitKey(1) & 0xFF
    time.sleep(0.01)
    (h, w) = Img.shape[:2]
    # Converte l'immagine nello spazio colore HSV
    hsv = cv2.cvtColor(Img, cv2.COLOR_BGR2HSV)
    # Applica la maschera per isolare il verde
    mask = cv2.inRange(hsv, lower_green, upper_green)
    #cv2.imshow("verde", mask) ####
    # Trova i contorni della maschera
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        #raise ValueError("Nessuna zona verde trovata nell'immagine.")
        TipoAzione="None"
    # Seleziona il contorno più grande
    else:
        largest_contour = max(contours, key=cv2.contourArea)
        # Calcola il rettangolo orientato (bounding box rotato)
        rect = cv2.minAreaRect(largest_contour)
        box = cv2.boxPoints(rect)
        centro , _ ,_ = rect
        box = np.int0(box)
        # Disegna il rettangolo sull'immagine originale (opzionale, per debug)
        Img_with_box = cv2.drawContours(Img.copy(), [box], 0, (255, 255, 255), 2)
        cv2.imshow('Linea', Img_with_box)
        key = cv2.waitKey(1) & 0xFF
        time.sleep(0.01)
        # L'inclinazione rispetto all'asse x è data dall'angolo del rettangolo
        angle=rect[-1] 
        if angle>0:
            angle = -(90-rect[-1]) 
        else:
            angle = -rect[-1]    
        #print("Trovato Verde inclinato di: ", angle)
        #time.sleep(0.01)
        Img_ruotata = Img 
        TrovVer1,(cVe1X,cVe1Y),TrovVer2,(cVe2X,cVe2Y)=CercaBlocchiCol(Img_ruotata,"verde",AreaSigVerde*0.6)
        cv2.imshow('Linea', Img_ruotata)
        key = cv2.waitKey(1) & 0xFF
        time.sleep(0.01)
        if TrovVer1 and TrovVer2 and (cVe1Y > (cVe2Y-50) and cVe1Y < (cVe2Y+50)): # Doppio verde verifica solo se falso
            if (Lv+Lt+cVe1Y+10)>h: #¶Il verde è basso bisogna verificare la parte alta
                #Verifica se esiste il nero sopra
                ImmBkAlto=Img_ruotata[cVe1Y-Lv-Lt:cVe1Y-Lv,cVe1X:cVe1X+Lt]
                TrovBkAlto,(cBkCeXSx,cBkCeYSx),_,_ = CercaBlocchiCol(ImmBkAlto,"nero",AreaSigBkVe)
                if TrovBkAlto:
                    TipoAzione="Fr"
                else:
                    TipoAzione="FF"
            else:
                #verifica se esiste il nero sotto
                ImmBkBasso=Img_ruotata[cVe1Y+Lv:cVe1Y+Lv+Lt,cVe1X:cVe1X+Lt]
                TrovBkBasso,(cBkCeXSx,cBkCeYSx),_,_ = CercaBlocchiCol(ImmBkBasso,"nero",AreaSigBkVe)
                if TrovBkBasso:
                    TipoAzione="FF"
                else:
                    TipoAzione="Fr"
        elif TrovVer1 and TrovVer2 and not (cVe1Y > (cVe2Y-50) and cVe1Y < (cVe2Y+50)):
            if cVe2Y > cVe1Y:
                (cVe1X,cVe1Y)=(cVe2X,cVe2Y)
            if (Lv+Lt+cVe1Y+10)>h: #¶Il verde è basso bisogna verificare la parte alta
                #Verifica se esiste il nero sopra
                ImmBkAlto=Img_ruotata[cVe1Y-Lv-Lt:cVe1Y-Lv,cVe1X:cVe1X+Lt]
                TrovBkAlto,(cBkCeXSx,cBkCeYSx),_,_ = CercaBlocchiCol(ImmBkAlto,"nero",AreaSigBkVe)
                if TrovBkAlto:
                    TipoAzione="CROSS"
                else:
                    TipoAzione="FF"
            else:
                #verifica se esiste il nero sotto
                ImmBkBasso=Img_ruotata[cVe1Y+Lv:cVe1Y+Lv+Lt,cVe1X:cVe1X+Lt]
                TrovBkBasso,(cBkCeXSx,cBkCeYSx),_,_ = CercaBlocchiCol(ImmBkBasso,"nero",AreaSigBkVe)
                if TrovBkBasso:
                    TipoAzione="FF"
                else:
                    TipoAzione="CROSS"
        elif TrovVer1:            
            if (Lv+Lt+cVe1Y+10)>h: #¶Il verde è basso bisogna verificare la parte alta
                #Verifica se esiste il nero sopra
                if cVe1X-Lt-1 < 0:
                    ImmBkAltoSx=Img_ruotata[cVe1Y-Lv-Lt:cVe1Y-Lv,0:cVe1X+Lt-Lt-1]
                else:    
                    ImmBkAltoSx=Img_ruotata[cVe1Y-Lv-Lt:cVe1Y-Lv,cVe1X-Lt-1:cVe1X+Lt-Lt-1]
                ImmBkAltoCx=Img_ruotata[cVe1Y-Lv-Lt:cVe1Y-Lv,cVe1X:cVe1X+Lt]
                if cVe1X+Lt+Lt+1 > RisX:
                    ImmBkAltoDx=Img_ruotata[cVe1Y-Lv-Lt:cVe1Y-Lv,cVe1X+Lt+1:RisX]
                else:
                    ImmBkAltoDx=Img_ruotata[cVe1Y-Lv-Lt:cVe1Y-Lv,cVe1X+Lt+1:cVe1X+Lt+Lt+1]
                try:
                    TrovBkAltoSx,(cBkCeXSx,cBkCeYSx),_,_ = CercaBlocchiCol(ImmBkAltoSx,"nero",AreaSigBkVe)
                except:    
                    TrovBkAltoSx,(cBkCeXSx,cBkCeYSx),_,_ = CercaBlocchiCol(ImmBkAltoCx,"nero",AreaSigBkVe)
                
                TrovBkAltoCx,(cBkCeXSx,cBkCeYSx),_,_ = CercaBlocchiCol(ImmBkAltoCx,"nero",AreaSigBkVe)
                
                try:
                    TrovBkAltoDx,(cBkCeXSx,cBkCeYSx),_,_ = CercaBlocchiCol(ImmBkAltoDx,"nero",AreaSigBkVe)
                except:
                    TrovBkAltoDx,(cBkCeXSx,cBkCeYSx),_,_ = CercaBlocchiCol(ImmBkAltoCx,"nero",AreaSigBkVe)
                if TrovBkAltoSx and TrovBkAltoCx and TrovBkAltoDx:
                    TipoAzione="CROSS"
                elif TrovBkAltoSx and TrovBkAltoCx and not TrovBkAltoDx:
                    TipoAzione="CROSS" #"FFDx"   
                elif not TrovBkAltoSx and TrovBkAltoCx and TrovBkAltoDx:
                    TipoAzione="CROSS" #"FFSx"                    
                else:
                    TipoAzione="FF"  
            else:
                #verifica se esiste il nero sotto
                if cVe1X-Lt-1 <0:
                    ImmBkBassoSx=Img_ruotata[cVe1Y+Lv:cVe1Y+Lv+Lt,0:cVe1X+Lt-Lt-1]
                else:    
                    ImmBkBassoSx=Img_ruotata[cVe1Y+Lv:cVe1Y+Lv+Lt,cVe1X-Lt-1:cVe1X+Lt-Lt-1]
                ImmBkBassoCx=Img_ruotata[cVe1Y+Lv:cVe1Y+Lv+Lt,cVe1X:cVe1X+Lt]
                if cVe1X+Lt+Lt+1 > RisX:
                    ImmBkBassoDx=Img_ruotata[cVe1Y+Lv:cVe1Y+Lv+Lt,cVe1X+Lt+1:RisX]
                else:    
                    ImmBkBassoDx=Img_ruotata[cVe1Y+Lv:cVe1Y+Lv+Lt,cVe1X+Lt+1:cVe1X+Lt+Lt+1]
                try:
                    TrovBkBassoSx,(cBkCeXSx,cBkCeYSx),_,_ = CercaBlocchiCol(ImmBkBassoSx,"nero",AreaSigBkVe)
                except:
                    TrovBkBassoSx,(cBkCeXSx,cBkCeYSx),_,_ = CercaBlocchiCol(ImmBkBassoCx,"nero",AreaSigBkVe)
                
                TrovBkBassoCx,(cBkCeXSx,cBkCeYSx),_,_ = CercaBlocchiCol(ImmBkBassoCx,"nero",AreaSigBkVe)
                try:
                    TrovBkBassoDx,(cBkCeXSx,cBkCeYSx),_,_ = CercaBlocchiCol(ImmBkBassoDx,"nero",AreaSigBkVe)
                except:
                    TrovBkBassoDx,(cBkCeXSx,cBkCeYSx),_,_ = CercaBlocchiCol(ImmBkBassoCx,"nero",AreaSigBkVe)
                if TrovBkBassoSx and TrovBkBassoCx and TrovBkBassoDx:
                    TipoAzione="FF"
                elif TrovBkBassoSx and TrovBkBassoCx and not TrovBkBassoDx:
                    TipoAzione="CROSS" #"FFDx"
                elif not TrovBkBassoSx and TrovBkBassoCx and TrovBkBassoDx:
                    TipoAzione="CROSS" #"FFSx"
                else:
                    TipoAzione="CROSS"
        else:
                TipoAzione="None"
        if TipoAzione=="CROSS":       
            if (Lv+Lt+cVe1X+10)>w: #il verde è troppo a destra bisogna verificare a sinistra
                ImmBkSx=Img_ruotata[cVe1Y:cVe1Y+Lt,cVe1X-Lv-Lt:cVe1X-Lv]
                TrovBkSx,(cBkCeXSx,cBkCeYSx),_,_ = CercaBlocchiCol(ImmBkSx,"nero",AreaSigBkVe)
                if TrovBkSx:
                    TipoAzione="Dx"
                else:
                    TipoAzione="Sx"
            else:
                ImmBkDx=Img_ruotata[cVe1Y:cVe1Y+Lt,cVe1X+Lv:cVe1X+Lv+Lt]
                TrovBkDx,(cBkCeXSx,cBkCeYSx),_,_ = CercaBlocchiCol(ImmBkDx,"nero",AreaSigBkVe)
                if TrovBkDx:
                    TipoAzione="Sx"
                else:
                    TipoAzione="Dx"
    if not (Img_ruotata is None):
        cv2.imshow('Linea', Img_ruotata)
        key = cv2.waitKey(1) & 0xFF
        
        time.sleep(0.01)
    print(TipoAzione, angle)
    return TipoAzione
    #time.sleep(1)
    #cv2.destroyAllWindows()




def PallinaNuova(Immagine, CLS):
    model = YOLO("best_ncnn_model_PalCol3", task="detect")
    # Se immagine con alpha → converti
    if Immagine.shape[2] == 4:
        Immagine = cv2.cvtColor(Immagine, cv2.COLOR_BGRA2BGR)
    # Ridimensionamento per NCNN
    img224 = cv2.resize(Immagine, (224, 224), interpolation=cv2.INTER_AREA)
    # Predizione YOLO
    results = model.predict(img224, conf=0.6, verbose=False)[0]
    # Nessun box rilevato
    if results.boxes is None or len(results.boxes) == 0:
        return False, None, 0, 0, 0, img224
    max_area = 0
    best_box = None
    # Cerca solo la classe richiesta
    for box in results.boxes:
        cls = int(box.cls[0])
        conf = float(box.conf[0])
        if cls != CLS:
            continue
        x1, y1, x2, y2 = map(int, box.xyxy[0])
        area = (x2 - x1) * (y2 - y1)
        if area > max_area:
            max_area = area
            best_box = (x1, y1, x2, y2, conf)
    # Nessun box della classe richiesta
    if best_box is None:
        return False, 0, 0, 0, None, img224
    # Estrai box migliore
    x1, y1, x2, y2, conf = best_box
    center_x = int((x1 + x2) / 2)
    center_y = int((y1 + y2) / 2)
    # Disegno direttamente sull'immagine 224x224
    annotated = img224.copy()
    cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 255, 0), 2)
    cv2.circle(annotated, (center_x, center_y), 5, (0, 0, 255), -1)
    cv2.putText(annotated, f"CLS {CLS}", (x1, y1 - 10),cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
    # Ritorno finale
    return True, max_area, center_x, center_y, CLS, annotated



def CercaPortaTri(Immagine,CLS):
    model = YOLO("best_ncnn_modelTrian3", task="detect")

    # Se immagine con alpha → converti
    if Immagine.shape[2] == 4:
        Immagine = cv2.cvtColor(Immagine, cv2.COLOR_BGRA2BGR)

    # Ridimensionamento per NCNN
    img224 = cv2.resize(Immagine, (224, 224), interpolation=cv2.INTER_AREA)

    # Predizione YOLO
    results = model.predict(img224, conf=0.6, verbose=False)[0]

    # Nessun box rilevato
    if results.boxes is None or len(results.boxes) == 0:
        return False, None, 0, 0, 0, img224

    max_area = 0
    best_box = None

    # Cerca solo la classe richiesta
    for box in results.boxes:
        cls = int(box.cls[0])
        conf = float(box.conf[0])

        if cls != CLS:
            continue

        x1, y1, x2, y2 = map(int, box.xyxy[0])
        area = (x2 - x1) * (y2 - y1)

        if area > max_area:
            max_area = area
            best_box = (x1, y1, x2, y2, conf)

    # Nessun box della classe richiesta
    if best_box is None:
        return False, 0, 0, 0, None, img224

    # Estrai box migliore
    x1, y1, x2, y2, conf = best_box
    center_x = int((x1 + x2) / 2)
    center_y = int((y1 + y2) / 2)

    # Disegno direttamente sull'immagine 224x224
    annotated = img224.copy()
    cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 255, 0), 2)
    cv2.circle(annotated, (center_x, center_y), 5, (0, 0, 255), -1)
    cv2.putText(annotated, f"CLS {CLS}", (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)

    # Ritorno finale
    return True, max_area, center_x, center_y, CLS, annotated


      
def VerificaUscita(Immagine):
    #model = YOLO('beststriscia.pt')  #TriVerde = 1  TriRosso = 2  Uscita = 3
    #model = YOLO('bestUscita1300.pt')  #TriVerde = 1  TriRosso = 2  Uscita = 3
    
    model = YOLO("best_ncnn_model_Exit", task="detect")
    
    if Immagine.shape[2] == 4:
        Immagine = cv2.cvtColor(Immagine, cv2.COLOR_BGRA2BGR)

    array = cv2.resize(Immagine, (224, 224), interpolation=cv2.INTER_AREA)
    #array = Immagine

    
    #predict = model.predict(source=array, imgsz=224)

# Predizione YOLO    
    #results = model.predict(source=array, imgsz=224)

# Predizione NCNN
    results = model.predict(array, conf=0.6, verbose=False)[0]

    closest_box = None
    max_area = 0
    center_x = 0
    center_y = 0 
    cls = None


    # Controllo robusto
    if results.boxes is None or len(results.boxes) == 0:
        box = None
        best_cls = None
        max_conf = 0
        annotated_frame = array
        closest_box=None
    else:
        box = results.boxes[0]
        cls = int(box.cls[0])
        max_conf = float(box.conf[0])
        annotated_frame = results.plot()


        
        for result in results:
            boxes = result.boxes
            for box in boxes:
                cls = int(box.cls[0])
                conf = float(box.conf[0])

                # Se vuoi filtrare solo sfere, ad esempio classe 0
                #if cls != 0:
                #    continue

                # Coordinate bounding box
                x1, y1, x2, y2 = box.xyxy[0]
                x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)

                # Calcola area del box
                area = (x2 - x1) * (y2 - y1)

                # Se questa è la più grande trovata finora ⇒ più vicina
                if area > max_area:
                    max_area = area
                    closest_box = (x1, y1, x2, y2, conf)

        if closest_box:
            x1, y1, x2, y2, conf = closest_box
            center_x = int((x1 + x2) / 2)
            center_y = int((y1 + y2) / 2)

            print(f"Porta Trovata, Tipo :({cls}, Centro: ({center_x}, {center_y}), Confidenza: {conf:.2f}, Area: {max_area}")

            # Disegna il box e il centro sull'immagine (opzionale)
            cv2.rectangle(Immagine, (x1, y1), (x2, y2), (0, 255, 0), 2)
            cv2.circle(Immagine, (center_x, center_y), 5, (0, 0, 255), -1)
            cv2.putText(Immagine, "Più vicina", (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
        
    return closest_box, max_area, center_x, center_y, cls, annotated_frame    

def VerificaVerde(Immagine):

    #model = YOLO('beststriscia.pt')  #TriVerde = 1  TriRosso = 2  Uscita = 3
    #model = YOLO('bestLine2.pt')  #Dx = 0  FDx = 1  FFr = 2  Fr = 3  FSx = 4  Sx = 5
    model = YOLO("best_ncnn_model_Cross2", task="detect")
    
    if Immagine.shape[2] == 4:
        Immagine = cv2.cvtColor(Immagine, cv2.COLOR_BGRA2BGR)
    
    array = cv2.resize(Immagine, (224, 224), interpolation=cv2.INTER_AREA)
    #array = Immagine
    
    #predict = model.predict(source=array, imgsz=224)

# Predizione YOLO    
    #results = model.predict(source=array, imgsz=224)

# Predizione NCNN
    results = model.predict(array, conf=0.7, verbose=False)[0]

    # Controllo robusto
    if results.boxes is None or len(results.boxes) == 0:
        box = None
        best_cls = None
        max_conf = 0
        annotated_frame = None
    else:
        box = results.boxes[0]
        cls = int(box.cls[0])
        max_conf = float(box.conf[0])
        annotated_frame = results.plot()

        if cls==1:
            best_cls="Di"
        elif cls==2:
            best_cls="Dx"
        elif cls==3:
            best_cls="Fr"
        elif cls==0:
            best_cls="Bi" 
        elif cls==4:
            best_cls="In" 
        elif cls==5:
            best_cls="Ln" 
        elif cls==6:
            best_cls="Ro" 
        elif cls==7:
            best_cls="Sx" 
        else:
            best_cls="No"      
        
        x1, y1, x2, y2 = box.xyxy[0]
        #x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)

        # Calcola area del box
        #area = (x2 - x1) * (y2 - y1)
        
        NomeFile="/home/pi/OneDrive/Incroci/"+best_cls+f"Cross{datetime.now()}.jpg"
        array = cv2.resize(Immagine, (224, 224), interpolation=cv2.INTER_AREA)
        if array is not None:
            #cv2.imshow("Foto Scattata", annotated_frame)
            cv2.imwrite(NomeFile, array)
            print(f"foto{NumFoto}.jpg salvata")
        #time.sleep(0.1)                
        if y1 < 80 and y2 < 80 and ((best_cls=="Dx") or  (best_cls=="Fr") or ( best_cls=="Sx")or ( best_cls=="Di")or ( best_cls=="In")):
            best_cls="Ln"
        if best_cls=="In":
            area = (x2 - x1) * (y2 - y1)
            if area < 9000:
                best_cls="Ln"

    return best_cls, max_conf, annotated_frame   


def AutoregolaCam(Cam):
    ####  AUTO REGOLAZIONE - TARATURA CAM   #####

    print("Taratura CAM") 

    # Blocca i valori stabili
    metadata = Cam.capture_metadata()
    exposure = metadata["ExposureTime"]
    gain = metadata["AnalogueGain"]
    #brigt = metadata["Brightness"]
    #expValue = metadata["ExposureValue"]
    #contras = metadata["Contrast"]
    
    
    with Cam.controls as controls:
        controls.AeEnable: False
        controls.ExposureTime: exposure
        controls.AnalogueGain: gain
        controls.Brightness = -0.05 #-0.15
        controls.Contrast = 1  
    
def CalcolaErrore(frame):
    global ErrPre
    LBanda=30 #50
    Errore=0
    Azione=None
    Xa=CentroX
    Alto = frame[0:LBanda,:]
    Basso = frame[(RisY-LBanda):RisY,LBanda+1:RisX-LBanda-1] 
    Destro = frame[(LBanda+1):(RisY),(RisX-LBanda):RisX]
    Sinistro = frame[(LBanda+1):(RisY),0:LBanda]
    TrovAlto,(cBkAlX,cBkAlY),_,_ = CercaBlocchiCol(Alto,"nero",AreaSigBk)
    TrovBasso,(cBkBaX,cBkBaY),_,_ = CercaBlocchiCol(Basso,"nero",AreaSigBk)
    TrovDestro,(cBkDeX,cBkDeY),_,_ = CercaBlocchiCol(Destro,"nero",AreaSigBk)
    TrovSinistro,(cBkSiX,cBkSiY),_,_ = CercaBlocchiCol(Sinistro,"nero",AreaSigBk)
    #Calcolo Errore
    print("      ", TrovAlto, "      ")
    print("      ", cBkAlX, "      ")
    print(TrovSinistro,"      ", TrovDestro)
    print(cBkSiX,cBkSiY,"      ", cBkDeX+RisX-LBanda, cBkDeY)
    print("      ", TrovBasso, "      ")
    print("      ", cBkBaX+LBanda, "      ")

    if TrovAlto: #Trovata la linea in alto
        Azione="ALTO"
        if TrovDestro and TrovSinistro:
            if abs(CentroX-cBkAlX) > 80:
                print("Alto Destro Sinistro", (CentroX-cBkAlX) )
                Errore=-1.2*(CentroX-cBkAlX)
                
            else:
                if cBkDeY< cBkSiY and not TrovBasso:
                    print("Sinistro-Destro")
                    #Azione="BusterDx"
                    #Errore=1.4*CentroX
                    Errore=-1.4*(CentroX-cBkAlX)
                elif cBkDeY > cBkSiY and not TrovBasso:
                    print("Destro-Sinistro")
                    #Azione="BusterSx"
                    #Errore=-1.4*CentroX
                    Errore=-1.4*(CentroX-cBkAlX)                    
                else:
                    print("Alto -Sinistro-Destro Basso")
                    Errore=-1.4*(CentroX-cBkAlX)
        else:    
            print("Alto")
            Errore=-(CentroX-cBkAlX)
    elif TrovSinistro or TrovDestro :
        if TrovBasso:
            if TrovSinistro and TrovDestro:
                if cBkBaX > CentroX:
                    print("Basso Destro Sinistro -Sinistro")
                    Azione="BusterSx"
                    Errore=-1.4*CentroX
                else:
                    print("Basso Destro Sinistro -Destro")
                    Azione="BusterDx"
                    Errore=1.4*CentroX
            elif TrovSinistro:
                print("Sinistro-Basso")
                Errore=-1.4*CentroX
            else:
                print("Destro-Basso") 
                Errore=1.4*CentroX
        
        else:    
            if TrovSinistro and TrovDestro:
                if cBkDeY< cBkSiY:
                    print("Sinistro-Destro")
                    Errore=1.2*CentroX
                else:
                    print("Destro-Sinistro")
                    Errore=-1.2*CentroX
            elif TrovSinistro:
                print("Sinistro")
                Errore=-CentroX
            else:
                print("Destro")
                Errore=CentroX
    elif TrovBasso: #Alto non trovato   
            print("Basso", ErrPre)
            #Azione="AngoloCeco"
            Errore=-(CentroX-cBkAlX)
    else:
        Azione="Discontinuo"
    Errore=int(Errore/CentroX*100)  # Errore Parametrizzato Maasimo negativo -100 e massimo positivo + 100
    ErrPre=Errore
    #print("Errore: ", Errore)
    return Azione,Errore    

####### ESEMPIO USO FUNZIONI  ########
