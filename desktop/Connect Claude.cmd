@echo off
title Connect Claude to Inkling
echo.
echo   One-time sign-in so Inkling can redraft your text in formal legal language.
echo   1. Pick a text style if asked, then choose to log in with your Claude account.
echo   2. Finish in the browser window that opens.
echo   3. When you see the Claude prompt, type /exit and close this window.
echo.
for /f "delims=" %%F in ('dir /b /s /o-d "%LOCALAPPDATA%\Claude-Data\claude.exe" 2^>nul') do (set "CLI=%%F" & goto found)
where claude >nul 2>nul && (set "CLI=claude" & goto found)
echo   Couldn't find the Claude command-line tool. Make sure the Claude desktop app is installed.
pause
exit /b 1
:found
cd /d "%TEMP%"
"%CLI%"
