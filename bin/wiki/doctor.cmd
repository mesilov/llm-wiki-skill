@echo off
rem Self-diagnosis of the wiki kit environment on Windows.
rem Plain cmd on purpose: it must report a missing Python, so it cannot need one.
rem Linux and macOS use the sh script "doctor" with the same checks.
rem Writes nothing, uses no network. Kept with CRLF line endings for cmd labels.
setlocal EnableExtensions DisableDelayedExpansion

rem Do not run tools from the current directory: only from PATH.
set "NoDefaultCurrentDirectoryInExePath=1"
set "GH_PROMPT_DISABLED=1"
set "GH_NO_UPDATE_NOTIFIER=1"
set "GLAB_CHECK_UPDATE=false"
set "NO_COLOR=1"

rem Messages are UTF-8; switch the console code page and restore it on exit.
set "OLDCP="
for /f "tokens=*" %%C in ('chcp 2^>nul') do for %%D in (%%C) do set "OLDCP=%%D"
if defined OLDCP set "OLDCP=%OLDCP:.=%"
if defined OLDCP chcp 65001 >nul 2>nul

set "CODE=0"
if "%~1"=="" goto :run
if not "%~2"=="" goto :bad_arguments
if "%~1"=="-h" goto :help
if "%~1"=="--help" goto :help

:bad_arguments
call :usage 1>&2
set "CODE=2"
goto :done

:help
call :usage
goto :done

:run
set "ERRORS=0"
call :check_python
call :check_forge
if "%ERRORS%"=="0" (
  echo Итог: окружение готово.
) else (
  echo Итог: ошибок: %ERRORS%.
  set "CODE=1"
)
goto :done

:done
if defined OLDCP chcp %OLDCP% >nul 2>nul
exit /b %CODE%

:usage
echo Использование: bin\wiki\doctor.cmd
echo.
echo Проверяет окружение комплекта llm-wiki:
echo   - Python 3.10+ (py -3, python или python3);
echo   - хотя бы один рабочий клиент forge: gh или glab.
echo Ничего не записывает, не обращается к сети и не проверяет авторизацию.
echo Код выхода: 0 - окружение готово, 1 - есть ошибки, 2 - неверные аргументы.
exit /b 0

rem ---------------------------------------------------------------- Python

:check_python
set "BAD_STATE="
set "BAD_VERSION="
set "BAD_PATH="
call :probe_python py -3
if "%PYSTATE%"=="ok" goto :python_ok
call :remember_python
call :probe_python python
if "%PYSTATE%"=="ok" goto :python_ok
call :remember_python
call :probe_python python3
if "%PYSTATE%"=="ok" goto :python_ok
call :remember_python
set /a ERRORS+=1
if "%BAD_STATE%"=="old" goto :python_old
if "%BAD_STATE%"=="broken" goto :python_broken
echo error  Python 3.10+ не найден (py -3, python, python3)
exit /b 0

:python_old
set "VALUE=Python %BAD_VERSION% (%BAD_PATH%): нужен Python 3.10+"
call :print "error "
exit /b 0

:python_broken
set "VALUE=Python: %BAD_PATH% не запускается; нужен Python 3.10+"
call :print "error "
exit /b 0

:python_ok
set "VALUE=%PYLABEL% %PYVER%: %PYEXE%"
call :print "ok    "
exit /b 0

rem Keep the most useful failure for the final message: old beats broken.
:remember_python
if "%PYSTATE%"=="old" if not "%BAD_STATE%"=="old" goto :remember_now
if "%PYSTATE%"=="broken" if not defined BAD_STATE goto :remember_now
exit /b 0
:remember_now
set "BAD_STATE=%PYSTATE%"
set "BAD_VERSION=%PYVER%"
set "BAD_PATH=%PYEXE%"
exit /b 0

rem %1 = command name, %2 = optional launcher argument (-3).
rem Sets PYEXE, PYVER, PYLABEL and PYSTATE: missing, ok, old or broken.
:probe_python
set "PYEXE="
set "PYVER="
set "PYSTATE=missing"
set "PYLABEL=%~1"
if not "%~2"=="" set "PYLABEL=%~1 %~2"
for /f "delims=" %%P in ('where $PATH:%~1 2^>nul') do if not defined PYEXE set "PYEXE=%%P"
if not defined PYEXE exit /b 0
set "PYSTATE=broken"
set "PYOUT="
for /f "usebackq tokens=1,2" %%A in (`call "%PYEXE%" %~2 -c "import sys; v=sys.version_info; sys.stdout.write('.'.join(map(str, v[:3])) + (' ok' if v[:2] >= (3, 10) else ' old'))" ^<nul 2^>nul`) do (
  set "PYVER=%%A"
  set "PYOUT=%%B"
)
if "%PYOUT%"=="ok" set "PYSTATE=ok"
if "%PYOUT%"=="old" set "PYSTATE=old"
exit /b 0

rem ----------------------------------------------------------------- forge

:check_forge
set "WORKING=0"
call :probe_tool gh
call :probe_tool glab
if not "%WORKING%"=="0" exit /b 0
set /a ERRORS+=1
echo error  нет рабочего клиента forge: установите gh или glab
exit /b 0

:probe_tool
set "TOOLEXE="
for /f "delims=" %%P in ('where $PATH:%~1 2^>nul') do if not defined TOOLEXE set "TOOLEXE=%%P"
if defined TOOLEXE goto :tool_found
echo skip   %~1: не найден
exit /b 0
:tool_found
call "%TOOLEXE%" --version <nul >nul 2>nul
if errorlevel 1 goto :tool_broken
set "TOOLVER="
for /f "usebackq delims=" %%L in (`call "%TOOLEXE%" --version ^<nul 2^>nul`) do if not defined TOOLVER set "TOOLVER=%%L"
if not defined TOOLVER set "TOOLVER=%TOOLEXE%"
set "VALUE=%~1: %TOOLVER%"
call :print "ok    "
set /a WORKING+=1
exit /b 0
:tool_broken
set "VALUE=%~1: %TOOLEXE% --version завершился с ошибкой"
call :print "warn  "
exit /b 0

rem Print "<label> <VALUE>" without letting & | < > in VALUE act as syntax.
:print
setlocal EnableDelayedExpansion
echo(%~1 !VALUE!
endlocal
exit /b 0
