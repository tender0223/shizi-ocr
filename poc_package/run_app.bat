@echo off
cd /d %~dp0
set TCL_LIBRARY=%~dp0runtime\tcl\tcl8.6
set TK_LIBRARY=%~dp0runtime\tcl\tk8.6
start "" "" runtime\pythonw.exe shizi_poc_app.py
