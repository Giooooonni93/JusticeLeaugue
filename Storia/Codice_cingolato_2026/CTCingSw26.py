from CTCingRobCl26 import Robot
import CTCingWebCl26 as WebCam
import CTCingDtConf26 as RwdConf
import threading
from datetime import datetime
import time
import cv2

PrAng=0
ArenaCompleta=False

Rwd=Robot()

print("avviato robot")

Immagine = None

def Cattura():
    global Immagine
    while True:
        Immagine = WebCam.CamSL.capture_array()   
        Imma=Immagine
        time.sleep(0.04)
        '''
        array = cv2.resize(Imma, (224, 224), interpolation=cv2.INTER_AREA)
        ora = datetime.now()
        if True:
            if array is not None:
                #i+=1
                #cv2.imshow("Foto Scattata", array)
                cv2.imwrite(f"/home/pi/OneDrive/FotoAzione/FotoA{datetime.now()}.jpg", array)
                #print(f"foto{datetime.now()}.jpg salvata")
                time.sleep(0.15)
        '''
VideoThred = threading.Thread(target=Cattura, daemon=True)
VideoThred.start()

print("Avviata CAM Seguilinea")

############## SEGUILINEA   ###############
Kp=RwdConf.Kp
Ki=RwdConf.Ki
Kd=RwdConf.Kd

Vel=RwdConf.Vel
VelCross=RwdConf.VelCrs
Alfa = RwdConf.Alfa


def AbbassaPinza():

    VelAz=0.001      # Per rallentare  AUMENTA per accellerare diminuisci
    pas=1
    Start=60    #20
    End=180
    for i in range(Start,End+pas,pas):
        Rwd.Braccio(i)
        time.sleep(VelAz)
        
        
def AlzaPinza():

    VelAz=0.01      # Per rallentare  AUMENTA per accellerare diminuisci
    pas=-1
    Start=175
    End=60  #20
    for i in range(Start,End+pas,pas):
        Rwd.Braccio(i)
        time.sleep(VelAz)

def CaricaPinza():

    VelAz=0.01      # Per rallentare  AUMENTA per accellerare diminuisci
    pas=-1
    Start=175
    End=80  #20
    for i in range(Start,End+pas,pas):
        Rwd.Braccio(i)
        time.sleep(VelAz)
        

def ApriPinza():

    VelAz=0.01      # Per rallentare  AUMENTA per accellerare diminuisci
    pas=-1
    Start=90 #95
    End=20
    for i in range(Start,End+pas,pas):
        Rwd.Pinza(i)
        time.sleep(VelAz)

def ChiudiPinza():
    
    VelAz=0.01      # Per rallentare  AUMENTA per accellerare diminuisci
    pas=1
    Start=20
    End=90 #95
    for i in range(Start,End+pas,pas):
        Rwd.Pinza(i)
        time.sleep(VelAz)

      

def SvuotaPinza():
    VelAz=0.05       # Per rallentare  AUMENTA per accellerare diminuisci
    pas=-1
    Start=80
    End=40
    for i in range(Start,End+pas,pas):
        Rwd.Braccio(i)
        time.sleep(VelAz)
    '''        
    ApriPinza()
    time.sleep(2)
    Rwd.Braccio(150)
    time.sleep(0.1)
    Rwd.Braccio(130)
    time.sleep(0.1)
    Rwd.Braccio(140)
    time.sleep(0.1)    
    pas2=-1
    Start2=145
    End2=40  
    for i in range(Start2,End2+pas,pas2):
        Rwd.Braccio(i)
        time.sleep(VelAz)    
    Rwd.Braccio(End2)
    '''
def CrosDx():           #Esegue incrocio a Destra
    #Funzione incrocio Destro
    #Rwd.Sterzo(Vel,65)
    Rwd.Sterzo(VelCross,0)
    time.sleep(0.8)
    print("giro a destra")
    Rwd.Stop()
    time.sleep(0.1)
    Rwd.Gira(40,VelCross) 
    Rwd.Sterzo(-VelCross,0)
    time.sleep(0.3)
    Rwd.Stop()
    #Rwd.Sterzo(-VelCross,0)
    #time.sleep(0.15)
    
    #Rwd.Stop()
    
