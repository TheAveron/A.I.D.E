@echo off
setlocal
REM Lancement d'A.I.D.E en production (Windows). Ne deploie rien : deploy.bat
REM se lance a part, backend et bot arretes.
REM
REM Deux modes :
REM - par defaut, HTTP simple : le backend ecoute directement sur le port 80 ;
REM - avec AIDE_CADDY=1 (variable d'environnement, ou ligne AIDE_CADDY=1 dans
REM   backend\app\config\.env) : Caddy (HTTPS, ports 80/443, scripts\Caddyfile)
REM   devant le backend sur 127.0.0.1:8000.
REM
REM Caddy est cherche dans l'ordre : service Windows "caddy", variable CADDY
REM (chemin complet de caddy.exe), PATH, puis C:\caddy\caddy.exe.

REM Le script est dans scripts\ : tout se fait depuis la racine du depot.
cd /d "%~dp0.."

REM --- 1. Les prerequis : rien n'est lance s'il en manque un ---
if not exist backend\.venv\Scripts\activate.bat (
  echo backend\.venv est introuvable : cree le venv ^(voir README, Installation^).
  goto :fail
)
if not exist backend\app\config\.env (
  echo backend\app\config\.env est introuvable ^(voir README, Installation^).
  goto :fail
)
if not exist backend\app\config\database.ini (
  echo backend\app\config\database.ini est introuvable ^(voir README, Installation^).
  goto :fail
)
if not exist frontend\build\client\index.html (
  echo frontend\build est introuvable ou incomplet : lance scripts\deploy.bat, ou renomme frontend\build.new en frontend\build.
  goto :fail
)
if not exist backend\documents\maps (
  echo backend\documents\maps est introuvable : cree le dossier, meme vide.
  goto :fail
)
findstr /i /r /c:"^ENV=production" backend\app\config\.env >nul
if errorlevel 1 echo Attention : ENV=production n'est pas dans backend\app\config\.env.

REM --- 2. Le mode : HTTP simple, ou Caddy si AIDE_CADDY=1 ---
set "USE_CADDY="
if "%AIDE_CADDY%"=="1" set "USE_CADDY=1"
findstr /r /c:"^AIDE_CADDY=1" backend\app\config\.env >nul
if not errorlevel 1 set "USE_CADDY=1"
if defined USE_CADDY (
  set "BACKEND_HOST=127.0.0.1"
  set "BACKEND_PORT=8000"
  set "SITE=https://cubecrusader.serveminecraft.net"
) else (
  set "BACKEND_HOST=0.0.0.0"
  set "BACKEND_PORT=80"
  set "SITE=http://cubecrusader.serveminecraft.net"
)
if not defined USE_CADDY (
  echo Mode HTTP simple, sans Caddy ^(AIDE_CADDY=1 pour le HTTPS^).
  goto :bot
)

REM --- 3. Caddy (mode AIDE_CADDY=1 seulement) ---
if not exist scripts\Caddyfile (
  echo scripts\Caddyfile est introuvable.
  goto :fail
)
REM Installe comme service : on le demarre s'il est arrete.
sc.exe query caddy >nul 2>&1
if errorlevel 1 goto :caddy_exe
sc.exe query caddy | find "RUNNING" >nul
if not errorlevel 1 (
  echo Caddy tourne deja ^(service Windows^).
  goto :bot
)
echo Demarrage du service Caddy...
sc.exe start caddy >nul
if errorlevel 1 (
  echo Impossible de demarrer le service Caddy : relance ce script en administrateur, ou "sc.exe start caddy".
  goto :fail
)
goto :bot

