# 🌐 Cyber-Grid: Terminal CTF Game

![Python Version](https://img.shields.io/badge/python-3.8%2B-blue.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)
![WebSockets](https://img.shields.io/badge/websockets-async-red.svg)

**Cyber-Grid** to asynchroniczna, wieloosobowa gra typu Capture The Flag (CTF) rozgrywana w całości w terminalu (TUI). Gracze wcielają się w hakerów, którzy w czasie rzeczywistym przejmują wirtualne węzły sieciowe, bronią ich przed innymi i rozprzestrzeniają wirtualne wirusy.

## ✨ Główne funkcjonalności

- **Silnik Real-Time:** Oparty na `asyncio` i `websockets`. Brak opóźnień między akcjami graczy.
- **Terminal User Interface (TUI):** Zbudowany przy użyciu biblioteki `curses` (działa na Linux, Mac, Windows).
- **Klasy postaci:** Wybierz klasę (Hacker, Brute, Ghost) dostosowaną do Twojego stylu gry (różne obrażenia i cooldowny).
- **Pasywna Infekcja:** Przejęte węzły automatycznie atakują sąsiadujące terytoria co 2 sekundy.
- **Thread-Safety:** Pełne zabezpieczenie przed *race conditions* dzięki użyciu `asyncio.Lock` na poziomie każdego węzła.
- **Auto-Reset:** Automatyczny restart rundy, gdy jeden z graczy przejmie ponad 75% siatki.

## 🚀 Instalacja

### Wymagania wstępne
- Python 3.8 lub nowszy.

### Krok 1: Klonowanie repozytorium
```bash
git clone https://github.com/hubertges/Mini-game.git
cd cyber-grid
```

### Krok 2: Utworzenie środowiska wirtualnego (Zalecane)
```bash
python -m venv venv
# Aktywacja (Linux / macOS):
source venv/bin/activate
# Aktywacja (Windows):
venv\Scripts\activate
```

### Krok 3: Instalacja zależności
```bash
pip install -r requirements.txt
```

## 🎮 Jak grać?

Aby rozpocząć grę, musisz uruchomić serwer, a następnie podłączyć do niego klientów.

**1. Uruchomienie serwera:**
```bash
python server.py
```
*Serwer nasłuchuje domyślnie na porcie `8765`.*

**2. Uruchomienie klienta (gracza):**
Otwórz nowe okno terminala i wpisz:
```bash
python client.py
```

### Sterowanie w grze
- ⬆️ ⬇️ ⬅️ ➡️ **Strzałki:** Nawigacja po menu oraz siatce węzłów.
- ⏎ **Enter:** Potwierdzenie wyboru / Atak / Leczenie.
- **Q / Ctrl+C:** Szybkie wyjście z gry.

## 🛠️ Stos technologiczny
- **Język:** Python 3
- **Sieć:** `websockets` (RFC 6455)
- **Współbieżność:** `asyncio`
- **Interfejs:** `curses` (wbudowany w Unix, portowany przez `windows-curses` na Windows).