def CrosSx():           #Esegue incrocio a Sinistra
    #Funzione Incrocio Sinistro
    #Rwd.Sterzo(Vel,-65)
    Rwd.Sterzo(VelCross,0)
    time.sleep(0.8)
    print("giro a sinistra")
    Rwd.Stop()
    time.sleep(0.1) 
    Rwd.Gira(-40,VelCross)
    Rwd.Sterzo(-VelCross,0)
    time.sleep(0.3)
    Rwd.Stop()
    #Rwd.Sterzo(-VelCross,0)
    #time.sleep(0.15)
    
    #Rwd.Stop()


def CrosFF():           #Esegue Dietrofront
    #Funzione Dietro Front
    Rwd.Stop()    
    time.sleep(0.1)
    Rwd.Sterzo(VelCross,0) 
    time.sleep(0.8)
    Rwd.Gira(170,VelCross)
    time.sleep(0.5)
    #Rwd.Sterzo(-VelCross,0)
    #time.sleep(0.1) 
    #Rwd.Stop() 

def BoosterDx():
    print('BOOOOOSter DX')
    Rwd.Sterzo(-VelCross,0)
    time.sleep(0.05)
    Rwd.Gira(35,VelCross)
    #Rwd.Sterzo(Vel,100)
    #time.sleep(0.50)
    

def BoosterSx():
    print('BOOOOOSter SX')
    Rwd.Sterzo(-VelCross,0)
    time.sleep(0.05)
    Rwd.Gira(-35,VelCross)
    #Rwd.Sterzo(Vel,-100)
    #time.sleep(0.50)
    

def Ostacolo():
    global Immagine
    Rwd.Stop()
    Rwd.Sterzo(-VelCross,0)
    time.sleep(0.2)
    Rwd.Gira(85,VelCross)            
    time.sleep(0.2)
    
    Rwd.Sterzo(VelCross,0)
    time.sleep(1.5)
    Rwd.Gira(-90,VelCross)            
    time.sleep(0.2)
    Rwd.Sterzo(VelCross,0)
    time.sleep(2.5)
    Rwd.Gira(-50,VelCross)            
    time.sleep(0.2)
    Rwd.Sterzo(VelCross,0)
    time.sleep(0.7)
    Rwd.Gira(25,VelCross)
    time.sleep(0.1)
    #Immagine = WebCam.CamSL.capture_array()

    print("Trova Linea Ripresa")
    Incr_Ril, confid, Img = WebCam.VerificaVerde(Immagine)
    conta=0
    passi=0
    TrovLinea=Incr_Ril=="Ln"
    while not TrovLinea:
        print('Linea NO trovata')
        conta +=1
        if conta >5:
            Rwd.Sterzo(VelCross,0)
            time.sleep(0.05)
            Rwd.Stop()
            conta=0
            passi +=1
            if passi > 5:
                Rwd.Sterzo(VelCross,-50)
                time.sleep(0.05) 
                passi=0
        else:
            Rwd.Sterzo(VelCross,-50)
            time.sleep(0.05)
            Rwd.Stop()            
        cv2.imshow('Linea', Immagine)
        key = cv2.waitKey(1) & 0xFF
        Immagine = WebCam.CamSL.capture_array()
        Incr_Ril, confid, Img = WebCam.VerificaVerde(Immagine)
        TrovLinea=Incr_Ril=="Ln"
    print('Linea trovata')
    Rwd.Stop()
    time.sleep(0.5)
    #Rwd.Sterzo(VelCross,0)
    #time.sleep(0.5)
    #Rwd.Stop()
    Rwd.Gira(-65,VelCross)
    time.sleep(0.2) #0.7 0.5