:caddy_exe
REM Sans service : caddy.exe dans une fenetre a part.
set "CADDY_EXE=%CADDY%"
if not defined CADDY_EXE for /f "delims=" %%c in ('where caddy 2^>nul') do if not defined CADDY_EXE set "CADDY_EXE=%%c"
if not defined CADDY_EXE if exist C:\caddy\caddy.exe set "CADDY_EXE=C:\caddy\caddy.exe"
if not defined CADDY_EXE (
  echo caddy.exe est introuvable : installe-le dans C:\caddy\ ^(voir README, HTTPS^) ou donne son chemin dans la variable CADDY.
  goto :fail
)
tasklist /fi "imagename eq caddy.exe" | find /i "caddy.exe" >nul
if not errorlevel 1 (
  echo Caddy tourne deja.
  goto :bot
)
REM Un backend lance en mode HTTP simple occupe le port 80 : il bloquerait Caddy.
netstat -ano | findstr /r /c:"TCP *[^ ]*:80 " >nul
if not errorlevel 1 (
  echo Le port 80 est deja occupe, sans doute par le backend lance en mode HTTP simple : arrete-le d'abord.
  echo Programme qui l'occupe : netstat -ano ^| findstr :80 donne son PID, tasklist /fi "pid eq PID" son nom.
  goto :fail
)
"%CADDY_EXE%" validate --config scripts\Caddyfile --adapter caddyfile >nul 2>&1
if errorlevel 1 (
  echo Le Caddyfile est invalide :
  "%CADDY_EXE%" validate --config scripts\Caddyfile --adapter caddyfile
  goto :fail
)
echo Demarrage de Caddy dans une nouvelle fenetre...
start "A.I.D.E - Caddy (HTTPS)" "%CADDY_EXE%" run --config "%~dp0Caddyfile"

:bot
REM --- 4. Le port du backend doit etre libre ---
netstat -ano | findstr /r /c:"TCP *[^ ]*:%BACKEND_PORT% " >nul
if not errorlevel 1 (
  echo Le port %BACKEND_PORT% est deja occupe : le backend tourne sans doute deja dans une autre fenetre.
  if not defined USE_CADDY echo Si c'est Caddy ^(service Windows^) : sc.exe stop caddy, puis sc.exe config caddy start= demand pour qu'il ne demarre plus avec la machine.
  goto :fail
)

REM --- 5. Le bot Discord, dans une fenetre a part, s'il est configure ---
REM Un second bot lance par erreur s'arrete tout seul (le site n'accepte
REM qu'un bot a la fois). Le bot passe par le site avec sa cle AIDE_BOT_API_KEY.
REM Ses reglages : backend\bot\.env (ou, en attendant, ceux du site).
set "BOT_ENV=backend\bot\.env"
if not exist "%BOT_ENV%" set "BOT_ENV=backend\app\config\.env"
findstr /r /c:"^DISCORD_BOT_TOKEN=." "%BOT_ENV%" >nul
if errorlevel 1 (
  echo Bot Discord non configure ^(pas de DISCORD_BOT_TOKEN dans %BOT_ENV%^) : il n'est pas lance.
  goto :backend
)
findstr /r /c:"^AIDE_BOT_API_KEY=." "%BOT_ENV%" >nul
if errorlevel 1 (
  echo Bot Discord non lance : AIDE_BOT_API_KEY manque dans %BOT_ENV% ^(cle a creer dans Administration, onglet Discord^).
  goto :backend
)
REM L'adresse du backend pour le bot suit le mode, sauf si ses reglages la donnent.
if not defined AIDE_API_URL (
  findstr /r /c:"^AIDE_API_URL=." "%BOT_ENV%" >nul
  if errorlevel 1 set "AIDE_API_URL=http://127.0.0.1:%BACKEND_PORT%"
)
echo Demarrage du bot Discord dans une nouvelle fenetre...
start "A.I.D.E - Bot Discord" /d "%~dp0..\backend" cmd /c ".venv\Scripts\python.exe -m bot & echo. & echo Bot Discord arrete. & pause"

:backend
REM --- 6. Le backend, dans cette fenetre (Ctrl+C pour l'arreter) ---
cd backend
call .venv\Scripts\activate.bat
echo Demarrage du backend sur %BACKEND_HOST%:%BACKEND_PORT% : %SITE%
REM Tout sur une ligne : cmd lit la ligne entiere avant de l'executer. Si
REM start.bat est modifie pendant que le backend tourne (git checkout de
REM deploy.bat), cmd ne relit pas la suite au milieu du nouveau fichier.
python -m fastapi run main.py --host %BACKEND_HOST% --port %BACKEND_PORT% & echo. & echo Backend arrete. Le bot Discord ^(et Caddy, en mode HTTPS^) tournent peut-etre toujours : ferme leurs fenetres ^(ou "sc.exe stop caddy"^) pour arreter le site. & pause & exit /b

:fail
echo.
echo Lancement interrompu.
pause
exit /b 1
