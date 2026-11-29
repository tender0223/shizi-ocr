@echo off
cd /d %~dp0
set PYTHONIOENCODING=utf-8
echo ===== ShiZi OCR POC - Win7 test =====
runtime\python.exe poc_ocr.py --dir testimages --models models > poc_result.txt 2>&1
echo Done. Results saved to poc_result.txt (please send it back).
pause