def InseguitoreIA():
    global Immagine
    ErrPID=0
    ErrDeriv=0
    ErrIntegr=0
    Err_Last=0
    Direzione=''
    ContDisc = 0
    Disco=False
    UscitaLinea=False
    err_filtr=0
    MargImm=0 
    start_timeSx = 0
    start_timeDx = 0
    Rwd.GetOnLed2()
    Rwd.GetOnLed1()
    Incr_Ril=""
    while True:
        start_timeCiclo = time.time()
        #Immagine = WebCam.CamSL.capture_array()
        cv2.imshow('Linea', Immagine)
        key = cv2.waitKey(1) & 0xFF
        time.sleep(0.01)
        sensori = Rwd.GetSensori()
        print('distanze', sensori['distanze'], "Posizione", sensori['imu'],"SW", sensori['switch']    )
        _,_,dFr,_= sensori['distanze']
        pitch, roll,_ = sensori['imu']
        ContDisc=0
        if pitch >-10 and pitch <10:
            VelSl = Vel
        else:
            VelSl = int(Vel*0.8)
        if dFr < 9:  #Ostacolo presente
            pitch, pitch,_ = sensori['imu']
            if pitch >-10 and pitch <10:
                Ostacolo()
                #OstacoloSx()
                #OstacoloSxLargo()
                #OstacoloSxLungo()
                
                #OstacoloDx()
                #OstacoloDxLungo()
                #OstacoloDxLargo()
                print("OSTACOLO")                   
            else:
                Rwd.Stop()
                time.sleep(0.5)     
        else:
            Start_Decisione=time.time()
            Incr_Ril, confid, Img = WebCam.VerificaVerde(Immagine)
            tempo_trascorsoCiclo = time.time()-Start_Decisione
            print("Tempo trascorso decisione: ",tempo_trascorsoCiclo)
            if Incr_Ril=="Sx":
                print ('IA           Incrocio          Sx Sx Sx Sx Sx: ', confid)
                pitch, roll,_ = sensori['imu']
                if pitch >-13 and pitch <13:
                    CrosSx()
                else:
                    print("Avanti prima del Sx")
                    Rwd.Dritto(VelSl,0.3)
                    #CrosSx()                        
            elif Incr_Ril=="Di":
                print ('IA-          Discontinuità      Di Di Di Di Di: ', confid) 
                #Immagine = WebCam.CamSL.capture_array()
                Disco,err_Corr=WebCam.CalcolaErrore(Immagine)
                print("IA         Discontinuità        Di Di Di Di Di : ", err_Corr)
                if err_Corr >120:
                    Rwd.Sterzo(VelSl,100)
                    time.sleep(0.25)
                elif err_Corr <-120:
                    Rwd.Sterzo(VelSl,-100)
                    time.sleep(0.25)
                else:    
                    Rwd.Sterzo(VelSl,0)
                    time.sleep(0.1)
                Rwd.Sterzo(VelSl,0)
                time.sleep(0.7) #0.5        Tempo di azione vai avanti per raggiungere l'altra estremità
                Rwd.Stop()
            elif Incr_Ril=="Dx":
                print ('IA            Incrocio         Dx Dx Dx Dx Dx:  ', confid)
                pitch, roll,_ = sensori['imu']
                if pitch >-13 and pitch <13:
                    CrosDx()
                else:
                    print("Avanti prima del Dx")
                    Rwd.Dritto(VelSl,0.3)
                    #CrosDx()                    
            elif Incr_Ril=="Fr":
                print ('IA        Incrocio             Fr Fr Fr Fr Fr : ', confid)
                pitch, roll,_ = sensori['imu']
                if pitch >-13 and pitch <13:
                    CrosFF()
                else:
                    print("Avanti prima del FR")
                    Rwd.Dritto(VelSl,0.3)
                    #CrosFF()
            elif Incr_Ril=="In":
                pitch, roll,_ = sensori['imu']
                if not(pitch >-13 and pitch <13):
                    print("No Avvio Arena")
                    Rwd.Dritto(VelSl,0.2)
                    #CrosFF()
                else:
                    Rwd.Stop()
                    time.sleep(0.3)
                    Rwd.Sterzo(VelSl,0)      #Sposta leggermente il robot
                    time.sleep(0.05)
                    Rwd.Stop()
                    time.sleep(0.3)
                    #Immagine = WebCam.CamSL.capture_array()
                    Incr_Ril, confid, Img= WebCam.VerificaVerde(Immagine)
                    if Incr_Ril=="In":
                        print ('IA     Arena                In In In In In: ', confid)
                        UscitaLinea=True
                        print("Trovata Fine Linea")
                        time.sleep(1)
                        break
            elif Incr_Ril=="Ro":
                Rwd.Stop()
                time.sleep(0.5)
                Rwd.Sterzo(VelSl,60)
                time.sleep(0.1)
                Rwd.Stop()
                time.sleep(0.1)
                #Immagine = WebCam.CamSL.capture_array()
                Incr_Ril, confid, Img= WebCam.VerificaVerde(Immagine)
                if Incr_Ril=="Ro":
                    print ('IA     STOP                 RO RO RO RO RO: ', confid)
                    time.sleep(8)

            elif Incr_Ril=="Bi":
                print ('IA         BIANCO               Bi Bi Bi Bi Bi: ') 
                #print('NON HO CAPITO') 
                Rwd.Sterzo(VelSl,100) 
                time.sleep(0.45)
                Rwd.Stop()
                #Immagine = WebCam.CamSL.capture_array()
                Incr_Ril, confid, Img= WebCam.VerificaVerde(Immagine)
                
                if Incr_Ril != "No" and Incr_Ril != "Bi":
                    Rwd.Sterzo(VelSl,0)
                    time.sleep(0.1)
                else:                   
                    Rwd.Sterzo(VelSl,-100)
                    time.sleep(0.85)
                    Rwd.Stop()
                    #Immagine = WebCam.CamSL.capture_array()
                    Incr_Ril, confid, Img= WebCam.VerificaVerde(Immagine)
                    
                    if Incr_Ril != "No" and Incr_Ril != "Bi":
                        Rwd.Sterzo(VelSl,0)
                        time.sleep(0.2)
                    else:
                        Rwd.Sterzo(VelSl,100)
                        time.sleep(0.40)
                        Rwd.Stop()
                        #time.sleep(0.2)
                        Rwd.Sterzo(-VelSl,0)
                        time.sleep(0.5)
                        Rwd.Stop() 

            else:       #elif Incr_Ril=="Ln":
                
                #Immagine = WebCam.CamSL.capture_array()
                Disco,err_Corr=WebCam.CalcolaErrore(Immagine)
                if Disco == "BusterDx":
                    BoosterDx()
                elif Disco == "BusterSx":
                    BoosterSx()
                else:
                    DeltaT = time.time()-start_timeCiclo
                    ErrIntegr += err_Corr*DeltaT
                    ErrDeriv =(Err_Last - err_Corr) / DeltaT
                    err_PID = (Kp * err_Corr) + (Ki * ErrIntegr) + (Kd * ErrDeriv)
                    Err_Last=err_Corr
                    print ('IA         Seguilinea           Ln Ln Ln Ln Ln: ', err_PID*Kp) 
                    #Rwd.Sterzo(Vel,err_PID) 
                    Rwd.Sterzo(VelSl,err_PID*Kp)
        tempo_trascorsoCiclo = time.time()-start_timeCiclo
        print("Oggi: ", datetime.now(),"Tempo Ciclo: ", tempo_trascorsoCiclo)
        sensori = Rwd.GetSensori()
        SwSf = sensori['switch']
        if (cv2.waitKey(1) & 0xFF == ord('q')) or not SwSf or UscitaLinea:
            break
        time.sleep(0.01)    
  
