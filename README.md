# MomentsGather Fotobox

Lädt die Fotos einer Fotobox während der Feier in die Galerie des Paares auf
[momentsgather.com](https://momentsgather.com). Dort erscheinen sie neben den
Handyfotos der Gäste, auch in der Live-Diashow. *English below.*

Ein kleines Windows-Programm, nichts zu installieren:
**MomentsGather Fotobox.exe** unter [Releases](../../releases/latest).

Das Programm ist nicht signiert. Beim ersten Start fragt Windows deshalb
eventuell nach („Der Computer wurde durch Windows geschützt“):
**Weitere Informationen → Trotzdem ausführen**. Wer lieber nachsieht, was es
tut: Der Quelltext liegt hier, und die Version zum Selbststarten braucht nur
Python (siehe unten).

## Für die Location

**Einmal einrichten**

1. Meldet euch auf momentsgather.com mit dem Konto an, mit dem die Fotobox
   hochladen soll, zum Beispiel dem Konto eurer Location. Ein kostenloses
   Konto reicht.
2. Profileinstellungen → API-Schlüssel → **API-Schlüssel generieren**. Der
   Schlüssel beginnt mit `mg_` und wird nur einmal angezeigt.
3. Startet **MomentsGather Fotobox.exe** auf dem Laptop der Fotobox.

**Vor jeder Hochzeit**

1. Das Paar schickt euch seinen Galerie-Link. Öffnet ihn einmal im Browser,
   angemeldet mit eurem Konto, und **tretet der Galerie bei**. Ohne
   Mitgliedschaft darf der Schlüssel dort nichts hochladen.
2. Im Programm Galerie-Link und Schlüssel einfügen. Unter **Wohin in der
   Galerie?** erscheinen dann die Ordner der Galerie: einen wählen, die ganze
   Galerie nehmen, oder **+ Neuer Ordner „Fotobox“** (wird beim Start
   angelegt, nur einmal).
3. Den Ordner auf dem Laptop wählen, in den die Fotobox-Software ihre Fotos
   speichert. **Start**.

Das Programm prüft zuerst Schlüssel, Link und Ordner und sagt sofort, wenn
etwas nicht stimmt. Steht da **Läuft** und der Name der Galerie, einfach
offen lassen.

**Gut zu wissen**

- Liegen beim ersten Start für eine Galerie schon Fotos im Ordner, fragt das
  Programm, ob sie mit hochgehen. **Nein**, wenn sie von einer früheren Feier
  sind: Dann gehen nur Fotos hoch, die ab jetzt dazukommen. Unterordner
  (etwa für Drucke) bleiben immer auf dem Computer.
- Kein Internet? Die Fotos warten und gehen hoch, sobald es wieder da ist.
- Neustart oder Absturz: das Programm wieder öffnen. Lief es vorher, macht es
  von selbst weiter. Nichts geht doppelt hoch.
- Der Laptop geht nicht in den Ruhezustand, solange es läuft.
- „Schlüssel erneuern“ in den Profileinstellungen macht den alten Schlüssel
  sofort ungültig: dann den neuen im Programm eintragen.
- Link und Schlüssel sind wie Passwörter. Mit dem Häkchen „merken“ bleiben
  sie verschlüsselt für diesen Windows-Benutzer auf dem Laptop, sonst nirgends.
  Das Protokoll nennt nur Dateinamen.

## Ohne die .exe: mit Python

`photobooth_upload.py` ist dasselbe Programm für die Kommandozeile. Es
braucht nur Python 3.8 oder neuer, keine Zusatzpakete:

```
python photobooth_upload.py --folder "C:\Fotobox\Bilder" --gallery "https://momentsgather.com/g/..."
```

Es fragt nach dem Schlüssel oder liest ihn aus `MOMENTSGATHER_API_KEY`.
`python photobooth_upload.py --help` zeigt alle Optionen. Das Fenster
(`python photobooth_app.py`) ist für Windows gebaut.

## API

Programm und Kommandozeile nutzen die öffentliche Upload-API, immer mit dem
Header `X-API-Key`, unter `https://momentsgather.com/api/gatherings/<token>/images/api`:

| Anfrage | Wofür |
|---|---|
| `GET …/check` | Startprüfung: darf dieser Schlüssel hier hochladen? Lädt nichts hoch. |
| `GET …/folders` | Die Ordner, in die der Schlüssel Bilder legen darf |
| `POST …/folders` | Einen Ordner anlegen (`{"name": "Fotobox"}`) |
| `POST` (der Pfad selbst) | Ein Bild hochladen (`multipart/form-data`, Feld `file`) |

`?collection_id=<id>` wählt bei Prüfung und Upload einen Ordner. Mehr in der
[API-Dokumentation](https://momentsgather.com/de/api-docs).

## Selbst bauen

```powershell
python -m pip install pyinstaller
powershell -File build_exe.ps1
```

Die .exe landet in `dist\`. Tests: `python -m pip install pytest`, dann
`python -m pytest -q`.

## Lizenz

- Der Code steht unter der [MIT-Lizenz](LICENSE).
- Die Schriften in `assets/` (DM Sans und Outfit) stehen unter der SIL Open
  Font License 1.1, siehe [assets/OFL.txt](assets/OFL.txt).
- Name und Logo „MomentsGather“ (`assets/logo-*.png`, `assets/app.ico`) sind
  von der MIT-Lizenz ausgenommen.

Anbieter: [Impressum](https://momentsgather.com/impressum). Fragen:
info@momentsgather.com

---

## English

Uploads a photo booth's pictures into the couple's gallery on
[momentsgather.com](https://momentsgather.com) during the party, where they
appear beside the guests' phone photos and in the live slideshow.

**Download:** *MomentsGather Fotobox.exe* (Windows) under
[Releases](../../releases/latest). Nothing to install. It is not code-signed,
so Windows SmartScreen may ask once on a new computer: **More info → Run
anyway**.

**Once:** sign in on momentsgather.com with the account the booth uploads as
(a free account is enough); Profile Settings → API Key → **Generate API Key**
(starts with `mg_`, shown once).

**Before each wedding:** open the couple's gallery link once, signed in with
that account, and **join the gallery**. In the program: link and key; under
**Where in the gallery?** pick one of the gallery's folders, the whole
gallery, or **+ New folder "Fotobox"** (made on Start, once). Then the
booth's photo folder on the laptop, **Start**. It checks everything first and
says so right away if something is wrong; once it says **Running**, leave it
open.

If the folder already holds photos at the first Start for a gallery, the
program asks whether they go up too (**No** if they are from an earlier
party). Subfolders always stay on the computer. No internet: photos wait.
Restart or crash: open it again, it carries on by itself, nothing goes up
twice. The laptop stays awake while it runs. Link and key are kept only when
"remember" is ticked, encrypted for that Windows user; the log names files
and nothing else.

**Without the .exe:** `python photobooth_upload.py --folder <booth folder>
--gallery <gallery link>` does the same from the command line with Python 3.8
or newer and no extra packages; it asks for the key or reads
`MOMENTSGATHER_API_KEY`. The window (`photobooth_app.py`) is built for
Windows. The endpoints it uses are in the table above and in the
[API docs](https://momentsgather.com/api-docs).

**License:** code under [MIT](LICENSE); the fonts in `assets/` under the SIL
Open Font License 1.1 ([assets/OFL.txt](assets/OFL.txt)); the MomentsGather
name and logo are not covered by the MIT license.
Provider: [Impressum](https://momentsgather.com/impressum). Questions:
info@momentsgather.com
