# Publishing to GitHub

1. Replace `<Your Name>` in `LICENSE`. Make sure no real private photos are in `samples/`.
2. In the project folder (PowerShell):
```powershell
git init
git add .
git status                      # check that venv/ and reports/*.pdf are NOT listed
git commit -m "Initial commit: Digital Image Forensics & Metadata Analyzer"
git branch -M main
```
3. On github.com create a new **empty** repository named `digital-image-forensics` (no README/license).
4. Connect and push (replace USERNAME):
```powershell
git remote add origin https://github.com/USERNAME/digital-image-forensics.git
git push -u origin main
```
5. Add screenshots to `docs/screenshots/`, commit and push. Add repository topics: `digital-forensics`, `exif`, `streamlit`, `python`, `cybersecurity`.
6. LinkedIn: describe it as an *educational* project, mention evidence integrity (hash before/after), the verified/observation/assumption report design, and the automated tests. Do not claim it is a certified forensic tool.
