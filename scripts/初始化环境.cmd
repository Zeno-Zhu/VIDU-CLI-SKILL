@echo off
python "%~dp0init_env.py" --check
exit /b %errorlevel%
