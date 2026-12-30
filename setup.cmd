@echo off
rem second-brain setup - the easy way (Windows).
rem
rem   Double-click setup.cmd, or run it from a terminal.
rem
rem Asks a few plain questions, explains each feature, then runs install.py for you.
rem You never need to remember any flags. install.py does the actual work.

setlocal EnableExtensions
cd /d "%~dp0"

rem --- python ------------------------------------------------------------------------------
set "PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1 && set "PY=python"
if not defined PY (
  echo Python 3.9 or newer is needed - it runs the small helper scripts.
  echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
  goto :end_fail
)

rem --- menu --------------------------------------------------------------------------------
call :title "second-brain setup"
if exist "%USERPROFILE%\.second-brain\config.json" (
  echo   Already installed on this machine.
  set "DEFAULT_CHOICE=2"
) else (
  echo   Not installed yet on this machine.
  set "DEFAULT_CHOICE=1"
)
echo.
echo   1^) Install   - first setup, or change your answers
echo   2^) Update    - after 'git pull'; keeps your answers
echo   3^) Uninstall - your vault and notes are kept
echo   4^) Run the self-tests - safe: temporary folder only
echo   5^) Quit
echo.
set "CHOICE="
set /p "CHOICE=  Choose [%DEFAULT_CHOICE%]: "
if not defined CHOICE set "CHOICE=%DEFAULT_CHOICE%"

if "%CHOICE%"=="2" ( call :title "Update" & %PY% install.py --update & goto :end )
if "%CHOICE%"=="3" ( call :title "Uninstall" & %PY% install.py --uninstall & goto :end )
if "%CHOICE%"=="4" ( call :title "Self-tests" & %PY% -m unittest discover tests & goto :end )
if "%CHOICE%"=="5" goto :eof
if not "%CHOICE%"=="1" ( echo   Unknown choice. & goto :end_fail )

rem --- install questions -------------------------------------------------------------------
call :title "1. Where should your vault live?"
echo   The vault is a normal folder of Markdown notes - Obsidian can open it.
echo   Each machine has its own vault, for example personal laptop vs work laptop.
set "VAULT="
set /p "VAULT=  Vault folder [~/second-brain]: "
if not defined VAULT set "VAULT=~/second-brain"

call :title "2. Which AI tool do you use on this machine?"
echo   1^) Claude Code
echo   2^) GitHub Copilot - CLI or VS Code
echo   3^) Both
set "DEF_TOOL=1"
if exist "%USERPROFILE%\.copilot\" set "DEF_TOOL=2"
if exist "%USERPROFILE%\.copilot\" if exist "%USERPROFILE%\.claude\" set "DEF_TOOL=3"
set "T="
set /p "T=  Choose [%DEF_TOOL%]: "
if not defined T set "T=%DEF_TOOL%"
set "TOOLS="
if "%T%"=="1" set "TOOLS=claude"
if "%T%"=="2" set "TOOLS=copilot"
if "%T%"=="3" set "TOOLS=claude,copilot"
if not defined TOOLS ( echo   Unknown choice. & goto :end_fail )

call :title "3. Features - turn each one on or off"

echo.
echo   [Automatic upkeep]  - recommended
echo   Small scripts that run by themselves, costing zero AI tokens:
echo    - keep index.md, the table of contents, and log.md up to date after every save
echo    - at the start of each session, tell the AI where your vault is, plus the
echo      current project's page and your standing rules
call :ask_yes "Turn on automatic upkeep?" y
set "HOOKS=%REPLY_YES%"

set "NUDGE=no"
set "GUARD=no"
set "GUARD_ROOT="
if "%HOOKS%"=="no" goto :ask_git
if "%TOOLS%"=="copilot" goto :ask_guard
echo.
echo   [Save reminder]  - Claude Code only
echo   In long sessions the AI may forget to save useful things by itself.
echo   This asks it once in a while - first after 8 of your prompts, then at most
echo   every 15 - to check if anything is worth saving. Costs one short extra AI
echo   reply each time. Short sessions never see it.
call :ask_yes "Turn on the save reminder?" n
set "NUDGE=%REPLY_YES%"