def ScaricaPalla(TipoAzione): #Tipo Azione corrisponde a triVerde(1) TriRosso(2) Uscita(3)
    max_area = 0
    center_x = 112
    center_y = 112
    tipo = "" 
    frame = None
    ContaGiro = 0
    
    
    print("Cerco Elemento", TipoAzione)
    
    while True:
        #Rwd.Pinza(110)
        Immagine = WebCam.CamAr.capture_array()
        closest_box, area, centro_x, centro_y, tipo, frame = WebCam.CercaPortaTri(Immagine, TipoAzione)
            ######
        sensori = Rwd.GetSensori()
        _,_,dFr,_=sensori['distanze']
        print("Distanza verde", dFr)
        if closest_box and tipo== TipoAzione: # Trovato triangolo verde/TriRosso    

            if centro_x < (center_x - 15): #30
                Rwd.Sterzo(Vel, -45)#35
                #time.sleep(0.05)
                #Rwd.Stop()
                
            elif centro_x > (center_x + 15):
                Rwd.Sterzo(Vel, 45)
                #time.sleep(0.15)
                #Rwd.Stop()
                
            else:
                if dFr > 14:
                    Rwd.Sterzo(Vel*0.8, 0)
                    #time.sleep()
                else:    
                    Rwd.Stop()
                    print("Scarico")
                    Rwd.Sterzo(Vel,0)
                    time.sleep(0.8) 
                    Rwd.Stop() 
                    sensori = Rwd.GetSensori()
                    _,dSx,_,dDx=sensori['distanze']    
                    if dSx < 20:
                        Rwd.Sterzo(-Vel,0)
                        time.sleep(1)
                        Rwd.Gira(45,Vel)
                        Rwd.Sterzo(Vel,-25)
                        time.sleep(4) 
                        Rwd.Stop() 
                    elif dDx < 20:
                        Rwd.Sterzo(-Vel,0)
                        time.sleep(1)
                        Rwd.Gira(-45,Vel)
                        Rwd.Sterzo(Vel,25)
                        time.sleep(4) 
                        Rwd.Stop() 

                    Rwd.Sterzo(-Vel,0)
                    time.sleep(0.6)
                    Rwd.Stop()
                    Rwd.Gira(180, Vel)
                    time.sleep(0.5)
                    Rwd.Sterzo(-Vel,0)
                    time.sleep(1.1)
                    Rwd.Stop()
                    SvuotaPinza()
                    time.sleep(2)
                    Rwd.Sterzo(Vel,0)
                    time.sleep(0.4) #2.9
                    Rwd.Sterzo(-Vel*1.5 ,0)
                    time.sleep(1) 
                    Rwd.Stop()
                    time.sleep(1)
                    break
        else:
            ContaGiro +=1
            print("Nessun Triangolo Verde.")

            if ContaGiro < 25:
                Rwd.Sterzo(int(Vel*0.6), 100) 
            else:
                sensori = Rwd.GetSensori()
                _,_,dFr,_=sensori['distanze']    
                if dFr > 15:
                    Rwd.Sterzo(Vel,0)
                    time.sleep(0.5)
                    #Rwd.Stop()
                else: 
                    Rwd.Sterzo(-Vel,0)
                    time.sleep(0.3)
                ContaGiro=0
        cv2.imshow('YOLOv8 Detection', frame)
        sensori = Rwd.GetSensori()
        SwSf=sensori['switch']           
        if cv2.waitKey(1) == ord('q') or not SwSf:
            break
    
    cv2.destroyAllWindows()

