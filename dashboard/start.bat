@echo off
echo.
echo  ============================================
echo   HerbCitrum Command Center
echo  ============================================
echo.

cd /d "%~dp0.."

echo  Instalando dependencias...
pip install -r dashboard/requirements.txt -q

echo.
echo  Iniciando servidor na porta 8000...
echo  Acesse: http://localhost:8000
echo.
echo  (Pressione Ctrl+C para parar)
echo.

python -m uvicorn dashboard.api:app --reload --port 8000