:ask_guard
echo.
echo   [Delete gate]
echo   Before the AI deletes something outside the current project, you get a
echo   yes/no question. Costs zero AI tokens.
call :ask_yes "Turn on the delete gate?" n
set "GUARD=%REPLY_YES%"
if "%GUARD%"=="no" goto :ask_git
echo   Optional: ask only outside one folder, such as the one with all your projects.
echo   Press Enter to keep the current setting - at first: the current project.
echo   Type project to go back to the current project.
set /p "GUARD_ROOT=  Folder: "

:ask_git
echo.
echo   [Vault history with git]  - recommended
echo   Keeps a local history of your notes, so nothing is ever really lost.
echo   Local only: nothing is uploaded anywhere. Only used for a NEW vault.
call :ask_yes "Turn on vault history?" y
set "GIT=%REPLY_YES%"

rem --- summary + run -----------------------------------------------------------------------
call :title "Summary"
echo   Vault folder:       %VAULT%
echo   AI tool(s):         %TOOLS%
echo   Automatic upkeep:   %HOOKS%
echo   Save reminder:      %NUDGE%
echo   Delete gate:        %GUARD%
if defined GUARD_ROOT echo   Delete gate folder: %GUARD_ROOT%
echo   Vault history:      %GIT%

set "F_HOOKS=--hooks" & if "%HOOKS%"=="no" set "F_HOOKS=--no-hooks"
set "F_NUDGE=--nudge" & if "%NUDGE%"=="no" set "F_NUDGE=--no-nudge"
set "F_GUARD=--guard" & if "%GUARD%"=="no" set "F_GUARD=--no-guard"
set "F_ROOT="
if defined GUARD_ROOT set "F_ROOT=--guard-root "%GUARD_ROOT%""
set "F_GIT=--git"     & if "%GIT%"=="no"   set "F_GIT=--no-git"

echo.
call :ask_yes "Show a preview of every change first? (nothing is changed)" y
if "%REPLY_YES%"=="no" goto :confirm
call :title "Preview"
%PY% install.py --yes --vault "%VAULT%" --tools %TOOLS% %F_HOOKS% %F_NUDGE% %F_GUARD% %F_ROOT% %F_GIT% --dry-run
if errorlevel 1 goto :end_fail

:confirm
echo.
call :ask_yes "Install now?" y
if "%REPLY_YES%"=="no" ( echo   Cancelled. Nothing was changed. & goto :end )

call :title "Installing"
%PY% install.py --yes --vault "%VAULT%" --tools %TOOLS% %F_HOOKS% %F_NUDGE% %F_GUARD% %F_ROOT% %F_GIT%
if errorlevel 1 ( echo. & echo   Something went wrong - see the messages above. & goto :end_fail )
echo.
echo   All set. Open a NEW session of your AI tool, in any project, and try:
echo     "save this: I prefer short answers"
echo   To change anything later, just run setup.cmd again.
goto :end

rem --- helpers -----------------------------------------------------------------------------
:title
echo.
echo ------------------------------------------------------------
echo   %~1
echo ------------------------------------------------------------
goto :eof

rem call :ask_yes "Question" y|n   ->  sets REPLY_YES to yes or no
:ask_yes
set "HINT=y/N" & if /i "%~2"=="y" set "HINT=Y/n"
:ask_yes_loop
set "ANS="
set /p "ANS=  %~1 [%HINT%]: "
if not defined ANS set "ANS=%~2"
if /i "%ANS%"=="y"   ( set "REPLY_YES=yes" & goto :eof )
if /i "%ANS%"=="yes" ( set "REPLY_YES=yes" & goto :eof )
if /i "%ANS%"=="n"   ( set "REPLY_YES=no" & goto :eof )
if /i "%ANS%"=="no"  ( set "REPLY_YES=no" & goto :eof )
echo   Please answer y or n.
goto :ask_yes_loop

:end
echo.
pause
exit /b 0

:end_fail
echo.
pause
exit /b 1