def TrovaUscita(): #Tipo Azione corrisponde a triVerde(1) TriRosso(2) Uscita(3)
    max_area = 0
    center_x = 112
    center_y = 112
    tipo = "" 
    frame = None
    ContaGiro = 0
    TipoAzione=0
    Rwd.Sterzo(Vel,0)
    time.sleep(2.5) 
    Rwd.Stop()
    print("Cerco Elemento", TipoAzione)
    trovato = False
    while True:
        #Rwd.Pinza(110)
        ImmArena = WebCam.CamAr.capture_array()
        closest_box, area, centro_x, centro_y, tipo, frame = WebCam.CercaPortaTri(ImmArena, TipoAzione)
            ######
        sensori = Rwd.GetSensori()
        _,_,dFr,_=sensori['distanze']    
        if closest_box and tipo== TipoAzione: # Trovato triangolo verde/TriRosso    

            if centro_x < (center_x - 15): #30
                Rwd.Sterzo(Vel, -45)#35
                #time.sleep(0.05)
                #Rwd.Stop()
                
            elif centro_x > (center_x + 15):
                Rwd.Sterzo(Vel, 45)
                #time.sleep(0.15)
                #Rwd.Stop()
                
            else:
                cv2.imshow('YOLOv8 Detection', frame)
                print("Area ",area, centro_x, centro_y)
                #Rwd.Stop()
                #time.sleep(2)
                if area < 13500:
                    Rwd.Sterzo(Vel*0.7, 0)
                    #time.sleep()
                else:    
                    Rwd.Stop()
                    print("Simo davanti alla porta VERIFICA")
                    ImmArena = WebCam.CamAr.capture_array()
                    closest_box, area, centro_x, centro_y, tipo, frame = WebCam.VerificaUscita(ImmArena)
                    cv2.imshow('YOLOv8 Detection', frame)
                    time.sleep(2)                    
                    if closest_box and tipo == 0:
                        trovato = True
                        '''
                        sensori = Rwd.GetSensori()
                        _,dSx,_,dDx=sensori['distanze']    
                        if dSx < 28:
                            Rwd.Sterzo(-Vel,0)
                            time.sleep(1)
                            Rwd.Sterzo(Vel,100)
                            time.sleep(0.5)
                            Rwd.Sterzo(Vel,0)
                            time.sleep(0.5)
                            Rwd.Sterzo(Vel,-100)
                            time.sleep(0.5)
                            Rwd.Sterzo(Vel,0)
                            time.sleep(1)
                             
                            Rwd.Stop()
                            time.sleep(3)                            
                        elif dDx < 28:
                            Rwd.Sterzo(-Vel,0)
                            time.sleep(1)
                            Rwd.Sterzo(Vel,100)
                            time.sleep(0.5)
                            Rwd.Sterzo(Vel,0)
                            time.sleep(0.5)
                            Rwd.Sterzo(Vel,-100)
                            time.sleep(0.5)
                            Rwd.Sterzo(Vel,0)
                            time.sleep(1)
                             
                            Rwd.Stop()
                            time.sleep(3)                            
                        '''
                        print("TROVATO")
                        Rwd.Stop()
                        time.sleep(0.5)
                        Rwd.Sterzo(Vel,0)
                        time.sleep(0.5)
                        Rwd.Stop()
                        time.sleep(2)
                        break
                    else:
                        print("NON E' L'USCITA")
                        Rwd.Sterzo(-Vel, 0)
                        time.sleep(2.5)
                        Rwd.Sterzo(Vel, 100)
                        time.sleep(1.1)
                        Rwd.Stop()
                        time.sleep(0.1)
                        trovato = False
        else:
            ContaGiro +=1
            print("Nessun Triangolo Verde.")

            if ContaGiro < 25:
                Rwd.Sterzo(int(Vel*0.6), 100) 
            else:
                sensori = Rwd.GetSensori()
                _,_,dFr,_=sensori['distanze']    
                if dFr > 25:
                    Rwd.Sterzo(Vel,0)
                    time.sleep(0.3)
                    #Rwd.Stop()
                else: 
                    Rwd.Sterzo(-Vel,0)
                    time.sleep(0.3)
                ContaGiro=0
        cv2.imshow('YOLOv8 Detection', frame)
        sensori = Rwd.GetSensori()
        SwSf=sensori['switch']           
        if cv2.waitKey(1) == ord('q') or not SwSf:
            break
    
    cv2.destroyAllWindows()


    
    
