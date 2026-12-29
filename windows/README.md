# AI Hub dla Windows x64 • wydanie próbne

Wersja dla Windows Terminal i Ubuntu w WSL 2. Interfejs pozostaje po angielsku. Instalator buduje Agent Deck ze źródeł. Zainstaluj Git i Go 1.26.12 lub nowsze w Ubuntu. Nie zawiera danych, historii ani logowań z Maca. Testy wykonano na macOS, bez uruchamiania na Windows. Nie obsługuje natywnie ARM64 ani samodzielnego PowerShella.

## Pierwsze uruchomienie

1. Jeśli nie masz WSL, otwórz PowerShell jako administrator, wpisz `wsl --install`, uruchom komputer ponownie i załóż konto w Ubuntu. Sprawdź `wsl -l -v`. Domyślną dystrybucją powinna być Ubuntu 24.04 lub nowsza z VERSION 2. [Instrukcja Microsoft](https://learn.microsoft.com/windows/wsl/install)
2. Pobierz całe repozytorium i otwórz folder windows. Uruchom `Install.cmd` jako zwykły użytkownik. Instalator w razie potrzeby użyje sudo w Ubuntu do instalacji tmux, less i Python 3. Pliki trafią do `~/.local/share/ai-hub`, a skrót do `~/.local/bin/hub`. Ponowna instalacja zachowuje bazę i istniejącą konfigurację. Instalator nie zmienia profilu PowerShell ani ustawień Windows Terminal.
3. W Ubuntu zainstaluj i zaloguj [Codex CLI](https://developers.openai.com/codex/cli/) oraz [Antigravity CLI](https://antigravity.google/docs/getting-started/?tab=cli) w wersji Linux. Uruchom `codex` i `agy` osobno. Przy problemach z przeglądarką spróbuj `hub login --no-browser`. Claude Code jest opcjonalny. Instalator sam nie pobiera klientów AI. CLI zainstalowane jedynie po stronie Windows nie wystarczą.
4. Otwórz ponownie Ubuntu w Windows Terminal. Wpisz `hub --check`, następnie `hub`. Jeżeli PATH nie zawiera ~/.local/bin, wpisz `~/.local/bin/hub` albo użyj `Start-Hub.cmd`. Sprawdzenie wykrywa narzędzia bez sprawdzania logowania ani dostępności modeli. Jeśli brakuje agy, wspólny czat nie zadziała.
5. Wybierz N i folder testowy, np. `~/hub-demo`. Możesz wkleić ścieżkę z Eksploratora, np. `C:\Projekty\Demo`. Przy pierwszym wejściu potwierdź zaufanie tylko do własnego projektu. Hub doda GEMINI.md, jeśli go brakuje. Wybierz dostępne na swoim koncie modele przez Ctrl+A, potem v. Presety z Maca mogą być niedostępne. Aby włączyć Claude po zalogowaniu, wpisz w Ubuntu w katalogu projektu `hub team claude on`.

## Próba bez kont i wydawania tokenów

W katalogu rozpakowanej paczki w Ubuntu uruchom `bash install.sh --dry-run`. Uruchamia testy Pythona bez instalowania. Testy nie potwierdzają działania WSL, schowka systemowego ani połączeń z usługami AI.

## Test po instalacji

Sprawdź przełączanie panelu Ctrl+A, potem b, oraz schowek przez zaznaczenie tekstu z polskimi znakami i wklejenie do Notatnika. Ctrl+A, potem 4 otwiera Work Chat. Wpisz `/status`. Sama komenda nie uruchamia agentów. Zwykła wiadomość po uzgodnieniu planu zleca pracę i może zużyć limity kont. Dyskusję bez wdrożenia rozpoczyna `/discuss`.

Ctrl+A, potem q odłącza widok. Zadania mogą dalej działać w WSL. Zatrzymanie WSL kończy procesy. Przed aktualizacją dokończ zadania i zamknij sesje Huba. Szczegóły są w TERMINAL.md.

## Pochodzenie

Agent Deck z [repozytorium autora](https://github.com/asheshgoplani/agent-deck) w rewizji 31e193d62fabcb0bc711a01bac2bb546d7b72773 z lokalnymi zmianami opisanymi w ../agent-deck-improvements.patch. Licencja w ../LICENSE-Agent-Deck.txt. Kompilacja z katalogu źródłowego projektu po zastosowaniu łatki używa polecenia `GOOS=linux GOARCH=amd64 CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o agent-deck-local ./cmd/agent-deck`.
