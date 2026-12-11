@echo off
python -m pip install pyinstaller pytesseract pypdfium2 Pillow pypdf
python -m PyInstaller --clean --onefile --windowed --icon icon.ico --name IRLab --add-data "docs;docs" --add-data "qrels.json;." --hidden-import pytesseract --collect-all pypdfium2 main.py
pause