def ArenaAI():
    global PrAng
    global ArenaCompleta
    max_area = 0
    center_x = 112
    center_y = 112
    tipo = "" 
    frame = None
    contatore= 0
    Rwd.GetOnLed2()
    Rwd.GetOnLed1()
    
    print("AVVIO ARENA")
    WebCam.AutoregolaCam(WebCam.CamAr)
    time.sleep(0.5)
    Posiz=Rwd.GetGyro()
    # Visualizza i valori letti
    _,_,PrAng=Posiz
    RstAng = PrAng % 90
    if RstAng > 35:
        Rwd.Gira(-int(RstAng*0.2),VelCross)
    else:
        Rwd.Gira(int(RstAng*0.2),VelCross)    
   
    Rwd.Sterzo(Vel,0)             
    time.sleep(0.7)
    Rwd.Stop()
    Rwd.Sterzo(-Vel,0)             
    time.sleep(0.5)
    Rwd.Stop()
    Arg=0
    Nera=0
    ContaGiro=0
    i = 0
    while True:
        Immagine = WebCam.CamAr.capture_array()
        array = cv2.resize(Immagine, (224, 224), interpolation=cv2.INTER_AREA)
        if array is not None:
            i+=1
            #cv2.imshow("Immagine", array)
            cv2.imwrite(f"/home/pi/Dataset/foto{i}.jpg", array)
            print(f"foto{i}.jpg salvata")
            time.sleep(0.1)
        if Arg < 2:
            TipoPalla=0
        else:
            TipoPalla=1
        closest_box, area, centro_x, centro_y, tipo, frame = WebCam.PallinaNuova(array, TipoPalla)
            ######
        if closest_box and tipo == TipoPalla:
            if area < 8000:
                if centro_x < (center_x):
                    Rwd.Sterzo(Vel, -35)
                    #time.sleep(0.05)
                    #Rwd.Stop()
                
                elif centro_x > (center_x):
                    Rwd.Sterzo(Vel, 35)
                    #time.sleep(0.05)
                    #Rwd.Stop()
                    
                else:
                    Rwd.Sterzo(Vel, 0)
                    #time.sleep(0.5)
                    #Rwd.Stop()
                
            else:
                Rwd.Stop()
                
                Immagine = WebCam.CamAr.capture_array()
                array = cv2.resize(Immagine, (224, 224), interpolation=cv2.INTER_AREA)
                if array is not None:
                    i+=1
                    #cv2.imshow("Immagine", array)
                    cv2.imwrite(f"/home/pi/Dataset/foto{i}.jpg", array)
                    print(f"foto{i}.jpg salvata")
                    time.sleep(0.1)
                closest_box, area, centro_x, centro_y, tipo, frame = WebCam.PallinaNuova(array, TipoPalla)
                if centro_x < (center_x -35):
                    Rwd.Sterzo(Vel, -100)
                    time.sleep(0.15)
                    Rwd.Stop()
                
                if centro_x > (center_x +35):
                    Rwd.Sterzo(Vel, 100)
                    time.sleep(0.15)
                    Rwd.Stop()
                if area > 17000:
                    Rwd.Sterzo(-Vel, 0)
                    time.sleep(0.2)
                    Rwd.Stop()
                print("Carica Pallina")
                Rwd.Sterzo(Vel, 0)
                time.sleep(1)
                Rwd.Stop()
                time.sleep(0.50)
                Rwd.Sterzo(-Vel, 0)
                time.sleep(0.55)
                Rwd.Stop()

                AbbassaPinza()
                
                time.sleep(0.5)
                Rwd.Sterzo(Vel, 0)
                time.sleep(0.7) #1.85
                Rwd.Stop()
                Rwd.Sterzo(-Vel, 0)
                time.sleep(0.7) #1.85
                Rwd.Stop()

                #ChiudiPinza()
                #time.sleep(0.5)
                #Rwd.Sterzo(-Vel, 0)
                #time.sleep(0.4)
                #Rwd.Stop()
                CaricaPinza()
                time.sleep(0.5)
                print("TIPO: ", tipo)
                print(contatore)
                sensori = Rwd.GetSensori()
                dPal,_,_,_=sensori['distanze']
                SwPal=True #dPal<4
                
                if SwPal:
                    if TipoPalla == 0:
                        print("Scarica Argento")
                        Arg+=1
                        ScaricaPalla(2)
                        print("Fermo")
                        Rwd.Stop()
                    else:
                        print("Scarica Nero")
                        Nera+=1
                        ScaricaPalla(1)
                        print("Fermo")
                        Rwd.Stop()
                if Arg >= 2 and Nera >= 1:
                    ArenaCompleta=True
                    break
                else:
                    ArenaCompleta=False
        else:
            ContaGiro +=1
            contatore = 0
            print("Nessuna sfera trovata.")
            sensori = Rwd.GetSensori()
            _,_,dFr,_= sensori['distanze']
            if dFr < 7:
                Rwd.Sterzo(-Vel,0)
                time.sleep(0.5)
                Rwd.Sterzo(Vel, 100)
                time.sleep(0.5)
            if ContaGiro < 25:
                Rwd.Sterzo(Vel, 100)
            else:
                Rwd.Sterzo(Vel,0)
                time.sleep(1)
                Rwd.Stop()
                ContaGiro=0
            #time.sleep(0.2)
            #Rwd.Stop()
            
        if frame is None:
            cv2.imshow('Linea', Immagine)
        else:
            cv2.imshow('Linea', frame)
        sensori = Rwd.GetSensori()
        SwSf=sensori['switch']            
        if cv2.waitKey(1) == ord('q') or not SwSf or ArenaCompleta:
            break
    #TrovaUscita(2)
    cv2.destroyAllWindows()      

