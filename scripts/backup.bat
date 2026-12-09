@echo off
REM Sauvegarde d'A.I.D.E (base + documents des factions + schematics), avec
REM rotation. A lancer a la main ou depuis le planificateur de taches : voir le
REM README, section "Sauvegardes". Usage : scripts\backup.bat [--dest DOSSIER]
REM Codes de sortie : 0 ok, 1 pg_dump absent ou en echec, 2 configuration, 3 archive.
setlocal
cd /d "%~dp0..\backend" || exit /b 2
if not exist .venv\Scripts\activate.bat (
  echo backend\.venv est introuvable. 1>&2
  exit /b 2
)
call .venv\Scripts\activate.bat
python -m scripts.backup %*
exit /b %ERRORLEVEL%
