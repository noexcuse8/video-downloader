"""Простое меню в терминале, чтобы проверить downloader.py до появления окна."""

from pathlib import Path

import downloader

FOLDER = Path.home() / "Downloads"


def choose(question, options):
    """Показать нумерованный список и вернуть номер выбора, считая с нуля."""
    print(f"\n{question}")
    for number, option in enumerate(options, start=1):
        print(f"  {number}. {option}")
    while True:
        answer = input("Numero: ").strip()
        if answer.isdecimal() and 1 <= int(answer) <= len(options):
            return int(answer) - 1
        print(f"Scrivi un numero da 1 a {len(options)}.")


def show_progress(percent):
    filled = int(percent // 5)
    print(f"\r[{'#' * filled}{'.' * (20 - filled)}] {percent:3.0f}%", end="", flush=True)


def main():
    missing = downloader.missing_tools()
    if missing:
        print("Mancano dei programmi:", ", ".join(missing))
        print("Installali con il comando: venv/bin/pip install -r requirements.txt")
        return

    url = input("Link del video: ").strip()
    print("Guardo cosa si può scaricare...")
    info = downloader.get_info(url)
    print(f"\n{info['title']}")

    FOLDER.mkdir(exist_ok=True)
    what = choose("Cosa scaricare?", ["Video", "Audio", "Testo"])

    if what == 0:
        height = None
        if info["qualities"]:
            names = [q["label"] for q in info["qualities"]]
            height = info["qualities"][choose("Qualità?", names)]["height"]
        path = downloader.download_video(url, FOLDER, height, show_progress)
    elif what == 1:
        kind = ["m4a", "mp3"][choose("Formato?", ["M4A (di solito come l'originale)", "MP3 192 kbps"])]
        path = downloader.download_audio(url, FOLDER, kind, show_progress)
    else:
        texts = info["texts"]
        if not texts:
            print("Questo video non ha sottotitoli.")
            return
        names = [t["lang"] + (" (automatici)" if t["auto"] else "") for t in texts]
        text = texts[choose("Lingua?", names)]
        with_times = choose("Tipo?", ["TXT, solo testo", "SRT, con i tempi"]) == 1
        path = downloader.download_text(url, FOLDER, text["lang"], text["auto"], with_times)

    print(f"\nFatto: {path}")


if __name__ == "__main__":
    try:
        main()
    except downloader.DownloaderError as error:
        print(f"\nNon riuscito: {error}")
    except (KeyboardInterrupt, EOFError):
        print("\nAnnullato.")
