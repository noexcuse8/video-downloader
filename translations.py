"""Языки окна. В коде все надписи на итальянском, а здесь их перевод на английский."""

language = "it"         # какой язык сейчас: "it" или "en"

# Слева надпись из кода, справа перевод. Вместо {} программа подставит значение.
ENGLISH = {
    # Главное окно
    "Scarica video": "Download video",
    "Download": "Downloads",
    "Download ({})": "Downloads ({})",
    "Scarica video da internet": "Download videos from the internet",
    "Incolla il link di un video da YouTube, Vimeo o un altro sito":
        "Paste a video link from YouTube, Vimeo or another site",
    "Cerca": "Search",
    "Scarica": "Download",
    "Cartella": "Folder",
    "Scegli...": "Choose...",
    "Dove salvare": "Where to save",
    "Qui appariranno i tuoi download.": "Your downloads will appear here.",
    "Incolla il link completo, deve iniziare con https://":
        "Paste the full link, it must start with https://",
    "Cerco il video...": "Looking for the video...",
    # Карточки
    "Testo": "Text",
    "Migliore": "Best",
    "Senza titolo": "Untitled",
    "TXT, solo testo": "TXT, plain text",
    "SRT, con i tempi": "SRT, with timings",
    "Lingua: {}": "Language: {}",
    "Lingua: {} (automatici)": "Language: {} (automatic)",
    "{}: {}, {} (automatici)": "{}: {}, {} (automatic)",
    "Qui non c'è video.": "There is no video here.",
    "Qui non c'è audio.": "There is no audio here.",
    "Questo video non ha sottotitoli.": "This video has no subtitles.",
    # Загрузки
    "Inizio...": "Starting...",
    "Annulla": "Cancel",
    "Annullato": "Cancelled",
    "Mi fermo...": "Stopping...",
    "Preparo il file...": "Preparing the file...",
    "Fatto: {}": "Done: {}",
    "Mostra": "Show",
    "È già in corso, guarda in «Download».": "Already in progress, see “Downloads”.",
    # Скачанные видео
    "Video scaricati": "Downloaded videos",
    "Clicca su un video per ritagliarne un pezzo.": "Click a video to cut out a piece of it.",
    "Qui appariranno i video che scarichi.": "The videos you download will appear here.",
    "File non trovato": "File not found",
    "File non trovato: è stato spostato o eliminato.": "File not found: it was moved or deleted.",
    # Редактор
    "‹ Indietro": "‹ Back",
    "Preparo l'anteprima...": "Preparing the preview...",
    "✂ Taglia": "✂ Cut",
    "+ Aggiungi frammento": "+ Add clip",
    "Frammenti": "Clips",
    "Frammento {}": "Clip {}",
    "Metti qui più pezzi, anche da video diversi: li salvi insieme o li unisci.":
        "Put several pieces here, even from different videos: save them together or join them.",
    "Unisci in un video ({})": "Join into one video ({})",
    "Salva il fotogramma attuale": "Save the current frame",
    "Verticale per Reels e Shorts. Trascina il riquadro sul video.":
        "Vertical for Reels and Shorts. Drag the frame over the video.",
    "Velocità": "Speed",
    "Non disponibile con 9:16 o velocità": "Not available with 9:16 or speed",
    "Il video è piccolo: per il 9:16 verrà ingrandito {} volte e sarà sfocato.":
        "The video is small: for 9:16 it will be enlarged {} times and look blurry.",
    "Salva": "Save",
    "Salva GIF": "Save GIF",
    "Senza audio": "No sound",
    "Salva tutti ({})": "Save all ({})",
    "Salvati": "Saved",
    "In attesa...": "Waiting...",
    "Pronto, trascinalo dove vuoi": "Ready, drag it anywhere",
    "Nome del file": "File name",
    "Come vuoi chiamare il file?": "What should the file be called?",
    "Il frammento dura {} s: la GIF sarà molto grande.": "The clip is {} s long: the GIF will be very large.",
    "Istantaneo": "Instant",
    "Senza ricodifica, l'inizio può spostarsi": "No re-encoding, the start may shift",
    "L'inizio non si sposta": "The start doesn't shift",
    "Inizierà {} s prima": "Will start {} s earlier",
    "L'inizio non si sposta. Formato {}: DaVinci potrebbe non aprirlo":
        "The start doesn't shift. {} format: DaVinci may not open it",
    "Inizierà {} s prima. Formato {}: DaVinci potrebbe non aprirlo":
        "Will start {} s earlier. {} format: DaVinci may not open it",
    "Spazio play  ·  I inizio  ·  O fine  ·  Invio salva  ·  S taglia  ·  ⌘Z annulla taglio  ·  ← → fotogramma  ·  ⇧← → secondo  ·  J K L":
        "Space play  ·  I start  ·  O end  ·  Enter save  ·  S cut  ·  ⌘Z undo cut  ·  ← → frame  ·  ⇧← → second  ·  J K L",
    "Questo video non si può tagliare all'istante.": "This video can't be cut instantly.",
    # Ошибки
    "Non riesco ad aprire questo video.": "I can't open this video.",
    "Errore imprevisto: {}": "Unexpected error: {}",
    "Questo non sembra un link. Copia l'indirizzo completo del video.":
        "This doesn't look like a link. Copy the full address of the video.",
    "Da questo sito non si può scaricare.": "Downloading from this site is not supported.",
    "Questo video è privato, non è accessibile.": "This video is private and can't be accessed.",
    "Video non disponibile: è stato rimosso o nascosto.":
        "Video unavailable: it was removed or hidden.",
    "Il sito chiede di accedere all'account, quindi non si può scaricare.":
        "The site asks you to sign in, so it can't be downloaded.",
    "Il sito chiede di aspettare. Riprova tra qualche minuto.":
        "The site asks you to wait. Try again in a few minutes.",
    "Lo spazio sul disco è finito.": "The disk is full.",
    "Impossibile raggiungere il sito. Controlla internet.":
        "Can't reach the site. Check your internet connection.",
    "Il sito non ha risposto. Controlla internet e riprova.":
        "The site didn't respond. Check your internet connection and try again.",
    "Questo è il link di una playlist. Serve il link di un solo video.":
        "This is a playlist link. A link to a single video is needed.",
    "Impossibile ottenere il testo di questo video.": "Couldn't get the text of this video.",
    "I sottotitoli ci sono, ma sono vuoti.": "There are subtitles, but they are empty.",
}


def t(text, *values):
    """Перевести надпись на текущий язык и подставить значения вместо {}."""
    if language == "en":
        text = ENGLISH.get(text, text)      # нет перевода -> оставить как есть
    if values:
        text = text.format(*[t(v) if isinstance(v, str) else v for v in values])
    return text