Rwd.GetOnLed1()
Rwd.GetOnLed2()


Rwd.Braccio(10)






WebCam.AutoregolaCam(WebCam.CamSL)
WebCam.AutoregolaCam(WebCam.CamAr)

Rwd.Stop()

while True:
    #Immagine = WebCam.CamSL.capture_array()
    ImmCol=Immagine
    sensori = Rwd.GetSensori()
    print(sensori['switch'])
    SwSf=sensori['switch']
    print ("Lo switch e': ",SwSf)
    if SwSf:
        print("AZIONE")
        
        #sensori = Rwd.GetSensori()
        #print('distanze', sensori['distanze'], "Posizione", sensori['imu'],"SW", sensori['switch']    )
        sensori = Rwd.GetSensori()
        SwSf=sensori['switch']
        time.sleep(0.3)
        if not SwSf:
            time.sleep(0.1)
        else:
            InseguitoreIA()
        sensori = Rwd.GetSensori()
        SwSf=sensori['switch']
        time.sleep(0.3)    
        if not SwSf:
            time.sleep(0.1)
        else:
            time.sleep(0.1)
            ArenaAI()
        sensori = Rwd.GetSensori()
        SwSf=sensori['switch']
        time.sleep(0.3)
        if not SwSf: #or OutArena
            time.sleep(0.1)
        else:
            time.sleep(0.1)
            TrovaUscita()            
        sensori = Rwd.GetSensori()
        SwSf=sensori['switch']
        time.sleep(0.3)
        
    else:
        Rwd.Stop()
        print("Pausa ....")
        sensori = Rwd.GetSensori()
        Posiz=Rwd.GetGyro()
        Swi=Rwd.GetSwitch()
        # Visualizza i valori letti
        print('distanze', sensori['distanze'], "Posizione", sensori['imu'],"SW", sensori['switch']    )
        time.sleep(0.5)

    #cv2.imshow('Arena', Arena)
    cv2.imshow('Linea', Immagine)
    if (cv2.waitKey(1) & 0xFF == ord('q')): 
        break
    time.sleep(0.1)

Rwd.GetOffLed1()
Rwd.GetOffLed2()


WebCam.CamAr.stop()
WebCam.CamSL.stop()

time.sleep(1)    
cv2.destroyAllWindows()
